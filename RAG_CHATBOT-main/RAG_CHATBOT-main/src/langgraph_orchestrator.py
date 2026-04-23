from typing import TypedDict, List, Dict, Any, Optional
from langgraph.graph import StateGraph, END
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.documents import Document
from src.vector_store import get_vector_store
from src.router import routing_logic
from langgraph.checkpoint.memory import MemorySaver

class AgentState(TypedDict):
    query: str
    thread_id: str
    context: List[Any]
    draft_answer: str
    confidence: float
    escalate: bool
    human_response: Optional[str]
    reasoning: Optional[Dict[str, Any]]

def retrieve_context_node(state: AgentState):
    query = state["query"]
    vectorstore = get_vector_store()
    results = vectorstore.similarity_search_with_score(query, k=3)
    
    # Filter out chunks that are mathematically too far away
    # We relaxed the distance limit to 1.8 because project-specific questions might use different phrasing
    docs = [doc for doc, score in results if score < 1.8]
    return {"context": docs}

def generate_draft_node(state: AgentState):
    query = state["query"]
    context = state.get("context", [])
    
    if not context:
        return {"draft_answer": "I'm sorry, I am unable to answer because that information isn't available in the provided document.", "confidence": 0.0, "reasoning": {"chunks": [], "prompt": "No context met thresholds. Vector generation bypassed."}}
    
    # Concatenate retrieved chunks
    context_text = "\n\n".join([doc.page_content for doc in context])
    
    try:
        import os
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise ValueError("GROQ_API_KEY is missing or empty. Please add it to .env")
        # Instantiate LLM (Requires GROQ_API_KEY in .env)
        llm = ChatGroq(model="llama-3.1-8b-instant", temperature=0.2, api_key=api_key)
        
        # Build strict prompt forcing the LLM to ground itself in the context
        prompt = ChatPromptTemplate.from_template(
            "You are a professional customer support AI.\n"
            "Answer the user's question directly using ONLY the provided Context.\n"
            "IMPORTANT: Do NOT use phrase preambles like 'Based on the provided context...' or 'I can help you understand...'. "
            "Just give the direct, professional answer immediately.\n"
            "If the context does not provide the answer, politely state that the information is unavailable.\n\n"
            "Context:\n{context}\n\n"
            "User Question: {query}\n"
            "Answer:"
        )
        
        # Execute chain
        chain = prompt | llm
        response_msg = chain.invoke({"context": context_text, "query": query})
        draft = response_msg.content
        
        # Capture AI Reasoning internals
        reasoning_data = {
            "chunks": [doc.page_content for doc in context],
            "prompt": prompt.format(context=context_text, query=query)
        }
        
        # Append Source Citations
        sources = set()
        for doc in context:
            import os
            src_name = os.path.basename(doc.metadata.get("source", "Unknown Document"))
            if src_name.startswith("temp_"):
                src_name = src_name[5:]
            page = doc.metadata.get("page", 0) + 1 # Often 0-indexed
            sources.add(f"{src_name} (Page {page})")
            
        if sources:
            draft += "<br><br><b>Sources:</b><br>" + "<br>".join([f"• {s}" for s in sources])
            
        confidence = 0.9 # Hardcoded for now; could be graded by the LLM itself
        
    except Exception as e:
        draft = f"System Error: LLM API connection failed. Ensure you have added your GROQ_API_KEY to the .env file. Error: {str(e)}"
        confidence = 0.0
        reasoning_data = {}
        
    return {"draft_answer": draft, "confidence": confidence, "reasoning": reasoning_data}

def evaluate_rules_node(state: AgentState):
    draft = state.get("draft_answer", "")
    query = state.get("query", "").lower()
    
    escalate = False
    # Only route to HITL for very specific escalation intents
    if "refund" in query or "angry" in query or "manager" in query:
        escalate = True
        
    return {"escalate": escalate}

def hitl_wait_node(state: AgentState):
    # This node is the designated interruption point.
    return state

def finalize_output_node(state: AgentState):
    human_response = state.get("human_response")
    if human_response:
        final = human_response
    else:
        final = state.get("draft_answer", "Error resolving output.")
    return {"draft_answer": final}

def build_graph():
    workflow = StateGraph(AgentState)
    
    workflow.add_node("retrieve", retrieve_context_node)
    workflow.add_node("generate", generate_draft_node)
    workflow.add_node("evaluate", evaluate_rules_node)
    workflow.add_node("hitl_wait", hitl_wait_node)
    workflow.add_node("finalize", finalize_output_node)
    
    workflow.set_entry_point("retrieve")
    workflow.add_edge("retrieve", "generate")
    workflow.add_edge("generate", "evaluate")
    
    workflow.add_conditional_edges(
        "evaluate",
        routing_logic,
        {
            "escalate": "hitl_wait",
            "respond": "finalize"
        }
    )
    
    workflow.add_edge("hitl_wait", "finalize")
    workflow.add_edge("finalize", END)
    
    checkpointer = MemorySaver()
    app = workflow.compile(checkpointer=checkpointer, interrupt_before=["hitl_wait"])
    return app

# Initialize the global graph
graph_app = build_graph()

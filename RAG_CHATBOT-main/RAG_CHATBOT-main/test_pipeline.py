import os
from fpdf import FPDF
from src.document_loader import load_pdf
from src.chunking import chunk_documents
from src.vector_store import build_vector_store
from src.langgraph_orchestrator import graph_app

# 1. Generate Dummy PDF
pdf_path = "dummy_manual.pdf"
if not os.path.exists(pdf_path):
    print("Generating Dummy PDF...")
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    text = (
        "Welcome to the Internet Router Support Manual.\n\n"
        "If your router starts smoking, this is a fire hazard. Please unplug it immediately and we will offer a full refund.\n\n"
        "To reset your device, press the red button on the back for 10 seconds."
    )
    pdf.multi_cell(0, 10, text)
    pdf.output(pdf_path)

# 2. Ingest
print("Loading PDF...")
documents = load_pdf(pdf_path)
print(f"Loaded {len(documents)} pages.")

# 3. Chunk
print("Chunking documents...")
chunks = chunk_documents(documents)
print(f"Created {len(chunks)} chunks.")

# 4. Embed & Store
print("Building ChromaDB vector store...")
build_vector_store(chunks)
print("Vector store ready.")

# 5. Test Inference
print("\n--- Testing Graph Inference ---")

# Test 1: Normal Query
query1 = "How do I reset my device?"
print(f"\nQuery: {query1}")
config1 = {"configurable": {"thread_id": "test_thread_1"}}
result1 = graph_app.invoke({"query": query1, "thread_id": "test_thread_1"}, config=config1)
print(f"Answer: {result1.get('draft_answer')}")

# Test 2: HITL Escalation (Trigger Keyword: refund)
query2 = "My router is smoking and I want a refund."
print(f"\nQuery: {query2}")
config2 = {"configurable": {"thread_id": "test_thread_2"}}
result2 = graph_app.invoke({"query": query2, "thread_id": "test_thread_2"}, config=config2)

# Check state
snapshot = graph_app.get_state(config2)
if snapshot.next and "hitl_wait" in snapshot.next:
    print("-> System correctly triggered HITL interrupt!")
    print("-> Escalation Reason detected.")
    
    # 6. Test HITL Resolution
    print("\n--- Testing HITL Resolution ---")
    print("Injecting Human Response...")
    graph_app.update_state(config2, {"human_response": "I am so sorry about the smoking router. I have processed your refund."}, as_node="hitl_wait")
    
    # Resume graph
    resume_result = graph_app.invoke(None, config=config2)
    print(f"Final Output to User after Human interaction: {resume_result.get('draft_answer')}")
else:
    print("-> Failed to trigger HITL. Output was:", result2.get("draft_answer"))

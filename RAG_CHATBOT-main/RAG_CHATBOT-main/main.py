import os
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv

from src.document_loader import load_pdf
from src.chunking import chunk_documents
from src.vector_store import build_vector_store, get_vector_store
from src.langgraph_orchestrator import graph_app

load_dotenv()

app = FastAPI(title="RAG HITL Customer Support Assistant", description="API serving Vector Operations and HITL queues")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    query: str
    thread_id: str

class ResolveRequest(BaseModel):
    human_response: str

@app.post("/api/v1/upload")
async def upload_pdf(file: UploadFile = File(...)):
    try:
        # Check if document is already in the vector database
        store = get_vector_store()
        try:
            data = store._collection.get(include=['metadatas'])
            existing_sources = set()
            for meta in data.get('metadatas', []):
                if meta and 'source' in meta:
                    src = os.path.basename(meta['source'])
                    if src.startswith("temp_"):
                        src = src[5:]
                    existing_sources.add(src)
            if file.filename in existing_sources:
                return {"status": "error", "message": f"Document '{file.filename}' already exists in the Knowledge Base."}
        except:
            pass # Fails gracefully if collection doesn't exist yet

        if not file.filename.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files are supported.")
            
        file_path = f"temp_{file.filename}"
        with open(file_path, "wb") as f:
            f.write(await file.read())
            
        # Ingest to RAG Pipeline
        documents = load_pdf(file_path)
        chunks = chunk_documents(documents)
        build_vector_store(chunks)
        os.remove(file_path) # Cleanup
        return {"status": "success", "message": f"Successfully indexed {file.filename} into ChromaDB"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/chat")
async def chat_endpoint(request: ChatRequest):
    # Setup state
    initial_state = {"query": request.query, "thread_id": request.thread_id}
    config = {"configurable": {"thread_id": request.thread_id}}
    
    # Run graph until end or interrupt
    result = graph_app.invoke(initial_state, config=config)
    
    # Check if interrupted
    snapshot = graph_app.get_state(config)
    if snapshot.next and "hitl_wait" in snapshot.next:
        return {"status": "pending_hitl", "message": "Redirecting to a human agent, please wait.", "thread_id": request.thread_id}
    
    # Return answer if no interrupt
    final_answer = result.get("draft_answer", "Error generating response.")
    reasonings = result.get("reasoning", {})
    return {"status": "ok", "answer": final_answer, "reasoning": reasonings}

@app.get("/api/v1/stats")
async def get_stats():
    try:
        store = get_vector_store()
        count = store._collection.count()
        
        # Calculate true unique document count
        data = store._collection.get(include=['metadatas'])
        sources = set()
        for meta in data.get('metadatas', []):
            if meta and 'source' in meta:
                sources.add(meta['source'])
                
        return {"documents": len(sources), "chunks": count, "embeddings": count}
    except Exception:
        return {"documents": 0, "chunks": 0, "embeddings": 0}

@app.get("/api/v1/documents")
async def get_documents():
    try:
        store = get_vector_store()
        data = store._collection.get(include=['metadatas'])
        sources = set()
        for meta in data.get('metadatas', []):
            if meta and 'source' in meta:
                import os
                src_name = os.path.basename(meta['source'])
                if src_name.startswith("temp_"):
                    src_name = src_name[5:]
                sources.add(src_name)
        return {"documents": list(sources)}
    except Exception:
        return {"documents": []}

@app.delete("/api/v1/documents/{filename}")
async def delete_document(filename: str):
    try:
        store = get_vector_store()
        data = store._collection.get(include=['metadatas'])
        ids_to_delete = []
        for i, meta in enumerate(data.get('metadatas', [])):
            if meta and 'source' in meta:
                import os
                src_name = os.path.basename(meta['source'])
                if src_name.startswith("temp_"):
                    src_name = src_name[5:]
                if src_name == filename:
                    ids_to_delete.append(data['ids'][i])
        
        if ids_to_delete:
            store._collection.delete(ids=ids_to_delete)
            return {"status": "success", "deleted_chunks": len(ids_to_delete)}
        else:
            raise HTTPException(status_code=404, detail="File not found in database")
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/v1/hitl/pending")
async def get_pending_hitl():
    """Returns a placeholder. In a production app, this queries active checkpointers."""
    return {"pending_threads": ["Endpoint ready. Tracking multiple thread checkpointers requires an explicitly mapped external DB."]}

@app.post("/api/v1/hitl/resolve/{thread_id}")
async def resolve_hitl(thread_id: str, request: ResolveRequest):
    config = {"configurable": {"thread_id": thread_id}}
    
    snapshot = graph_app.get_state(config)
    if not snapshot.next or "hitl_wait" not in snapshot.next:
        raise HTTPException(status_code=400, detail="Thread is not waiting for HITL.")
        
    # Inject the human response directly into the checkpoint
    graph_app.update_state(config, {"human_response": request.human_response}, as_node="hitl_wait")
    
    # Resume graph execution
    result = graph_app.invoke(None, config=config)
    
    final_answer = result.get("draft_answer", "Error resolving output.")
    return {"status": "resumed", "thread_id": thread_id, "final_answer": final_answer}

# Mount Frontend static files to root (So visiting http://localhost:8000 loads the UI)
if os.path.exists("static"):
    app.mount("/", StaticFiles(directory="static", html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    # To run this script: uvicorn main:app --reload
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)

import os
from typing import List
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document
from src.embeddings import get_embedding_model

PERSIST_DIR = "./chroma_db"

def build_vector_store(chunks: List[Document]):
    """Builds and persists a ChromaDB vector store from document chunks."""
    embeddings = get_embedding_model()
    # Create or update the vector store
    vectorstore = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=PERSIST_DIR,
        collection_name="support_kb"
    )
    vectorstore.persist()
    return vectorstore

def get_vector_store():
    """Retrieves the existing ChromaDB vector store."""
    embeddings = get_embedding_model()
    if not os.path.exists(PERSIST_DIR):
        print(f"Warning: Vector DB directory '{PERSIST_DIR}' does not exist yet.")
    vectorstore = Chroma(
        persist_directory=PERSIST_DIR,
        embedding_function=embeddings,
        collection_name="support_kb"
    )
    return vectorstore

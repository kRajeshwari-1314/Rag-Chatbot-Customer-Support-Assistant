from langchain_community.embeddings import HuggingFaceEmbeddings

def get_embedding_model():
    """Returns a local sentence-transformer embedding model."""
    # Using a fast, lightweight local model suitable for most RAG tutorials/internships
    embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
    return embeddings

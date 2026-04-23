# High-Level Design (HLD): RAG Customer Support Assistant

## 1. System Overview
**Problem Definition:** Traditional customer support systems rely heavily on human agents, leading to slow response times and high operational costs. Pure LLM-based bots often hallucinate and lack specific company knowledge trapped in unstructured PDFs.
**Scope of the System:** A Retrieval-Augmented Generation (RAG) system that safely orchestrates query resolution using LangGraph. The system ingests company PDFs, accurately retrieves context, generates grounded responses via an LLM, and includes a Human-in-the-Loop (HITL) escalation mechanism for edge-cases or low-confidence scenarios.

## 2. Architecture Diagram
```mermaid
graph TD
    User([User]) -->|Query| UI[User Interface]
    UI -->|Start Session| Orchestrator[LangGraph Workflow Engine]
    
    subgraph Document Ingestion Pipeline
        PDF[Raw PDFs] --> Loader[Document Loader]
        Loader --> Chunker[Chunking System]
        Chunker --> Embed[Embedding Module]
        Embed --> VDB[(ChromaDB Vector Store)]
    end
    
    subgraph Runtime Execution
        Orchestrator --> Retriever[Retrieval Layer]
        Retriever -->|Similarity Search| VDB
        VDB -->|Top-K Context| Retriever
        Retriever --> LLM[LLM Processing Layer]
        LLM --> Router[Routing / Decision Layer]
    end
    
    Router -->|Confidence High| Resp[Stream Output to User]
    Router -->|Confidence Low or Intent Trigger| HITL((HITL System))
    HITL -->|Wait for Human| Dashboard[Human Dashboard]
    Dashboard -->|Inject Response| Orchestrator
```

## 3. Component Description
- **Document Loader:** Extracts static text and metadata from PDF files using semantic parsing libraries.
- **Chunking Strategy:** Uses Recursive Character Text Splitting to divide text into digestible fragments (e.g., 700 chars with 100 char overlap) preserving context boundaries.
- **Embedding Model:** Converts text chunks into dense mathematical vectors for semantic layout.
- **Vector Store (ChromaDB):** An optimized local vector database enabling high-speed cosine similarity nearest-neighbor lookup.
- **Retriever:** Acts as the bridge, using the embedded user query to fetch the most semantically relevant text chunks from the Vector Store.
- **LLM Processing Layer:** The foundational Generative AI model that constructs the final answer exclusively using the retrieved context.
- **Graph Workflow Engine (LangGraph):** A state machine (Directed Acyclic Graph) managing conversational sequence phases, memory checkpoints, and thread suspension.
- **Routing Layer:** A rules engine grading LLM output confidence, keyword intent, and sentiment to conditionally govern if the bot responds or escalates.
- **HITL Module:** A structured off-ramp to queue complex issues to a human agent, halting the bot thread and waiting for an async payload to resume.

## 4. Data Flow
**Ingestion Lifecycle:**
Raw PDF → Text Extraction → Cleaning/Normalization → Text Chunking → Vector Embeddings Generated → Stored & Indexed in ChromaDB.

**Query Lifecycle:**
User Query → Embedded into a vector → Cosine Similarity Search in ChromaDB → Top-K chunks retrieved → Chunks injected into LLM Prompt Canvas → LLM drafts response → Router Evaluates Confidence → 
If Pass: Stream to User.
If Fail: Save State → Interrupt Thread → Alert Human → Human Injects Answer → Resume State → Stream to User.

## 5. Technology Choices
- **ChromaDB:** Selected due to its lightweight nature, SQLite backed storage, and sufficient performance for local workloads without DevOps overhead.
- **LangGraph:** Chosen over standard LangChain because LangGraph natively supports cyclic flows, state persistence, and manual thread interrupts (crucial for HITL pausing).
- **LLM Choice:** Can support OpenAI `gpt-4o-mini` for fast instruction-following, or open-source `llama3-8b` deployed locally.
- **FastAPI:** To wrap the core logic in a high-performance asynchronous API for chat, polling, and webhooks.

## 6. Scalability Considerations
- **Handling Large Documents:** Vector chunking prevents LLM context window overflows. ChromaDB utilizes HNSW indexing allowing `log(N)` lookups regardless of document corpus size.
- **Increasing Query Load:** FastAPI's asynchronous architecture handles multiple simultaneous requests non-blockingly. LangGraph's Thread Checkpointers use SQLite/Postgres to persist states outside of RAM.
- **Latency Concerns:** To mitigate cold starts and LLM generation time, streaming responses (Server-Sent Events) can be employed, allowing the UI to start rendering answers instantly.

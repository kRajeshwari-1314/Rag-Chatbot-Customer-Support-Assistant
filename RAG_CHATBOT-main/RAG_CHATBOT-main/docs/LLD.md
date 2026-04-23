# Low-Level Design (LLD): RAG Customer Support Assistant

## 1. Module-Level Design
- **Document Processing Module:** Uses standard PDF loaders (like `PyMuPDFLoader`) to read binary streams and output `Document(page_content, metadata)` lists.
- **Chunking Module:** Employs `RecursiveCharacterTextSplitter(chunk_size=700, chunk_overlap=100)` to output fixed string arrays.
- **Embedding Module:** A wrapper around embedding endpoints (`embed_documents` and `embed_query`).
- **Vector Storage Module:** Singleton connection to a local ChromaDB instance managing the specific collections.
- **Retrieval Module:** Performs `similarity_search_with_score(query, k=4)`. It applies threshold filtering to discard irrelevant results.
- **Query Processing Module:** Constructs the specific prompt utilizing the string-joined context and the user query.
- **Graph Execution Module:** Configures the `StateGraph` object, initializing the Checkpointer for memory, and compiling the workflow flow.
- **HITL Module:** Interacts with LangGraph's interruption exceptions, exposing the thread data (`current_state`) to external API listeners.

## 2. Data Structures
**Document & Chunk Format:**
```json
{
  "page_content": "Detailed instructions on how to reboot your device...",
  "metadata": {"source": "manual.pdf", "page": 4}
}
```

**Embedding Structure:** Float array (e.g., `[0.015, -0.045, ... ]`) containing `N` dimensions based on the model used.

**Graph State Object (TypedDict):**
```python
class AgentState(TypedDict):
    thread_id: str
    query: str
    context: List[Any]
    draft_answer: str
    confidence: float
    escalate: bool
    human_response: str
```

**Query-Response Interface:**
```json
{
  "status": "resolved | pending_hitl",
  "response": "Final Answer text."
}
```

## 3. Workflow Design (LangGraph)
- **Nodes:**
  - `retrieve_context`: Fetches chunk data from ChromaDB.
  - `generate_draft`: Constructs LLM answer using standard Chat prompt.
  - `evaluate_rules`: Checks confidence, sentiment, and flags boolean `escalate`.
  - `hitl_wait`: Halts thread execution via Interrupt for human interaction.
  - `finalize_output`: Formats final JSON payload containing the bot or human response to surface to user.
- **Edges:** Input → `retrieve_context` → `generate_draft` → `evaluate_rules`
- **Conditional Edge:** From `evaluate_rules`:
  - If `escalate == True` → Route to `hitl_wait`
  - If `escalate == False` → Route to `finalize_output`

## 4. Conditional Routing Logic
The `evaluate_rules` node runs a deterministic logic block:
- **Low Confidence:** Extracted natively from the LLM self-grading step, or evaluating if the highest Cosine similarity score in retrieval crossed a minimum threshold.
- **Missing Context:** The retrieved context returns no documents (`[]`). Immediate escalation flag is set.
- **Complex/Sensitive Query:** Regex patterns flag high-risk user keywords (e.g., `"refund"`, `"lawyer"`, `"angry"`) triggering instant escalation without LLM generation attempt.

## 5. HITL Design
- **Trigger:** When LangGraph hits the `hitl_wait` node, it throws an `Interrupt` exception, suspending the python thread execution context and dumping the `AgentState` to SQLite memory checkpointers.
- **Status Response:** The REST API immediately returns an accepted trace to the user UI: "Redirecting to a human agent, please wait."
- **Integration:** The human accesses an admin dashboard polling `GET /api/hitl/pending`. After reviewing the paused log, they submit `POST /api/hitl/{thread_id}` with `{"human_response": "..."}` payload. The server injects the variable into the persistent state map and triggers `graph.resume(thread_id)`, pushing it to `finalize_output`.

## 6. API / Interface Design
`POST /chat`
- **Input:** `{"query": "How do I access settings?", "thread_id": "123"}`
- **Output:** `{"status": "ok", "answer": "Click the gear icon."}`

`GET /hitl`
- **Output:** `[{"thread_id": "124", "query": "Your product broke my table", "reason": "negative_sentiment"}]`

`POST /hitl/resolve/{thread_id}`
- **Input:** `{"answer_injection": "We are sorry, we will refund you."}`
- **Output:** `{"status": "resumed"}`

## 7. Error Handling
- **Missing Data / No Chunks:** Handled before prompt building. `draft_answer` is overwritten with hardcoded "Context missing" text, forcing evaluation node to escalate.
- **LLM Failure:** Try/Catch blocks around HTTP LLM invocations with a retry and exponential backoff. If limit exceeded, hard fallback to HITL queue.

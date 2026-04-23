# Technical Documentation: RAG System with LangGraph & HITL

## 1. Introduction
**What is RAG?**
Retrieval-Augmented Generation (RAG) is an architectural framework that bridges Large Language Models with specific, external knowledge bases. Rather than training models continuously on custom data, RAG retrieves relevant document snippets during inference and provides them to the LLM as explicit context to answer a given query.
**Why it is needed?**
Generic LLMs frequently hallucinate when interrogated about proprietary systems or local company procedures. RAG restricts the LLM to ground its answers strictly using factual, validated sources.
**Use Case Overview:**
This project focuses on a Customer Support Assistant. It programmatically auto-resolves Tier-1 support queries directly from manuals. Since customer interaction requires high accuracy and brand safety, a Human-in-the-Loop (HITL) off-ramp ensures that low confidence or sensitive interactions are immediately queued for human resolution.

## 2. System Architecture Explanation
The architecture relies entirely on an asynchronous pipeline built with **LangGraph**.
1. **Ingestion Platform:** PDF data is loaded, chunked, translated into spatial coordinates via embeddings, and indexed within a ChromaDB dataset.
2. **Retrieval & Generation Flow:** A chat message initiates a stateful session thread. LangGraph triggers the *Retrieval Node*, extracting nearby context arrays based on user query similarity. The *Generation Node* injects this retrieved context into a prompt urging the LLM to use *only* those fragments.
3. **Safety Governance:** The *Routing Layer* decides if the generated text is deterministic and safe. If yes, the user sees it. If the bot admits failure or triggers constraints, LangGraph's *Checkpointer* module halts thread execution (persisting its state to disk) and shifts control via an API payload to waiting support staff.

## 3. Design Decisions
- **Chunk Size Choice:** `700` token/character chunk sizes with an overlap of `100`. The chunks are large enough to contain contiguous paragraphs (representing complete thoughts) while being constrained enough to maintain an uncluttered context window for the LLM. The overlap prevents meaning fracture across page boundaries.
- **Embedding Strategy:** Dense vector embeddings (e.g. OpenAI's `text-embedding-3`). Semantic vector space maps synonyms contextually, so "notebook" and "laptop" map near each other, capturing real linguistic intent rather than literal text matching.
- **Retrieval Approach:** Top-K Nearest Neighbor Cosine Similarity. K is constrained to ~4 chunks.
- **Prompt Design Logic:** The system operates under strict guardrails. The prompt is injected with: *"You are an expert agent. Assess the question and answer using ONLY the provided <context>. If the <context> lacks facts to answer, definitively reply with 'INSUFFICIENT_CONTEXT'."*

## 4. Workflow Explanation (LangGraph)
Unlike chains representing one-way flows, **LangGraph** models the LLM framework as a Directed Acyclic Graph (DAG) state machine. A single memory payload (`AgentState`) flows circularly between nodes.
Nodes perform specialized computing tasks while conditional edges govern structural jumps. This allows us to intercept the execution thread mid-cycle and hold it asynchronously utilizing standard OS or database concurrency handling.

## 5. Conditional Logic
Intent detection leverages deterministic grading parameters:
- **Lexical Overrides:** Pre-execution regex checking blocks explicit profanity, or legal escalation terms out of the gate.
- **Self-Reflection Constraints:** Capturing exact strings like "INSUFFICIENT_CONTEXT" returned by the LLM drafting node.
When the criteria match the negative case, the deterministic python router edge redirects execution firmly out of the normal pipeline track and into the `hitl_wait` suspended node trap.

## 6. HITL Implementation
**Role of Human Intervention:** An operative agent handles unexpected scenarios, assuming the 'persona' of the bot within the user's ongoing session.
**Benefits & Limitations:** Ensures 100% resolution accuracy for dangerous queries and builds trust, but relies on a scaled sync-operator workforce to prevent web session timeout from the end-user's perspective. 

## 7. Challenges & Trade-offs
- **Retrieval Accuracy vs. Speed:** A larger Top-K limit increases context density, improving generation accuracy, but consumes broader context windows which costs more and increases TTFT (Time to First Token) generation speeds.
- **Chunk Size vs. Indexing Precision:** If chunks are too small, the underlying semantic value disintegrates. If they are too massive, their dimensional vectors become "muddy" and less accurate when matched against short specific queries.
- **Cost vs. Performance:** Opting for open-source local embeddings and LLMs (e.g., Llama/Mistral) eliminates volume-based API costs, making it infinitely scalable financially, though it sacrifices compute speed and hardware simplicity compared to managed API approaches.

## 8. Testing Strategy
- **Component Tests:** Evaluate vector mapping accuracy (ensure chunks are populated properly in SQLite representation).
- **Behavioral Scenarios:**
  - *Standard Happy Path:* "What is my account limit?" → verifies pipeline response accuracy.
  - *Intent Escalation:* "Connect me to a manager right now" → verifies immediate hitl flag execution.
  - *Context Desertion:* Queries in multiple foreign languages or nonsense text → verifies LLM self-reflection fallback works.

## 9. Future Enhancements
- **Agentic Multi-Document Selection:** Enabling the LLM to selectively query multiple unique sub-databases rather than searching a single unstructured pool.
- **Local Feedback Loop Mechanism:** Tracking diffs between what the LLM 'drafted' and what the human agent 'replaced' to structurally fine-tune weights offline.
- **End-to-End Containerization:** Wrapping ChromaDB, the API, the LangGraph app, and the Dashboard within a Kubernetes footprint for scalable enterprise rollout.

# Policy2Code — System Architecture Blueprint

## 1. Why Multi-Agent Verification?

Single-LLM "paste your policy and code" wrappers fail in production because:
1. **Context overflow & hallucination:** Stuffing an entire repository into one prompt misses subtle imports or fabricates line numbers.
2. **Static-only blind spots:** Code scanning alone cannot catch dynamic third-party scripts injected at runtime (e.g., tag managers or CDN beacons).
3. **Lack of closed-loop remediation:** Flagging a bug without generating a verified patch leaves teams stuck with manual work.

Policy2Code solves this with a **4-stage deterministic + agentic pipeline** orchestrated by **LangGraph**.

---

## 2. Multi-Agent Execution Graph

```mermaid
flowchart TD
    Input["Target Inputs: Policy URL + GitHub Repo + Live App URL"] --> Router["Resilient LLM Router (Gemini -> Groq -> OpenRouter)"]
    Input --> PolicyAgent["Agent 1: Legal Claim Extractor (PydanticAI)"]
    PolicyAgent -->|"Structured PolicyObligation[]"| FanOut{"Parallel Inspection"}
    FanOut --> CodeAgent["Agent 2: Tree-sitter AST Code Inspector"]
    FanOut --> RuntimeAgent["Agent 3: Playwright Live Runtime Sniffer"]
    CodeAgent -->|"CodeFinding[] (file:line AST)"| DriftJudge["Agent 4: LangGraph Drift Judge"]
    RuntimeAgent -->|"RuntimeFinding[] (Cookies/Beacons)"| DriftJudge
    DriftJudge -->|"DriftViolation[] + Score"| AutoFixer["Agent 5: Remediation Patch & PR Generator"]
    AutoFixer --> StreamUI["SSE Stream -> Next.js + React Flow Command Center"]
```

---

## 3. Resilience & Production Engineering

- **Multi-Provider Failover:** Every LLM call routes through `LLMRouter` (`Gemini 2.5 Flash` -> `Groq Llama 3.3 70B` -> `OpenRouter :free`). Rate limits (`429`) or timeouts trigger automatic exponential backoff and provider rotation.
- **Strict Type Safety:** All inter-agent messages use **Pydantic v2** schemas so malformed JSON never crashes downstream nodes.
- **Sandboxed Git Clones:** Repositories are shallow-cloned (`--depth=1`) into isolated temporary directories with strict size caps and automatic cleanup.
- **Real-Time Observability:** Every graph transition emits typed **Server-Sent Events (SSE)** so users and judges can inspect agent reasoning, retries, and tool calls live.

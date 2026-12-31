# Policy2Code

![Policy2Code — Autonomous Privacy & Compliance Drift Auditor](./docs/banner.png)

> **Autonomous Privacy & Compliance Drift Auditor & Auto-Fixer**  
> Built for **Zyrelyx Global AI Hackathon 2026** (*Architect, deploy, and scale next generation AI agents and autonomous SaaS*).

Startups draft Privacy Policies promising zero pre-consent tracking, strict cookie gating, and zero PII logging—yet ship code and third-party tags that silently violate those promises. **Policy2Code** audits **what your Privacy Policy promises** against **what your AST source code** and **live browser runtime** actually do, then generates **ready-to-merge unified diffs and GitHub Pull Requests**.

---

## Multi-Agent Architecture

```mermaid
flowchart TD
    Input["Inputs: Policy URL/Text + GitHub Repo + Live App URL"] --> Router["Resilient LLM Router (Gemini -> Groq -> OpenRouter :free)"]
    Input --> PolicyAgent["Agent 1: Legal Claim Extractor (PolicyParser)"]
    PolicyAgent -->|"PolicyObligation[]"| FanOut{"LangGraph Parallel Fan-Out"}
    FanOut --> CodeAgent["Agent 2: Tree-sitter AST Inspector (JS/TS/TSX/Python)"]
    FanOut --> RuntimeAgent["Agent 3: Playwright Live Runtime Sniffer"]
    CodeAgent -->|"CodeFinding[] (file:line AST)"| DriftJudge["Agent 4: LangGraph Drift Judge"]
    RuntimeAgent -->|"RuntimeFinding[] (Cookies/Beacons/Storage)"| DriftJudge
    DriftJudge -->|"DriftViolation[] + Score (0-100)"| AutoFixer["Agent 5: Auto-Fix Diff & GitHub PR Engine"]
    AutoFixer --> StreamUI["SSE Stream -> Next.js 16 + React Flow Command Center"]
```

---

## Key Engineering Highlights

- **AST-Level Precision (Not Fragile Regex):** Uses **Tree-sitter** (`0.27.0`) across `.py`, `.js`, `.jsx`, `.ts`, `.tsx` to ignore commented-out code and pinpoint exact `file:line` violations.
- **Dual Static + Dynamic Verification:** Pairs static AST scanning with **Playwright** (`1.65+`) headless Chromium inspection to catch pre-consent cookies, `localStorage` leaks, and dynamically injected third-party beacons.
- **Resilient Multi-Provider LLM Router:** Automatic retry & failover chain (**Google Gemini → Groq `openai/gpt-oss-120b` → OpenRouter `openrouter/free`**) with strict **Pydantic v2** schema validation and live telemetry.
- **Closed-Loop Auto-Remediation:** Generates git-ready unified diffs (`difflib`) and opens real GitHub Pull Requests via REST API (with safe `dry_run` preview when no token is supplied).
- **Live Inspectable Orchestration:** **LangGraph** streams node transitions in real time over **Server-Sent Events (SSE)** to a **Next.js 16 + React Flow** dashboard.

---

## Deterministic Evaluation Benchmark (`eval/`)

Verified via [`eval/run_benchmark.py`](./eval/run_benchmark.py) against the controlled NovaPulse fixture (`sample-target/`) and a clean commented repository:

| Metric | Measured Result |
| :--- | :--- |
| Category Precision | **100.00%** |
| Category Recall | **100.00%** |
| Category F1 Score | **100.00%** |
| Clean Repo False Positives | **0** (decoy comments ignored) |
| Unit & Integration Tests (`pytest`) | **23 / 23 Passed** |

---

## Monorepo Structure

```text
policy2code/
├── apps/
│   ├── api/                 # FastAPI 0.165 + LangGraph 1.3 + Tree-sitter + Playwright
│   └── web/                 # Next.js 16.5 + Tailwind v4 + React Flow v12 UI
├── eval/                    # Automated precision/recall benchmark suite
├── sample-target/           # Deliberately drifted mini SaaS ("NovaPulse Cloud") for 1-click demos
├── docs/                    # Architecture, Deployment Guide, and Devpost submission assets
├── Dockerfile               # Production container with Chromium OS dependencies
├── render.yaml              # Render Free Docker blueprint
└── .env.example             # Safe environment template
```

---

## Local Quick Start

### 1. Configure Environment
```bash
cp .env.example .env
# Add at least GEMINI_API_KEY (and optional GROQ_API_KEY / OPENROUTER_API_KEY)
```

### 2. Run Backend (`apps/api`)
```bash
cd apps/api
python -m venv .venv
source .venv/Scripts/activate   # Windows Git Bash (or `source .venv/bin/activate` on Linux/macOS)
pip install -r requirements.txt
python -m playwright install chromium
uvicorn app.main:app --reload --port 8000
```

### 3. Run Frontend (`apps/web`)
```bash
cd apps/web
cp .env.example .env.local
npm install
npm run dev
```
Open `http://localhost:3000` and click **"Load NovaPulse Demo"** → **"Run Audit"**.

### 4. Run Tests & Benchmark
```bash
cd apps/api
python -m pytest -v
python ../../eval/run_benchmark.py
```

---

## Deployment & Docs

- [System Architecture](./docs/ARCHITECTURE.md)
- [Free Production Deployment Guide (Render + Vercel)](./docs/DEPLOYMENT_GUIDE.md)

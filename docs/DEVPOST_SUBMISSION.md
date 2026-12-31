# Policy2Code — Devpost Submission Copy-Paste Guide

Exact content mapped to every step of the **Zyrelyx Global AI Hackathon** Devpost form.

---

## Step 1: Project Overview

- **Project name** *(max 60 chars — 10 chars used)*:
  `Policy2Code`
- **Elevator pitch** *(max 200 chars — 159 chars used)*:
  `Autonomous multi-agent auditor that verifies Privacy Policies against Tree-sitter AST code and live Playwright runtime behavior, then auto-generates GitHub PR fixes.`
- **Thumbnail**:
  Upload `docs/devpost-cover-3x2.png` (exact 1200×800 3:2 ratio!).

---

## Step 2: Project Details

### About the project (Markdown — Copy & Paste!)

```markdown
## Inspiration
Startups routinely publish Privacy Policies promising *"no pre-consent tracking"*, *"strictly necessary cookies only"*, and *"never logging raw PII"*—while shipping analytics SDKs, console logs, and third-party beacons that silently violate those promises. Manual legal-to-engineering audits are slow, expensive, and break on the very next deployment. We built **Policy2Code** to close the compliance drift loop autonomously.

## What it does
Policy2Code verifies **what an app's Privacy Policy promises** against **what its source code and live browser runtime actually execute**, then writes the fixes:

1. **Agent 1 — Legal Claim Extractor (`PolicyParser`):** Parses any live Privacy Policy URL or raw Markdown into typed, verifiable `PolicyObligation` commitments with verbatim source quotes.
2. **Agent 2 — Static AST Code Inspector (`Tree-sitter`):** Walks `.py`, `.js`, `.jsx`, `.ts`, and `.tsx` syntax trees (ignoring comments) to pinpoint exact `file:line` violations—pre-consent trackers, cookie writes, PII logging, unencrypted `http://` calls, and third-party ad-broker transfers.
3. **Agent 3 — Live Runtime Sniffer (`Playwright`):** Launches a fresh zero-consent headless Chromium session against the live app URL to capture pre-consent cookies, `localStorage` leaks, and third-party network beacons.
4. **Agent 4 — LangGraph Drift Judge:** Cross-references Policy Obligations vs. AST + Runtime evidence in a stateful parallel fan-out graph, streaming real-time progress over SSE and scoring drift (`0–100`).
5. **Agent 5 — Autonomous Remediator & PR Engine:** Generates git-ready unified diffs (consent gating, PII redaction, HTTPS upgrades) and opens real GitHub Pull Requests via REST API.

## How we built it
- **Multi-Agent Orchestration:** `LangGraph` (`StateGraph` with parallel target inspection and real-time `astream` SSE events).
- **Resilient Multi-Provider LLM Router:** Automatic retry and failover chain across **Google Gemini (`gemini-3.5-flash-lite`) → Groq (`openai/gpt-oss-120b`) → OpenRouter (`openrouter/free`)** with strict **Pydantic v2** structured output validation.
- **Static & Dynamic Engines:** **Tree-sitter (`0.27.0`)** AST walkers + **Playwright (`1.65+`)** headless Chromium network/cookie/storage inspection.
- **Command Center UI:** **Next.js 16.5 (Turbopack)**, **Tailwind CSS v4**, and **React Flow (`@xyflow/react`)** rendering live node transitions, 3-column proof cards, and syntax-highlighted unified diffs.

## Challenges we ran into
- **Event Loop Subprocess Conflict on Windows:** `uvicorn --reload` forces `SelectorEventLoop` on Windows, which breaks `async_playwright()` subprocess launches (`NotImplementedError`). We solved this by isolating Windows headless browser sessions onto a dedicated `ProactorEventLoop` worker thread while keeping native async execution on Linux/Docker.
- **Static False Positives & LLM Transient `503` Spikes:** Our `eval/` benchmark flagged a false positive on benign `GET /health` `fetch()` calls, pushing us to refine outbound payload/domain heuristics until precision reached **100.00%**. Similarly, real `503 UNAVAILABLE` spikes during testing validated our multi-provider `LLMRouter` retry & failover design.

## Accomplishments that we're proud of
- **100.00% Precision, 100.00% Recall, 100.00% F1** with **0 false positives** on our automated `eval/run_benchmark.py` suite (30 ms runtime).
- **23 / 23 automated unit & integration tests** passing (`pytest`).
- End-to-end live audit on our deliberately drifted **NovaPulse Cloud** target detecting 5/5 policy violations across both AST and live Chromium runtime, generating clean unified diffs in one flow.

## What we learned
Combining deterministic AST + browser telemetry with structured LLM adjudication eliminates hallucinated line numbers and turns AI from a passive chat wrapper into verifiable engineering infrastructure.

## What's next for Policy2Code
- GitHub Actions CI/CD check that blocks PR merges whenever new code introduces Privacy Policy drift.
- Automatic bidirectional Privacy Policy PR updates when intentional new analytics SDKs are added.
- Multi-page authenticated crawl flows for deeper SaaS runtime auditing.
```

### Built with (Tags — pick/type up to 25)
`python`, `fastapi`, `langgraph`, `nextjs`, `typescript`, `tailwindcss`, `react-flow`, `tree-sitter`, `playwright`, `pydantic`, `gemini-api`, `groq`, `openrouter`, `docker`, `github-api`

### "Try it out" links
1. **Live Web App:** `https://<your-vercel-app>.vercel.app`
2. **Backend API & Swagger Docs:** `https://<your-render-service>.onrender.com/docs`
3. **GitHub Repository:** `https://github.com/<your-username>/policy2code`

### Image gallery (3:2 or crisp screenshots — upload 4–5 images)
Upload these in order:
1. `docs/devpost-cover-3x2.png` (Cover banner)
2. Screenshot of **Live LangGraph Execution Trace** mid-run (`PolicyParser COMPLETE` -> `Tree-sitter` & `Playwright RUNNING`)
3. Screenshot of **Compliance Drift Score (`5/100`) + Drift Violations 3-Column Proof Cards**
4. Screenshot of **Auto-Fix Code Diff Viewer + GitHub PR Export**
5. Screenshot of **AST & Runtime Evidence Tab**

### Video demo script (~2 minutes — YouTube / Loom / Vimeo)
- **0:00 – 0:20 (The Problem):** Show NovaPulse's Privacy Policy promising no pre-consent tracking, then open `src/app/layout.tsx` showing `posthog.init()` + `document.cookie` secretly running.
- **0:20 – 0:45 (Architecture & Setup):** Briefly show the **Policy2Code** header (`API Online | gemini → groq → openrouter`) and explain the 5-agent LangGraph + Tree-sitter + Playwright stack.
- **0:45 – 1:30 (Live Execution):** Click **"Load NovaPulse Demo"** → **"Run Audit"**. Narrate the **React Flow graph** lighting up in real time via SSE (`PolicyParser` → parallel `Tree-sitter AST` + `Playwright` → `Drift Judge` → `Remediator`).
- **1:30 – 2:00 (Proof & Auto-Fix):** Show `5/100` score, expand a Drift Violation showing Policy Quote + `file:line` + Playwright beacon, switch to **Auto-Fix Patches** tab showing `hasUserConsent()` unified diff + GitHub PR export, and flash `pytest` (`23/23`) + `eval/` (`100% F1`) terminal output!

---

## Step 3: Additional Info (Upload Clean Source ZIP <= 35 MB)

Do NOT zip `node_modules/` or `.venv/` or `.env`! Run this single Git command from `~/OneDrive/Desktop/policy2code` to create a super clean **~150 KB** source archive with zero secrets:

```bash
git archive --format=zip --output=policy2code-submission.zip HEAD
```

Upload `policy2code-submission.zip` in the **Upload a File** box, then delete it locally before pushing if desired (or keep it outside git).

---

## Step 4: Submit
Check the Official Rules & Terms checkbox and click **Submit project**! (You can still edit until **Dec 7, 2026 @ 10:30 AM IST**.)

# Policy2Code

> **Autonomous Privacy & Compliance Drift Auditor & Auto-Fixer**  
> Built for **Zyrelyx Global AI Hackathon 2026** (*Architect, deploy, and scale next generation AI agents and autonomous SaaS*).

Policy2Code eliminates silent compliance drift between what an application's **Privacy Policy promises** and what its **source code + live runtime actually execute**.

---

## Core Capabilities

1. **Legal Claim Extraction (`PolicyParser` Agent):** Converts unstructured Privacy Policy URLs/text into typed, verifiable compliance obligations (tracking, cookies, PII logging, third-party sharing, retention).
2. **AST-Level Code Auditing (`Tree-sitter` Inspector):** Parses JavaScript/TypeScript/Python repositories at the syntax-tree level (not fragile regex) to pinpoint exact `file:line` tracking SDKs, cookie writes, and PII leaks.
3. **Live Runtime Inspection (`Playwright` Sniffer):** Launches an isolated headless browser against the live URL to capture pre-consent cookies, third-party network beacons, and storage mutations.
4. **Autonomous Drift Judge & Auto-Fixer (`LangGraph`):** Cross-references Policy vs. Code vs. Runtime evidence, computes a Compliance Drift Score, streams live agent state via SSE, and generates unified code patches (or 1-click GitHub PRs).
5. **Resilient Multi-Provider LLM Router:** Automatic failover across **Google Gemini -> Groq -> OpenRouter (`:free`)** with structured Pydantic validation.

---

## Monorepo Structure

```text
policy2code/
├── apps/
│   ├── api/            # FastAPI + LangGraph + PydanticAI + Tree-sitter + Playwright backend
│   └── web/            # Next.js 16 + Tailwind + React Flow live agent command center
├── eval/               # Automated accuracy benchmarks against intentionally drifted repos
├── sample-target/      # Deliberately drifted mini SaaS app for deterministic testing & live demos
├── docs/               # System architecture diagrams & engineering design docs
├── .env.example        # Environment variable template (safe to commit)
├── .gitattributes      # Cross-platform LF line-ending normalization
└── .gitignore          # Strict secret, build, and runtime artifact exclusions
```

---

## Architecture

See [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) for the full multi-agent state graph, resilience chain, and data flow.

---

## Quick Start (Updated per Phase)

*Build phases in progress — setup commands will expand as each service comes online.*

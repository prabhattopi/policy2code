# Policy2Code Evaluation Suite

This folder contains deterministic benchmarks verifying Policy2Code's static AST scanner and drift adjudication engine against known ground-truth fixtures:

- **Drifted Target (`sample-target/`):** Verifies 100% category recall across pre-consent analytics, tracking cookies, PII logging, third-party data broker transfers, and unencrypted HTTP calls.
- **Clean & Commented Fixture:** Verifies Tree-sitter ignores decoy comments (`// posthog.init(...)`) and produces `0` false positives on clean code.

## Run

```bash
cd apps/api
source .venv/Scripts/activate
python ../../eval/run_benchmark.py
```

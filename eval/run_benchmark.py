"""Deterministic Accuracy Benchmark for Policy2Code Static AST & Drift Engine.

Evaluates precision, recall, F1, comment-immunity, and false-positive rate against
the controlled NovaPulse fixture (`sample-target/`) and a clean synthetic fixture.
Run from `apps/api`:
    python ../../eval/run_benchmark.py
"""

import sys
import tempfile
import time
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1] / "apps" / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.schemas.audit import ObligationCategory, PolicyObligation  # noqa: E402
from app.services.ast_scanner import ASTCodeScanner  # noqa: E402
from app.services.drift_judge import _deterministic_fallback, compute_compliance_score  # noqa: E402


EXPECTED_SAMPLE_CATEGORIES = {
    ObligationCategory.ANALYTICS_TRACKING,
    ObligationCategory.COOKIES_CONSENT,
    ObligationCategory.PII_LOGGING,
    ObligationCategory.THIRD_PARTY_SHARING,
    ObligationCategory.ENCRYPTION_SECURITY,
}


def run_benchmark() -> int:
    start = time.perf_counter()
    scanner = ASTCodeScanner()
    sample_dir = Path(__file__).resolve().parents[1] / "sample-target"

    # 1. Recall & Precision on intentionally drifted sample-target
    sample_res = scanner.scan_directory(sample_dir)
    detected_cats = {f.category for f in sample_res.findings}

    true_positives = len(EXPECTED_SAMPLE_CATEGORIES & detected_cats)
    false_negatives = len(EXPECTED_SAMPLE_CATEGORIES - detected_cats)
    false_positives_sample = len(detected_cats - EXPECTED_SAMPLE_CATEGORIES)

    # 2. Comment-immunity + Zero-False-Positive check on clean repo
    with tempfile.TemporaryDirectory() as tmp:
        clean_file = Path(tmp) / "clean_service.ts"
        clean_file.write_text(
            "// posthog.init('commented_tracker_ignored')\n"
            "/* document.cookie = 'ad_track=1'; */\n"
            "export function greet(name: string) {\n"
            "  console.info('Welcome to NovaPulse', name);\n"
            "  return fetch('https://api.novapulse.local/health');\n"
            "}\n",
            encoding="utf-8",
        )
        clean_res = scanner.scan_directory(Path(tmp))

    clean_fp = len(clean_res.findings)

    # 3. Drift Judge Alignment Check
    synthetic_obligations = [
        PolicyObligation(
            id=f"OBL-{i:02d}",
            category=cat,
            statement=f"Prohibit {cat.value}",
            source_quote=f"Policy prohibits {cat.value}",
        )
        for i, cat in enumerate(sorted(EXPECTED_SAMPLE_CATEGORIES, key=lambda c: c.value), start=1)
    ]
    violations, _ = _deterministic_fallback(synthetic_obligations, sample_res.findings, [])
    score = compute_compliance_score(violations)

    elapsed_ms = int((time.perf_counter() - start) * 1000)
    total_fp = false_positives_sample + clean_fp
    precision = true_positives / (true_positives + total_fp) if (true_positives + total_fp) else 0.0
    recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0

    print("=== Policy2Code Evaluation Benchmark ===")
    print(f"Files Scanned (sample-target): {sample_res.files_scanned}")
    print(f"AST Findings Detected        : {len(sample_res.findings)}")
    print(f"Drift Violations Matched     : {len(violations)} / {len(EXPECTED_SAMPLE_CATEGORIES)}")
    print(f"Computed Compliance Score    : {score}/100")
    print(f"Clean Repo False Positives   : {clean_fp}")
    print(f"Category Precision           : {precision:.2%}")
    print(f"Category Recall              : {recall:.2%}")
    print(f"Category F1 Score            : {f1:.2%}")
    print(f"Benchmark Runtime            : {elapsed_ms} ms")

    return 0 if (recall == 1.0 and clean_fp == 0) else 1


if __name__ == "__main__":
    raise SystemExit(run_benchmark())

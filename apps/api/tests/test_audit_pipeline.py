from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.audit import (
    CodeFinding,
    DriftViolation,
    LLMTelemetry,
    ObligationCategory,
    PolicyObligation,
    RuntimeFinding,
    Severity,
)
from app.services.audit_graph import AuditOrchestrator
from app.services.drift_judge import DriftJudgeAgent, compute_compliance_score
from app.services.remediator import RemediatorAgent, build_unified_diff


def test_compute_compliance_score_clamped():
    violations = [
        DriftViolation(
            id="DRIFT-01",
            obligation_id="OBL-01",
            severity=Severity.CRITICAL,
            title="PII Leak",
            explanation="Logs raw email.",
            policy_quote="Never log emails.",
        ),
        DriftViolation(
            id="DRIFT-02",
            obligation_id="OBL-02",
            severity=Severity.HIGH,
            title="Pre-consent Tracker",
            explanation="Loads PostHog.",
            policy_quote="No tracking before opt-in.",
        ),
    ]
    assert compute_compliance_score(violations) == 60
    assert compute_compliance_score([]) == 100


def test_build_unified_diff_formats_git_patch():
    orig = "console.log(email);\n"
    patched = "console.log('[REDACTED]');\n"
    diff = build_unified_diff("src/auth.ts", orig, patched)
    assert "--- a/src/auth.ts" in diff
    assert "+++ b/src/auth.ts" in diff
    assert "-console.log(email);" in diff
    assert "+console.log('[REDACTED]');" in diff


@pytest.mark.asyncio
async def test_drift_judge_deterministic_fallback_when_router_fails():
    class FailingRouter:
        async def generate_structured(self, *args, **kwargs):
            raise RuntimeError("Simulated outage")

    obligations = [
        PolicyObligation(
            id="OBL-01",
            category=ObligationCategory.ANALYTICS_TRACKING,
            statement="No analytics before consent",
            source_quote="We never track before consent.",
        )
    ]
    code_findings = [
        CodeFinding(
            id="CODE-01",
            category=ObligationCategory.ANALYTICS_TRACKING,
            file_path="src/app/layout.tsx",
            line_start=7,
            line_end=7,
            symbol_or_call="posthog.init",
            snippet="posthog.init('key')",
        )
    ]
    runtime_findings = [
        RuntimeFinding(
            id="RUN-01",
            category=ObligationCategory.ANALYTICS_TRACKING,
            kind="network_beacon",
            target="us.i.posthog.com",
            details="Loaded before consent",
        )
    ]

    judge = DriftJudgeAgent(router=FailingRouter())
    violations, score, summary, telemetry = await judge.adjudicate(
        obligations, code_findings, runtime_findings
    )
    assert telemetry is None
    assert len(violations) == 1
    assert violations[0].obligation_id == "OBL-01"
    assert len(violations[0].code_evidence) == 1
    assert len(violations[0].runtime_evidence) == 1
    assert score == 85


@pytest.mark.asyncio
async def test_langgraph_audit_orchestrator_end_to_end_and_stream(monkeypatch):
    from app.services.policy_parser import _ObligationListResponse
    from app.services.drift_judge import _LLMDriftAssessment, _LLMDriftItem
    from app.services.remediator import _FilePatchOutput

    class MockRouter:
        async def generate_structured(self, prompt, response_model, system_prompt):
            tel = LLMTelemetry(
                provider_used="gemini", model_used="gemini-3.5-flash-lite", attempts=1, latency_ms=42
            )
            if response_model.__name__ == "_ObligationListResponse":
                return (
                    _ObligationListResponse(
                        obligations=[
                            PolicyObligation(
                                id="OBL-01",
                                category=ObligationCategory.ANALYTICS_TRACKING,
                                statement="No analytics before consent.",
                                source_quote="We do not load trackers prior to consent.",
                            ),
                            PolicyObligation(
                                id="OBL-02",
                                category=ObligationCategory.PII_LOGGING,
                                statement="Never log raw email or password.",
                                source_quote="We never log user email addresses or passwords.",
                            ),
                        ]
                    ),
                    tel,
                )
            if response_model.__name__ == "_LLMDriftAssessment":
                return (
                    _LLMDriftAssessment(
                        violations=[
                            _LLMDriftItem(
                                obligation_id="OBL-01",
                                severity=Severity.HIGH,
                                title="Eager PostHog Initialization",
                                explanation="PostHog initialized on mount without consent.",
                                code_finding_ids=["CODE-04", "CODE-05"],
                                runtime_finding_ids=[],
                            )
                        ],
                        summary="Found pre-consent analytics and PII logging drift.",
                    ),
                    tel,
                )
            return (
                _FilePatchOutput(
                    summary="Gate tracking behind consent and redact PII logs.",
                    patched_code="// compliant patched code\nexport const safe = true;\n",
                ),
                tel,
            )

    sample_target = Path(__file__).resolve().parents[3] / "sample-target"
    orchestrator = AuditOrchestrator(router=MockRouter())

    events = []
    async for ev in orchestrator.stream(
        policy_text=(sample_target / "PRIVACY_POLICY.md").read_text(encoding="utf-8"),
        local_path=str(sample_target),
        app_url=None,
    ):
        events.append(ev)

    event_types = [e["event"] for e in events]
    assert event_types[0] == "audit_started"
    assert "node_completed" in event_types
    assert event_types[-1] == "audit_complete"

    report = events[-1]["report"]
    assert report["compliance_score"] < 100
    assert len(report["violations"]) >= 2
    assert len(report["patches"]) >= 1
    assert "--- a/" in report["patches"][0]["unified_diff"]


def test_audit_demo_preset_and_pr_dry_run():
    client = TestClient(create_app())
    preset = client.get("/api/v1/audit/demo-preset")
    assert preset.status_code == 200
    assert preset.json()["app_url"].endswith("/demo-target")

    pr_resp = client.post(
        "/api/v1/audit/pr",
        json={
            "repo_url": "https://github.com/octocat/Hello-World",
            "audit_id": "TEST1234",
            "patches": [
                {
                    "violation_id": "DRIFT-01",
                    "fix_target": "code",
                    "file_path": "src/auth.ts",
                    "summary": "Redact email",
                    "original_code": "a",
                    "patched_code": "b",
                    "unified_diff": "--- a/src/auth.ts\n+++ b/src/auth.ts",
                }
            ],
        },
    )
    assert pr_resp.status_code == 200
    assert pr_resp.json()["status"] in {"dry_run", "created"}

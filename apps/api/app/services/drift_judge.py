from collections import defaultdict
from typing import Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from app.schemas.audit import (
    CodeFinding,
    DriftViolation,
    LLMTelemetry,
    ObligationCategory,
    PolicyObligation,
    RuntimeFinding,
    Severity,
)
from app.services.llm_router import LLMRouter


class _LLMDriftItem(BaseModel):
    obligation_id: str
    severity: Severity
    title: str
    explanation: str
    code_finding_ids: List[str] = Field(default_factory=list)
    runtime_finding_ids: List[str] = Field(default_factory=list)


class _LLMDriftAssessment(BaseModel):
    violations: List[_LLMDriftItem] = Field(default_factory=list)
    summary: str = ""


_SEVERITY_WEIGHTS: Dict[Severity, int] = {
    Severity.CRITICAL: 25,
    Severity.HIGH: 15,
    Severity.MEDIUM: 8,
    Severity.LOW: 3,
}

_DEFAULT_SEVERITY_BY_CATEGORY: Dict[ObligationCategory, Severity] = {
    ObligationCategory.PII_LOGGING: Severity.CRITICAL,
    ObligationCategory.THIRD_PARTY_SHARING: Severity.CRITICAL,
    ObligationCategory.ENCRYPTION_SECURITY: Severity.HIGH,
    ObligationCategory.ANALYTICS_TRACKING: Severity.HIGH,
    ObligationCategory.COOKIES_CONSENT: Severity.HIGH,
    ObligationCategory.DATA_RETENTION: Severity.MEDIUM,
}

_SYSTEM_PROMPT = """You are Agent 4 (Compliance Drift Judge) in Policy2Code.
Cross-reference extracted Privacy Policy obligations against static AST CodeFindings and live Playwright RuntimeFindings.

Rules:
1. Only flag a DriftViolation when concrete CodeFinding IDs and/or RuntimeFinding IDs contradict a PolicyObligation.
2. Cite exact obligation_id (e.g., OBL-01), code_finding_ids (e.g., CODE-04), and runtime_finding_ids (e.g., RUN-01).
3. Never invent IDs that were not provided in the input.
4. Assign realistic severity:
   - critical: raw PII logging (emails/passwords), or unauthorized third-party data broker sharing
   - high: pre-consent analytics trackers, tracking cookies set before opt-in, or unencrypted http:// endpoints
   - medium: missing security headers or retention policy gaps
5. Provide a concise 1-2 sentence executive summary."""


def compute_compliance_score(violations: List[DriftViolation]) -> int:
    """Compute bounded 0-100 compliance score weighted by violation severity."""
    penalty = sum(_SEVERITY_WEIGHTS.get(v.severity, 8) for v in violations)
    return max(0, min(100, 100 - penalty))


def _deterministic_fallback(
    obligations: List[PolicyObligation],
    code_findings: List[CodeFinding],
    runtime_findings: List[RuntimeFinding],
) -> Tuple[List[DriftViolation], str]:
    """Category-aligned deterministic fallback ensuring zero silent misses."""
    code_by_cat: Dict[ObligationCategory, List[CodeFinding]] = defaultdict(list)
    runtime_by_cat: Dict[ObligationCategory, List[RuntimeFinding]] = defaultdict(list)
    for cf in code_findings:
        code_by_cat[cf.category].append(cf)
    for rf in runtime_findings:
        runtime_by_cat[rf.category].append(rf)

    violations: List[DriftViolation] = []
    idx = 1
    for obl in obligations:
        matched_code = code_by_cat.get(obl.category, [])
        matched_runtime = runtime_by_cat.get(obl.category, [])
        if not matched_code and not matched_runtime:
            continue
        severity = _DEFAULT_SEVERITY_BY_CATEGORY.get(obl.category, Severity.MEDIUM)
        violations.append(
            DriftViolation(
                id=f"DRIFT-{idx:02d}",
                obligation_id=obl.id,
                severity=severity,
                title=f"{obl.category.value.replace('_', ' ').title()} Drift ({obl.id})",
                explanation=(
                    f"Policy states '{obl.statement}', but automated inspection detected "
                    f"{len(matched_code)} static code issue(s) and {len(matched_runtime)} runtime signal(s)."
                ),
                policy_quote=obl.source_quote,
                code_evidence=matched_code,
                runtime_evidence=matched_runtime,
            )
        )
        idx += 1

    summary = (
        f"Detected {len(violations)} compliance drift violation(s) across "
        f"{len(code_findings)} code finding(s) and {len(runtime_findings)} runtime signal(s)."
    )
    return violations, summary


class DriftJudgeAgent:
    """Agent 4: Cross-references Policy Obligations against Code + Runtime evidence."""

    def __init__(self, router: Optional[LLMRouter] = None):
        self.router = router or LLMRouter()

    async def adjudicate(
        self,
        obligations: List[PolicyObligation],
        code_findings: List[CodeFinding],
        runtime_findings: List[RuntimeFinding],
    ) -> Tuple[List[DriftViolation], int, str, Optional[LLMTelemetry]]:
        """Evaluate drift violations, compute score, and return optional LLM telemetry."""
        if not obligations or (not code_findings and not runtime_findings):
            score = 100
            summary = "No compliance drift detected between policy obligations and inspected evidence."
            return [], score, summary, None

        obl_map = {o.id: o for o in obligations}
        code_map = {c.id: c for c in code_findings}
        run_map = {r.id: r for r in runtime_findings}

        prompt = (
            "POLICY OBLIGATIONS:\n"
            f"{[o.model_dump(mode='json') for o in obligations]}\n\n"
            "STATIC AST CODE FINDINGS:\n"
            f"{[c.model_dump(mode='json') for c in code_findings]}\n\n"
            "LIVE RUNTIME FINDINGS:\n"
            f"{[r.model_dump(mode='json') for r in runtime_findings]}\n"
        )

        try:
            assessment, telemetry = await self.router.generate_structured(
                prompt=prompt,
                response_model=_LLMDriftAssessment,
                system_prompt=_SYSTEM_PROMPT,
            )
        except Exception:
            violations, summary = _deterministic_fallback(obligations, code_findings, runtime_findings)
            return violations, compute_compliance_score(violations), summary, None

        violations: List[DriftViolation] = []
        covered_obligations: set[str] = set()
        for idx, item in enumerate(assessment.violations, start=1):
            obl = obl_map.get(item.obligation_id)
            if obl is None:
                continue
            code_ev = [code_map[cid] for cid in item.code_finding_ids if cid in code_map]
            run_ev = [run_map[rid] for rid in item.runtime_finding_ids if rid in run_map]
            if not code_ev and not run_ev:
                continue
            covered_obligations.add(obl.id)
            violations.append(
                DriftViolation(
                    id=f"DRIFT-{idx:02d}",
                    obligation_id=obl.id,
                    severity=item.severity,
                    title=item.title.strip() or f"Compliance Drift ({obl.id})",
                    explanation=item.explanation.strip(),
                    policy_quote=obl.source_quote,
                    code_evidence=code_ev,
                    runtime_evidence=run_ev,
                )
            )

        # Backfill any clear category matches the LLM overlooked
        fallback_violations, _ = _deterministic_fallback(obligations, code_findings, runtime_findings)
        for fb in fallback_violations:
            if fb.obligation_id not in covered_obligations:
                violations.append(
                    fb.model_copy(update={"id": f"DRIFT-{len(violations) + 1:02d}"})
                )

        score = compute_compliance_score(violations)
        summary = assessment.summary.strip() or (
            f"Detected {len(violations)} compliance drift violation(s) (score {score}/100)."
        )
        return violations, score, summary, telemetry

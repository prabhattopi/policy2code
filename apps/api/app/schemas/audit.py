from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class ObligationCategory(str, Enum):
    ANALYTICS_TRACKING = "analytics_tracking"
    COOKIES_CONSENT = "cookies_consent"
    THIRD_PARTY_SHARING = "third_party_sharing"
    PII_LOGGING = "pii_logging"
    DATA_RETENTION = "data_retention"
    ENCRYPTION_SECURITY = "encryption_security"


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class PolicyObligation(BaseModel):
    """A single atomic, verifiable commitment extracted from a Privacy Policy."""

    id: str = Field(..., description="Unique obligation identifier, e.g., OBL-01")
    category: ObligationCategory
    statement: str = Field(..., description="Normalized rule derived from the policy")
    source_quote: str = Field(..., description="Exact verbatim excerpt from the policy")
    is_prohibitive: bool = Field(
        default=True,
        description="True when policy promises NOT to do something or requires prior consent",
    )


class CodeFinding(BaseModel):
    """Static AST-level detection found in source repository."""

    id: str
    category: ObligationCategory
    file_path: str
    line_start: int
    line_end: int
    symbol_or_call: str
    snippet: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.95)


class RuntimeFinding(BaseModel):
    """Dynamic runtime evidence captured via headless browser inspection."""

    id: str
    category: ObligationCategory
    kind: str = Field(..., description="cookie | network_beacon | local_storage | header")
    target: str = Field(..., description="Cookie name, third-party domain, or storage key")
    triggered_before_consent: bool = True
    details: str


class DriftViolation(BaseModel):
    """Confirmed mismatch between Policy Obligation and Code/Runtime Evidence."""

    id: str
    obligation_id: str
    severity: Severity
    title: str
    explanation: str
    policy_quote: str
    code_evidence: List[CodeFinding] = Field(default_factory=list)
    runtime_evidence: List[RuntimeFinding] = Field(default_factory=list)


class RemediationPatch(BaseModel):
    """Auto-generated code or policy fix for a DriftViolation."""

    violation_id: str
    fix_target: str = Field(..., description="code | policy")
    file_path: str
    summary: str
    original_code: str
    patched_code: str
    unified_diff: str


class LLMTelemetry(BaseModel):
    """Resilience metadata returned for every AI inference call."""

    provider_used: str
    model_used: str
    attempts: int
    latency_ms: int
    failover_events: List[str] = Field(default_factory=list)


class AuditReport(BaseModel):
    """Complete output of an end-to-end Policy2Code audit."""

    audit_id: str
    compliance_score: int = Field(ge=0, le=100)
    obligations: List[PolicyObligation] = Field(default_factory=list)
    code_findings: List[CodeFinding] = Field(default_factory=list)
    runtime_findings: List[RuntimeFinding] = Field(default_factory=list)
    violations: List[DriftViolation] = Field(default_factory=list)
    patches: List[RemediationPatch] = Field(default_factory=list)
    telemetry: List[LLMTelemetry] = Field(default_factory=list)
    summary: str = ""

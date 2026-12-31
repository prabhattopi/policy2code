export type ObligationCategory =
  | "analytics_tracking"
  | "cookies_consent"
  | "third_party_sharing"
  | "pii_logging"
  | "data_retention"
  | "encryption_security";

export type Severity = "critical" | "high" | "medium" | "low";

export interface PolicyObligation {
  id: string;
  category: ObligationCategory;
  statement: string;
  source_quote: string;
  is_prohibitive: boolean;
}

export interface CodeFinding {
  id: string;
  category: ObligationCategory;
  file_path: string;
  line_start: number;
  line_end: number;
  symbol_or_call: string;
  snippet: string;
  confidence: number;
}

export interface RuntimeFinding {
  id: string;
  category: ObligationCategory;
  kind: string;
  target: string;
  triggered_before_consent: boolean;
  details: string;
}

export interface DriftViolation {
  id: string;
  obligation_id: string;
  severity: Severity;
  title: string;
  explanation: string;
  policy_quote: string;
  code_evidence: CodeFinding[];
  runtime_evidence: RuntimeFinding[];
}

export interface RemediationPatch {
  violation_id: string;
  fix_target: string;
  file_path: string;
  summary: string;
  original_code: string;
  patched_code: string;
  unified_diff: string;
}

export interface LLMTelemetry {
  provider_used: string;
  model_used: string;
  attempts: number;
  latency_ms: number;
  failover_events: string[];
}

export interface AuditReport {
  audit_id: string;
  compliance_score: number;
  obligations: PolicyObligation[];
  code_findings: CodeFinding[];
  runtime_findings: RuntimeFinding[];
  violations: DriftViolation[];
  patches: RemediationPatch[];
  telemetry: LLMTelemetry[];
  summary: string;
}

export interface ProviderStatus {
  provider: string;
  configured: boolean;
  model: string;
}

export interface AuditRunPayload {
  policy_url?: string;
  policy_text?: string;
  repo_url?: string;
  local_path?: string;
  app_url?: string;
}

export interface DemoPreset {
  name: string;
  policy_url: string;
  local_path: string;
  app_url: string;
  repo_url: string;
}

export interface StreamNodeCounts {
  obligations: number;
  code_findings: number;
  runtime_findings: number;
  violations: number;
  patches: number;
}

export type StreamEvent =
  | { event: "audit_started"; audit_id: string; node: string }
  | {
      event: "node_completed";
      audit_id: string;
      node: string;
      counts: StreamNodeCounts;
      warnings: string[];
    }
  | { event: "audit_complete"; audit_id: string; report: AuditReport }
  | { event: "error"; detail: string };

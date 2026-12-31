"use client";

import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Code2,
  Cpu,
  FileText,
  Globe,
  Play,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Terminal,
  Wrench,
} from "lucide-react";
import { fetchDemoPreset, fetchHealth, streamAudit } from "@/lib/api";
import type { AuditReport, ProviderStatus, Severity, StreamNodeCounts } from "@/lib/types";
import { AgentGraph, AgentPipelineStatus } from "./AgentGraph";
import { DiffViewer } from "./DiffViewer";

type TabId = "violations" | "patches" | "evidence" | "obligations";

const INITIAL_STATUSES: AgentPipelineStatus = {
  parse_policy: "idle",
  ast_inspector: "idle",
  runtime_sniffer: "idle",
  judge_drift: "idle",
  generate_patches: "idle",
};

const INITIAL_COUNTS: StreamNodeCounts = {
  obligations: 0,
  code_findings: 0,
  runtime_findings: 0,
  violations: 0,
  patches: 0,
};

function severityBadge(severity: Severity) {
  const styles: Record<Severity, string> = {
    critical: "border-rose-500/40 bg-rose-500/15 text-rose-300",
    high: "border-amber-500/40 bg-amber-500/15 text-amber-300",
    medium: "border-yellow-500/40 bg-yellow-500/15 text-yellow-300",
    low: "border-zinc-600 bg-zinc-800 text-zinc-300",
  };
  return (
    <span className={`rounded-md border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${styles[severity]}`}>
      {severity}
    </span>
  );
}

export function AuditDashboard() {
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);

  const [policyUrl, setPolicyUrl] = useState("");
  const [policyText, setPolicyText] = useState("");
  const [repoUrl, setRepoUrl] = useState("");
  const [localPath, setLocalPath] = useState("");
  const [appUrl, setAppUrl] = useState("");
  const [usePolicyText, setUsePolicyText] = useState(false);

  const [running, setRunning] = useState(false);
  const [statuses, setStatuses] = useState<AgentPipelineStatus>(INITIAL_STATUSES);
  const [counts, setCounts] = useState<StreamNodeCounts>(INITIAL_COUNTS);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [report, setReport] = useState<AuditReport | null>(null);
  const [activeTab, setActiveTab] = useState<TabId>("violations");

  useEffect(() => {
    fetchHealth()
      .then((data) => {
        setApiOnline(true);
        setProviders(data.providers || []);
      })
      .catch(() => {
        setApiOnline(false);
      });
  }, []);

  const handleLoadDemo = async () => {
    setErrorMsg(null);
    try {
      const preset = await fetchDemoPreset();
      setUsePolicyText(false);
      setPolicyUrl(preset.policy_url);
      setPolicyText("");
      setLocalPath(preset.local_path);
      setRepoUrl(preset.repo_url || "");
      setAppUrl(preset.app_url);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not load demo preset from API.");
    }
  };

  const handleRunAudit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setWarnings([]);
    setReport(null);
    setCounts(INITIAL_COUNTS);
    setStatuses({
      parse_policy: "running",
      ast_inspector: "idle",
      runtime_sniffer: "idle",
      judge_drift: "idle",
      generate_patches: "idle",
    });
    setRunning(true);

    try {
      await streamAudit(
        {
          policy_url: !usePolicyText && policyUrl.trim() ? policyUrl.trim() : undefined,
          policy_text: usePolicyText && policyText.trim() ? policyText.trim() : undefined,
          repo_url: repoUrl.trim() ? repoUrl.trim() : undefined,
          local_path: localPath.trim() ? localPath.trim() : undefined,
          app_url: appUrl.trim() ? appUrl.trim() : undefined,
        },
        (ev) => {
          if (ev.event === "node_completed") {
            setCounts(ev.counts);
            if (ev.warnings?.length) setWarnings(ev.warnings);

            if (ev.node === "parse_policy") {
              setStatuses((prev) => ({
                ...prev,
                parse_policy: "done",
                ast_inspector: "running",
                runtime_sniffer: "running",
              }));
            } else if (ev.node === "inspect_targets") {
              setStatuses((prev) => ({
                ...prev,
                ast_inspector: "done",
                runtime_sniffer: "done",
                judge_drift: "running",
              }));
            } else if (ev.node === "judge_drift") {
              setStatuses((prev) => ({
                ...prev,
                judge_drift: "done",
                generate_patches: "running",
              }));
            } else if (ev.node === "generate_patches") {
              setStatuses((prev) => ({
                ...prev,
                generate_patches: "done",
              }));
            }
          } else if (ev.event === "audit_complete") {
            setReport(ev.report);
            setStatuses({
              parse_policy: "done",
              ast_inspector: "done",
              runtime_sniffer: "done",
              judge_drift: "done",
              generate_patches: "done",
            });
            setCounts({
              obligations: ev.report.obligations.length,
              code_findings: ev.report.code_findings.length,
              runtime_findings: ev.report.runtime_findings.length,
              violations: ev.report.violations.length,
              patches: ev.report.patches.length,
            });
          } else if (ev.event === "error") {
            setErrorMsg(ev.detail);
            setStatuses((prev) => ({ ...prev, parse_policy: "error" }));
          }
        },
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Audit failed unexpectedly.");
    } finally {
      setRunning(false);
    }
  };

  const scoreColor =
    !report
      ? "text-zinc-300"
      : report.compliance_score >= 80
        ? "text-emerald-400"
        : report.compliance_score >= 45
          ? "text-amber-400"
          : "text-rose-400";

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
      {/* Top Navbar */}
      <header className="mb-6 flex flex-col gap-4 border-b border-zinc-800/80 pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-emerald-500/30 bg-emerald-500/15 text-emerald-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-zinc-100 sm:text-xl">Policy2Code</h1>
            <p className="text-xs text-zinc-400">
              Autonomous Privacy & Compliance Drift Auditor · AST + Playwright + LangGraph
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Provider Health Strip */}
          <div className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/90 px-3 py-1.5 text-xs">
            <span
              className={`h-2 w-2 rounded-full ${
                apiOnline === true ? "bg-emerald-400" : apiOnline === false ? "bg-rose-500" : "bg-amber-400"
              }`}
            />
            <span className="text-zinc-400">
              {apiOnline ? "API Online" : apiOnline === false ? "API Offline" : "Checking API..."}
            </span>
            {providers.length > 0 && (
              <span className="hidden border-l border-zinc-700 pl-2 text-zinc-300 sm:inline">
                {providers
                  .filter((p) => p.configured)
                  .map((p) => p.provider)
                  .join(" → ") || "No LLM keys"}
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={handleLoadDemo}
            className="inline-flex items-center gap-1.5 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-300 transition hover:bg-cyan-500/20"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Load NovaPulse Demo
          </button>
        </div>
      </header>

      {/* Audit Configuration Form */}
      <form onSubmit={handleRunAudit} className="mb-6 rounded-2xl border border-zinc-800 bg-zinc-900/50 p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-zinc-100">
            <Terminal className="h-4 w-4 text-emerald-400" /> Target Specification
          </h2>
          <div className="inline-flex rounded-lg border border-zinc-800 bg-zinc-950 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setUsePolicyText(false)}
              className={`rounded-md px-2.5 py-1 font-medium transition ${
                !usePolicyText ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              Policy URL
            </button>
            <button
              type="button"
              onClick={() => setUsePolicyText(true)}
              className={`rounded-md px-2.5 py-1 font-medium transition ${
                usePolicyText ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              Paste Policy Text
            </button>
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          {!usePolicyText ? (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">Privacy Policy URL</label>
              <input
                type="url"
                value={policyUrl}
                onChange={(e) => setPolicyUrl(e.target.value)}
                placeholder="https://example.com/privacy"
                required={!usePolicyText}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
              />
            </div>
          ) : (
            <div>
              <label className="mb-1.5 block text-xs font-medium text-zinc-300">Privacy Policy Text / Markdown</label>
              <textarea
                rows={2}
                value={policyText}
                onChange={(e) => setPolicyText(e.target.value)}
                placeholder="We never track users before explicit consent..."
                required={usePolicyText}
                className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
              />
            </div>
          )}

          <div>
            <label className="mb-1.5 block text-xs font-medium text-zinc-300">
              GitHub Repo URL <span className="text-zinc-500">{localPath ? "(using local demo path)" : "(or local path)"}</span>
            </label>
            <input
              type="text"
              value={localPath || repoUrl}
              onChange={(e) => {
                const v = e.target.value;
                if (v.startsWith("http://") || v.startsWith("https://")) {
                  setLocalPath("");
                  setRepoUrl(v);
                } else {
                  setRepoUrl("");
                  setLocalPath(v);
                }
              }}
              placeholder="https://github.com/owner/repo"
              className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1.5 block text-xs font-medium text-zinc-300">
              Live Web App URL <span className="text-zinc-500">(Playwright runtime)</span>
            </label>
            <div className="flex gap-2">
              <input
                type="url"
                value={appUrl}
                onChange={(e) => setAppUrl(e.target.value)}
                placeholder="https://app.example.com"
                className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-600 focus:border-emerald-500 focus:outline-none"
              />
              <button
                type="submit"
                disabled={running}
                className="inline-flex shrink-0 items-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-bold text-zinc-950 transition hover:bg-emerald-400 disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5 fill-current" />
                {running ? "Auditing..." : "Run Audit"}
              </button>
            </div>
          </div>
        </div>

        {errorMsg && (
          <div className="mt-4 rounded-lg border border-rose-500/40 bg-rose-950/40 px-3 py-2 text-xs text-rose-300">
            {errorMsg}
          </div>
        )}
        {warnings.length > 0 && (
          <div className="mt-3 rounded-lg border border-amber-500/40 bg-amber-950/30 px-3 py-2 text-xs text-amber-300">
            {warnings.join(" | ")}
          </div>
        )}
      </form>

      {/* Live Multi-Agent Execution Graph */}
      <section className="mb-6">
        <div className="mb-2.5 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-zinc-100">
            <Activity className="h-4 w-4 text-cyan-400" /> Live LangGraph Execution Trace
          </h2>
          {report && (
            <span className="font-mono text-xs text-zinc-400">Audit ID: {report.audit_id}</span>
          )}
        </div>
        <AgentGraph statuses={statuses} counts={counts} />
      </section>

      {/* Executive Summary + Score + Telemetry */}
      {report && (
        <>
          <section className="mb-6 grid gap-4 lg:grid-cols-4">
            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-5">
              <div className="text-xs font-medium text-zinc-400">Compliance Drift Score</div>
              <div className={`mt-2 text-4xl font-extrabold tracking-tight ${scoreColor}`}>
                {report.compliance_score}
                <span className="text-lg font-normal text-zinc-500">/100</span>
              </div>
              <div className="mt-2 text-xs text-zinc-400">
                {report.compliance_score >= 80
                  ? "Low drift risk"
                  : report.compliance_score >= 45
                    ? "Moderate drift detected"
                    : "Critical compliance drift"}
              </div>
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-5 lg:col-span-2">
              <div className="text-xs font-medium text-zinc-400">Executive Summary</div>
              <p className="mt-2 text-sm leading-relaxed text-zinc-200">{report.summary}</p>
              <div className="mt-3 flex flex-wrap gap-3 text-xs text-zinc-400">
                <span>{report.obligations.length} obligations</span>
                <span>·</span>
                <span>{report.code_findings.length} AST hits</span>
                <span>·</span>
                <span>{report.runtime_findings.length} runtime signals</span>
                <span>·</span>
                <span className="text-emerald-400">{report.patches.length} code patches ready</span>
              </div>
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/60 p-5">
              <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-400">
                <Cpu className="h-3.5 w-3.5 text-cyan-400" /> LLM Resilience Telemetry
              </div>
              <div className="mt-2.5 space-y-1.5">
                {report.telemetry.map((t, i) => (
                  <div key={i} className="flex items-center justify-between text-xs">
                    <span className="font-mono text-zinc-200">
                      {t.provider_used} ({t.attempts}x)
                    </span>
                    <span className="text-zinc-400">
                      {t.latency_ms}ms
                      {t.failover_events.length > 0 ? " · recovered" : ""}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </section>

          {/* Inspection Tabs */}
          <div className="mb-4 flex flex-wrap gap-2 border-b border-zinc-800 pb-3">
            {[
              { id: "violations" as const, label: `Drift Violations (${report.violations.length})`, icon: ShieldAlert },
              { id: "patches" as const, label: `Auto-Fix Patches (${report.patches.length})`, icon: Wrench },
              {
                id: "evidence" as const,
                label: `AST & Runtime Evidence (${report.code_findings.length + report.runtime_findings.length})`,
                icon: Code2,
              },
              { id: "obligations" as const, label: `Legal Obligations (${report.obligations.length})`, icon: FileText },
            ].map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                    active
                      ? "bg-zinc-800 text-zinc-100 ring-1 ring-zinc-700"
                      : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* Tab Panels */}
          {activeTab === "violations" && (
            <div className="space-y-4">
              {report.violations.length === 0 ? (
                <div className="flex items-center gap-3 rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-6 text-sm text-emerald-300">
                  <CheckCircle2 className="h-5 w-5" /> No policy-to-code drift detected!
                </div>
              ) : (
                report.violations.map((v) => (
                  <div key={v.id} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        {severityBadge(v.severity)}
                        <span className="font-mono text-xs text-zinc-400">{v.id} → {v.obligation_id}</span>
                        <h3 className="text-sm font-semibold text-zinc-100">{v.title}</h3>
                      </div>
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-zinc-300">{v.explanation}</p>

                    <div className="mt-4 grid gap-3 lg:grid-cols-3">
                      <div className="rounded-lg border border-zinc-800 bg-zinc-950/70 p-3">
                        <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-cyan-400">
                          Policy Promised
                        </div>
                        <p className="text-xs italic text-zinc-300">&ldquo;{v.policy_quote}&rdquo;</p>
                      </div>

                      <div className="rounded-lg border border-zinc-800 bg-zinc-950/70 p-3">
                        <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-amber-400">
                          Static AST Code Proof ({v.code_evidence.length})
                        </div>
                        {v.code_evidence.length === 0 ? (
                          <p className="text-xs text-zinc-500">No static AST hits linked.</p>
                        ) : (
                          <ul className="space-y-1.5 font-mono text-[11px] text-zinc-300">
                            {v.code_evidence.map((c) => (
                              <li key={c.id}>
                                <span className="text-amber-300">{c.file_path}:{c.line_start}</span> — {c.symbol_or_call}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>

                      <div className="rounded-lg border border-zinc-800 bg-zinc-950/70 p-3">
                        <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-rose-400">
                          Live Runtime Proof ({v.runtime_evidence.length})
                        </div>
                        {v.runtime_evidence.length === 0 ? (
                          <p className="text-xs text-zinc-500">Not triggered in initial page load.</p>
                        ) : (
                          <ul className="space-y-1.5 text-[11px] text-zinc-300">
                            {v.runtime_evidence.map((r) => (
                              <li key={r.id}>
                                <span className="font-mono text-rose-300">[{r.kind}]</span> {r.target}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {activeTab === "patches" && (
            <DiffViewer auditId={report.audit_id} defaultRepoUrl={repoUrl} patches={report.patches} />
          )}

          {activeTab === "evidence" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
                <h3 className="mb-3 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-400">
                  <Code2 className="h-4 w-4" /> Tree-sitter AST Findings ({report.code_findings.length})
                </h3>
                <div className="space-y-3">
                  {report.code_findings.map((cf) => (
                    <div key={cf.id} className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-mono font-semibold text-amber-300">
                          {cf.file_path}:{cf.line_start}
                        </span>
                        <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-300">
                          {cf.category}
                        </span>
                      </div>
                      <pre className="mt-2 overflow-x-auto font-mono text-[11px] text-zinc-300">{cf.snippet}</pre>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
                <h3 className="mb-3 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-rose-400">
                  <Globe className="h-4 w-4" /> Playwright Runtime Signals ({report.runtime_findings.length})
                </h3>
                <div className="space-y-3">
                  {report.runtime_findings.map((rf) => (
                    <div key={rf.id} className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-mono font-semibold text-rose-300">{rf.target}</span>
                        <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-300">{rf.kind}</span>
                      </div>
                      <p className="mt-1.5 text-xs text-zinc-400">{rf.details}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {activeTab === "obligations" && (
            <div className="space-y-3">
              {report.obligations.map((obl) => (
                <div key={obl.id} className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-xs font-bold text-cyan-400">{obl.id}</span>
                    <span className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] font-medium text-zinc-300">
                      {obl.category}
                    </span>
                    {obl.is_prohibitive && (
                      <span className="inline-flex items-center gap-1 rounded bg-amber-500/15 px-2 py-0.5 text-[10px] text-amber-300">
                        <AlertTriangle className="h-3 w-3" /> Prohibitive
                      </span>
                    )}
                  </div>
                  <p className="mt-2 text-sm text-zinc-100">{obl.statement}</p>
                  <p className="mt-1 text-xs italic text-zinc-400">&ldquo;{obl.source_quote}&rdquo;</p>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

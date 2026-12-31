"use client";

import { useState } from "react";
import { Check, Copy, FileCode2, GitPullRequest } from "lucide-react";
import { exportPatchesToPR } from "@/lib/api";
import type { RemediationPatch } from "@/lib/types";

interface DiffViewerProps {
  auditId: string;
  defaultRepoUrl?: string;
  patches: RemediationPatch[];
}

export function DiffViewer({ auditId, defaultRepoUrl = "", patches }: DiffViewerProps) {
  const [copiedPath, setCopiedPath] = useState<string | null>(null);
  const [repoUrl, setRepoUrl] = useState(defaultRepoUrl || "https://github.com/octocat/Hello-World");
  const [githubToken, setGithubToken] = useState("");
  const [prResult, setPrResult] = useState<string | null>(null);
  const [prError, setPrError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (patches.length === 0) {
    return (
      <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-8 text-center text-sm text-zinc-400">
        No code patches generated yet. Run an audit on a repository with compliance drift to inspect automated fixes.
      </div>
    );
  }

  const handleCopy = async (patch: RemediationPatch) => {
    await navigator.clipboard.writeText(patch.unified_diff);
    setCopiedPath(patch.file_path);
    setTimeout(() => setCopiedPath(null), 1800);
  };

  const handleCreatePR = async () => {
    setSubmitting(true);
    setPrError(null);
    setPrResult(null);
    try {
      const res = await exportPatchesToPR({
        repo_url: repoUrl,
        audit_id: auditId,
        patches,
        github_token: githubToken || undefined,
      });
      if (res.pr_url) {
        setPrResult(`PR created on branch ${res.branch_name}: ${res.pr_url}`);
      } else {
        setPrResult(`${res.message} (Branch preview: ${res.branch_name})`);
      }
    } catch (err) {
      setPrError(err instanceof Error ? err.message : "Failed to create PR");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* 1-Click GitHub PR Export Panel */}
      <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/20 p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
          <div className="grid flex-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-300">Target GitHub Repo URL</label>
              <input
                type="url"
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                placeholder="https://github.com/owner/repo"
                className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-zinc-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-zinc-300">
                GitHub Token <span className="text-zinc-500">(optional — empty runs dry-run preview)</span>
              </label>
              <input
                type="password"
                value={githubToken}
                onChange={(e) => setGithubToken(e.target.value)}
                placeholder="ghp_... (leave blank for preview)"
                className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-zinc-100 focus:border-emerald-500 focus:outline-none"
              />
            </div>
          </div>
          <button
            type="button"
            onClick={handleCreatePR}
            disabled={submitting}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:opacity-50"
          >
            <GitPullRequest className="h-4 w-4" />
            {submitting ? "Exporting PR..." : "Export Fixes as GitHub PR"}
          </button>
        </div>
        {prResult && <p className="mt-2.5 text-xs text-emerald-300">{prResult}</p>}
        {prError && <p className="mt-2.5 text-xs text-rose-400">{prError}</p>}
      </div>

      {/* Unified Diff Cards */}
      {patches.map((patch) => (
        <div key={patch.file_path} className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/70">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800 bg-zinc-900 px-4 py-3">
            <div className="flex items-center gap-2">
              <FileCode2 className="h-4 w-4 text-emerald-400" />
              <span className="font-mono text-xs font-semibold text-zinc-100">{patch.file_path}</span>
              <span className="rounded bg-zinc-800 px-2 py-0.5 text-[10px] font-medium text-amber-300">
                Fixes {patch.violation_id}
              </span>
            </div>
            <button
              type="button"
              onClick={() => handleCopy(patch)}
              className="inline-flex items-center gap-1.5 rounded-md border border-zinc-700 bg-zinc-800 px-2.5 py-1 text-xs text-zinc-200 hover:bg-zinc-700"
            >
              {copiedPath === patch.file_path ? (
                <>
                  <Check className="h-3.5 w-3.5 text-emerald-400" /> Copied
                </>
              ) : (
                <>
                  <Copy className="h-3.5 w-3.5" /> Copy Diff
                </>
              )}
            </button>
          </div>
          <div className="border-b border-zinc-800/80 bg-zinc-950/60 px-4 py-2 text-xs text-zinc-300">
            {patch.summary}
          </div>
          <pre className="overflow-x-auto p-4 font-mono text-xs leading-relaxed">
            {patch.unified_diff.split("\n").map((line, i) => {
              let lineClass = "text-zinc-300";
              if (line.startsWith("+") && !line.startsWith("+++")) {
                lineClass = "bg-emerald-500/15 text-emerald-300";
              } else if (line.startsWith("-") && !line.startsWith("---")) {
                lineClass = "bg-rose-500/15 text-rose-300";
              } else if (line.startsWith("@@")) {
                lineClass = "text-cyan-400";
              }
              return (
                <div key={i} className={`px-2 ${lineClass}`}>
                  {line || " "}
                </div>
              );
            })}
          </pre>
        </div>
      ))}
    </div>
  );
}

import type { AuditRunPayload, DemoPreset, ProviderStatus, RemediationPatch, StreamEvent } from "./types";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export async function fetchHealth(): Promise<{ status: string; providers: ProviderStatus[] }> {
  const resp = await fetch(`${API_BASE}/health`, { cache: "no-store" });
  if (!resp.ok) {
    throw new Error(`API health check failed (${resp.status})`);
  }
  return resp.json();
}

export async function fetchDemoPreset(): Promise<DemoPreset> {
  const resp = await fetch(`${API_BASE}/api/v1/audit/demo-preset`, { cache: "no-store" });
  if (!resp.ok) {
    throw new Error(`Failed to fetch demo preset (${resp.status})`);
  }
  return resp.json();
}

export async function streamAudit(
  payload: AuditRunPayload,
  onEvent: (event: StreamEvent) => void,
): Promise<void> {
  const resp = await fetch(`${API_BASE}/api/v1/audit/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!resp.ok || !resp.body) {
    const errText = await resp.text();
    throw new Error(errText || `Audit stream failed with status ${resp.status}`);
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const frames = buffer.split("\n\n");
    buffer = frames.pop() ?? "";

    for (const frame of frames) {
      const dataLines = frame
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).trim());
      if (dataLines.length === 0) continue;
      const parsed = JSON.parse(dataLines.join("\n")) as StreamEvent;
      onEvent(parsed);
    }
  }
}

export async function exportPatchesToPR(params: {
  repo_url: string;
  audit_id: string;
  patches: RemediationPatch[];
  github_token?: string;
}): Promise<{ status: string; pr_url?: string; branch_name: string; message?: string }> {
  const resp = await fetch(`${API_BASE}/api/v1/audit/pr`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ detail: "PR export failed" }));
    throw new Error(err.detail || "PR export failed");
  }
  return resp.json();
}

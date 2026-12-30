import difflib
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.schemas.audit import DriftViolation, LLMTelemetry, RemediationPatch
from app.services.llm_router import LLMRouter
from app.services.repo_cloner import open_target_repo


class _FilePatchOutput(BaseModel):
    summary: str = Field(..., description="Short summary of the compliance fix")
    patched_code: str = Field(..., description="Complete updated source file content")


_SYSTEM_PROMPT = """You are Agent 5 (Autonomous Compliance Remediator) in Policy2Code.
Given a source code file and confirmed compliance DriftViolations in that file, output a minimal,
production-ready patched version of the COMPLETE file that resolves all listed violations.

Guidelines:
1. Gate analytics SDK init (e.g. posthog.init, gtag) and non-essential cookies behind an explicit consent check helper (e.g. `hasUserConsent()`).
2. Redact or remove raw PII (`email`, `password`, `ip_address`) from logs (`console.log`, `logger.info`).
3. Remove or gate unauthorized third-party data broker transfers and upgrade insecure `http://` endpoints to `https://`.
4. Preserve existing imports, types, exports, and unrelated functionality cleanly.
5. Return ONLY the complete patched file text inside `patched_code`."""


def build_unified_diff(file_path: str, original: str, patched: str) -> str:
    """Generate a standard git-style unified diff between original and patched file."""
    orig_lines = original.splitlines(keepends=True)
    patch_lines = patched.splitlines(keepends=True)
    diff = difflib.unified_diff(
        orig_lines,
        patch_lines,
        fromfile=f"a/{file_path}",
        tofile=f"b/{file_path}",
        lineterm="",
    )
    return "\n".join(line.rstrip("\r\n") for line in diff)


class RemediatorAgent:
    """Agent 5: Generates minimal code fixes + unified diffs (and optional GitHub PRs)."""

    def __init__(self, router: Optional[LLMRouter] = None):
        self.router = router or LLMRouter()

    async def generate_patches(
        self,
        violations: List[DriftViolation],
        repo_url: Optional[str] = None,
        local_path: Optional[str] = None,
        file_contents: Optional[Dict[str, str]] = None,
    ) -> Tuple[List[RemediationPatch], List[LLMTelemetry]]:
        """Produce RemediationPatch objects grouped per implicated file."""
        if not violations:
            return [], []

        violations_by_file: Dict[str, List[DriftViolation]] = defaultdict(list)
        for v in violations:
            seen_files: set[str] = set()
            for cf in v.code_evidence:
                if cf.file_path not in seen_files:
                    seen_files.add(cf.file_path)
                    violations_by_file[cf.file_path].append(v)

        if not violations_by_file:
            return [], []

        loaded_files: Dict[str, str] = dict(file_contents or {})
        if not loaded_files and (repo_url or local_path):
            settings = get_settings()
            async with open_target_repo(
                repo_url=repo_url,
                local_path=local_path,
                max_size_mb=settings.max_clone_size_mb,
            ) as (root_dir, _):
                for rel_path in violations_by_file:
                    target_file = (root_dir / rel_path).resolve()
                    if target_file.is_file():
                        loaded_files[rel_path] = target_file.read_text(encoding="utf-8", errors="replace")

        patches: List[RemediationPatch] = []
        telemetries: List[LLMTelemetry] = []

        for rel_path, file_violations in violations_by_file.items():
            original_code = loaded_files.get(rel_path)
            if not original_code:
                continue

            issue_desc = "\n".join(
                f"- [{v.id} | {v.severity.value}] {v.title}: {v.explanation} (Policy: {v.policy_quote})"
                for v in file_violations
            )
            prompt = (
                f"FILE PATH: {rel_path}\n\n"
                f"CONFIRMED VIOLATIONS IN THIS FILE:\n{issue_desc}\n\n"
                f"ORIGINAL FILE CONTENT:\n```\n{original_code}\n```"
            )

            try:
                out, telemetry = await self.router.generate_structured(
                    prompt=prompt,
                    response_model=_FilePatchOutput,
                    system_prompt=_SYSTEM_PROMPT,
                )
                telemetries.append(telemetry)
                patched_code = out.patched_code.strip() + "\n"
                summary = out.summary.strip()
            except Exception:
                continue

            if patched_code.strip() == original_code.strip():
                continue

            unified_diff = build_unified_diff(rel_path, original_code, patched_code)
            patches.append(
                RemediationPatch(
                    violation_id=", ".join(v.id for v in file_violations),
                    fix_target="code",
                    file_path=rel_path,
                    summary=summary,
                    original_code=original_code,
                    patched_code=patched_code,
                    unified_diff=unified_diff,
                )
            )

        return patches, telemetries


async def create_github_pr(
    repo_url: str,
    patches: List[RemediationPatch],
    audit_id: str,
    github_token: Optional[str] = None,
) -> dict:
    """Open a GitHub Pull Request with generated remediation patches (or return dry-run preview)."""
    settings = get_settings()
    token = (github_token or settings.github_token or "").strip()
    parsed = urlparse(repo_url.strip())
    parts = [p for p in parsed.path.strip("/").removesuffix(".git").split("/") if p]
    if len(parts) < 2:
        raise ValueError(f"Invalid GitHub repository URL: '{repo_url}'")

    owner, repo = parts[0], parts[1]
    branch_name = f"policy2code/compliance-fix-{audit_id.lower()}"

    if not Settings.is_key_configured(token):
        return {
            "status": "dry_run",
            "message": "No GITHUB_TOKEN configured. Returning ready-to-apply patch preview.",
            "branch_name": branch_name,
            "files_to_update": [p.file_path for p in patches],
        }

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }

    async with httpx.AsyncClient(timeout=20.0, headers=headers) as client:
        repo_resp = await client.get(f"https://api.github.com/repos/{owner}/{repo}")
        repo_resp.raise_for_status()
        default_branch = repo_resp.json()["default_branch"]

        ref_resp = await client.get(
            f"https://api.github.com/repos/{owner}/{repo}/git/ref/heads/{default_branch}"
        )
        ref_resp.raise_for_status()
        base_sha = ref_resp.json()["object"]["sha"]

        create_ref = await client.post(
            f"https://api.github.com/repos/{owner}/{repo}/git/refs",
            json={"ref": f"refs/heads/{branch_name}", "sha": base_sha},
        )
        create_ref.raise_for_status()

        for patch in patches:
            import base64

            file_meta = await client.get(
                f"https://api.github.com/repos/{owner}/{repo}/contents/{patch.file_path}",
                params={"ref": branch_name},
            )
            file_sha = file_meta.json().get("sha") if file_meta.status_code == 200 else None
            encoded = base64.b64encode(patch.patched_code.encode("utf-8")).decode("ascii")
            put_body = {
                "message": f"fix(compliance): {patch.summary[:72]}",
                "content": encoded,
                "branch": branch_name,
            }
            if file_sha:
                put_body["sha"] = file_sha
            put_resp = await client.put(
                f"https://api.github.com/repos/{owner}/{repo}/contents/{patch.file_path}",
                json=put_body,
            )
            put_resp.raise_for_status()

        pr_body = (
            "## Automated Privacy & Compliance Remediation (Policy2Code)\n\n"
            f"Audit ID: `{audit_id}`\n\n"
            + "\n".join(f"- **{p.file_path}** ({p.violation_id}): {p.summary}" for p in patches)
        )
        pr_resp = await client.post(
            f"https://api.github.com/repos/{owner}/{repo}/pulls",
            json={
                "title": f"fix(compliance): resolve {len(patches)} policy-to-code drift issue(s)",
                "head": branch_name,
                "base": default_branch,
                "body": pr_body,
            },
        )
        pr_resp.raise_for_status()
        pr_data = pr_resp.json()
        return {
            "status": "created",
            "pr_number": pr_data["number"],
            "pr_url": pr_data["html_url"],
            "branch_name": branch_name,
        }

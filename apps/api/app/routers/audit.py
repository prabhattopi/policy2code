import json
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.schemas.audit import AuditReport, RemediationPatch
from app.services.audit_graph import AuditOrchestrator
from app.services.llm_router import AllProvidersFailedError
from app.services.policy_fetcher import PolicyFetchError
from app.services.remediator import create_github_pr

router = APIRouter(prefix="/api/v1/audit", tags=["audit"])

SAMPLE_TARGET_DIR = Path(__file__).resolve().parents[4] / "sample-target"


class AuditRunRequest(BaseModel):
    """End-to-end compliance drift audit request."""

    policy_url: Optional[str] = Field(default=None, description="Public Privacy Policy URL")
    policy_text: Optional[str] = Field(default=None, description="Raw Privacy Policy Markdown/text")
    repo_url: Optional[str] = Field(default=None, description="Public HTTPS GitHub repository URL")
    local_path: Optional[str] = Field(default=None, description="Optional local repository path (demo)")
    app_url: Optional[str] = Field(default=None, description="Live web app URL for Playwright inspection")


class CreatePRRequest(BaseModel):
    repo_url: str
    audit_id: str
    patches: List[RemediationPatch]
    github_token: Optional[str] = None


@router.get("/demo-preset")
async def get_demo_preset(request: Request) -> dict:
    """Return pre-filled inputs for 1-click NovaPulse SaaS compliance audit."""
    base_url = str(request.base_url).rstrip("/")
    return {
        "name": "NovaPulse Cloud (Deliberately Drifted SaaS)",
        "policy_url": f"{base_url}/demo-target/privacy",
        "local_path": str(SAMPLE_TARGET_DIR),
        "app_url": f"{base_url}/demo-target",
        "repo_url": "",
    }


@router.post("/run", response_model=AuditReport)
async def run_full_audit(payload: AuditRunRequest) -> AuditReport:
    """Execute the complete 4-stage LangGraph audit pipeline synchronously."""
    orchestrator = AuditOrchestrator()
    try:
        return await orchestrator.run(
            policy_url=payload.policy_url,
            policy_text=payload.policy_text,
            repo_url=payload.repo_url,
            local_path=payload.local_path,
            app_url=payload.app_url,
        )
    except PolicyFetchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AllProvidersFailedError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/stream")
async def stream_full_audit(payload: AuditRunRequest) -> StreamingResponse:
    """Stream live LangGraph node transitions and final AuditReport over Server-Sent Events."""
    orchestrator = AuditOrchestrator()

    async def event_generator():
        try:
            async for item in orchestrator.stream(
                policy_url=payload.policy_url,
                policy_text=payload.policy_text,
                repo_url=payload.repo_url,
                local_path=payload.local_path,
                app_url=payload.app_url,
            ):
                event_name = item.get("event", "message")
                yield f"event: {event_name}\ndata: {json.dumps(item)}\n\n"
        except Exception as exc:
            err_payload = {"event": "error", "detail": str(exc)}
            yield f"event: error\ndata: {json.dumps(err_payload)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/pr")
async def export_patches_to_github_pr(payload: CreatePRRequest) -> dict:
    """Export generated RemediationPatches as a GitHub Pull Request (or dry-run preview)."""
    if not payload.patches:
        raise HTTPException(status_code=422, detail="No patches supplied to open a Pull Request.")
    try:
        return await create_github_pr(
            repo_url=payload.repo_url,
            patches=payload.patches,
            audit_id=payload.audit_id,
            github_token=payload.github_token,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

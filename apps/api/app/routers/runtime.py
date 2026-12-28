from typing import List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.schemas.audit import RuntimeFinding
from app.services.runtime_sniffer import PlaywrightRuntimeSniffer, RuntimeInspectError

router = APIRouter(prefix="/api/v1/runtime", tags=["runtime"])


class RuntimeSniffRequest(BaseModel):
    """Request payload for Agent 3 (Playwright Live Runtime Sniffer)."""

    app_url: str = Field(..., description="Live HTTP/HTTPS URL of the target web application")
    wait_ms: int = Field(default=1500, ge=300, le=8000, description="Post-load observation window in ms")


class RuntimeSniffResponse(BaseModel):
    """Live runtime cookies, third-party beacons, and storage leaks."""

    app_url: str
    page_title: str
    cookies_count: int
    third_party_requests_count: int
    finding_count: int
    findings: List[RuntimeFinding]


@router.post("/sniff", response_model=RuntimeSniffResponse)
async def sniff_live_runtime(payload: RuntimeSniffRequest) -> RuntimeSniffResponse:
    """Run Agent 3 (PlaywrightRuntimeSniffer) against a live URL."""
    sniffer = PlaywrightRuntimeSniffer()
    try:
        snapshot = await sniffer.inspect(app_url=payload.app_url, wait_ms=payload.wait_ms)
    except RuntimeInspectError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return RuntimeSniffResponse(
        app_url=snapshot.app_url,
        page_title=snapshot.page_title,
        cookies_count=snapshot.cookies_count,
        third_party_requests_count=snapshot.third_party_requests_count,
        finding_count=len(snapshot.findings),
        findings=snapshot.findings,
    )

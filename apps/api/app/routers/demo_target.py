from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, PlainTextResponse

router = APIRouter(prefix="/demo-target", tags=["demo-target"])

SAMPLE_TARGET_DIR = Path(__file__).resolve().parents[4] / "sample-target"


@router.get("", include_in_schema=False)
@router.get("/", include_in_schema=False)
async def serve_demo_app():
    """Serve the deliberately drifted NovaPulse demo page for live Playwright inspection."""
    return FileResponse(SAMPLE_TARGET_DIR / "public" / "index.html", media_type="text/html")


@router.get("/privacy", include_in_schema=False)
async def serve_demo_privacy():
    """Serve NovaPulse's Privacy Policy page."""
    return FileResponse(SAMPLE_TARGET_DIR / "public" / "privacy.html", media_type="text/html")


@router.get("/policy.md", include_in_schema=False)
async def serve_demo_policy_markdown():
    """Serve raw Markdown version of NovaPulse's Privacy Policy."""
    text = (SAMPLE_TARGET_DIR / "PRIVACY_POLICY.md").read_text(encoding="utf-8")
    return PlainTextResponse(text)

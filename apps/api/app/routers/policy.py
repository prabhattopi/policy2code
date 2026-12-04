from typing import List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.schemas.audit import LLMTelemetry, PolicyObligation
from app.services.llm_router import AllProvidersFailedError
from app.services.policy_fetcher import PolicyFetchError
from app.services.policy_parser import PolicyParserAgent

router = APIRouter(prefix="/api/v1/policy", tags=["policy"])


class PolicyExtractRequest(BaseModel):
    """Request payload for Agent 1 (Legal Claim Extractor)."""

    policy_url: Optional[str] = Field(default=None, description="Public HTTP/HTTPS URL of the Privacy Policy")
    policy_text: Optional[str] = Field(default=None, description="Raw Markdown or plain-text Privacy Policy")


class PolicyExtractResponse(BaseModel):
    """Structured obligations extracted from a Privacy Policy."""

    source: str
    char_count: int
    obligation_count: int
    obligations: List[PolicyObligation]
    telemetry: LLMTelemetry


@router.post("/extract", response_model=PolicyExtractResponse)
async def extract_policy_obligations(payload: PolicyExtractRequest) -> PolicyExtractResponse:
    """Run Agent 1 (PolicyParserAgent) on a live policy URL or raw policy text."""
    agent = PolicyParserAgent()
    try:
        fetched, obligations, telemetry = await agent.extract(
            policy_url=payload.policy_url,
            policy_text=payload.policy_text,
        )
    except PolicyFetchError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AllProvidersFailedError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return PolicyExtractResponse(
        source=fetched.source,
        char_count=fetched.char_count,
        obligation_count=len(obligations),
        obligations=obligations,
        telemetry=telemetry,
    )

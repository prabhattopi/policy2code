from typing import List, Optional, Tuple

from pydantic import BaseModel, Field

from app.schemas.audit import LLMTelemetry, PolicyObligation
from app.services.llm_router import LLMRouter
from app.services.policy_fetcher import FetchedPolicy, fetch_policy_text


class _ObligationListResponse(BaseModel):
    """Internal wrapper model so structured LLM output returns a clean typed list."""

    obligations: List[PolicyObligation] = Field(default_factory=list)


_SYSTEM_PROMPT = """You are Agent 1 (Legal Claim Extractor) in Policy2Code.
Your job is to extract concrete, technically auditable privacy and security commitments from a Privacy Policy.

Rules:
1. Only extract claims that can be verified against source code or live browser runtime behavior:
   - analytics_tracking (Google Analytics, PostHog, Mixpanel, Segment, Meta Pixel, telemetry)
   - cookies_consent (essential vs non-essential cookies, prior consent / opt-in before tracking)
   - third_party_sharing (selling/sharing data with advertisers, data brokers, or external SDKs)
   - pii_logging (emails, phone numbers, IP addresses, passwords in logs or unmasked payloads)
   - data_retention (retention period, deletion on request)
   - encryption_security (HTTPS/TLS, password hashing, encryption at rest)
2. Every obligation MUST include an exact verbatim `source_quote` copied from the input policy.
3. Set `is_prohibitive = true` when the policy forbids an action (e.g. "We do not track", "never sell", "only after consent").
4. Assign sequential IDs: OBL-01, OBL-02, ...
5. Do NOT invent obligations that are not stated in the policy text."""


class PolicyParserAgent:
    """Agent 1: Converts unstructured privacy policy prose into verifiable PolicyObligations."""

    def __init__(self, router: Optional[LLMRouter] = None):
        self.router = router or LLMRouter()

    async def extract(
        self,
        policy_url: Optional[str] = None,
        policy_text: Optional[str] = None,
    ) -> Tuple[FetchedPolicy, List[PolicyObligation], LLMTelemetry]:
        """Fetch policy content and extract normalized atomic obligations."""
        fetched = await fetch_policy_text(policy_url=policy_url, policy_text=policy_text)

        prompt = (
            "Analyze the following Privacy Policy text and extract all technically auditable obligations.\n\n"
            f"--- POLICY SOURCE: {fetched.source} ---\n"
            f"{fetched.text}\n"
            "--- END POLICY ---"
        )

        parsed, telemetry = await self.router.generate_structured(
            prompt=prompt,
            response_model=_ObligationListResponse,
            system_prompt=_SYSTEM_PROMPT,
        )

        # Normalize IDs sequentially and drop blank quotes for downstream audit integrity
        normalized: List[PolicyObligation] = []
        for idx, item in enumerate(parsed.obligations, start=1):
            if not item.statement.strip() or not item.source_quote.strip():
                continue
            normalized.append(
                item.model_copy(update={"id": f"OBL-{idx:02d}"})
            )

        return fetched, normalized, telemetry

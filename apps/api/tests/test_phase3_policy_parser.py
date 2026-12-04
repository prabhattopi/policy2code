import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.schemas.audit import LLMTelemetry, ObligationCategory, PolicyObligation
from app.services.policy_fetcher import PolicyFetchError, clean_html_to_text, fetch_policy_text, validate_http_url
from app.services.policy_parser import PolicyParserAgent, _ObligationListResponse


def test_clean_html_strips_scripts_and_nav():
    html = """
    <html>
      <head><script>console.log('tracker');</script><style>body{color:red}</style></head>
      <body>
        <nav>Home | Pricing | Login</nav>
        <main>
          <h1>Privacy Policy</h1>
          <p>We do not use third-party analytics cookies before user consent.</p>
          <p>We never log raw user email addresses in application logs.</p>
        </main>
        <footer>Copyright 2026</footer>
      </body>
    </html>
    """
    cleaned = clean_html_to_text(html)
    assert "tracker" not in cleaned
    assert "Home | Pricing" not in cleaned
    assert "We do not use third-party analytics cookies before user consent." in cleaned
    assert "We never log raw user email addresses in application logs." in cleaned


def test_validate_http_url_rejects_unsafe_schemes():
    assert validate_http_url("https://example.com/privacy") == "https://example.com/privacy"
    with pytest.raises(PolicyFetchError):
        validate_http_url("file:///etc/passwd")
    with pytest.raises(PolicyFetchError):
        validate_http_url("not-a-url")


@pytest.mark.asyncio
async def test_fetch_policy_text_rejects_empty_inputs():
    with pytest.raises(PolicyFetchError):
        await fetch_policy_text(policy_url=None, policy_text="   ")


@pytest.mark.asyncio
async def test_policy_parser_normalizes_obligations_and_drops_empty_quotes(monkeypatch):
    class FakeRouter:
        async def generate_structured(self, prompt, response_model, system_prompt):
            payload = _ObligationListResponse(
                obligations=[
                    PolicyObligation(
                        id="WRONG-99",
                        category=ObligationCategory.COOKIES_CONSENT,
                        statement="Obtain consent before placing analytics cookies.",
                        source_quote="We only place analytics cookies after explicit opt-in.",
                        is_prohibitive=True,
                    ),
                    PolicyObligation(
                        id="BAD-02",
                        category=ObligationCategory.PII_LOGGING,
                        statement="Invalid item without quote",
                        source_quote="   ",
                        is_prohibitive=True,
                    ),
                ]
            )
            telemetry = LLMTelemetry(provider_used="gemini", model_used="gemini-3.5-flash-lite", attempts=1, latency_ms=120)
            return payload, telemetry

    agent = PolicyParserAgent(router=FakeRouter())
    fetched, obligations, telemetry = await agent.extract(
        policy_text="Privacy Policy: We only place analytics cookies after explicit opt-in."
    )
    assert fetched.source == "direct_text"
    assert len(obligations) == 1
    assert obligations[0].id == "OBL-01"
    assert telemetry.provider_used == "gemini"


def test_policy_extract_endpoint(monkeypatch):
    async def fake_extract(self, policy_url=None, policy_text=None):
        from app.services.policy_fetcher import FetchedPolicy

        return (
            FetchedPolicy(source="direct_text", text=policy_text or "", char_count=len(policy_text or "")),
            [
                PolicyObligation(
                    id="OBL-01",
                    category=ObligationCategory.THIRD_PARTY_SHARING,
                    statement="Do not sell or share personal data with ad networks.",
                    source_quote="We never sell or share your personal data with third-party advertisers.",
                    is_prohibitive=True,
                )
            ],
            LLMTelemetry(provider_used="gemini", model_used="gemini-3.5-flash-lite", attempts=1, latency_ms=95),
        )

    monkeypatch.setattr(PolicyParserAgent, "extract", fake_extract)
    client = TestClient(create_app())
    resp = client.post(
        "/api/v1/policy/extract",
        json={"policy_text": "We never sell or share your personal data with third-party advertisers."},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["obligation_count"] == 1
    assert data["obligations"][0]["id"] == "OBL-01"

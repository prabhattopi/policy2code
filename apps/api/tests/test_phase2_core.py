import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import Settings
from app.main import create_app
from app.schemas.audit import ObligationCategory, PolicyObligation
from app.services.llm_router import AllProvidersFailedError, LLMRouter


class SampleOutput(BaseModel):
    status: str
    score: int


def test_health_endpoint():
    client = TestClient(create_app())
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert len(body["providers"]) == 3


def test_schema_validation():
    obl = PolicyObligation(
        id="OBL-01",
        category=ObligationCategory.ANALYTICS_TRACKING,
        statement="Do not send user analytics before consent.",
        source_quote="We never share telemetry prior to explicit opt-in.",
    )
    assert obl.is_prohibitive is True


@pytest.mark.asyncio
async def test_llm_router_failover_from_gemini_to_groq(monkeypatch):
    settings = Settings(
        gemini_api_key="fake-gemini-key",
        groq_api_key="fake-groq-key",
        openrouter_api_key="",
        _env_file=None,
    )
    router = LLMRouter(settings=settings, max_retries_per_provider=1)

    async def mock_gemini(*args, **kwargs):
        raise TimeoutError("Simulated 429 rate limit on Gemini")

    async def mock_openai_compat(spec, *args, **kwargs):
        assert spec.name == "groq"
        return '```json\n{"status": "healthy", "score": 98}\n```'

    monkeypatch.setattr(router, "_call_gemini", mock_gemini)
    monkeypatch.setattr(router, "_call_openai_compat", mock_openai_compat)

    result, telemetry = await router.generate_structured("Test prompt", SampleOutput)
    assert result.status == "healthy"
    assert result.score == 98
    assert telemetry.provider_used == "groq"
    assert telemetry.attempts == 2
    assert len(telemetry.failover_events) == 1


@pytest.mark.asyncio
async def test_llm_router_raises_when_no_keys():
    settings = Settings(
        gemini_api_key="",
        groq_api_key="your_groq_api_key_here",
        openrouter_api_key="",
        _env_file=None,
    )
    router = LLMRouter(settings=settings)
    with pytest.raises(AllProvidersFailedError):
        await router.generate_text("Hello")

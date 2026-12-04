import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Any, Callable, Coroutine, List, Optional, Tuple, Type, TypeVar

from google import genai
from google.genai import types as genai_types
from openai import AsyncOpenAI
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.schemas.audit import LLMTelemetry

logger = logging.getLogger("policy2code.llm_router")

T = TypeVar("T", bound=BaseModel)


class AllProvidersFailedError(RuntimeError):
    """Raised when every configured LLM provider in the failover chain fails."""


@dataclass(frozen=True)
class ProviderSpec:
    """Descriptor for an LLM provider slot in the failover chain."""

    name: str
    model: str
    api_key: str
    base_url: Optional[str] = None


def _strip_json_fences(raw: str) -> str:
    """Strip markdown ```json fences if an OpenAI-compatible model emits them."""
    text = raw.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, flags=re.DOTALL | re.IGNORECASE)
    return fence_match.group(1).strip() if fence_match else text


class LLMRouter:
    """Resilient multi-provider LLM router with automatic rate-limit failover.

    Priority order:
      1. Google Gemini (free tier, native JSON schema mode)
      2. Groq Cloud (free tier, ultra-fast open-weights inference)
      3. OpenRouter (free `:free` fallback pool)
    """

    def __init__(self, settings: Optional[Settings] = None, max_retries_per_provider: int = 2):
        self.settings = settings or get_settings()
        self.max_retries_per_provider = max_retries_per_provider
        self.providers = self._build_provider_chain()

    def _build_provider_chain(self) -> List[ProviderSpec]:
        candidates = [
            ProviderSpec(
                name="gemini",
                model=self.settings.gemini_model,
                api_key=self.settings.gemini_api_key,
            ),
            ProviderSpec(
                name="groq",
                model=self.settings.groq_model,
                api_key=self.settings.groq_api_key,
                base_url="https://api.groq.com/openai/v1",
            ),
            ProviderSpec(
                name="openrouter",
                model=self.settings.openrouter_model,
                api_key=self.settings.openrouter_api_key,
                base_url="https://openrouter.ai/api/v1",
            ),
        ]
        return [p for p in candidates if Settings.is_key_configured(p.api_key)]

    def provider_status(self) -> List[dict]:
        """Return safe configuration status (never exposes secrets)."""
        configured = {p.name: p.model for p in self.providers}
        return [
            {"provider": "gemini", "configured": "gemini" in configured, "model": self.settings.gemini_model},
            {"provider": "groq", "configured": "groq" in configured, "model": self.settings.groq_model},
            {
                "provider": "openrouter",
                "configured": "openrouter" in configured,
                "model": self.settings.openrouter_model,
            },
        ]

    async def _call_gemini(
        self,
        spec: ProviderSpec,
        prompt: str,
        system_prompt: str,
        response_model: Optional[Type[T]] = None,
    ) -> str:
        client = genai.Client(api_key=spec.api_key)
        config_kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "temperature": 0.1,
        }
        if response_model is not None:
            config_kwargs["response_mime_type"] = "application/json"
            config_kwargs["response_schema"] = response_model

        response = await asyncio.wait_for(
            client.aio.models.generate_content(
                model=spec.model,
                contents=prompt,
                config=genai_types.GenerateContentConfig(**config_kwargs),
            ),
            timeout=self.settings.llm_timeout_seconds,
        )
        if not response.text:
            raise ValueError("Gemini returned an empty response")
        return response.text

    async def _call_openai_compat(
        self,
        spec: ProviderSpec,
        prompt: str,
        system_prompt: str,
        response_model: Optional[Type[T]] = None,
    ) -> str:
        extra_headers = {}
        if spec.name == "openrouter":
            extra_headers = {"HTTP-Referer": "https://policy2code.local", "X-Title": "Policy2Code"}

        client = AsyncOpenAI(
            api_key=spec.api_key,
            base_url=spec.base_url,
            timeout=self.settings.llm_timeout_seconds,
            default_headers=extra_headers or None,
        )
        effective_system = system_prompt
        kwargs: dict[str, Any] = {
            "model": spec.model,
            "temperature": 0.1,
        }
        if response_model is not None:
            schema_json = json.dumps(response_model.model_json_schema(), indent=2)
            effective_system = (
                f"{system_prompt}\n\nYou MUST respond with valid JSON matching this schema ONLY:\n{schema_json}"
            )
            kwargs["response_format"] = {"type": "json_object"}

        kwargs["messages"] = [
            {"role": "system", "content": effective_system},
            {"role": "user", "content": prompt},
        ]
        completion = await client.chat.completions.create(**kwargs)
        content = completion.choices[0].message.content
        if not content:
            raise ValueError(f"{spec.name} returned an empty response")
        return content

    async def _invoke_provider(
        self,
        spec: ProviderSpec,
        prompt: str,
        system_prompt: str,
        response_model: Optional[Type[T]],
    ) -> str:
        if spec.name == "gemini":
            return await self._call_gemini(spec, prompt, system_prompt, response_model)
        return await self._call_openai_compat(spec, prompt, system_prompt, response_model)

    async def _run_with_failover(
        self,
        prompt: str,
        system_prompt: str,
        response_model: Optional[Type[T]] = None,
    ) -> Tuple[Any, LLMTelemetry]:
        if not self.providers:
            raise AllProvidersFailedError(
                "No LLM API keys configured. Copy .env.example to .env and add at least one key."
            )

        failover_events: List[str] = []
        total_attempts = 0
        start = time.perf_counter()

        for spec in self.providers:
            for attempt in range(1, self.max_retries_per_provider + 1):
                total_attempts += 1
                try:
                    raw = await self._invoke_provider(spec, prompt, system_prompt, response_model)
                    parsed: Any = (
                        response_model.model_validate_json(_strip_json_fences(raw))
                        if response_model is not None
                        else raw.strip()
                    )
                    latency_ms = int((time.perf_counter() - start) * 1000)
                    telemetry = LLMTelemetry(
                        provider_used=spec.name,
                        model_used=spec.model,
                        attempts=total_attempts,
                        latency_ms=latency_ms,
                        failover_events=failover_events,
                    )
                    return parsed, telemetry
                except Exception as exc:
                    event = f"{spec.name}({spec.model}) attempt {attempt} failed: {type(exc).__name__}: {exc}"
                    logger.warning(event)
                    failover_events.append(event)
                    if attempt < self.max_retries_per_provider:
                        await asyncio.sleep(0.5 * attempt)

        raise AllProvidersFailedError(" | ".join(failover_events))

    async def generate_text(
        self,
        prompt: str,
        system_prompt: str = "You are a precise compliance engineering assistant.",
    ) -> Tuple[str, LLMTelemetry]:
        """Generate plain text with automatic provider failover."""
        return await self._run_with_failover(prompt, system_prompt, response_model=None)

    async def generate_structured(
        self,
        prompt: str,
        response_model: Type[T],
        system_prompt: str = "You are a precise compliance engineering assistant.",
    ) -> Tuple[T, LLMTelemetry]:
        """Generate and validate output strictly against a Pydantic v2 schema."""
        return await self._run_with_failover(prompt, system_prompt, response_model=response_model)

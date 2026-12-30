from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.routers.audit import router as audit_router
from app.routers.code import router as code_router
from app.routers.demo_target import router as demo_target_router
from app.routers.policy import router as policy_router
from app.routers.runtime import router as runtime_router
from app.schemas.audit import LLMTelemetry
from app.services.llm_router import AllProvidersFailedError, LLMRouter

logger = setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    router = LLMRouter(settings=settings)
    configured = [p["provider"] for p in router.provider_status() if p["configured"]]
    logger.info("Starting %s v%s | Configured LLM providers: %s", settings.app_name, settings.app_version, configured)
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Autonomous Privacy & Compliance Drift Auditor and Auto-Fixer",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(policy_router)
    app.include_router(code_router)
    app.include_router(runtime_router)
    app.include_router(demo_target_router)
    app.include_router(audit_router)
    app.include_router(runtime_router)
    app.include_router(demo_target_router)
    app.include_router(runtime_router)
    app.include_router(demo_target_router)

    @app.get("/health", tags=["system"])
    async def health() -> dict:
        router = LLMRouter(settings=get_settings())
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "providers": router.provider_status(),
        }

    @app.get("/api/v1/providers", tags=["llm"])
    async def list_providers() -> dict:
        router = LLMRouter(settings=get_settings())
        return {"providers": router.provider_status()}

    class PingRequest(BaseModel):
        prompt: str = Field(
            default="Reply with a 1-sentence privacy engineering fact.",
            min_length=3,
            max_length=500,
        )

    class PingStructuredResponse(BaseModel):
        fact: str
        domain: str

    @app.post("/api/v1/llm/ping", tags=["llm"])
    async def ping_llm(payload: PingRequest) -> dict:
        """Smoke-test the live multi-provider LLM router and structured JSON output."""
        router = LLMRouter(settings=get_settings())
        try:
            result, telemetry = await router.generate_structured(
                prompt=payload.prompt,
                response_model=PingStructuredResponse,
                system_prompt="Return a concise JSON object with keys 'fact' and 'domain'.",
            )
            return {
                "result": result.model_dump(),
                "telemetry": telemetry.model_dump(),
            }
        except AllProvidersFailedError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return app


app = create_app()

"""FastAPI application exposing the first Eval product resource."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from eval_api.models import HealthResponse, RunDetailResponse
from eval_api.services import RunService
from eval_core.providers import DeepSeekProvider


LOCAL_WEB_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


def create_app(run_service: RunService | None = None) -> FastAPI:
    application = FastAPI(title="Eval API", version="0.1.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(LOCAL_WEB_ORIGINS),
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["Accept", "Content-Type"],
    )

    @application.get("/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse()

    @application.get("/api/runs/demo", response_model=RunDetailResponse)
    def demo_run() -> RunDetailResponse:
        try:
            service = run_service or RunService(
                provider=DeepSeekProvider.from_environment()
            )
            return service.get_demo_run()
        except Exception:
            raise HTTPException(
                status_code=500,
                detail="The demo run could not be evaluated.",
            ) from None

    return application


app = create_app()

"""FastAPI application exposing the first Eval product resource."""

from __future__ import annotations

from fastapi import Body, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from eval_api.clients import (
    VapiAuthenticationError,
    VapiCallNotFoundError,
    VapiConfigurationError,
    VapiConnectivityError,
    VapiHttpCallClient,
    VapiInvalidCallIdError,
    VapiRateLimitError,
    VapiResponseError,
    VapiUpstreamError,
)
from eval_api.models import HealthResponse, RunDetailResponse
from eval_api.services import RunService, VapiRunService
from eval_core.providers import DeepSeekProvider
from eval_ingestion.errors import IngestionError


LOCAL_WEB_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)


def create_app(
    run_service: RunService | None = None,
    vapi_run_service: VapiRunService | None = None,
) -> FastAPI:
    application = FastAPI(title="Eval API", version="0.1.0")
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(LOCAL_WEB_ORIGINS),
        allow_credentials=False,
        allow_methods=["GET", "POST"],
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

    @application.post("/api/runs/vapi/demo", response_model=RunDetailResponse)
    def vapi_demo_run(payload: object = Body(...)) -> RunDetailResponse:
        try:
            service = vapi_run_service or VapiRunService(
                provider_factory=DeepSeekProvider.from_environment
            )
            return service.evaluate_completed_call(payload)
        except IngestionError:
            raise HTTPException(
                status_code=400,
                detail="The Vapi completed-call payload is invalid or unsupported.",
            ) from None
        except Exception:
            raise HTTPException(
                status_code=500,
                detail="The Vapi completed call could not be evaluated.",
            ) from None

    @application.post(
        "/api/runs/vapi/{call_id}/demo",
        response_model=RunDetailResponse,
    )
    def fetched_vapi_demo_run(call_id: str) -> RunDetailResponse:
        try:
            service = vapi_run_service or VapiRunService(
                provider_factory=DeepSeekProvider.from_environment,
                call_client=VapiHttpCallClient.from_environment(),
            )
            return service.evaluate_call_id(call_id)
        except VapiInvalidCallIdError:
            raise HTTPException(
                status_code=400,
                detail="The Vapi call ID is invalid.",
            ) from None
        except VapiCallNotFoundError:
            raise HTTPException(
                status_code=404,
                detail="The requested Vapi call was not found.",
            ) from None
        except VapiConfigurationError:
            raise HTTPException(
                status_code=503,
                detail="The Vapi integration is not configured.",
            ) from None
        except VapiAuthenticationError:
            raise HTTPException(
                status_code=503,
                detail="The Vapi integration is unavailable.",
            ) from None
        except (
            VapiRateLimitError,
            VapiUpstreamError,
            VapiConnectivityError,
            VapiResponseError,
        ):
            raise HTTPException(
                status_code=502,
                detail="Vapi is temporarily unavailable.",
            ) from None
        except IngestionError:
            raise HTTPException(
                status_code=400,
                detail="The fetched Vapi call is incomplete or unsupported.",
            ) from None
        except Exception:
            raise HTTPException(
                status_code=500,
                detail="The fetched Vapi call could not be evaluated.",
            ) from None

    return application


app = create_app()

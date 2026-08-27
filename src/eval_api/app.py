"""FastAPI application exposing the first Eval product resource."""

from __future__ import annotations

from urllib.parse import parse_qs

from fastapi import Body, FastAPI, HTTPException, Query, Request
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
from eval_api.models import (
    EvaluationContextSummaryResponse,
    HealthResponse,
    RunDetailResponse,
)
from eval_api.services import CalloRunService, RunService, VapiRunService
from eval_api.services.callo_run_service import CalloRunEvaluationError
from eval_api.services.external_evaluation_context import (
    ExternalEvaluationContext,
    MissingExternalEvaluationContextError,
    UnknownExternalEvaluationContextError,
    external_evaluation_contexts,
    resolve_external_evaluation_context,
)
from eval_core.providers import DeepSeekProvider
from eval_ingestion.errors import IngestionError


LOCAL_WEB_ORIGINS = (
    "http://localhost:3000",
    "http://127.0.0.1:3000",
)
CALLO_FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"
CALLO_POSTBACK_MAX_BYTES = 1024 * 1024
CALLO_REQUIRED_FIELDS = ("ct_call_id", "ct_transcribing")


def _resolve_external_context_or_400(
    context_id: str | None,
) -> ExternalEvaluationContext:
    try:
        return resolve_external_evaluation_context(context_id)
    except MissingExternalEvaluationContextError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    except UnknownExternalEvaluationContextError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


def _request_media_type(request: Request) -> str:
    return request.headers.get("content-type", "").partition(";")[0].strip().lower()


def _validate_content_length(request: Request) -> None:
    raw_length = request.headers.get("content-length")
    if raw_length is None:
        return
    try:
        content_length = int(raw_length)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="The Callo postback Content-Length is invalid.",
        ) from None
    if content_length < 0:
        raise HTTPException(
            status_code=400,
            detail="The Callo postback Content-Length is invalid.",
        )
    if content_length > CALLO_POSTBACK_MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The Callo postback is too large.",
        )


async def _read_bounded_callo_body(request: Request) -> bytes:
    _validate_content_length(request)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > CALLO_POSTBACK_MAX_BYTES:
            raise HTTPException(
                status_code=413,
                detail="The Callo postback is too large.",
            )
        body.extend(chunk)
    return bytes(body)


def _decode_callo_form(body: bytes) -> dict[str, object]:
    try:
        encoded_form = body.decode("utf-8", errors="strict")
        parsed = parse_qs(
            encoded_form,
            keep_blank_values=True,
            max_num_fields=100,
            separator="&",
        )
    except (UnicodeDecodeError, ValueError):
        raise HTTPException(
            status_code=400,
            detail="The Callo form postback is malformed.",
        ) from None

    minimal_payload: dict[str, object] = {}
    for field_name in CALLO_REQUIRED_FIELDS:
        values = parsed.get(field_name)
        if values is None:
            continue
        if len(values) != 1:
            raise HTTPException(
                status_code=400,
                detail="The Callo form postback contains duplicate required fields.",
            )
        minimal_payload[field_name] = values[0]
    return minimal_payload


def _decode_callo_query(request: Request) -> dict[str, object]:
    minimal_payload: dict[str, object] = {}
    for field_name in CALLO_REQUIRED_FIELDS:
        values = request.query_params.getlist(field_name)
        if not values:
            continue
        if len(values) != 1:
            raise HTTPException(
                status_code=400,
                detail="The Callo query contains duplicate required fields.",
            )
        minimal_payload[field_name] = values[0]
    return minimal_payload


def _resolve_callo_payload(
    query_payload: dict[str, object],
    form_payload: dict[str, object],
) -> dict[str, object]:
    payload: dict[str, object] = {}
    for field_name in CALLO_REQUIRED_FIELDS:
        query_has_field = field_name in query_payload
        form_has_field = field_name in form_payload
        if not query_has_field and not form_has_field:
            raise HTTPException(
                status_code=400,
                detail="The Callo postback is missing a required field.",
            )
        if (
            query_has_field
            and form_has_field
            and query_payload[field_name] != form_payload[field_name]
        ):
            raise HTTPException(
                status_code=400,
                detail="The Callo postback contains conflicting required fields.",
            )
        payload[field_name] = (
            query_payload[field_name]
            if query_has_field
            else form_payload[field_name]
        )
    return payload


def create_app(
    run_service: RunService | None = None,
    vapi_run_service: VapiRunService | None = None,
    callo_run_service: CalloRunService | None = None,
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

    @application.get(
        "/api/evaluation-contexts",
        response_model=tuple[EvaluationContextSummaryResponse, ...],
    )
    def evaluation_context_catalog() -> tuple[EvaluationContextSummaryResponse, ...]:
        return tuple(
            EvaluationContextSummaryResponse(
                id=context.id,
                title=context.title,
                description=context.description,
            )
            for context in external_evaluation_contexts()
        )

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
    def vapi_demo_run(
        payload: object = Body(...),
        evaluation_context_id: str | None = Query(default=None),
    ) -> RunDetailResponse:
        evaluation_context = _resolve_external_context_or_400(
            evaluation_context_id
        )
        try:
            service = vapi_run_service or VapiRunService(
                provider_factory=DeepSeekProvider.from_environment
            )
            return service.evaluate_completed_call(
                payload,
                evaluation_context=evaluation_context,
            )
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
    def fetched_vapi_demo_run(
        call_id: str,
        evaluation_context_id: str | None = Query(default=None),
    ) -> RunDetailResponse:
        evaluation_context = _resolve_external_context_or_400(
            evaluation_context_id
        )
        try:
            service = vapi_run_service or VapiRunService(
                provider_factory=DeepSeekProvider.from_environment,
                call_client=VapiHttpCallClient.from_environment(),
            )
            return service.evaluate_call_id(
                call_id,
                evaluation_context=evaluation_context,
            )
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

    @application.post(
        "/api/runs/callo/demo",
        response_model=RunDetailResponse,
    )
    async def callo_demo_postback(request: Request) -> RunDetailResponse:
        """Development-only Callo postback; authentication is not implemented."""

        evaluation_context = _resolve_external_context_or_400(
            request.query_params.get("evaluation_context_id")
        )
        query_payload = _decode_callo_query(request)
        body = await _read_bounded_callo_body(request)
        if body and _request_media_type(request) != CALLO_FORM_CONTENT_TYPE:
            raise HTTPException(
                status_code=415,
                detail="The Callo endpoint requires application/x-www-form-urlencoded.",
            )
        if not body and not query_payload and _request_media_type(request) != CALLO_FORM_CONTENT_TYPE:
            raise HTTPException(
                status_code=415,
                detail="The Callo endpoint requires application/x-www-form-urlencoded.",
            )
        form_payload = _decode_callo_form(body) if body else {}
        payload = _resolve_callo_payload(query_payload, form_payload)
        try:
            service = callo_run_service or CalloRunService(
                provider_factory=DeepSeekProvider.from_environment
            )
            return service.evaluate_postback(
                payload,
                evaluation_context=evaluation_context,
            )
        except IngestionError:
            raise HTTPException(
                status_code=400,
                detail="The Callo postback is invalid or unsupported.",
            ) from None
        except CalloRunEvaluationError:
            raise HTTPException(
                status_code=500,
                detail="The Callo postback could not be evaluated.",
            ) from None
        except Exception:
            raise HTTPException(
                status_code=500,
                detail="The Callo postback could not be evaluated.",
            ) from None

    return application


app = create_app()

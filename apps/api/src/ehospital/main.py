"""FastAPI application factory.

Sub-phase 1.2 wires the shared kernel: correlation IDs, JSON logging and the single
error envelope. Domain routers are added by their modules in later sub-phases.
"""

from __future__ import annotations

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import RequestResponseEndpoint

from ehospital.config import get_settings
from ehospital.shared.correlation import (
    get_correlation_id,
    is_valid_correlation_id,
    new_correlation_id,
    set_correlation_id,
)
from ehospital.shared.db import session_factory
from ehospital.shared.errors import (
    AppError,
    ApplicationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    error_envelope,
)
from ehospital.shared.logging import bind_log_context, configure_logging
from ehospital.shared.rate_limit import InMemoryRateLimiter


def create_app() -> FastAPI:
    configure_logging()
    settings = get_settings()
    app = FastAPI(title="E-Hospital API", version="0.4.0")
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    app.state.engine = engine
    app.state.settings = settings
    app.state.session_factory = session_factory(engine)
    app.state.login_rate_limiter = InMemoryRateLimiter(limit=10, window_seconds=60)
    app.state.password_rate_limiter = InMemoryRateLimiter(limit=5, window_seconds=60)

    from ehospital.modules.billing.api import router as billing_router
    from ehospital.modules.clinical.api.routes import router as clinical_router
    from ehospital.modules.identity.api.routes import router as identity_router
    from ehospital.modules.inventory.api import router as inventory_router
    from ehospital.modules.lis.api import router as lab_catalogue_router
    from ehospital.modules.lis.critical_alerts_api import router as lab_critical_alerts_router
    from ehospital.modules.lis.critical_values_api import router as lab_critical_values_router
    from ehospital.modules.lis.orders_api import router as lab_orders_router
    from ehospital.modules.lis.qc_api import router as lab_qc_router
    from ehospital.modules.lis.report_api import router as lab_reports_router
    from ehospital.modules.lis.results_api import router as lab_results_router
    from ehospital.modules.lis.samples_api import router as lab_samples_router
    from ehospital.modules.medicine.api import router as medicine_router
    from ehospital.modules.order_composer.api.routes import router as order_router
    from ehospital.modules.organization.api.routes import router as organization_router
    from ehospital.modules.patient.api.routes import router as patient_router
    from ehospital.modules.pharmacy.api import router as pharmacy_router
    from ehospital.modules.radiology.api import router as radiology_router
    from ehospital.modules.reception.api.routes import router as reception_router
    from ehospital.modules.reception.api.visit_routes import router as visit_router

    app.include_router(identity_router)
    app.include_router(organization_router)
    app.include_router(patient_router)
    app.include_router(reception_router)
    app.include_router(visit_router)
    app.include_router(clinical_router)
    app.include_router(order_router)
    app.include_router(medicine_router)
    app.include_router(lab_catalogue_router)
    app.include_router(lab_orders_router)
    app.include_router(lab_samples_router)
    app.include_router(lab_results_router)
    app.include_router(lab_reports_router)
    app.include_router(lab_critical_alerts_router)
    app.include_router(lab_critical_values_router)
    app.include_router(lab_qc_router)
    app.include_router(pharmacy_router)
    app.include_router(radiology_router)
    app.include_router(billing_router)
    app.include_router(inventory_router)

    @app.middleware("http")
    async def correlation_id_middleware(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        incoming = request.headers.get("X-Correlation-ID")
        correlation_id = (
            incoming if incoming and is_valid_correlation_id(incoming) else new_correlation_id()
        )
        set_correlation_id(correlation_id)
        bind_log_context({"correlation_id": correlation_id})
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = get_correlation_id()
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=error_envelope(exc))

    @app.exception_handler(ApplicationError)
    async def application_error_handler(request: Request, exc: ApplicationError) -> JSONResponse:
        # Domain/application errors are mapped to the single stable error envelope.
        if isinstance(exc, AuthorizationError):
            code, http_status = "FORBIDDEN", 403
        elif isinstance(exc, NotFoundError):
            code, http_status = "NOT_FOUND", 404
        elif isinstance(exc, ConflictError):
            code, http_status = "CONFLICT", 409
        else:
            code, http_status = "VALIDATION_ERROR", 422
        error = AppError(code, str(exc) or code, status_code=http_status)
        return JSONResponse(status_code=http_status, content=error_envelope(error))

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError) -> JSONResponse:
        # Never echo database constraint names or SQL state to the caller.
        error = AppError("CONFLICT", "The request conflicts with existing data", status_code=409)
        return JSONResponse(status_code=409, content=error_envelope(error))

    @app.exception_handler(SQLAlchemyError)
    async def database_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
        error = AppError("SERVICE_UNAVAILABLE", "Service temporarily unavailable", status_code=503)
        return JSONResponse(status_code=503, content=error_envelope(error))

    @app.exception_handler(ValueError)
    async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
        # Domain services raise ValueError with operator-safe validation messages.
        error = AppError("VALIDATION_ERROR", str(exc) or "Validation failed", status_code=422)
        return JSONResponse(status_code=422, content=error_envelope(error))

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        error = AppError("INTERNAL_ERROR", "An unexpected error occurred", status_code=500)
        return JSONResponse(status_code=500, content=error_envelope(error))

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Standard envelope and never echo rejected input (it may contain passwords).
        error = AppError("VALIDATION_ERROR", "Request validation failed", status_code=422)
        return JSONResponse(status_code=422, content=error_envelope(error))

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        messages = {
            404: ("NOT_FOUND", "Resource not found"),
            405: ("METHOD_NOT_ALLOWED", "Method not allowed"),
        }
        code, message = messages.get(exc.status_code, ("HTTP_ERROR", "Request failed"))
        error = AppError(code, message, status_code=exc.status_code)
        return JSONResponse(status_code=exc.status_code, content=error_envelope(error))

    @app.get("/health/live", tags=["health"])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["health"], response_model=None)
    def ready() -> JSONResponse | dict[str, str]:
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "degraded"},
            )
        return {"status": "ready"}

    return app


app = create_app()

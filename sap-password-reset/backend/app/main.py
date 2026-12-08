"""FastAPI application factory."""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import router
from .audit import AuditLogger
from .config import Settings
from .notifier import build_notifier
from .policy import evaluate_password
from .rate_limit import SlidingWindowLimiter
from .sap import build_sap_client
from .store import ChallengeStore

logger = logging.getLogger("sap_pwdreset")
request_id_ctx: ContextVar[str] = ContextVar("request_id", default="-")


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    # Fail fast if the configured initial password would violate the policy.
    violations = evaluate_password(cfg.initial_password, settings=cfg)
    if violations:
        codes = ", ".join(violation.code for violation in violations)
        raise ValueError(
            "INITIAL_PASSWORD does not satisfy the configured password policy "
            f"({codes})."
        )

    docs_enabled = cfg.environment != "production"
    app = FastAPI(
        title=cfg.app_name,
        version="0.1.0",
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    # Runtime services live on app.state so tests can build isolated apps.
    app.state.settings = cfg
    app.state.challenges = ChallengeStore()
    app.state.limiter = SlidingWindowLimiter()
    app.state.sap = build_sap_client(cfg)
    app.state.notifier = build_notifier(cfg)
    app.state.audit = AuditLogger(cfg.audit_log_path)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        request.state.request_id = request_id
        token = request_id_ctx.set(request_id)
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if request.url.path.startswith(cfg.api_prefix):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        forwarded_proto = request.headers.get("x-forwarded-proto", "")
        if request.url.scheme == "https" or forwarded_proto == "https":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        return response

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError):
        # Never echo the request body here: it may contain a password.
        return JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "code": "invalid_request",
                    "message": "Please check the information you entered and try again.",
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception):
        reference = getattr(request.state, "request_id", request_id_ctx.get())
        logger.exception("Unhandled error reference=%s", reference)
        return JSONResponse(
            status_code=500,
            content={
                "detail": {
                    "code": "internal_error",
                    "message": (
                        "Something went wrong. Please try again or contact the IT "
                        "Helpdesk."
                    ),
                    "reference": reference,
                }
            },
        )

    app.include_router(router, prefix=cfg.api_prefix)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {
            "service": cfg.app_name,
            "status": "ok",
            "docs": "/docs" if docs_enabled else "disabled",
        }

    return app


app = create_app()

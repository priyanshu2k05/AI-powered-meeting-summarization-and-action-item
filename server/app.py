"""FastAPI application factory and hardened server entrypoint (Phases R1 & D2)."""

from __future__ import annotations

import secrets
import time
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from server.config import ServerConfig, load_server_config
from server.db import prepare_database
from server.errors import ApiError, register_exception_handlers
from server.jobs import DEFAULT_JOB_TTL_SECONDS, JobManager
from server.routes import PipelineFactory, router
from server.security import (
    STRICT_CSP_POLICY,
    DailyJobCounter,
    LoginThrottle,
    SlidingWindowLimiter,
    is_https_request,
)
from src.config import PROJECT_ROOT, Settings, get_settings
from src.logger import get_logger

logger = get_logger(__name__)

_VITE_DEV_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]


def create_app(
    *,
    settings: Settings | None = None,
    server_config: ServerConfig | None = None,
    db_path: Path | None = None,
    pipeline_factory: PipelineFactory | None = None,
    job_ttl_seconds: float = DEFAULT_JOB_TTL_SECONDS,
    frontend_dist: Path | None = None,
) -> FastAPI:
    """Create the configured FastAPI application with D2 hardening and optional SPA serving."""
    cfg = server_config if server_config is not None else load_server_config()

    app = FastAPI(
        title="Meeting Summarizer API",
        version="2.0.0-dev",
        docs_url=None if cfg.is_production else "/docs",
        redoc_url=None if cfg.is_production else "/redoc",
        openapi_url=None if cfg.is_production else "/openapi.json",
    )

    effective_settings = settings if settings is not None else get_settings(require_api_key=False)
    resolved_db = (
        db_path
        if db_path is not None
        else (cfg.database_path if cfg.database_path is not None else effective_settings.db_path)
    )
    prepare_database(resolved_db, seed_demo=cfg.seed_demo)

    app.state.settings = settings
    app.state.server_config = cfg
    app.state.db_path = resolved_db
    app.state.pipeline_factory = pipeline_factory
    app.state.job_manager = JobManager(ttl_seconds=job_ttl_seconds)
    app.state.login_throttle = LoginThrottle(
        max_failures=cfg.rate_limit_login_max_attempts,
        window_seconds=float(cfg.rate_limit_login_window_seconds),
        lockout_seconds=float(cfg.rate_limit_login_lockout_seconds),
    )
    app.state.job_rate_limiter = SlidingWindowLimiter(
        max_events=cfg.rate_limit_job_max,
        window_seconds=float(cfg.rate_limit_job_window_seconds),
    )
    app.state.daily_job_counter = DailyJobCounter(limit=cfg.daily_job_limit)

    if not cfg.is_production:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=_VITE_DEV_ORIGINS,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type"],
        )

    @app.middleware("http")
    async def _security_headers_and_request_log(request: Request, call_next) -> Response:
        req_id = secrets.token_hex(6)
        started = time.monotonic()
        response: Response = await call_next(request)
        duration_ms = (time.monotonic() - started) * 1000.0

        path = request.url.path
        logger.info(
            "req_id=%s method=%s path=%s status=%d duration_ms=%.1f",
            req_id,
            request.method,
            path,
            response.status_code,
            duration_ms,
        )

        csp_header = (
            "Content-Security-Policy-Report-Only"
            if cfg.csp_mode == "report-only"
            else "Content-Security-Policy"
        )
        response.headers["X-Request-ID"] = req_id
        response.headers[csp_header] = STRICT_CSP_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"

        if is_https_request(request):
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        if path.startswith("/assets/"):
            response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        elif path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        else:
            response.headers.setdefault("Cache-Control", "no-cache")

        return response

    register_exception_handlers(app)
    app.include_router(router)

    dist_dir = frontend_dist if frontend_dist is not None else (PROJECT_ROOT / "frontend" / "dist")
    index_file = dist_dir / "index.html"
    if dist_dir.is_dir() and index_file.is_file():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def _serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/") or full_path == "api":
                raise ApiError(404, "not_found", "API endpoint not found.")
            if cfg.is_production and full_path.rstrip("/") in {
                "docs",
                "docs/oauth2-redirect",
                "redoc",
                "openapi.json",
            }:
                raise ApiError(404, "not_found", "Endpoint is disabled.")
            candidate = (dist_dir / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and candidate.is_relative_to(dist_dir.resolve())
            ):
                return FileResponse(candidate)
            return FileResponse(index_file)

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    runtime_cfg = app.state.server_config
    uvicorn.run(
        app,
        host=runtime_cfg.host,
        port=runtime_cfg.port,
        proxy_headers=False,
    )

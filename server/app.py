"""FastAPI application factory and local runner entrypoint (Phase R1)."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from server.errors import ApiError, register_exception_handlers
from server.jobs import DEFAULT_JOB_TTL_SECONDS, JobManager
from server.routes import PipelineFactory, router
from src.config import PROJECT_ROOT, Settings

_VITE_DEV_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]


def create_app(
    *,
    settings: Settings | None = None,
    db_path: Path | None = None,
    pipeline_factory: PipelineFactory | None = None,
    job_ttl_seconds: float = DEFAULT_JOB_TTL_SECONDS,
    frontend_dist: Path | None = None,
) -> FastAPI:
    """Create the configured FastAPI application bound to local meeting services."""
    app = FastAPI(
        title="Meeting Summarizer API",
        version="2.0.0-dev",
        docs_url=None,
        redoc_url=None,
    )

    app.state.settings = settings
    app.state.db_path = db_path
    app.state.pipeline_factory = pipeline_factory
    app.state.job_manager = JobManager(ttl_seconds=job_ttl_seconds)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_VITE_DEV_ORIGINS,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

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

    uvicorn.run("server.app:app", host="127.0.0.1", port=8000)

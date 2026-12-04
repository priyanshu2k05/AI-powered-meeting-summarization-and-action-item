"""Consistent JSON error types and FastAPI exception handlers (Phase R1)."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.logger import get_logger

logger = get_logger(__name__)


class ApiError(Exception):
    """Structured HTTP error serialized as `{ "code": ..., "message": ... }`."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


def error_payload(code: str, message: str) -> dict[str, str]:
    """Return the canonical API error payload without internal paths or tracebacks."""
    return {"code": code, "message": message}


def register_exception_handlers(app: FastAPI) -> None:
    """Attach global exception handlers so all errors share one JSON shape."""

    @app.exception_handler(ApiError)
    async def _handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(exc.code, exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = exc.errors()
        first_msg = errors[0].get("msg", "Invalid request input.") if errors else "Invalid request input."
        return JSONResponse(
            status_code=400,
            content=error_payload("invalid_request", f"Invalid request: {first_msg}"),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _handle_http_exception(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "http_error"
        detail = exc.detail if isinstance(exc.detail, str) and exc.detail else "Request could not be completed."
        return JSONResponse(
            status_code=exc.status_code,
            content=error_payload(code, detail),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content=error_payload("internal_error", "An unexpected server error occurred."),
        )

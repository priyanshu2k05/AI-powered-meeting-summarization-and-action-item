"""Server deployment, authentication, rate-limit, and header configuration (Phase D2)."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

from src.config import ENV_PATH
from src.logger import get_logger

logger = get_logger(__name__)

CspMode = Literal["enforce", "report-only"]


def _parse_bool(raw: str | None, *, default: bool = False) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(name: str, raw: str | None, *, default: int, minimum: int = 0) -> int:
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer, got '{raw}'.") from exc
    if value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}.")
    return value


@dataclass(frozen=True)
class ServerConfig:
    """Validated runtime hardening settings for `server/`."""

    app_env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    database_path: Path | None = None
    app_passcode: str = ""
    allow_open_access: bool = False
    session_secret: str = ""
    session_ttl_seconds: int = 8 * 3600
    demo_readonly: bool = False
    daily_job_limit: int = 50
    rate_limit_job_max: int = 10
    rate_limit_job_window_seconds: int = 3600
    rate_limit_login_max_attempts: int = 5
    rate_limit_login_window_seconds: int = 300
    rate_limit_login_lockout_seconds: int = 300
    trusted_proxy_hops: int = 1
    csp_mode: CspMode = "enforce"
    seed_demo: bool = False
    session_secret_generated: bool = False

    @property
    def is_production(self) -> bool:
        return self.app_env in {"production", "prod"}

    @property
    def auth_required(self) -> bool:
        return bool(self.app_passcode)


def load_server_config(*, enforce_startup_guards: bool = True) -> ServerConfig:
    """Load and validate server hardening configuration from environment variables."""
    load_dotenv(dotenv_path=ENV_PATH, override=False)

    app_env = (os.getenv("APP_ENV", "development").strip().lower() or "development")
    is_prod = app_env in {"production", "prod"}

    raw_host = os.getenv("HOST", "").strip()
    host = raw_host or ("0.0.0.0" if is_prod else "127.0.0.1")

    default_port = 10000 if is_prod else 8000
    port = _parse_int("PORT", os.getenv("PORT"), default=default_port, minimum=1)
    if port > 65535:
        raise ValueError(f"PORT must be <= 65535, got {port}.")

    raw_db = os.getenv("DATABASE_PATH", "").strip()
    database_path = Path(raw_db) if raw_db else None

    app_passcode = os.getenv("APP_PASSCODE", "").strip()
    allow_open_access = _parse_bool(os.getenv("ALLOW_OPEN_ACCESS"), default=False)

    if enforce_startup_guards and is_prod and not app_passcode and not allow_open_access:
        raise RuntimeError(
            "APP_PASSCODE must be set when APP_ENV=production "
            "(or set ALLOW_OPEN_ACCESS=true explicitly)."
        )

    raw_secret = os.getenv("SESSION_SECRET", "").strip()
    secret_generated = False
    if not raw_secret:
        raw_secret = secrets.token_urlsafe(32)
        secret_generated = True
        if is_prod:
            logger.warning(
                "SESSION_SECRET is not set; generated an ephemeral session secret for this process."
            )

    csp_raw = os.getenv("CSP_MODE", "enforce").strip().lower() or "enforce"
    if csp_raw not in {"enforce", "report-only"}:
        raise ValueError(f"CSP_MODE must be 'enforce' or 'report-only', got '{csp_raw}'.")
    csp_mode: CspMode = "report-only" if csp_raw == "report-only" else "enforce"

    return ServerConfig(
        app_env=app_env,
        host=host,
        port=port,
        database_path=database_path,
        app_passcode=app_passcode,
        allow_open_access=allow_open_access,
        session_secret=raw_secret,
        session_ttl_seconds=_parse_int(
            "SESSION_TTL_SECONDS", os.getenv("SESSION_TTL_SECONDS"), default=8 * 3600, minimum=60
        ),
        demo_readonly=_parse_bool(os.getenv("DEMO_READONLY"), default=False),
        daily_job_limit=_parse_int(
            "DAILY_JOB_LIMIT", os.getenv("DAILY_JOB_LIMIT"), default=50, minimum=1
        ),
        rate_limit_job_max=_parse_int(
            "RATE_LIMIT_JOB_MAX", os.getenv("RATE_LIMIT_JOB_MAX"), default=10, minimum=1
        ),
        rate_limit_job_window_seconds=_parse_int(
            "RATE_LIMIT_JOB_WINDOW_SECONDS",
            os.getenv("RATE_LIMIT_JOB_WINDOW_SECONDS"),
            default=3600,
            minimum=1,
        ),
        rate_limit_login_max_attempts=_parse_int(
            "LOGIN_MAX_ATTEMPTS",
            os.getenv("LOGIN_MAX_ATTEMPTS") or os.getenv("RATE_LIMIT_LOGIN_MAX_ATTEMPTS"),
            default=5,
            minimum=1,
        ),
        rate_limit_login_window_seconds=_parse_int(
            "LOGIN_WINDOW_SECONDS",
            os.getenv("LOGIN_WINDOW_SECONDS") or os.getenv("RATE_LIMIT_LOGIN_WINDOW_SECONDS"),
            default=300,
            minimum=1,
        ),
        rate_limit_login_lockout_seconds=_parse_int(
            "LOGIN_LOCKOUT_SECONDS",
            os.getenv("LOGIN_LOCKOUT_SECONDS") or os.getenv("RATE_LIMIT_LOGIN_LOCKOUT_SECONDS"),
            default=300,
            minimum=1,
        ),
        trusted_proxy_hops=_parse_int(
            "TRUSTED_PROXY_HOPS", os.getenv("TRUSTED_PROXY_HOPS"), default=1, minimum=0
        ),
        csp_mode=csp_mode,
        seed_demo=_parse_bool(os.getenv("SEED_DEMO"), default=False),
        session_secret_generated=secret_generated,
    )

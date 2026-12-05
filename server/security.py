"""Security helpers: signed cookies, CSRF verification, proxy IP resolution, bounded limiters."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import threading
import time
from collections import OrderedDict, deque
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import Request

from server.errors import ApiError

AUTH_COOKIE_NAME = "mn_session"
_MAX_TRACKED_IPS = 2048

# Strictly verified against built Vite output in frontend/dist (no inline scripts, styles, or CDNs).
STRICT_CSP_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "font-src 'self'; "
    "img-src 'self'; "
    "connect-src 'self'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "object-src 'none'"
)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(raw: str) -> bytes | None:
    try:
        padding = "=" * (-len(raw) % 4)
        return base64.urlsafe_b64decode(raw + padding)
    except Exception:
        return None


def verify_passcode_constant_time(candidate: str, expected: str) -> bool:
    """Compare user-supplied passcode against `APP_PASSCODE` in constant time."""
    if not expected:
        return False
    return hmac.compare_digest(candidate.encode("utf-8"), expected.encode("utf-8"))


def create_session_token(secret: str, *, ttl_seconds: int, now: float | None = None) -> str:
    """Mint an HMAC-SHA256 signed session token with a fixed expiration timestamp."""
    issued_at = int(time.time() if now is None else now)
    payload = {"v": 1, "iat": issued_at, "exp": issued_at + ttl_seconds}
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def verify_session_token(token: str | None, secret: str, *, now: float | None = None) -> bool:
    """Verify HMAC signature and expiry of a session cookie token in constant time."""
    if not token or not secret or "." not in token:
        return False
    parts = token.split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return False
    payload_b64, sig_b64 = parts

    expected_sig = _b64url_encode(
        hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(sig_b64, expected_sig):
        return False

    raw_payload = _b64url_decode(payload_b64)
    if raw_payload is None:
        return False
    try:
        data = json.loads(raw_payload.decode("utf-8"))
    except Exception:
        return False
    if not isinstance(data, dict):
        return False
    exp = data.get("exp")
    if not isinstance(exp, int):
        return False

    current = time.time() if now is None else now
    return current < exp


def is_https_request(request: Request) -> bool:
    """Return True when the incoming request arrived over HTTPS (direct or reverse-proxied)."""
    xfp = request.headers.get("x-forwarded-proto", "")
    if xfp:
        first_proto = xfp.split(",")[0].strip().lower()
        if first_proto == "https":
            return True
    return request.url.scheme.lower() == "https"


def resolve_client_ip(request: Request, *, trusted_proxy_hops: int = 1) -> str:
    """Extract client IP using `X-Forwarded-For` counted from the RIGHT by `trusted_proxy_hops`.

    Never trusts the leftmost XFF entry when proxy hops are trusted, preventing client
    IP spoofing via forged `X-Forwarded-For` headers.
    """
    peer = request.client.host if request.client and request.client.host else "unknown"
    if trusted_proxy_hops <= 0:
        return peer

    xff = request.headers.get("x-forwarded-for", "").strip()
    if not xff:
        return peer

    parts = [part.strip() for part in xff.split(",") if part.strip()]
    if not parts:
        return peer

    if len(parts) >= trusted_proxy_hops:
        return parts[-trusted_proxy_hops]
    return parts[0]


def verify_same_origin_csrf(request: Request) -> None:
    """Enforce Origin/Referer/Host same-origin check on state-changing requests.

    Compares only the host/netloc (never URL scheme), because TLS terminates at
    Render's proxy so browser `Origin` uses `https://` while the app sees `http`.
    """
    if request.method.upper() not in {"POST", "PUT", "DELETE"}:
        return

    app_host = request.headers.get("host", "").strip().lower()
    forwarded_host = request.headers.get("x-forwarded-host", "").split(",")[0].strip().lower()
    allowed_hosts = {h for h in (app_host, forwarded_host) if h}
    if not allowed_hosts:
        raise ApiError(403, "csrf_rejected", "Missing Host header on state-changing request.")

    sec_fetch_site = request.headers.get("sec-fetch-site", "").strip().lower()
    if sec_fetch_site == "cross-site":
        raise ApiError(403, "csrf_rejected", "Cross-site requests are rejected.")

    origin = request.headers.get("origin", "").strip()
    if origin:
        origin_host = urlparse(origin).netloc.lower()
        if not origin_host or origin_host not in allowed_hosts:
            raise ApiError(403, "csrf_rejected", "Request origin does not match application host.")
        return

    referer = request.headers.get("referer", "").strip()
    if referer:
        referer_host = urlparse(referer).netloc.lower()
        if not referer_host or referer_host not in allowed_hosts:
            raise ApiError(403, "csrf_rejected", "Request referer does not match application host.")


class SlidingWindowLimiter:
    """Bounded in-memory per-IP sliding-window rate limiter with LRU eviction."""

    def __init__(
        self,
        *,
        max_events: int,
        window_seconds: float,
        max_tracked_ips: int = _MAX_TRACKED_IPS,
    ) -> None:
        self._max_events = max_events
        self._window_seconds = window_seconds
        self._max_tracked_ips = max_tracked_ips
        self._lock = threading.Lock()
        self._events: OrderedDict[str, deque[float]] = OrderedDict()

    def _evict_if_needed_locked(self, now: float) -> None:
        cutoff = now - self._window_seconds
        empty_keys: list[str] = []
        for ip, dq in self._events.items():
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                empty_keys.append(ip)
        for key in empty_keys:
            self._events.pop(key, None)
        while len(self._events) > self._max_tracked_ips:
            self._events.popitem(last=False)

    def check_and_record(self, ip: str, *, now: float | None = None) -> tuple[bool, int]:
        """Record an event if under cap; return `(allowed, retry_after_seconds)`."""
        current = time.monotonic() if now is None else now
        with self._lock:
            self._evict_if_needed_locked(current)
            if ip not in self._events:
                while len(self._events) >= self._max_tracked_ips:
                    self._events.popitem(last=False)
                dq = deque()
                self._events[ip] = dq
            else:
                self._events.move_to_end(ip)
                dq = self._events[ip]

            if len(dq) >= self._max_events:
                retry_after = max(1, int(self._window_seconds - (current - dq[0])) + 1)
                return False, retry_after

            dq.append(current)
            return True, 0


class LoginThrottle:
    """Bounded per-IP failed-login tracker with temporary lockout."""

    def __init__(
        self,
        *,
        max_failures: int,
        window_seconds: float,
        lockout_seconds: float,
        max_tracked_ips: int = _MAX_TRACKED_IPS,
    ) -> None:
        self._max_failures = max_failures
        self._window_seconds = window_seconds
        self._lockout_seconds = lockout_seconds
        self._max_tracked_ips = max_tracked_ips
        self._lock = threading.Lock()
        self._failures: OrderedDict[str, deque[float]] = OrderedDict()
        self._locked_until: OrderedDict[str, float] = OrderedDict()

    def _prune_locked(self, now: float) -> None:
        expired_locks = [ip for ip, until in self._locked_until.items() if now >= until]
        for ip in expired_locks:
            self._locked_until.pop(ip, None)

        cutoff = now - self._window_seconds
        empty_ips: list[str] = []
        for ip, dq in self._failures.items():
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                empty_ips.append(ip)
        for ip in empty_ips:
            self._failures.pop(ip, None)

        while len(self._failures) > self._max_tracked_ips:
            self._failures.popitem(last=False)
        while len(self._locked_until) > self._max_tracked_ips:
            self._locked_until.popitem(last=False)

    def check_allowed(self, ip: str, *, now: float | None = None) -> None:
        """Raise 429 if IP is currently in a failed-login lockout window."""
        current = time.monotonic() if now is None else now
        with self._lock:
            self._prune_locked(current)
            until = self._locked_until.get(ip)
            if until is not None and current < until:
                retry_after = max(1, int(until - current) + 1)
                raise ApiError(
                    429,
                    "rate_limited",
                    f"Too many failed login attempts. Try again in {retry_after} seconds.",
                )

    def record_failure(self, ip: str, *, now: float | None = None) -> None:
        """Record a failed login and activate lockout if threshold is reached."""
        current = time.monotonic() if now is None else now
        with self._lock:
            self._prune_locked(current)
            if ip not in self._failures:
                while len(self._failures) >= self._max_tracked_ips:
                    self._failures.popitem(last=False)
                dq = deque()
                self._failures[ip] = dq
            else:
                self._failures.move_to_end(ip)
                dq = self._failures[ip]
            dq.append(current)
            if len(dq) >= self._max_failures:
                if ip not in self._locked_until:
                    while len(self._locked_until) >= self._max_tracked_ips:
                        self._locked_until.popitem(last=False)
                self._locked_until[ip] = current + self._lockout_seconds
                self._locked_until.move_to_end(ip)
                dq.clear()

    def record_success(self, ip: str) -> None:
        """Clear prior failures for IP after successful login."""
        with self._lock:
            self._failures.pop(ip, None)
            self._locked_until.pop(ip, None)


class DailyJobCounter:
    """Constant-memory global daily job quota resetting at UTC midnight (and restart)."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._lock = threading.Lock()
        self._utc_date = datetime.now(timezone.utc).date()
        self._count = 0

    def _roll_if_new_day_locked(self, now_utc: datetime | None = None) -> None:
        today = (now_utc or datetime.now(timezone.utc)).date()
        if today != self._utc_date:
            self._utc_date = today
            self._count = 0

    def check_available(self, *, now_utc: datetime | None = None) -> None:
        """Raise 429 if today's global job limit has been reached."""
        with self._lock:
            self._roll_if_new_day_locked(now_utc)
            if self._count >= self._limit:
                raise ApiError(
                    429,
                    "daily_limit_reached",
                    "Daily meeting processing limit reached. Please try again after UTC midnight.",
                )

    def consume_if_available(self, *, now_utc: datetime | None = None) -> None:
        """Atomically verify and increment today's global job count, or raise 429."""
        with self._lock:
            self._roll_if_new_day_locked(now_utc)
            if self._count >= self._limit:
                raise ApiError(
                    429,
                    "daily_limit_reached",
                    "Daily meeting processing limit reached. Please try again after UTC midnight.",
                )
            self._count += 1

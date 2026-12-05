"""Phase D2 security, hardening, auth, rate-limit, header, and CSP tests."""

from __future__ import annotations

import logging
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from server.app import create_app
from server.config import ServerConfig, load_server_config
from server.security import (
    AUTH_COOKIE_NAME,
    STRICT_CSP_POLICY,
    DailyJobCounter,
    LoginThrottle,
    SlidingWindowLimiter,
    create_session_token,
    verify_session_token,
)
from src.config import PROJECT_ROOT, Settings
from src.schemas import (
    ActionItem,
    Decision,
    GroundingStats,
    MeetingAnalysis,
    Transcript,
    TranscriptSegment,
)
from src.storage import list_meetings, save_meeting


def _make_settings(tmp_path: Path, *, api_key: str = "dummy-test-key") -> Settings:
    return Settings(
        gemini_api_key=api_key,
        llm_model="gemini-2.5-flash",
        transcribe_model="gemini-2.5-flash",
        db_path=tmp_path / "meetings.db",
    )


def _seed_meeting(db_path: Path) -> int:
    transcript = Transcript(
        segments=[
            TranscriptSegment(
                start=0.0,
                end=4.0,
                speaker="Priya",
                text="We approved the beta launch for Friday.",
            )
        ],
        source_type="pasted",
        source_name="sync.txt",
    )
    analysis = MeetingAnalysis(
        title="Hardening Check Sync",
        summary="Approved beta launch.",
        key_points=["Beta launch Friday"],
        decisions=[
            Decision(
                text="Approve beta launch for Friday",
                evidence_quote="We approved the beta launch for Friday.",
                grounded=True,
            )
        ],
        action_items=[
            ActionItem(
                task="Publish release notes",
                owner="Priya",
                deadline_text="Friday",
                priority="high",
                evidence_quote="We approved the beta launch for Friday.",
                grounded=True,
                owner_verified=True,
            )
        ],
        open_questions=[],
        next_meeting=None,
        grounding_stats=GroundingStats(
            decisions_grounded=1,
            decisions_ungrounded=0,
            action_items_grounded=1,
            action_items_ungrounded=0,
            owners_verified=1,
            owners_cleared=0,
        ),
    )
    return save_meeting(
        transcript=transcript,
        analysis=analysis,
        llm_model="gemini-2.5-flash",
        transcribe_model="gemini-2.5-flash",
        title="Hardening Check Sync",
        db_path=db_path,
    )


def _poll_until_settled(client: TestClient, job_id: str, headers: dict[str, str] | None = None) -> dict[str, Any]:
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        r = client.get(f"/api/jobs/{job_id}", headers=headers or {})
        assert r.status_code == 200
        body = r.json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError(f"Job {job_id} did not settle in time")


class _StubPipeline:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def process_text(self, *_args: Any, **_kwargs: Any) -> int:
        return _seed_meeting(self.db_path)

    def process_audio(self, *_args: Any, **_kwargs: Any) -> int:
        return _seed_meeting(self.db_path)


def test_startup_guard_and_config_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("APP_PASSCODE", raising=False)
    monkeypatch.delenv("ALLOW_OPEN_ACCESS", raising=False)
    monkeypatch.delenv("SESSION_SECRET", raising=False)

    with pytest.raises(RuntimeError, match="APP_PASSCODE must be set"):
        load_server_config(enforce_startup_guards=True)

    # Explicit open-access override works and generates an ephemeral secret without printing it
    monkeypatch.setenv("ALLOW_OPEN_ACCESS", "true")
    monkeypatch.setenv("PORT", "10042")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "nested" / "app.db"))
    with caplog.at_level(logging.WARNING):
        cfg = load_server_config(enforce_startup_guards=True)

    assert cfg.is_production is True
    assert cfg.host == "0.0.0.0"
    assert cfg.port == 10042
    assert cfg.session_secret_generated is True
    assert len(cfg.session_secret) >= 24
    assert cfg.session_secret not in caplog.text
    assert "generated an ephemeral session secret" in caplog.text

    # Startup creates DB directory, enables WAL, and seeds demo when SEED_DEMO=true
    db_file = tmp_path / "nested" / "app.db"
    cfg_seeded = ServerConfig(
        app_env="production",
        host="0.0.0.0",
        port=10042,
        database_path=db_file,
        app_passcode="secret-pass-1234",
        session_secret="fixed-secret-for-test",
        seed_demo=True,
    )
    app = create_app(settings=_make_settings(tmp_path), server_config=cfg_seeded, db_path=db_file)
    assert db_file.is_file()
    with sqlite3.connect(str(db_file)) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    assert str(mode).lower() == "wal"
    assert len(list_meetings(db_path=db_file)) == 1

    # Re-initializing with SEED_DEMO=true does not duplicate rows
    create_app(settings=_make_settings(tmp_path), server_config=cfg_seeded, db_path=db_file)
    assert len(list_meetings(db_path=db_file)) == 1
    assert app.state.server_config.auth_required is True


def test_unauthenticated_routes_cookie_flags_expiry_and_logout(tmp_path: Path) -> None:
    db_path = tmp_path / "auth.db"
    mid = _seed_meeting(db_path)

    dist_dir = tmp_path / "dist"
    (dist_dir / "assets").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>Public SPA</body></html>", encoding="utf-8")
    (dist_dir / "assets" / "app-abc123.js").write_text("console.log(1);", encoding="utf-8")

    cfg = ServerConfig(
        app_env="production",
        host="0.0.0.0",
        port=10000,
        app_passcode="correct-horse-99",
        session_secret="signing-secret-xyz",
        session_ttl_seconds=28800,
        csp_mode="enforce",
    )
    app = create_app(
        settings=_make_settings(tmp_path),
        server_config=cfg,
        db_path=db_path,
        frontend_dist=dist_dir,
        pipeline_factory=lambda _s, d: _StubPipeline(d),
    )
    client = TestClient(app)

    # Static SPA and 3 allowlisted endpoints succeed without cookie
    assert client.get("/").status_code == 200
    assert client.get("/assets/app-abc123.js").status_code == 200
    assert client.get("/api/health").status_code == 200
    status_anon = client.get("/api/auth/status")
    assert status_anon.status_code == 200
    assert status_anon.json() == {
        "auth_required": True,
        "authenticated": False,
        "demo_readonly": False,
        "deployed_mode": True,
    }
    assert "correct-horse-99" not in status_anon.text
    assert "signing-secret-xyz" not in status_anon.text

    # Every other /api route requires the cookie
    protected_calls = [
        client.post("/api/auth/logout"),
        client.get("/api/meetings"),
        client.get(f"/api/meetings/{mid}"),
        client.delete(f"/api/meetings/{mid}"),
        client.put(f"/api/meetings/{mid}/action-items", json={"items": []}),
        client.get(f"/api/meetings/{mid}/export?format=pdf"),
        client.post("/api/jobs/text", json={"text": "Alice: Hi"}),
        client.post("/api/jobs/audio", files={"file": ("a.wav", b"123", "audio/wav")}),
        client.get("/api/jobs/nonexistent-id"),
    ]
    for resp in protected_calls:
        assert resp.status_code == 401
        assert resp.json()["code"] == "unauthorized"

    # Bad signature or tampered cookie stays rejected
    client.cookies.set(AUTH_COOKIE_NAME, "eyJ2IjoxfQ.invalidsig")
    assert client.get("/api/meetings").status_code == 401
    client.cookies.clear()

    # Wrong passcode rejected cleanly with generic message
    bad_login = client.post("/api/auth/login", json={"passcode": "wrong-pass"})
    assert bad_login.status_code == 401
    assert bad_login.json() == {"code": "invalid_passcode", "message": "Invalid passcode."}

    # Login over proxied HTTPS sets HttpOnly, SameSite=strict, Secure, Max-Age=28800
    https_client = TestClient(app, base_url="https://testserver")
    ok_login = https_client.post(
        "/api/auth/login",
        json={"passcode": "correct-horse-99"},
        headers={"X-Forwarded-Proto": "https"},
    )
    assert ok_login.status_code == 200
    assert ok_login.json()["authenticated"] is True
    set_cookie = ok_login.headers.get("set-cookie", "")
    assert f"{AUTH_COOKIE_NAME}=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=strict" in set_cookie or "samesite=strict" in set_cookie.lower()
    assert "Secure" in set_cookie
    assert "Max-Age=28800" in set_cookie

    # Plain HTTP local login omits Secure so http://127.0.0.1 works in local browsers
    http_login = client.post("/api/auth/login", json={"passcode": "correct-horse-99"})
    assert http_login.status_code == 200
    assert "Secure" not in http_login.headers.get("set-cookie", "")

    # Authenticated requests & export work cleanly with cookie
    assert https_client.get("/api/auth/status").json()["authenticated"] is True
    assert https_client.get("/api/meetings").status_code == 200
    pdf_resp = https_client.get(f"/api/meetings/{mid}/export?format=pdf")
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    # Logout clears cookie and revokes access
    logout_resp = https_client.post("/api/auth/logout")
    assert logout_resp.status_code == 200
    assert https_client.get("/api/meetings").status_code == 401

    # Direct token expiry helper verification
    now = 1_700_000_000.0
    tok = create_session_token("signing-secret-xyz", ttl_seconds=60, now=now)
    assert verify_session_token(tok, "signing-secret-xyz", now=now + 59) is True
    assert verify_session_token(tok, "signing-secret-xyz", now=now + 61) is False
    tampered = tok[:-1] + ("A" if tok[-1] != "A" else "B")
    assert verify_session_token(tampered, "signing-secret-xyz", now=now + 10) is False


def test_csrf_rejection_for_mismatched_origin_referer_and_fetch_site(tmp_path: Path) -> None:
    db_path = tmp_path / "csrf.db"
    mid = _seed_meeting(db_path)
    cfg = ServerConfig(
        app_env="production",
        app_passcode="pass-1234-5678",
        session_secret="csrf-secret",
    )
    app = create_app(
        settings=_make_settings(tmp_path),
        server_config=cfg,
        db_path=db_path,
        pipeline_factory=lambda _s, d: _StubPipeline(d),
    )
    client = TestClient(app)

    assert client.post("/api/auth/login", json={"passcode": "pass-1234-5678"}).status_code == 200

    # Cross-origin Origin rejected on POST, PUT, DELETE
    for method, url, kwargs in [
        ("POST", "/api/jobs/text", {"json": {"text": "Alice: hi"}}),
        ("PUT", f"/api/meetings/{mid}/action-items", {"json": {"items": []}}),
        ("DELETE", f"/api/meetings/{mid}", {}),
    ]:
        resp = client.request(
            method,
            url,
            headers={"Origin": "https://evil.example", "Host": "app.example"},
            **kwargs,
        )
        assert resp.status_code == 403
        assert resp.json()["code"] == "csrf_rejected"

    # Cross-origin Referer & Sec-Fetch-Site rejected
    ref_bad = client.post(
        "/api/jobs/text",
        json={"text": "Alice: hi"},
        headers={"Referer": "https://evil.example/page", "Host": "app.example"},
    )
    assert ref_bad.status_code == 403

    sfs_bad = client.post(
        "/api/jobs/text",
        json={"text": "Alice: hi"},
        headers={"Sec-Fetch-Site": "cross-site", "Host": "app.example"},
    )
    assert sfs_bad.status_code == 403

    # Matching Origin == Host passes CSRF
    same_ok = client.post(
        "/api/jobs/text",
        json={"text": "Alice: same origin"},
        headers={"Origin": "https://app.example", "Host": "app.example"},
    )
    assert same_ok.status_code == 202


def test_rate_limits_spoofed_xff_and_bounded_memory(tmp_path: Path) -> None:
    db_path = tmp_path / "ratelimit.db"
    cfg = ServerConfig(
        app_env="production",
        app_passcode="good-pass-9876",
        session_secret="rl-secret",
        rate_limit_login_max_attempts=3,
        rate_limit_login_window_seconds=60,
        rate_limit_login_lockout_seconds=120,
        rate_limit_job_max=2,
        rate_limit_job_window_seconds=3600,
        trusted_proxy_hops=1,
    )
    app = create_app(
        settings=_make_settings(tmp_path),
        server_config=cfg,
        db_path=db_path,
        pipeline_factory=lambda _s, d: _StubPipeline(d),
    )
    client = TestClient(app)

    # Attacker tries spoofing leftmost X-Forwarded-For values across wrong logins
    for spoof in ("1.1.1.1", "2.2.2.2", "3.3.3.3"):
        r = client.post(
            "/api/auth/login",
            json={"passcode": "wrong"},
            headers={"X-Forwarded-For": f"{spoof}, 203.0.113.50"},
        )
        assert r.status_code == 401

    # 4th login attempt from same rightmost client IP is throttled despite new spoofed leftmost IP
    throttled = client.post(
        "/api/auth/login",
        json={"passcode": "good-pass-9876"},
        headers={"X-Forwarded-For": "4.4.4.4, 203.0.113.50"},
    )
    assert throttled.status_code == 429
    assert throttled.json()["code"] == "rate_limited"

    # Different real client IP logs in cleanly, and job limiter enforces per-IP cap ignoring leftmost XFF
    assert (
        client.post(
            "/api/auth/login",
            json={"passcode": "good-pass-9876"},
            headers={"X-Forwarded-For": "198.51.100.20"},
        ).status_code
        == 200
    )
    for i, spoof in enumerate(("10.0.0.1", "10.0.0.2")):
        j = client.post(
            "/api/jobs/text",
            json={"text": f"Bob: job {i}"},
            headers={"X-Forwarded-For": f"{spoof}, 198.51.100.20"},
        )
        assert j.status_code == 202
        _poll_until_settled(client, j.json()["job_id"])

    blocked_job = client.post(
        "/api/jobs/text",
        json={"text": "Bob: job 3"},
        headers={"X-Forwarded-For": "10.0.0.99, 198.51.100.20"},
    )
    assert blocked_job.status_code == 429
    assert blocked_job.json()["code"] == "rate_limited"

    # Multi-hop XFF verification (TRUSTED_PROXY_HOPS=2 ignores spoofed left AND rightmost LB)
    cfg_2hop = ServerConfig(
        app_env="production",
        app_passcode="good-pass-9876",
        session_secret="rl2-secret",
        rate_limit_job_max=1,
        trusted_proxy_hops=2,
    )
    app_2hop = create_app(
        settings=_make_settings(tmp_path),
        server_config=cfg_2hop,
        db_path=tmp_path / "rl2.db",
        pipeline_factory=lambda _s, d: _StubPipeline(d),
    )
    c2 = TestClient(app_2hop)
    assert c2.post("/api/auth/login", json={"passcode": "good-pass-9876"}).status_code == 200
    assert (
        c2.post(
            "/api/jobs/text",
            json={"text": "Alice: hop1"},
            headers={"X-Forwarded-For": "1.2.3.4, 203.0.113.77, 172.64.0.1"},
        ).status_code
        == 202
    )
    assert (
        c2.post(
            "/api/jobs/text",
            json={"text": "Alice: hop2"},
            headers={"X-Forwarded-For": "9.9.9.9, 203.0.113.77, 172.64.0.9"},
        ).status_code
        == 429
    )

    # Bounded memory LRU eviction check
    limiter = SlidingWindowLimiter(max_events=5, window_seconds=60.0, max_tracked_ips=3)
    for idx in range(10):
        limiter.check_and_record(f"192.0.2.{idx}", now=100.0)
    assert len(limiter._events) <= 3

    throttle = LoginThrottle(max_failures=2, window_seconds=60.0, lockout_seconds=60.0, max_tracked_ips=3)
    for idx in range(10):
        throttle.record_failure(f"192.0.2.{idx}", now=100.0)
    assert len(throttle._failures) <= 3


def test_daily_cap_utc_reset_and_demo_readonly(tmp_path: Path) -> None:
    db_path = tmp_path / "daily.db"
    mid = _seed_meeting(db_path)

    # Daily cap stops at limit
    cfg_cap = ServerConfig(
        app_env="production",
        allow_open_access=True,
        daily_job_limit=2,
        rate_limit_job_max=100,
    )
    app_cap = create_app(
        settings=_make_settings(tmp_path),
        server_config=cfg_cap,
        db_path=db_path,
        pipeline_factory=lambda _s, d: _StubPipeline(d),
    )
    c = TestClient(app_cap)
    for i in range(2):
        r = c.post("/api/jobs/text", json={"text": f"Alice: ok {i}"})
        assert r.status_code == 202
        _poll_until_settled(c, r.json()["job_id"])
    cap_hit = c.post("/api/jobs/text", json={"text": "Alice: over daily cap"})
    assert cap_hit.status_code == 429
    assert cap_hit.json()["code"] == "daily_limit_reached"

    # UTC midnight rollover resets counter cleanly
    counter = DailyJobCounter(limit=1)
    day1 = datetime(2026, 12, 5, 23, 59, tzinfo=timezone.utc)
    day2 = day1 + timedelta(minutes=2)
    counter.consume_if_available(now_utc=day1)
    with pytest.raises(Exception):
        counter.consume_if_available(now_utc=day1)
    counter.consume_if_available(now_utc=day2)

    # DEMO_READONLY blocks writes but allows read & export
    cfg_ro = ServerConfig(
        app_env="production",
        app_passcode="demo-pass-1234",
        session_secret="ro-secret",
        demo_readonly=True,
    )
    app_ro = create_app(
        settings=_make_settings(tmp_path),
        server_config=cfg_ro,
        db_path=db_path,
        pipeline_factory=lambda _s, d: _StubPipeline(d),
    )
    c_ro = TestClient(app_ro)
    login_r = c_ro.post("/api/auth/login", json={"passcode": "demo-pass-1234"})
    assert login_r.status_code == 200
    assert login_r.json()["demo_readonly"] is True
    assert c_ro.get("/api/meetings").status_code == 200
    assert c_ro.get(f"/api/meetings/{mid}/export?format=md").status_code == 200

    for method, url, kwargs in [
        ("POST", "/api/jobs/text", {"json": {"text": "blocked"}}),
        ("POST", "/api/jobs/audio", {"files": {"file": ("a.wav", b"123", "audio/wav")}}),
        ("PUT", f"/api/meetings/{mid}/action-items", {"json": {"items": []}}),
        ("DELETE", f"/api/meetings/{mid}", {}),
    ]:
        res = c_ro.request(method, url, **kwargs)
        assert res.status_code == 403
        assert res.json()["code"] == "demo_readonly"


def test_production_headers_disabled_docs_no_cors_and_safe_logging(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    db_path = tmp_path / "hdr.db"
    dist_dir = tmp_path / "dist"
    (dist_dir / "assets").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>App</body></html>", encoding="utf-8")
    (dist_dir / "assets" / "app.js").write_text("console.log(1);", encoding="utf-8")

    cfg = ServerConfig(
        app_env="production",
        app_passcode="secret-pass-4321",
        session_secret="hdr-secret",
        csp_mode="enforce",
    )
    app = create_app(
        settings=_make_settings(tmp_path, api_key="AIzaDummySecretValueForLogCheck"),
        server_config=cfg,
        db_path=db_path,
        frontend_dist=dist_dir,
        pipeline_factory=lambda _s, d: _StubPipeline(d),
    )
    client = TestClient(app)

    # /docs, /redoc, /openapi.json disabled in production
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404

    # Security headers present on HTML & API; no wildcard CORS; HSTS only over HTTPS
    html_resp = client.get("/", headers={"Origin": "http://127.0.0.1:5173"})
    assert html_resp.status_code == 200
    assert "access-control-allow-origin" not in html_resp.headers
    assert html_resp.headers.get("content-security-policy") == STRICT_CSP_POLICY
    assert html_resp.headers.get("x-content-type-options") == "nosniff"
    assert html_resp.headers.get("referrer-policy") == "no-referrer"
    assert html_resp.headers.get("x-frame-options") == "DENY"
    assert "strict-transport-security" not in html_resp.headers
    assert html_resp.headers.get("cache-control") == "no-cache"

    asset_https = client.get("/assets/app.js", headers={"X-Forwarded-Proto": "https"})
    assert asset_https.status_code == 200
    assert asset_https.headers.get("strict-transport-security") == "max-age=31536000; includeSubDomains"
    assert asset_https.headers.get("cache-control") == "public, max-age=31536000, immutable"

    # Report-only mode header swap works
    cfg_ro = ServerConfig(
        app_env="production",
        allow_open_access=True,
        csp_mode="report-only",
    )
    ro_resp = TestClient(
        create_app(settings=_make_settings(tmp_path), server_config=cfg_ro, db_path=db_path)
    ).get("/api/health")
    assert "content-security-policy-report-only" in ro_resp.headers
    assert "content-security-policy" not in ro_resp.headers

    # Request ID + zero secret/transcript leakage in logs
    with caplog.at_level(logging.INFO):
        r_login = client.post("/api/auth/login", json={"passcode": "secret-pass-4321"})
        assert r_login.status_code == 200
        assert r_login.headers.get("x-request-id")
        r_job = client.post(
            "/api/jobs/text",
            json={"text": "CONFIDENTIAL_TRANSCRIPT_MARKER_XYZ"},
        )
        assert r_job.status_code == 202

    assert "req_id=" in caplog.text
    assert "secret-pass-4321" not in caplog.text
    assert "hdr-secret" not in caplog.text
    assert "AIzaDummySecretValueForLogCheck" not in caplog.text
    assert "CONFIDENTIAL_TRANSCRIPT_MARKER_XYZ" not in caplog.text
    time.sleep(0.05)


def test_built_frontend_dist_is_compatible_with_strict_csp() -> None:
    dist_dir = PROJECT_ROOT / "frontend" / "dist"
    index_path = dist_dir / "index.html"
    assert index_path.is_file(), "Run `npm.cmd run build` in frontend/ before verifying CSP compatibility."

    html = index_path.read_text(encoding="utf-8")
    inline_scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html, re.IGNORECASE)
    inline_styles = re.findall(r"<style\b|\sstyle=", html, re.IGNORECASE)
    external_html_urls = re.findall(r"""(?:src|href)=["']https?://""", html, re.IGNORECASE)

    assert inline_scripts == [], f"Inline scripts would be blocked by `{STRICT_CSP_POLICY}`: {inline_scripts}"
    assert inline_styles == [], f"Inline styles in HTML would be blocked by `{STRICT_CSP_POLICY}`: {inline_styles}"
    assert external_html_urls == [], f"External asset URLs found in index.html: {external_html_urls}"

    css_files = list((dist_dir / "assets").glob("*.css"))
    assert len(css_files) >= 1
    for css_file in css_files:
        css_text = css_file.read_text(encoding="utf-8")
        css_urls = re.findall(r"url\(([^)]+)\)", css_text, re.IGNORECASE)
        for url in css_urls:
            cleaned = url.strip().strip("'\"")
            assert not cleaned.lower().startswith("data:"), f"data: URL blocked by CSP in {css_file.name}: {cleaned}"
            assert not cleaned.lower().startswith(("http://", "https://")), f"External URL blocked by CSP: {cleaned}"


def test_render_proxy_https_csrf_cookie_and_hsts(tmp_path: Path) -> None:
    """Behind Render's HTTPS proxy, browser sends https Origin/X-Forwarded-Proto while app sees http."""
    db_path = tmp_path / "proxy.db"
    cfg = ServerConfig(
        app_env="production",
        app_passcode="proxy-pass-9876",
        session_secret="proxy-secret",
        trusted_proxy_hops=1,
    )
    app = create_app(
        settings=_make_settings(tmp_path),
        server_config=cfg,
        db_path=db_path,
        pipeline_factory=lambda _s, d: _StubPipeline(d),
    )
    client = TestClient(app, base_url="http://example.onrender.com")

    # Proxied HTTPS login: Origin scheme is https while Uvicorn sees http -> compares host only -> PASS
    ok_login = client.post(
        "/api/auth/login",
        json={"passcode": "proxy-pass-9876"},
        headers={
            "Host": "example.onrender.com",
            "Origin": "https://example.onrender.com",
            "X-Forwarded-Proto": "https",
        },
    )
    assert ok_login.status_code == 200
    set_cookie = ok_login.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie
    assert "Secure" in set_cookie
    assert ok_login.headers.get("strict-transport-security") == "max-age=31536000; includeSubDomains"
    # Render terminates TLS at its edge proxy and forwards Cookie over plain HTTP to uvicorn.
    proxied_cookie = f"{AUTH_COOKIE_NAME}={ok_login.cookies[AUTH_COOKIE_NAME]}"

    # Proxied HTTPS POST with matching host passes CSRF even across scheme mismatch
    ok_post = client.post(
        "/api/jobs/text",
        json={"text": "Alice: Proxied submission works."},
        headers={
            "Host": "example.onrender.com",
            "Origin": "https://example.onrender.com",
            "X-Forwarded-Proto": "https",
            "Cookie": proxied_cookie,
        },
    )
    assert ok_post.status_code == 202

    # Plain HTTP (no X-Forwarded-Proto: https) omits Secure flag and HSTS
    http_client = TestClient(app, base_url="http://127.0.0.1:8000")
    http_login = http_client.post("/api/auth/login", json={"passcode": "proxy-pass-9876"})
    assert http_login.status_code == 200
    assert "Secure" not in http_login.headers.get("set-cookie", "")
    assert "strict-transport-security" not in http_login.headers

    # Mismatched Origin host rejected with 403 csrf_rejected even over X-Forwarded-Proto: https
    bad_origin = client.post(
        "/api/jobs/text",
        json={"text": "Alice: evil"},
        headers={
            "Host": "example.onrender.com",
            "Origin": "https://evil.onrender.com",
            "X-Forwarded-Proto": "https",
            "Cookie": proxied_cookie,
        },
    )
    assert bad_origin.status_code == 403
    assert bad_origin.json()["code"] == "csrf_rejected"

    # Mismatched Referer host rejected; matching Referer host accepted
    bad_ref = client.post(
        "/api/jobs/text",
        json={"text": "Alice: evil ref"},
        headers={
            "Host": "example.onrender.com",
            "Referer": "https://attacker.example/form",
            "X-Forwarded-Proto": "https",
            "Cookie": proxied_cookie,
        },
    )
    assert bad_ref.status_code == 403
    good_ref = client.post(
        "/api/jobs/text",
        json={"text": "Alice: good ref"},
        headers={
            "Host": "example.onrender.com",
            "Referer": "https://example.onrender.com/meetings/1",
            "X-Forwarded-Proto": "https",
            "Cookie": proxied_cookie,
        },
    )
    assert good_ref.status_code == 202


def test_uvicorn_no_proxy_headers_preserves_security_xff(tmp_path: Path) -> None:
    """Uvicorn ProxyHeadersMiddleware must stay disabled so security.py resolves XFF hops."""
    import uvicorn
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    cfg = ServerConfig(app_env="production", allow_open_access=True, trusted_proxy_hops=1)
    app = create_app(settings=_make_settings(tmp_path), server_config=cfg, db_path=tmp_path / "xff.db")

    uvi_cfg = uvicorn.Config(app, host="127.0.0.1", port=0, proxy_headers=False)
    built = uvi_cfg.build_middleware_stack() if hasattr(uvi_cfg, "build_middleware_stack") else None
    assert not isinstance(built, ProxyHeadersMiddleware)
    app_py_text = (PROJECT_ROOT / "server" / "app.py").read_text(encoding="utf-8")
    assert "proxy_headers=False" in app_py_text

    # Confirm security.py takes the client IP TRUSTED_PROXY_HOPS from the right, not leftmost spoof
    from server.security import resolve_client_ip
    from starlette.requests import Request

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/api/health",
        "headers": [(b"x-forwarded-for", b"1.1.1.1, 203.0.113.9, 10.0.0.2")],
        "client": ("127.0.0.1", 12345),
    }
    assert resolve_client_ip(Request(scope), trusted_proxy_hops=1) == "10.0.0.2"
    assert resolve_client_ip(Request(scope), trusted_proxy_hops=2) == "203.0.113.9"


def test_login_lockout_defaults_env_reset_and_ip_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify exact LOGIN_* defaults (5 attempts / 300s / 300s), env overrides, reset, and per-IP buckets."""
    for var in (
        "LOGIN_MAX_ATTEMPTS",
        "LOGIN_WINDOW_SECONDS",
        "LOGIN_LOCKOUT_SECONDS",
        "RATE_LIMIT_LOGIN_MAX_ATTEMPTS",
        "RATE_LIMIT_LOGIN_WINDOW_SECONDS",
        "RATE_LIMIT_LOGIN_LOCKOUT_SECONDS",
    ):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("APP_ENV", "development")

    default_cfg = load_server_config()
    assert default_cfg.rate_limit_login_max_attempts == 5
    assert default_cfg.rate_limit_login_window_seconds == 300
    assert default_cfg.rate_limit_login_lockout_seconds == 300

    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "7")
    monkeypatch.setenv("LOGIN_WINDOW_SECONDS", "120")
    monkeypatch.setenv("LOGIN_LOCKOUT_SECONDS", "600")
    custom_cfg = load_server_config()
    assert custom_cfg.rate_limit_login_max_attempts == 7
    assert custom_cfg.rate_limit_login_window_seconds == 120
    assert custom_cfg.rate_limit_login_lockout_seconds == 600

    # End-to-end lockout isolation across client IPs and counter reset on success
    db_path = tmp_path / "lockout.db"
    cfg = ServerConfig(
        app_env="production",
        app_passcode="right-pass-5555",
        session_secret="lockout-secret",
        trusted_proxy_hops=1,
    )
    app = create_app(settings=_make_settings(tmp_path), server_config=cfg, db_path=db_path)
    client = TestClient(app)

    # IP-A fails 5 times -> locked out on 6th attempt
    for _ in range(5):
        r = client.post(
            "/api/auth/login",
            json={"passcode": "wrong"},
            headers={"X-Forwarded-For": "198.51.100.10"},
        )
        assert r.status_code == 401
    locked = client.post(
        "/api/auth/login",
        json={"passcode": "right-pass-5555"},
        headers={"X-Forwarded-For": "198.51.100.10"},
    )
    assert locked.status_code == 429
    assert locked.json()["code"] == "rate_limited"

    # IP-B is unaffected and succeeds immediately
    ip_b = client.post(
        "/api/auth/login",
        json={"passcode": "right-pass-5555"},
        headers={"X-Forwarded-For": "198.51.100.20"},
    )
    assert ip_b.status_code == 200

    # Shared-bucket check: if TRUSTED_PROXY_HOPS=1 behind a 2-hop proxy tail ("..., 10.0.0.1"),
    # all users trailing that same internal proxy hop share the "10.0.0.1" bucket (calibrated in D5).
    for _ in range(5):
        assert (
            client.post(
                "/api/auth/login",
                json={"passcode": "wrong"},
                headers={"X-Forwarded-For": "198.51.100.40, 10.0.0.1"},
            ).status_code
            == 401
        )
    shared_bucket = client.post(
        "/api/auth/login",
        json={"passcode": "right-pass-5555"},
        headers={"X-Forwarded-For": "198.51.100.41, 10.0.0.1"},
    )
    assert shared_bucket.status_code == 429

    # IP-C fails 4 times, succeeds once (resets counter), then fails 4 more times without lockout
    for _ in range(4):
        assert (
            client.post(
                "/api/auth/login",
                json={"passcode": "wrong"},
                headers={"X-Forwarded-For": "198.51.100.30"},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/auth/login",
            json={"passcode": "right-pass-5555"},
            headers={"X-Forwarded-For": "198.51.100.30"},
        ).status_code
        == 200
    )
    for _ in range(4):
        assert (
            client.post(
                "/api/auth/login",
                json={"passcode": "wrong"},
                headers={"X-Forwarded-For": "198.51.100.30"},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/auth/login",
            json={"passcode": "right-pass-5555"},
            headers={"X-Forwarded-For": "198.51.100.30"},
        ).status_code
        == 200
    )

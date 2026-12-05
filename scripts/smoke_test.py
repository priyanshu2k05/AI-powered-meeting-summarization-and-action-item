"""End-to-end HTTP smoke test for local production rehearsals and live Render URLs.

Usage:
    SMOKE_PASSCODE=... python scripts/smoke_test.py --base-url https://your-app.onrender.com
    SMOKE_PASSCODE=... BASE_URL=http://127.0.0.1:10000 python scripts/smoke_test.py

Environment variables:
    BASE_URL         Target service origin (default: http://127.0.0.1:8000)
    SMOKE_PASSCODE   Application passcode when authentication is enabled (never printed)
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import http.cookiejar
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOG_PATH = PROJECT_ROOT / "data" / "api_calls.log"
BUDGET_MAX_CALLS = 150


def _append_api_call_log(log_path: Path, note: str) -> int:
    """Record one live Gemini API call in data/api_calls.log (gitignored) and return total."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    existing = 0
    if log_path.is_file():
        existing = len([ln for ln in log_path.read_text(encoding="utf-8").splitlines() if ln.strip()])
    total = existing + 1
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(f"{stamp} | call={total}/{BUDGET_MAX_CALLS} | {note}\n")
    return total


class _HttpSession:
    """Thin stdlib HTTP client retaining session cookies and exposing raw headers."""

    def __init__(self, base_url: str, *, use_cookies: bool = True) -> None:
        self.base_url = base_url.rstrip("/")
        self.parsed = urllib.parse.urlsplit(self.base_url)
        self.origin = f"{self.parsed.scheme}://{self.parsed.netloc}"
        handlers: list[urllib.request.BaseHandler] = []
        self.cookie_jar: http.cookiejar.CookieJar | None = None
        if use_cookies:
            self.cookie_jar = http.cookiejar.CookieJar()
            handlers.append(urllib.request.HTTPCookieProcessor(self.cookie_jar))
        self.opener = urllib.request.build_opener(*handlers)

    def request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, object] | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict[str, str], list[str], bytes]:
        url = f"{self.base_url}{path}"
        hdrs = dict(headers or {})
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        if method.upper() in {"POST", "PUT", "DELETE"}:
            hdrs.setdefault("Origin", self.origin)
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method.upper())
        try:
            with self.opener.open(req, timeout=timeout) as resp:
                hdr_map = {k.lower(): v for k, v in resp.headers.items()}
                set_cookies = resp.headers.get_all("Set-Cookie") or []
                return resp.status, hdr_map, set_cookies, resp.read()
        except urllib.error.HTTPError as err:
            hdr_map = {k.lower(): v for k, v in err.headers.items()}
            set_cookies = err.headers.get_all("Set-Cookie") or []
            return err.code, hdr_map, set_cookies, err.read()


def _parse_json(payload: bytes) -> dict[str, object]:
    return json.loads(payload.decode("utf-8"))


def run_smoke(
    *,
    base_url: str,
    skip_live_job: bool = False,
    log_api_call: bool = True,
    api_log_path: Path = DEFAULT_LOG_PATH,
    poll_timeout_seconds: float = 90.0,
) -> int:
    session = _HttpSession(base_url, use_cookies=True)
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}: {detail}")

    # 1. Health endpoint + production security headers
    status_h, hdr_h, _, body_h = session.request("GET", "/api/health")
    health = _parse_json(body_h) if status_h == 200 else {}
    check(
        "Health endpoint",
        status_h == 200 and bool(health.get("ok")),
        f"status={status_h}, api_key_configured={health.get('api_key_configured')}, version={health.get('version')}",
    )

    # 2. Root SPA HTML, CSP / headers, no wildcard CORS, /docs disabled in production
    status_root, hdr_root, _, body_root = session.request(
        "GET", "/", headers={"Origin": "https://evil.example"}
    )
    root_text = body_root.decode("utf-8", errors="replace")
    status_docs, _, _, _ = session.request("GET", "/docs")
    status_openapi, _, _, _ = session.request("GET", "/openapi.json")
    csp_present = "content-security-policy" in hdr_root or "content-security-policy-report-only" in hdr_root
    check(
        "SPA root, security headers & disabled /docs",
        status_root == 200
        and "<div id=\"root\"" in root_text
        and csp_present
        and hdr_root.get("x-content-type-options") == "nosniff"
        and hdr_root.get("referrer-policy") == "no-referrer"
        and hdr_root.get("x-frame-options") == "DENY"
        and "access-control-allow-origin" not in hdr_root
        and status_docs == 404
        and status_openapi == 404,
        f"root={status_root}, docs={status_docs}, openapi={status_openapi}, csp={csp_present}",
    )

    # 3. Auth status + unauthenticated guard check
    status_auth, _, _, body_auth = session.request("GET", "/api/auth/status")
    auth_info = _parse_json(body_auth) if status_auth == 200 else {}
    auth_required = bool(auth_info.get("auth_required"))
    demo_readonly = bool(auth_info.get("demo_readonly"))

    status_unauth, _, _, _ = session.request("GET", "/api/meetings")
    if auth_required:
        check(
            "Unauthenticated /api/meetings blocked (401)",
            status_unauth == 401,
            f"status={status_unauth}, deployed_mode={auth_info.get('deployed_mode')}",
        )
    else:
        check(
            "Auth status reachable (open access mode)",
            status_auth == 200 and status_unauth == 200,
            f"auth_status={status_auth}, meetings={status_unauth}",
        )

    # 4. Login via cookie jar if auth_required (passcode never logged)
    if auth_required:
        passcode = os.getenv("SMOKE_PASSCODE", "")
        if not passcode:
            check("SMOKE_PASSCODE present for login", False, "SMOKE_PASSCODE env var is empty")
            return 1
        status_login, hdr_login, set_cookies, _ = session.request(
            "POST",
            "/api/auth/login",
            json_body={"passcode": passcode},
        )
        cookie_line = "; ".join(set_cookies)
        check(
            "Cookie login succeeds with HttpOnly & SameSite=Strict",
            status_login == 200 and "HttpOnly" in cookie_line and "samesite=strict" in cookie_line.lower(),
            f"status={status_login}, cookies_stored={len(session.cookie_jar or [])}",
        )

        # When testing plain HTTP origin, also simulate Render HTTPS proxy headers in a stateless request
        if session.parsed.scheme == "http":
            stateless = _HttpSession(base_url, use_cookies=False)
            px_status, px_hdrs, px_cookies, _ = stateless.request(
                "POST",
                "/api/auth/login",
                json_body={"passcode": passcode},
                headers={
                    "Host": "smoke-proxy.onrender.com",
                    "Origin": "https://smoke-proxy.onrender.com",
                    "X-Forwarded-Proto": "https",
                    "X-Forwarded-For": "198.51.100.77",
                },
            )
            px_cookie_text = "; ".join(px_cookies)
            check(
                "Simulated HTTPS proxy host-only CSRF, Secure cookie & HSTS",
                px_status == 200
                and "Secure" in px_cookie_text
                and px_hdrs.get("strict-transport-security") == "max-age=31536000; includeSubDomains",
                f"status={px_status}, hsts={'strict-transport-security' in px_hdrs}, secure={'Secure' in px_cookie_text}",
            )

    # 5. CSRF mismatch rejection check
    status_csrf, _, _, body_csrf = session.request(
        "POST",
        "/api/jobs/text",
        json_body={"text": "Alice: evil cross-site attempt"},
        headers={"Origin": "https://evil.example"},
    )
    check(
        "Cross-origin POST rejected by CSRF check (403)",
        status_csrf == 403 and "csrf_rejected" in body_csrf.decode("utf-8", errors="ignore"),
        f"status={status_csrf}",
    )

    # 6. List seeded / stored meetings + test export on any existing meeting
    status_list, _, _, body_list = session.request("GET", "/api/meetings")
    meetings = json.loads(body_list.decode("utf-8")) if status_list == 200 else []
    check(
        "List meetings succeeds",
        status_list == 200 and isinstance(meetings, list),
        f"status={status_list}, count={len(meetings) if isinstance(meetings, list) else 'err'}",
    )

    if isinstance(meetings, list) and meetings:
        sample_id = meetings[0]["id"]
        s_det0, _, _, b_det0 = session.request("GET", f"/api/meetings/{sample_id}")
        det0 = _parse_json(b_det0) if s_det0 == 200 else {}
        det0_analysis = det0.get("analysis") if isinstance(det0.get("analysis"), dict) else {}
        det0_items = det0_analysis.get("action_items") if isinstance(det0_analysis.get("action_items"), list) else []
        check(
            "Seeded/existing meeting detail returns analysis & action items",
            s_det0 == 200 and len(det0_items) >= 1,
            f"meeting_id={sample_id}, status={s_det0}, action_items={len(det0_items)}",
        )
        s_md, _, _, b_md = session.request("GET", f"/api/meetings/{sample_id}/export?format=md")
        s_pdf, _, _, b_pdf = session.request("GET", f"/api/meetings/{sample_id}/export?format=pdf")
        check(
            "Seeded/existing meeting MD & PDF export",
            s_md == 200 and len(b_md) > 20 and s_pdf == 200 and b_pdf.startswith(b"%PDF"),
            f"meeting_id={sample_id}, md={s_md} ({len(b_md)}B), pdf={s_pdf} ({len(b_pdf)}B)",
        )

    # 7. Optional live text job + poll + detail/evidence + action-item edit + cleanup delete
    if skip_live_job or demo_readonly or not health.get("api_key_configured"):
        reason = (
            "skip_live_job flag"
            if skip_live_job
            else "demo_readonly=true" if demo_readonly else "api_key_configured=false"
        )
        print(f"[SKIP] Live text summarization job skipped ({reason}; 0 Gemini calls).")
    else:
        transcript_text = (
            "Priya: Let's finalize the Render deployment checklist by Friday afternoon.\n"
            "Rahul: I'll verify the production smoke test script and check the health endpoint today.\n"
            "Priya: Agreed, we will launch the public demo once the smoke test passes."
        )
        status_job, _, _, body_job = session.request(
            "POST",
            "/api/jobs/text",
            json_body={"text": transcript_text, "source_name": "smoke_test_note"},
        )
        created = _parse_json(body_job) if status_job == 202 else {}
        job_id = str(created.get("job_id") or "")
        check("Submit live text job (202)", status_job == 202 and bool(job_id), f"status={status_job}, job_id={job_id}")
        if log_api_call and status_job == 202:
            total = _append_api_call_log(api_log_path, f"scripts/smoke_test.py POST /api/jobs/text ({session.origin})")
            print(f"[INFO] Logged live Gemini call #{total}/{BUDGET_MAX_CALLS} -> {api_log_path}")

        meeting_id: int | None = None
        if job_id:
            deadline = time.monotonic() + poll_timeout_seconds
            final_job: dict[str, object] = {}
            while time.monotonic() < deadline:
                sj, _, _, bj = session.request("GET", f"/api/jobs/{job_id}")
                final_job = _parse_json(bj) if sj == 200 else {}
                st = final_job.get("status")
                if st == "done":
                    meeting_id = int(final_job["meeting_id"])  # type: ignore[arg-type]
                    break
                if st == "failed":
                    break
                time.sleep(1.5)
            check(
                "Poll live text job until done",
                meeting_id is not None,
                f"status={final_job.get('status')}, meeting_id={meeting_id}, error={final_job.get('error')}",
            )

        if meeting_id is not None:
            s_det, _, _, b_det = session.request("GET", f"/api/meetings/{meeting_id}")
            detail = _parse_json(b_det) if s_det == 200 else {}
            analysis = detail.get("analysis") if isinstance(detail.get("analysis"), dict) else {}
            items = analysis.get("action_items") if isinstance(analysis.get("action_items"), list) else []
            has_span = any(isinstance(it, dict) and it.get("evidence_span") is not None for it in items)
            check(
                "Meeting detail returns action items & evidence_span",
                s_det == 200 and len(items) >= 1 and has_span,
                f"status={s_det}, action_items={len(items)}, has_evidence_span={has_span}",
            )

            if items:
                updated_items = []
                for idx, item in enumerate(items):
                    updated_items.append(
                        {
                            "source_index": idx,
                            "task": f"{item['task']} [smoke-checked]" if idx == 0 else item["task"],
                            "owner": item.get("owner"),
                            "deadline_text": item.get("deadline_text"),
                            "priority": item.get("priority", "not_stated"),
                        }
                    )
                s_put, _, _, _ = session.request(
                    "PUT",
                    f"/api/meetings/{meeting_id}/action-items",
                    json_body={"items": updated_items},
                )
                check("Action-item edit persists (PUT)", s_put == 200, f"status={s_put}")

            s_exp_pdf, _, _, b_exp_pdf = session.request("GET", f"/api/meetings/{meeting_id}/export?format=pdf")
            check(
                "Smoke meeting PDF export succeeds",
                s_exp_pdf == 200 and b_exp_pdf.startswith(b"%PDF"),
                f"status={s_exp_pdf}, bytes={len(b_exp_pdf)}",
            )

            s_del, _, _, _ = session.request("DELETE", f"/api/meetings/{meeting_id}")
            check("Cleanup delete smoke meeting", s_del == 200, f"status={s_del}, meeting_id={meeting_id}")

    # 8. Logout clears session cookie
    if auth_required:
        s_out, _, _, _ = session.request("POST", "/api/auth/logout")
        s_after, _, _, _ = session.request("GET", "/api/meetings")
        check(
            "Logout clears session & blocks subsequent /api/meetings",
            s_out == 200 and s_after == 401,
            f"logout={s_out}, after_meetings={s_after}",
        )

    passed = sum(1 for _, ok, _ in checks if ok)
    total = len(checks)
    print(f"SMOKE SUMMARY: {passed}/{total} PASSED")
    return 0 if passed == total else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke test for React + FastAPI Meeting Summarizer deployment.")
    parser.add_argument(
        "--base-url",
        default=os.getenv("BASE_URL", "http://127.0.0.1:8000"),
        help="Target service URL (defaults to BASE_URL env var or http://127.0.0.1:8000).",
    )
    parser.add_argument(
        "--skip-live-job",
        action="store_true",
        help="Skip live Gemini text summarization job (uses 0 Gemini calls).",
    )
    parser.add_argument(
        "--no-api-log",
        action="store_true",
        help="Do not append to data/api_calls.log when running a live job.",
    )
    args = parser.parse_args()
    return run_smoke(
        base_url=args.base_url,
        skip_live_job=args.skip_live_job,
        log_api_call=not args.no_api_log,
    )


if __name__ == "__main__":
    raise SystemExit(main())

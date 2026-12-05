# Backend API Specification (Phase R0)

- **Server:** FastAPI + Uvicorn (`server/app.py`), wrapping existing `src/pipeline.py`, `src/storage.py`, `src/exporter.py`, and `src/summarizer.py` without altering core logic in `src/`.
- **Binding & Security Model (Updated in Phase D2):**
  - Binds to `127.0.0.1:8000` in development and `0.0.0.0:${PORT:-10000}` (`--workers 1`) when `APP_ENV=production`.
  - **Fail-closed startup guard:** In `APP_ENV=production`, startup refuses to boot without `APP_PASSCODE` (recommended >= 12 random characters) unless `ALLOW_OPEN_ACCESS=true` is explicitly set. If `SESSION_SECRET` is omitted, an ephemeral process secret is generated without printing it.
  - **Cookie Auth & Allowlist:** Only `GET /api/health`, `GET /api/auth/status`, and `POST /api/auth/login` (plus static SPA `/`, `/assets/*`) are unauthenticated. All other `/api/*` endpoints require a valid HMAC-SHA256 signed `HttpOnly`, `SameSite=Strict` (`Secure` over HTTPS), 8-hour cookie (`mn_session`). State-changing `POST`/`PUT`/`DELETE` requests enforce same-origin CSRF checks (`Origin`/`Referer`/`Host` and `Sec-Fetch-Site`).
  - **Rate Limiting & Quotas (Bounded Memory):** `POST /api/auth/login` enforces per-IP failed-attempt lockout; `POST /api/jobs/*` enforces per-IP sliding-window limits and a global `DAILY_JOB_LIMIT` (`429`, resetting at **UTC midnight and on restart**). Client IPs count `TRUSTED_PROXY_HOPS` (default `1`) from the right of `X-Forwarded-For` (never trusting leftmost spoofed headers). `DEMO_READONLY=true` blocks writes (`403`) while allowing reads and exports.
  - Serves the built React bundle (`frontend/dist`) on the same origin in production. Cross-origin CORS (`127.0.0.1:5173`, `localhost:5173`) is disabled in production; `/docs`, `/redoc`, `/openapi.json` return `404` in production.
  - `GEMINI_API_KEY`, `APP_PASSCODE`, `SESSION_SECRET`, and transcript prose are never returned in responses, logs, or frontend bundles. Every response includes `X-Request-ID`, strict `CSP` (`CSP_MODE=enforce|report-only`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, and HTTPS-only `HSTS`.

---

## Authentication Endpoints (Phase D2)

- **`GET /api/auth/status`** (unauthenticated) -> `{ "auth_required": bool, "authenticated": bool, "demo_readonly": bool, "deployed_mode": bool }` (never reveals secrets).
- **`POST /api/auth/login`** (unauthenticated, rate-limited per IP, CSRF-checked) -> accepts `{ "passcode": "..." }`, checks in constant time (`hmac.compare_digest`), sets `HttpOnly` `mn_session` cookie on `200`, or returns generic `401 invalid_passcode` / `429 rate_limited`.
- **`POST /api/auth/logout`** (authenticated, CSRF-checked) -> clears `mn_session` cookie.

---

## Endpoints

### 1. Health Check
- **`GET /api/health`**
- **Response `200 OK`:**
  ```json
  {
    "ok": true,
    "api_key_configured": true,
    "max_audio_mb": 15,
    "version": "2.0.0-dev"
  }
  ```

### 2. Start Audio Transcription + Analysis Job
- **`POST /api/jobs/audio`** (`multipart/form-data`, field `file`)
- **Validation & Security:**
  - Enforces single active job lock (API quota protection); returns `409 Conflict` (`code: "job_in_progress"`) if a job is currently `queued` or `running`.
  - Validates extension whitelist (`SUPPORTED_AUDIO_MIME_TYPES`).
  - Streams upload chunks to a private `tempfile.TemporaryDirectory` while counting bytes; aborts immediately with `413 Payload Too Large` (`code: "file_too_large"`) if bytes exceed `15 * 1024 * 1024` (never trusts `Content-Length` header).
  - Rejects empty (`0` bytes) uploads with `400 Bad Request`.
  - Sanitizes filename via `src.pipeline.sanitize_filename` and guarantees temp directory deletion in `finally`.
- **Execution:** Runs `MeetingPipeline.process_audio` in a background worker thread with progress callback updating job `stage` (`"Transcribing"` -> `"Analyzing"` -> `"Saving"`).
- **Response `202 Accepted`:** `{ "job_id": "<uuid>" }`

### 3. Start Text / Transcript Analysis Job
- **`POST /api/jobs/text`**
- **Inputs (supports two content types):**
  - `application/json`: `{ "text": "<transcript>", "source_name": "pasted_transcript" }`
  - `multipart/form-data`: `file` (`.txt`, `.vtt`, `.srt`, streamed with a safe text cap and sanitized filename)
- **Validation:**
  - Rejects empty/whitespace-only text before queuing (`400 Bad Request`, `code: "empty_input"`).
  - Rejects missing `GEMINI_API_KEY` (`400 Bad Request`, `code: "missing_api_key"`).
  - Returns `409 Conflict` (`code: "job_in_progress"`) if another job is already running.
- **Response `202 Accepted`:** `{ "job_id": "<uuid>" }`

### 4. Poll Job Status
- **`GET /api/jobs/{job_id}`**
- **Behavior:** Reads from an in-memory job registry with automatic TTL cleanup (expired completed/failed jobs older than `3600s` are pruned).
- **Response `200 OK`:**
  ```json
  {
    "job_id": "...",
    "status": "queued | running | done | failed",
    "stage": "Transcribing | Analyzing | Saving | null",
    "meeting_id": 1,
    "error": { "code": "...", "message": "..." }
  }
  ```
- **Errors:** `404 Not Found` (`code: "job_not_found"`) if unknown or expired.

### 5. List Meetings
- **`GET /api/meetings`**
- **Response `200 OK`:** List of lightweight `MeetingSummaryRow` objects ordered newest first:
  ```json
  [
    {
      "id": 1,
      "title": "Quick Sync",
      "created_at": "2026-12-03T12:00:00+00:00",
      "source_type": "audio",
      "source_name": "sample_meeting.ext.mpeg",
      "updated_at": "2026-12-03T12:00:05+00:00"
    }
  ]
  ```

### 6. Get Meeting Details + Computed Evidence Spans
- **`GET /api/meetings/{meeting_id}`**
- **Behavior:** Loads `MeetingRecord` via `src.storage.get_meeting` (re-validating Pydantic models) and computes `evidence_span: { "start": int, "end": int } | null` on request (not stored in SQLite) for every decision and action item against `transcript.full_text`.
- **Evidence Span Algorithm:**
  - Uses the **same** normalization (`lowercase`, punctuation replaced by spaces, collapsed whitespace) and fuzzy `difflib.SequenceMatcher >= 0.90` sliding-window matching rule as `src.summarizer.is_quote_grounded`.
  - Maps the matched normalized substring or best-matching word window back to exact character indices `[start, end)` in `transcript.full_text` (so React can highlight `full_text.slice(start, end)` safely without `dangerouslySetInnerHTML`).
  - Returns `null` when not found (e.g. ungrounded or user-added items).
- **Errors:** `404 Not Found` (`code: "meeting_not_found"`), `500 Internal Server Error` (`code: "corrupted_record"`) without raw tracebacks.

### 7. Delete Meeting
- **`DELETE /api/meetings/{meeting_id}`**
- **Response `200 OK`:** `{ "deleted": true, "id": 1 }` (or `404 Not Found`).

### 8. Replace / Update Action Items
- **`PUT /api/meetings/{meeting_id}/action-items`**
- **Request Body:** Full replacement list referencing existing item indices (optional `source_index: int | null`) plus edited fields (`task`, `owner`, `deadline_text`, `priority`):
  ```json
  {
    "items": [
      {
        "source_index": 0,
        "task": "Fix the login bug",
        "owner": "Rahul",
        "deadline_text": "Wednesday",
        "priority": "high"
      },
      {
        "source_index": null,
        "task": "Send follow-up notes",
        "owner": null,
        "deadline_text": "Friday",
        "priority": "medium"
      }
    ]
  }
  ```
- **Protection Rule:** Reuses `src.storage.apply_action_item_edits` (and `update_analysis`) so `grounded` and `evidence_quote` on existing items can **never** be modified or forged by the client. Empty `task` returns `400 Bad Request`.
- **Response `200 OK`:** Updated meeting payload (same shape as `GET /api/meetings/{meeting_id}` including `evidence_span`).

### 9. Export Meeting
- **`GET /api/meetings/{meeting_id}/export?format=md|pdf|json`**
- **Behavior:** Calls `to_markdown`, `to_pdf_bytes`, or `to_json` from `src.exporter` (zero API calls).
- **Errors:** `400 Bad Request` for unsupported `format`, `404 Not Found` if meeting missing.

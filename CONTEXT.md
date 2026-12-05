# Project Context

## 1. Project Goal
**"AI-Powered Meeting Summarization and Action Item Extraction"** — a final-year capstone project with a 2-day delivery timeline.

- **Inputs**: Meeting audio/video file OR pasted text transcript.
- **Outputs**:
  - Timestamped (or raw) transcript
  - Concise meeting summary
  - Key decisions made
  - Structured action items (`task`, `owner`, `deadline`, `priority`)
  - Exportable reports in **Markdown** and **PDF**
  - Persistent meeting history stored locally in **SQLite**

## 2. Approved Tech Stack
*(Do not change without asking the user.)*
- **Language**: Python 3.14.7 (`C:\Python314\python.exe`), virtual environment (`.venv`)
- **Transcription**: Gemini API (audio understanding) behind a `Transcriber` interface in `src/transcriber.py` (so another backend can be plugged in later), plus text input (paste, `.txt`, `.vtt`, `.srt`). *(D-005: `faster-whisper`/`av` dropped due to Windows Smart App Control blocking unsigned `av`.)*
- **Summarization & Action Item Extraction**: LLM via API (**Gemini API** via `google-genai`); API key loaded from `.env`, never hardcoded
- **Structured Output Validation**: Pydantic (strict JSON schema validation + retry on malformed output)
- **UI**: React 19 + TypeScript + Vite (`frontend/`) served via FastAPI (`server/`) *(Note: the earlier `v1.0` prototype on `master` used Streamlit and stays preserved in git history.)*
- **Storage**: SQLite (meeting history)
- **Export**: Markdown + PDF (`fpdf2`)
- **Testing**: `pytest`

## 3. Architecture Overview
Linear, modular pipeline orchestrated by a single service layer and served via FastAPI + React:

1. **Ingestion Layer (`src/transcriber.py`)**:
   - Path A (Audio): Accepts uploaded audio file and transcribes via a `Transcriber` interface backed by Gemini API audio understanding (pluggable for future backends).
   - Path B (Text): Accepts pasted transcript or `.txt`, `.vtt`, `.srt` files and parses/normalizes segments and text.
2. **LLM Intelligence Layer (`src/summarizer.py`, `src/prompts.py`, `src/schemas.py`)**:
   - Handles long transcripts via segment-aligned chunking (`CHUNK_CHAR_LIMIT`, default 400,000 chars) + deterministic dedupe + 1 merge-summary call.
   - Calls Gemini API (`temperature=0.1`) with strict prompt delimiters and instructions for JSON output matching raw Pydantic schemas (`RawMeetingAnalysis` — no code-set flags exposed to LLM).
   - Enforces non-hallucination for missing fields (`owner=None`, `deadline_text=None`, `priority="not_stated"`) and runs deterministic code-side grounding (`difflib >= 0.9` sliding window) + owner verification checks (`grounded`, `owner_verified`, `owner_cleared`, `GroundingStats`).
   - Validates response with Pydantic and retries on validation/parse failure (with error feedback) or transient 429/5xx/network errors.
3. **Orchestration & Persistence Layers (`src/pipeline.py`, `src/storage.py`)**:
   - `MeetingPipeline` (`src/pipeline.py`) orchestrates `Transcribing` -> `Analyzing` -> `Saving`, maps errors into `PipelineError(user_message)`, sanitizes filenames, and cleans up temporary upload directories immediately (even on failure).
   - `src/storage.py` persists meetings in SQLite (`data/meetings.db`) using parameterized queries, context-managed connections, and Pydantic re-validation on read (`save_meeting`, `list_meetings`, `get_meeting`, `update_analysis`, `delete_meeting`).
4. **Export Layer (`src/exporter.py`)**:
   - Pure functions (`to_markdown`, `to_pdf_bytes`, `to_json`) rendering meeting notes (title, date, summary, key points, decisions, action items with `"Unassigned"`, `"needs verification"`, and `"edited by you"` markers, open questions, next meeting, and full transcript).
   - PDF export uses `fpdf2` with `C:\Windows\Fonts\arial.ttf` when present (or safe Latin-1 `Helvetica` fallback with replacement note).
5. **API & Presentation Layers (`server/`, `frontend/`)**:
   - `server/` exposes `/api/*` endpoints wrapping `src/` (`MeetingPipeline`, SQLite `storage`, `exporter`, plus on-read `evidence_span` computation) and serves `frontend/dist`.
   - `frontend/` renders the Editorial Sage workspace (top bar + slide-over History drawer, 3-mode intake, Results Ledger, Transcript Evidence Trail `<mark>` highlighting, inline action-item editing via `PUT /api/meetings/{id}/action-items`, and Markdown/PDF/JSON exports).

## 4. Folder Structure
```text
.
├── .env                # Local API key & model overrides (gitignored, never committed)
├── .env.example        # Placeholder environment variable template
├── .gitignore          # Excludes .env, .venv, caches, data/*.db, media, scratch
├── .venv/              # Python 3.14.7 virtual environment (gitignored)
├── requirements.txt    # Pinned runtime-only Python dependencies
├── requirements-dev.txt # Pinned dev & testing dependencies (pytest, httpx, coverage, pyflakes)
├── CONTEXT.md          # Project context, architecture, schemas, constraints
├── PROGRESS.md         # Live checklist and phase-by-phase status
├── RULES.md            # Mandatory engineering & anti-hallucination rules
├── DECISIONS.md        # Log of technical decisions and rejected alternatives
├── PLAN.md             # Full 7-phase plan (Phase 0..6) with acceptance criteria
├── README.md           # Complete project documentation, setup, usage, limitations, and future work
├── GEMINI.md           # Workspace agent rules pointing to memory files
├── pytest.ini          # Pytest configuration and integration marker registration
├── server/             # FastAPI REST API + static frontend serving
├── frontend/           # React 19 + TypeScript + Vite UI (dist/ gitignored)
├── docs/
│   ├── ARCHITECTURE.md # Mermaid component, sequence, and anti-hallucination diagrams
│   ├── DEMO_SCRIPT.md  # 6-7 minute viva demo guide + offline backup plan
│   ├── EVALUATION.md   # Measured results, post-hoc lenient metric, and limitations
│   ├── VIVA_QA.md      # 20 examiner Q&As grounded in project evidence
│   └── screenshots/    # UI screenshot placeholders (to be added by author)
├── eval/
│   ├── README.md       # Frozen matching rules and evaluation metric definitions
│   ├── cases/          # 5 synthetic evaluation transcripts
│   └── ground_truth/   # 5 frozen ground-truth JSON expectations
├── scripts/
│   ├── check_api.py    # Gemini API model discovery and tiny text smoke test
│   ├── transcribe_cli.py # CLI tool to transcribe audio/text files and save JSON to data/
│   ├── summarize_cli.py  # CLI tool to summarize transcript JSON/.txt/.vtt/.srt and save to data/analyses/
│   ├── run_eval.py     # Runs the 5 frozen eval cases once (or --recompute) and writes docs/EVALUATION.md
│   └── seed_demo.py    # Seeds pre-saved real sample meeting into SQLite for offline demo backup
├── src/
│   ├── __init__.py
│   ├── config.py       # .env loader, Settings dataclass (including chunk_char_limit=400000), key validation
│   ├── logger.py       # Safe stdlib logging setup
│   ├── prompts.py      # Named system instructions, delimiter constants, and retry templates
│   ├── schemas.py      # Pydantic models (Transcript, Raw* LLM schemas, verified MeetingAnalysis)
│   ├── transcriber.py  # Transcriber interface + Gemini audio & text/subtitle parsers
│   ├── summarizer.py   # Prompting, chunking, Gemini JSON extraction, grounding checks, retry
│   ├── pipeline.py     # UI-independent orchestration, temp upload cleanup, PipelineError mapping
│   ├── storage.py      # SQLite meeting persistence and action-item edit helper
│   ├── exporter.py     # Pure Markdown, PDF (`fpdf2`), and JSON exporters
│   └── evaluator.py    # Deterministic evaluation matcher and metric aggregation
├── tests/
│   ├── fixtures/       # Synthetic text/VTT/SRT fixtures + ground_truth_sample_meeting.json
│   ├── test_transcriber.py # Transcription unit tests + @pytest.mark.integration audio test
│   ├── test_summarizer.py  # Summarization unit tests + @pytest.mark.integration ground-truth test
│   ├── test_storage.py     # SQLite storage & action-item edit unit tests
│   ├── test_pipeline.py    # Pipeline orchestration & error-mapping unit tests
│   ├── test_exporter.py    # Markdown, PDF, and JSON export unit tests
│   ├── test_eval.py        # Evaluation matcher & metric unit tests
│   └── test_api.py         # FastAPI endpoint & evidence_span tests
├── data/               # Local SQLite DB, transcripts, analyses, eval_runs, uploads (gitignored)
└── samples/            # sample_meeting.ext.mpeg + demo_seed_meeting.json for tests & demo fallback
```

## 5. Data Schemas (Implemented in Phases 2–3)
- **TranscriptSegment**: `start` (float | None, seconds), `end` (float | None, seconds), `speaker` (str | None), `text` (non-empty str)
- **Transcript**: `segments` (non-empty list of `TranscriptSegment`), `source_type` (`"audio" | "text" | "vtt" | "srt" | "pasted"`), `source_name` (str), `full_text` (property)
- **ActionItem**: `task` (str), `owner` (str | None), `deadline_text` (str | None), `priority` (Literal `"high" | "medium" | "low" | "not_stated"`), `evidence_quote` (str), `grounded` (bool, set by code), `owner_verified` (bool, set by code), `owner_cleared` (bool, set by code), `user_edited` (bool, default False)
- **Decision**: `text` (str), `evidence_quote` (str), `grounded` (bool, set by code)
- **GroundingStats**: `decisions_grounded`, `decisions_ungrounded`, `action_items_grounded`, `action_items_ungrounded`, `owners_verified`, `owners_cleared`
- **MeetingAnalysis**: `title` (str | None), `summary` (str), `key_points` (list[str]), `decisions` (list[Decision]), `action_items` (list[ActionItem]), `open_questions` (list[str]), `next_meeting` (str | None), `grounding_stats` (GroundingStats)
- **MeetingRecord (SQLite)**: `id`, `title`, `created_at`, `source_type`, `source_name`, `transcript` (`Transcript`), `analysis` (`MeetingAnalysis`), `llm_model`, `transcribe_model`, `updated_at`

## 6. Key Decisions Summary
*(See `DECISIONS.md` for full log.)*
- **D-001**: Modular flat `src/` layout + `app/` + `tests/` for simplicity and easy viva explanation.
- **D-002**: Workspace `GEMINI.md` created to enforce reading `RULES.md`, `CONTEXT.md`, `PROGRESS.md`, `DECISIONS.md` at session/phase start.
- **D-005**: Dropped `faster-whisper`/`av` (blocked by Windows Smart App Control); stay on Python 3.14.7 and use Gemini API audio understanding behind a `Transcriber` interface alongside text/subtitle inputs (`.txt`, `.vtt`, `.srt`).

## 7. Known Constraints, Privacy & Environment Notes
- **Timeline**: 2 days total; prioritize working end-to-end reliability over extra features.
- **Python Version**: `Python 3.14.7` (`C:\Python314\python.exe`).
- **Windows Smart App Control**: Enabled (`VerifiedAndReputablePolicyState=1`); blocks unsigned `av` binaries, so local `faster-whisper` is excluded (D-005).
- **Privacy / External API Limitation**: Both meeting audio files and transcripts are sent to Google's Gemini API over HTTPS for transcription and summarization (requires internet access, API key, and implies cloud data transmission rather than offline-only processing).
- **Audio Size Limit (Phase 2)**: `GeminiAudioTranscriber` passes audio inline (`types.Part.from_bytes`) and enforces a 15 MB raw file size cap (to remain safely under the 20 MB inline Gemini request limit after base64 overhead). Larger files or multi-part audio chunking / Files API uploads are not supported yet and are rejected with a clear error message.
- **PDF Font / Script Limitation (Phase 5)**: `src/exporter.py` loads `C:\Windows\Fonts\arial.ttf` when present (or falls back to core `Helvetica` with Latin-1 character replacement if unavailable). Standard Windows `arial.ttf` lacks Hindi/Devanagari and complex-script glyphs, so Devanagari/non-Latin scripts may not render in exported PDFs (non-BMP characters are replaced with `?`, and export never crashes).
- **No Secrets**: `.env` must remain local and gitignored; `.env.example` provides placeholders only.
- **No Unverified Claims**: Every library API, Gemini model ID, and test metric must be verified by running commands or inspecting installed packages.

## 8. Definition of Done (Final Capstone)
1. Clean `.venv` setup reproducible via `requirements.txt` and `.env.example`.
2. Both audio upload (Gemini `Transcriber`) and text/transcript (`.txt`, `.vtt`, `.srt`, pasted text) flows work end-to-end in the React + FastAPI web app.
3. Gemini API outputs validated via Pydantic JSON schema with retry and safe fallback for unmentioned owners/deadlines.
4. Meeting history persists in SQLite and action items can be edited in the UI.
5. Export to Markdown and PDF produces clean, readable files.
6. `pytest` suite passes with real executed tests (no fabricated results).
7. Real evaluation run on 3–5 sample meetings documented with measured results.
8. `README.md`, Mermaid architecture diagram, demo script, and limitations/future work complete, with all phases committed cleanly in git.

## React Migration
- **Branch & Cleanup (`D-022`):** React migration originated on `feature/react-ui` off `master` (`v1.0`, `ae085a9`). On `deploy/render` (Phase D1b), `app/` and `tests/test_ui.py` were removed so this branch is React + FastAPI only; `master` and tag `v1.0` keep the original Streamlit prototype untouched in git history, and `src/` core business logic stays intact.
- **Verified Frontend Stack (Phase R0 Spike):** Node `v24.19.0`, `npm.cmd` `11.17.0` (`npm.ps1` is blocked by PowerShell ExecutionPolicy, so always invoke `npm.cmd`), React `^19.3.1`, Vite `8.4.1` (`rolldown@1.3.4`, `lightningcss@1.33.0`), `@vitejs/plugin-react@6.3.1`, TypeScript `7.0.2` (requires `src/vite-env.d.ts` with `/// <reference types="vite/client" />` for CSS imports). All passed Windows Smart App Control without issues.
- **Backend API (`server/`, Phase R1):** FastAPI `0.165.0`, Uvicorn `0.55.0`, `python-multipart` `0.0.34`, `httpx` `0.29.0` pinned in `requirements.txt`. Implements all 9 endpoints in [docs/API.md](docs/API.md) (`app.py`, `routes.py`, `jobs.py`, `evidence.py`, `schemas.py`, `errors.py`) bound to `127.0.0.1:8000` with Vite dev-only CORS, streaming 15 MB audio upload cap, single active job `409` lock + TTL job registry, server-computed `evidence_span`, `apply_action_item_edits` grounding integrity, and optional `frontend/dist` SPA static serving.
- **UI Design & Privacy:** Designed in [docs/UI_DESIGN.md](docs/UI_DESIGN.md) using the 6-color editorial palette (`#F5F7FA` Mineral Mist, `#FFFFFF` Crisp Paper, `#111827` Deep Slate, `#1D4ED8` Archive Cobalt, `#15803D` Verified Spruce, `#B45309` Caution Ochre), self-hosted `@fontsource/ibm-plex-sans` + `@fontsource/bitter` (version `5.3.0` verified on npm), zero external network requests from the browser, and `GEMINI_API_KEY` kept server-side only.
- **Frontend Shell (`frontend/`, Phase R2):** Built with React `19.3.1`, TypeScript `7.0.2`, Vite `8.4.1` (`vite.config.ts` proxying `/api` to `127.0.0.1:8000` with `changeOrigin: false`), typed API client (`src/api/client.ts`, `src/types/api.ts`), CSS tokens/styles (`src/styles/tokens.css`, `src/styles/global.css`), and responsive `AppShell` (`260px` desktop History Rail, `< 960px` modal drawer with Escape/focus-return, single-column `680px` Intake vs `55%/45%` Meeting shell modes, live `/api/health` badge).
- **Meeting List, Ingest & Polling (`frontend/`, Phase R3):** `HistoryRail` (live `/api/meetings` list, title/source search filter, active selection, `<dialog>` delete confirmation via `ConfirmDialog`), `IntakeSheet` (3-mode switcher: Audio upload with 15 MB browser guard, `.txt`/`.vtt`/`.srt` upload with local preview, Paste text; missing-key disabled state; privacy notice; `Transcribing -> Analyzing -> Saving` stage tracker polling `/api/jobs/{id}`), and `MeetingPreviewShell` (loads `MeetingDetailResponse`, full interactive Decisions/Action Items/Evidence Trail/Exports slated for Phase R4).
- **Analysis Workspace, Evidence Trail, Editing & Exports (`frontend/`, Phase R4):** `MeetingWorkspace`, `ActionItemsSection`, `TranscriptPane`, `StatusBadge`, and `src/utils/evidence.ts` replace the preview shell with Summary, Key Points, Decisions, filtered Action Items (`All | Unassigned | Needs checking`), inline edit/add/remove + Undo backed by `PUT /api/meetings/{id}/action-items`, Markdown/PDF/JSON export links, and interactive `"Show in transcript"` Evidence Trail `<mark>` highlighting + mobile `Results`/`Transcript` tab jump & `"Back to item"` flow.
- **Verification & Docs (`Phase R5`):** Added `key={meeting.id}` reset across workspace child components, ArrowLeft/Right tab focus navigation on `IntakeSheet`, and updated `README.md` with React + FastAPI dev/prod run instructions *(alongside the legacy fallback before D1b removed Streamlit)*. All `57` offline Python tests (`48` core + `7` FastAPI + `2` legacy UI `AppTest`), `6` Node frontend unit tests, strict TS + Vite build, and a live HTTP E2E flow (`GET /`, `/api/health`, `/api/jobs/text` with Gemini, `evidence_span`, `PUT` edit, PDF/MD export, `DELETE`) passed.
- **Visual Redesign (`Phase R6`, `D-019`):** Redesigned frontend presentation layer around `#E5E8CE` Pale Sage Ivory + `#789575` Muted Forest Sage + WCAG-verified dark pine/ivory/amber tokens (`scripts/check_contrast.py`), self-hosted `@fontsource/anton` + `@fontsource/ibm-plex-sans`, top-bar navigation replacing permanent sidebar, focus-trapped slide-over History drawer, editorial hero (`CLEARER MEETINGS` backdrop + original SVG transcript card), accessible drag-and-drop intake with file chip, Recent notes, pill controls, Mist Sage Tint (`#D6DEC4`) transcript pane, Warm Amber Wash (`#F5E2B2`) highlights, and Export pill menu (`server/`, `src/` unchanged).
- **API Contract:** Specified in [docs/API.md](docs/API.md) (9 endpoints under `/api/`, streaming 15 MB audio upload cap, single active job `409` lock, TTL job registry, computed `evidence_span`, `127.0.0.1` loopback binding only).

## Deployment and Verification
- **Active Branch:** `deploy/render` branched from `feature/react-ui` (`19ff824`). Local commits only; `master` (`v1.0`) and `feature/react-ui` remain untouched, and `src/` pipeline logic stays unchanged.
- **Deployment Architecture (`D-020`–`D-024`):** Multi-stage `Dockerfile` (`node:24-slim` builds `frontend/dist`, `python:3.14-slim` runs single-worker Uvicorn `--workers 1 --no-proxy-headers` as non-root `appuser` on `0.0.0.0:${PORT:-10000}`, `DATABASE_PATH=/tmp/meetings.db`), `.dockerignore`, and Render Free Tier Blueprint (`render.yaml`, `runtime: docker`, `plan: free`, `autoDeployTrigger: "off"`, `healthCheckPath: /api/health`), documented in [docs/DEPLOYMENT_PLAN.md](docs/DEPLOYMENT_PLAN.md) and [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md). `requirements.txt` holds 37 runtime-only pinned packages (no `colorama`/dev bloat); `requirements-dev.txt` installs `-r requirements.txt` plus `pytest`, `httpx`, `coverage`, `pyflakes`, and their closure (React + FastAPI only; Streamlit removed in Phase D1b).
- **Production Hardening (`D-023`–`D-024`, Phase D2 & Follow-ups):** `server/config.py`, `server/security.py`, `server/db.py`, `server/routes.py`, `server/app.py`, and `frontend/` implement fail-closed `APP_ENV=production` `APP_PASSCODE` guard (`ALLOW_OPEN_ACCESS` opt-out), signed `HttpOnly`/`SameSite=Strict` (`Secure` over HTTPS) cookies, host-only CSRF `Origin`/`Referer`/`Host` verification (`--no-proxy-headers` disables Uvicorn proxy-header rewriting), right-hand `TRUSTED_PROXY_HOPS` (`1` default, unverified behind Cloudflare+Render until D5 calibration) rate limiting + configurable `LOGIN_MAX_ATTEMPTS`/`LOGIN_WINDOW_SECONDS`/`LOGIN_LOCKOUT_SECONDS` (`5`/`300`/`300`) + bounded LRU memory + UTC-resetting `DAILY_JOB_LIMIT`, `DEMO_READONLY`, strict `CSP_MODE=enforce|report-only` (`0` inline scripts/styles in `dist`), SQLite `WAL` + `SEED_DEMO`, and the UI login/logout/readonly/deployed-notice flows.
- **Verification & Budget (`docs/TEST_PLAN.md`):** Planned 150-call max live Gemini API budget (`data/api_calls.log` gitignored, `>=7s` pacing; `D4b.3` allows up to 5 real audio files = 30 calls, total max 98 / 150; `2 / 150` used in D3 smoke rehearsal, `148` remaining). Verified `65` offline Python tests + `11` frontend Node tests + `11/11` live-server HTTP security probe + `16/16` staged runtime smoke test via `scripts/smoke_test.py` (`DOCKER BUILD NOT TESTED` locally because Docker is not installed). Evaluation campaign (`D4`) and live Render verification (`D5`) remain.

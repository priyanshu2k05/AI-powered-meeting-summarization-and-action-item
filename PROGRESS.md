# Project Progress

## Phase Checklist
- [x] **Phase 0: Bootstrap** — Memory files, folder structure, final plan, git init
- [x] **Phase 1: Skeleton** — venv, requirements, .env.example, .gitignore, config, logging, Streamlit hello world
- [x] **Phase 2: Transcription** — Transcriber interface, Gemini audio transcription, text/subtitle parsing (.txt, .vtt, .srt), tests
- [x] **Phase 3: LLM Intelligence** — Prompt, Pydantic schemas, chunking, validation/retry, non-hallucination, tests
- [x] **Phase 4: Integration** — Streamlit UI pipeline, SQLite history, error handling, tests
- [x] **Phase 5: Export and Quality** — Markdown/PDF export, editable action items, 3–5 sample evaluation, pytest
- [x] **Phase 6: Final Delivery** — README, Mermaid diagram, demo script, requirements check, cleanup, limitations

---

## Phase Details

### Phase 0: Bootstrap
- **Status**: COMPLETE
- **Files created/changed**:
  - `CONTEXT.md`
  - `PROGRESS.md`
  - `RULES.md`
  - `DECISIONS.md`
  - `PLAN.md`
  - `README.md`
  - `GEMINI.md`
  - `app/.gitkeep`, `src/.gitkeep`, `tests/.gitkeep`, `data/.gitkeep`, `samples/.gitkeep`
- **What works**:
  - Memory files, workspace rules (`GEMINI.md`), and project folder skeleton created with no application code.
  - Git repository initialized and Phase 0 baseline committed.
- **What is broken / missing**:
  - None for Phase 0. (Note: `ffmpeg` binary not found on PATH; Python 3.14.7 installed — wheel compatibility will be checked in Phase 1.)
- **Exact NEXT STEP**: Await user approval, then begin Phase 1 (create `venv`, `requirements.txt`, `.env.example`, `.gitignore`, config, logging, and hello-world Streamlit app).

### Phase 1: Skeleton
- **Status**: COMPLETE
- **Files created/changed**:
  - `.gitignore`, `.env.example`, `requirements.txt`
  - `src/__init__.py`, `src/config.py`, `src/logger.py`, `src/transcriber.py`, `src/summarizer.py`, `src/schemas.py`, `src/storage.py`, `src/exporter.py`
  - `app/main.py`, `scripts/check_api.py`
  - `CONTEXT.md`, `DECISIONS.md`, `PLAN.md`, `PROGRESS.md`
- **What works**:
  - `.gitignore` excludes `.env`, `.venv/`, caches, `data/*.db`, media, and scratch folders (`git check-ignore -v .env` verified).
  - `.venv` (Python 3.14.7) created with `streamlit==1.68.0`, `pydantic==2.14.4`, `google-genai==3.6.1`, `fpdf2==2.9.0`, `python-dotenv==1.2.4`, `pytest==9.2.0` and pinned in `requirements.txt` via `pip freeze`.
  - `src.config`, `src.logger`, and all skeleton modules import cleanly; `Settings.require_api_key()` raises a clear `ValueError` when missing.
  - `scripts/check_api.py` listed 26 available `generateContent` models and verified `gemini-2.5-flash` -> `API_OK`.
  - Headless Streamlit `app/main.py` served `HEALTH: 200 ok` and `ROOT: 200 7863` on `127.0.0.1:8509`.
- **What is broken / missing**:
  - None for Phase 1. (Transcription, LLM extraction, SQLite storage, and export logic belong to Phases 2–5.)
- **Exact NEXT STEP**: Await user approval, then start Phase 2 (`src/schemas.py` transcript models, `src/transcriber.py` `Transcriber` interface + Gemini audio & `.txt`/`.vtt`/`.srt`/pasted-text parsing, and `pytest` tests).

### Phase 2: Transcription
- **Status**: COMPLETE
- **Files created/changed**:
  - `DECISIONS.md`, `CONTEXT.md`, `PROGRESS.md`, `.gitignore`, `pytest.ini`
  - `src/schemas.py`, `src/transcriber.py`, `scripts/transcribe_cli.py`
  - `tests/test_transcriber.py`, `tests/fixtures/*`
- **What works**:
  - `src/schemas.py`: `TranscriptSegment` and `Transcript` (with `full_text` property and non-empty text/time-order validation).
  - `src/transcriber.py`: Abstract `Transcriber`, offline `PlainTextTranscriber` (pasted + `.txt`), `VttTranscriber`, `SrtTranscriber` (UTF-8 & UTF-8-BOM, cue/header stripping, timestamps & speaker labels without invention, malformed timestamp safety), `GeminiAudioTranscriber` (explicit MIME map, 15 MB inline limit, timeout in ms, backoff retry on 429/5xx, empty/blocked checks), and `get_transcriber` factory.
  - `scripts/transcribe_cli.py`: CLI verified live once on `samples/sample_meeting.ext.mpeg` (`source_type=audio`, `segments=4`, `elapsed=4.32s`, saved JSON to gitignored `data/transcripts/sample_meeting.ext_transcript.json`).
  - Offline `pytest -v -m "not integration"` passed: `16 passed, 1 deselected in 0.93s`.
- **What is broken / missing**:
  - Audio transcription accuracy vs spoken audio is NOT VERIFIED (user to compare transcript against `samples/sample_meeting.ext.mpeg`).
  - Audio files larger than 15 MB inline cap are rejected (no chunking or Files API upload in Phase 2).
- **Exact NEXT STEP**: Await user approval, then start Phase 3 (LLM intelligence: `src/schemas.py` extraction models, `src/summarizer.py` prompt, chunking, Pydantic JSON validation + retry, non-hallucination for missing owners/deadlines, and tests).

### Phase 3: LLM Intelligence
- **Status**: COMPLETE
- **Files created/changed**:
  - `DECISIONS.md`, `CONTEXT.md`, `PROGRESS.md`, `.gitignore`, `.env.example`
  - `src/config.py`, `src/schemas.py`, `src/prompts.py`, `src/transcriber.py`, `src/summarizer.py`
  - `scripts/summarize_cli.py`
  - `tests/test_transcriber.py`, `tests/test_summarizer.py`, `tests/fixtures/ground_truth_sample_meeting.json`
- **What works**:
  - `GeminiAudioTranscriber` and `MeetingSummarizer` both catch/retry `httpx2.TransportError` / `httpcore2.NetworkError` / `TimeoutException` with clear `"Could not reach the Gemini API. Check your internet connection."` message.
  - Raw LLM schemas (`RawMeetingAnalysis`, `RawActionItem`, `RawDecision`, `RawSummarySynthesis`) exclude code-set flags (`grounded`, `owner_verified`); `src/prompts.py` isolates system instructions, data delimiters, and validation feedback templates.
  - `src/summarizer.py` handles structured JSON output, schema validation retries (up to 3), 429/5xx backoff, deterministic quote grounding (`difflib >= 0.9` sliding window, preserving ungrounded items with `grounded=False`), deterministic owner verification (`owner=None` if not in transcript), grounding stats, and segment-aligned chunking (`CHUNK_CHAR_LIMIT=24000` initially in Phase 3; raised to `400000` in Phase 4 per D-009) + single merge-summary call.
  - `scripts/summarize_cli.py` prints formatted tables with grounding/owner flags and saves JSON to gitignored `data/analyses/`.
  - Offline `pytest -v -m "not integration"` passed: `28 passed, 2 deselected in 1.10s`.
  - Live ground-truth integration test (`test_ground_truth_sample_meeting_integration`) ran ONCE and passed (`1 passed, 10 deselected in 3.05s`) with all 6 ground-truth checks PASS.
- **What is broken / missing**:
  - None for Phase 3. (`scripts/summarize_cli.py` itself was not executed separately against the live API to avoid using extra quota beyond the ground-truth integration test; CLI imports and missing-file check will be checked before commit.)
- **Exact NEXT STEP**: Await user approval, then start Phase 4 (Integration: SQLite history in `src/storage.py` and end-to-end Streamlit UI in `app/main.py`).

### Phase 4: Integration
- **Status**: COMPLETE
- **Files created/changed**:
  - `DECISIONS.md`, `CONTEXT.md`, `PROGRESS.md`, `.env.example`
  - `src/config.py`, `src/prompts.py`, `src/schemas.py`, `src/summarizer.py`, `src/storage.py`, `src/pipeline.py`
  - `app/main.py`
  - `tests/test_storage.py`, `tests/test_pipeline.py`, `tests/test_ui.py`
- **What works**:
  - Task 0a & 0b: `DEFAULT_CHUNK_CHAR_LIMIT=400_000` justified in D-009; imperative `task` prompt updated and `test_ground_truth_sample_meeting_integration` re-passed (`6/6` checks PASS).
  - `src/storage.py`: Parameterized SQLite persistence (`init_db`, `save_meeting`, `list_meetings`, `get_meeting`, `update_analysis`, `delete_meeting`) with context-managed connections and Pydantic re-validation on read.
  - `src/pipeline.py`: `MeetingPipeline` (`process_audio`, `process_text`, `process_uploaded_bytes`), progress stages (`Transcribing`, `Analyzing`, `Saving`), sanitized temp-file handling with guaranteed deletion, and unified `PipelineError(user_message)`.
  - `app/main.py`: Full Streamlit UI (history sidebar with delete confirmation, 3 input tabs, `st.status`, offline parse preview, 4 result tabs, Gemini API notice, missing-key disabled Process buttons, escaped Markdown Action Items table avoiding `pandas._cyutility` Smart App Control block per D-010).
  - Offline tests passing: `41 passed, 2 deselected in 1.18s` (non-UI in sandbox) + `2 passed in 2.20s` (`tests/test_ui.py` via `AppTest`).
  - Live end-to-end `process_audio` run on `samples/sample_meeting.ext.mpeg` with temp DB succeeded (`id=1`, `title="Quick Sync"`, `decisions=1`, `action_items=3`, `4/4` grounded, `2` owners verified).
  - Headless Streamlit `app/main.py` served `HEALTH: 200 ok` and `ROOT: 200 7863` on `127.0.0.1:8510`.
- **What is broken / missing**:
  - `AppTest` cannot execute inside the Antigravity terminal sandbox (socket/runner restriction) or simulate native browser `st.file_uploader` / live browser rendering directly; tested outside sandbox via `AppTest` for UI load, missing key, offline parse, and mocked pasted-text flow, plus headless server HTTP 200 probe.
  - `st.dataframe`/`st.table` cannot be used on this machine because Windows Smart App Control blocks `pandas._libs._cyutility` (resolved cleanly via escaped Markdown table, D-010).
- **Exact NEXT STEP**: Await user approval, then start Phase 5 (Export & Quality: Markdown/PDF export in `src/exporter.py`, UI action-item editing saved to SQLite, evaluation on 3–5 sample meetings, and full `pytest` run).

### Phase 5: Export and Quality
- **Status**: COMPLETE
- **Files created/changed**:
  - `DECISIONS.md`, `CONTEXT.md`, `PROGRESS.md`, `.gitignore`
  - `src/prompts.py`, `src/schemas.py`, `src/storage.py`, `src/exporter.py`, `src/evaluator.py`, `app/main.py`
  - `eval/README.md`, `eval/cases/*`, `eval/ground_truth/*` (frozen in commit `b7c436a`)
  - `scripts/run_eval.py`, `docs/EVALUATION.md`
  - `tests/test_exporter.py`, `tests/test_eval.py`, `tests/test_storage.py`, `tests/test_ui.py`
- **What works**:
  - Task 0 (`D-011`): Investigated Phase 4 decision-count variance (transcript diff identical wording; LLM non-determinism), updated `src/prompts.py` rule 6 generically, and verified 3/3 post-fix ground-truth runs PASS (2 decisions, 3 action items).
  - Task 1 (`D-012`): `src/exporter.py` exports Markdown, PDF (`fpdf2` with Windows Arial TTF or safe Latin-1 fallback), and JSON via UI `st.download_button` without API calls.
  - Task 2: Action items editable/addable/deletable via `st.form` in `app/main.py` with `user_edited=True` tracking, `grounded` & `evidence_quote` preserved, and SQLite `update_analysis` persistence.
  - Task 3: 5 synthetic cases frozen (`b7c436a`); live `scripts/run_eval.py` scored Action P=100.0% (11/11), Action R=100.0% (11/11), Decision P=100.0% (5/5), Decision R=100.0% (5/5), Deadline Acc=63.6% (7/11), Hallucinated Owners=0, Grounded=100.0% (16/16) in `docs/EVALUATION.md`.
  - Task 4: Offline non-UI suite `48 passed, 2 deselected` + UI `AppTest` `2 passed` (`50` offline tests passing).
  - Task 5: Docs hygiene pass updated stale `CHUNK_CHAR_LIMIT` reference in Phase 3 notes and updated `CONTEXT.md` architecture/layout/schemas/PDF font limitations.
- **What is broken / missing**:
  - PDF export with standard Windows `arial.ttf` lacks Hindi/Devanagari glyphs (renders cleanly without crashing, documented in `CONTEXT.md`).
  - Browser download file save cannot be exercised directly in `AppTest` (download buttons verified present; `to_markdown`, `to_pdf_bytes`, `to_json` verified via unit tests).
- **Exact NEXT STEP**: Await user approval, then start Phase 6 (Final Delivery: `README.md`, Mermaid architecture diagram, demo script, requirements check, cleanup, limitations & future work).

### Phase 6: Final Delivery
- **Status**: COMPLETE
- **Files created/changed**:
  - `README.md`, `CONTEXT.md`, `DECISIONS.md`, `PROGRESS.md`
  - `eval/README.md`, `src/evaluator.py`, `scripts/run_eval.py`, `tests/test_eval.py`, `docs/EVALUATION.md`
  - `docs/ARCHITECTURE.md`, `docs/DEMO_SCRIPT.md`, `docs/VIVA_QA.md`, `docs/screenshots/.gitkeep`
  - `samples/demo_seed_meeting.json`, `scripts/seed_demo.py`
- **What works**:
  - Recomputed `docs/EVALUATION.md` (`0` new API calls): `case_02_casual_discussion` shows `N/A (no expected items)` and is excluded from micro-average denominators; added post-hoc `lenient_deadline_accuracy` (`81.8%`, `9/11`) alongside strict primary `deadline_accuracy` (`63.6%`, `7/11`), plus honest `How to Read These Results` and `eval/real/` skipped note.
  - Finalized `README.md`, `docs/ARCHITECTURE.md` (3 Mermaid diagrams), `docs/DEMO_SCRIPT.md`, `scripts/seed_demo.py` + `samples/demo_seed_meeting.json` (verified on temp DB), and `docs/VIVA_QA.md` (20 Q&As).
  - Clean-install venv outside project (`%TEMP%\meeting_ai_clean_venv`) installed `requirements.txt` and passed `50 passed, 2 deselected in 3.76s` before deletion.
  - Secret scan (`git grep`, `git log -S`, non-`.env` file scan for `AIza`) returned `0` matches; scratch files cleaned.
- **What is broken / missing**:
  - Mermaid diagrams in `docs/ARCHITECTURE.md` are NOT RENDER-TESTED (no local Mermaid renderer CLI installed).
  - `docs/screenshots/` contains `.gitkeep` placeholders only (user to capture screenshots before presentation).
  - `eval/real/` does not exist (no real-world user-annotated evaluation cases run).
- **Exact NEXT STEP**: Project delivered (`v1.0` tagged).

---

## Project Status

### What Works
- Audio upload (`GeminiAudioTranscriber`, 11 formats <= 15 MB) and offline transcript parsing (`.txt`, `.vtt`, `.srt`, pasted text) behind `Transcriber` ABC.
- Structured JSON extraction (`gemini-2.5-flash`, `RawMeetingAnalysis` -> Pydantic validation + 3 retries + 429/5xx/network backoff) with deterministic quote grounding (`difflib >= 0.90`), owner verification, and chunking (`CHUNK_CHAR_LIMIT=400000`).
- Local SQLite persistence (`data/meetings.db`) with parameterized SQL, CRUD, and human-in-the-loop action-item editing (`user_edited`, preserving `grounded` & `evidence_quote`).
- Pure Markdown, PDF (`fpdf2`), and JSON exports + offline demo backup seeder (`scripts/seed_demo.py`).
- `50` offline tests (48 non-UI + 2 Streamlit `AppTest`) passing in both `.venv` and a clean outside-project venv.

### What Is NOT Verified
- Live audio transcription word-error-rate / spoken-audio accuracy against `samples/sample_meeting.ext.mpeg` (user to verify against audio).
- Mermaid rendering in `docs/ARCHITECTURE.md` (NOT RENDER-TESTED).
- General real-world precision/recall (no `eval/real/` cases exist; `docs/EVALUATION.md` covers 5 synthetic text cases, 1 run each).
- Interactive browser file-picker upload and file download save dialog (verified via unit/pipeline tests + `AppTest` + headless HTTP 200 probe, not automated real-browser click-through).

### Known Limitations
- **Cloud API transmission:** Both audio and transcript text are sent to Google's Gemini API over HTTPS.
- **15 MB inline audio cap:** Larger recordings are rejected with a clear message (Gemini Files API / audio splitting is future work).
- **Windows Smart App Control:** Blocks unsigned `av` (`faster-whisper` dropped per D-005) and `pandas._libs._cyutility` (UI uses escaped Markdown tables per D-010).
- **PDF Devanagari/complex scripts:** Standard Windows `arial.ttf` lacks Devanagari glyphs; PDFs never crash, and non-Latin-1/astral characters degrade safely.
- **LLM non-determinism:** Even at `temperature=0.1`, outputs can occasionally vary across runs (mitigated by rule 6 and UI editing, not eliminated).

## React Migration

### Phase Checklist
- [x] Phase R0: Feasibility, plan and design
- [x] Phase R1: FastAPI backend API (`server/`)
- [x] Phase R2: React scaffold, theme & layout shell (`frontend/`)
- [x] Phase R3: Meeting list, ingest workflow & job polling
- [x] Phase R4: Analysis detail, inline action-item editing & exports
- [x] Phase R5: End-to-end verification, polish & docs
- [x] Phase R6: Visual redesign (sage-ivory editorial theme, hero & drawer nav)

### Phase R0 — Feasibility, Plan & Design (2026-12-03)
- Created `feature/react-ui` branch off `master` (`ae085a9`, `v1.0`).
- Verified Node `v24.19.0`, `npm.cmd` `11.17.0`, and ran a scratch Vite `8.4.1` + React `19` + TypeScript `7.0.2` spike (`npm.cmd run build` + dev server HTTP 200 probe) with zero Windows Smart App Control blocks.
- Verified `@fontsource/ibm-plex-sans` (`5.3.0`) and `@fontsource/bitter` (`5.3.0`) exist on npm, and installed `fastapi` (`0.165.0`) + `httpx` (`0.29.0`) alongside `uvicorn` (`0.55.0`) and `python-multipart` (`0.0.34`) in `.venv`.
- Wrote `docs/UI_DESIGN.md` (two-pass design + critique, 6-color palette, type scale, desktop/mobile wireframes, accessibility floor) and `docs/API.md` (9 endpoints, job registry/409 lock, streaming 15 MB cap, `127.0.0.1` binding).
- Updated `DECISIONS.md` (`D-014`), `CONTEXT.md`, and `PROGRESS.md`; verified all 50 existing offline tests pass after dependency install.

### Phase R1 — FastAPI Backend API (`server/`) (2026-12-04)
- Created `server/__init__.py`, `server/errors.py`, `server/schemas.py`, `server/evidence.py`, `server/jobs.py`, `server/routes.py`, `server/app.py`, and updated pinned `requirements.txt` (`fastapi==0.165.0`, `httpx==0.29.0`, etc.).
- Implemented all 9 `/api/*` endpoints from `docs/API.md`: `/api/health`, `/api/jobs/audio`, `/api/jobs/text` (JSON + multipart `.txt`/`.vtt`/`.srt`), `/api/jobs/{job_id}`, `/api/meetings`, `/api/meetings/{id}`, `DELETE /api/meetings/{id}`, `PUT /api/meetings/{id}/action-items`, and `/api/meetings/{id}/export?format=md|pdf|json`.
- Verified security & integrity: single active job `409` lock + TTL expiry, chunked streaming 15 MB audio upload cap (413 without trusting `Content-Length`), guaranteed temp directory cleanup, `apply_action_item_edits` reuse (no client-forged `grounded` / `evidence_quote`), server-computed `evidence_span`, consistent `{ "code", "message" }` errors, Vite dev-only CORS, and `127.0.0.1` loopback binding.
- Added `tests/test_api.py` (7/7 passed via `TestClient` outside sandbox); all 57 offline tests (`48` core + `7` API + `2` Streamlit UI) and headless Uvicorn `GET /api/health` (`200`) passed; `src/` and `app/` remain completely untouched.

### Phase R2 — React Scaffold, Theme & Layout Shell (`frontend/`) (2026-12-04)
- Updated `.gitignore` (`frontend/node_modules/`, `frontend/dist/`, `frontend/.vite/`) and created `frontend/` (`package.json`, `package-lock.json`, `tsconfig.json`, `vite.config.ts`, `index.html`, `src/vite-env.d.ts`, `src/types/api.ts`, `src/api/client.ts`, `src/styles/tokens.css`, `src/styles/global.css`, `src/components/AppShell.tsx`, `src/components/AppShell.css`, `src/App.tsx`, `src/main.tsx`).
- Self-hosted `@fontsource/ibm-plex-sans` (`400/500/600`) and `@fontsource/bitter` (`500/600/700`); built cleanly with `npm.cmd run build` (`tsc --noEmit && vite build` in `346ms`) with zero external URLs in built HTML/CSS.
- Verified HTTP `200` on both Vite dev (`127.0.0.1:5173` + `/api/health` proxy) and FastAPI serving `frontend/dist` (`127.0.0.1:8000` + `/api/health`); re-ran `48` core offline tests + `7` FastAPI backend tests (`55` passed).
- Live browser visual inspection (`browser` subagent) failed to connect because Chrome remote debugging (`DevToolsActivePort`) was not active on the host; visual layout & keyboard drawer interactions remain to be inspected in a live Chrome session.

### Phase R3 — Meeting List, Ingest Workflow & Job Polling (2026-12-04)
- Created `HistoryRail.tsx` (+ CSS) wired to `GET /api/meetings`, real-time search by title/source name, active selection, retry on error, and delete trigger backed by native `<dialog>` modal `ConfirmDialog.tsx` (`DELETE /api/meetings/{id}`).
- Created `IntakeSheet.tsx` (+ CSS) with 3-mode `role="tablist"` (`Upload audio`, `Upload transcript`, `Paste text`), browser-side extension/empty/15 MB audio validation (`src/utils/validation.ts`), local `.txt`/`.vtt`/`.srt` file preview, missing-key/offline submit disablement, plain-language privacy notice, and abort-safe `600ms` polling stage tracker (`Transcribing -> Analyzing -> Saving`).
- Created `MeetingPreviewShell.tsx` to display loaded `MeetingDetailResponse` (summary, overview counts, timestamped transcript) on selection or job completion prior to Phase R4's full interactive workspace.
- Verified: `npm.cmd run build` (`tsc --noEmit && vite build` in `415ms`), `node --test tests/validation.test.ts` (`4 pass`), core offline pytest (`48 passed, 2 deselected`), FastAPI backend pytest (`7 passed`), and live Uvicorn HTTP `200` on `/` & `/api/meetings`; live Chrome visual & interactive verification remains NOT RUN (awaiting Chrome remote debugging or Phase R5 check).

### Phase R4 — Analysis Detail, Inline Editing & Exports (2026-12-04)
- Created `MeetingWorkspace.tsx` (+ CSS), `ActionItemsSection.tsx` (+ CSS), `TranscriptPane.tsx` (+ CSS), `StatusBadge.tsx`, `src/utils/evidence.ts`, and `tests/evidence.test.ts`; removed superseded `MeetingPreviewShell.tsx`.
- Implemented Summary, Key Points, Open Questions, Next Meeting, Decisions with `"Quote found in the transcript"` / `"Check this one"` SVG+text badges, and Markdown / PDF / JSON export links (`/api/meetings/{id}/export`).
- Implemented the Evidence Trail: clicking `"Show in transcript"` highlights exact `[start, end)` `evidence_span` characters safely via React `<mark>` nodes (smooth scroll honoring `prefers-reduced-motion`), shows `"Couldn't locate the quote"` when `evidence_span` is `null`, and switches mobile `< 960px` view to Transcript with `"Back to item"` focus return.
- Implemented Action Items filters (`All | Unassigned | Needs checking`), inline edit form (`task`, `owner`, `deadline_text`, `priority`), `+ Add action item`, immediate `PUT /api/meetings/{id}/action-items` persistence, rollback on error, and Undo restore banner on removal.
- Verified: `npm.cmd run build` (`tsc --noEmit && vite build` in `443ms`), `node --test tests/validation.test.ts tests/evidence.test.ts` (`6 pass`), core offline pytest (`48 passed, 2 deselected`), and FastAPI backend pytest (`7 passed`); live browser visual & interaction check awaits Chrome remote debugging or Phase R5 E2E verification.

### Phase R5 — End-to-End Verification, Polish & Docs (2026-12-04)
- Applied final polish: keyed `ActionItemsSection` & `TranscriptPane` by `meeting.id` to isolate edit/undo state across meeting switches, and added ArrowLeft/Right keyboard tab focus navigation to `IntakeSheet`.
- Updated `README.md` with React + FastAPI dev/prod setup, test instructions, and architecture/structure notes alongside the preserved Streamlit (`app/main.py`) fallback.
- Ran full regression & live E2E checks: `npm.cmd run build` (`368ms`), `node --test` (`6 pass`), offline Python suite (`48` core + `7` FastAPI API + `2` Streamlit UI = `57 passed`), live Uvicorn + Gemini HTTP E2E flow (`GET /`, `/api/health`, `/api/jobs/text`, `evidence_span`, `PUT` edit preserving `grounded=True`, PDF/MD export, `DELETE`), and secret/diff scan (`0` secrets, `0` changes in `src/` or `app/`).
- Live visual inspection via Chrome DevTools MCP remains NOT RUN (remote debugging `DevToolsActivePort` was unavailable on the host).

### Phase R6 — Visual Redesign (`frontend/` Only, 2026-12-04)
- Replaced design plan (`docs/UI_DESIGN.md`) and logged `D-019`: Pale Sage Ivory (`#E5E8CE`) canvas, Muted Forest Sage (`#789575`) decorative display/circles, Soft Meadow Ivory (`#F4F6E8`) panels, Mist Sage Tint (`#D6DEC4`) transcript pane, Warm Amber Wash (`#F5E2B2`) evidence highlights, Deep Forest Ink (`#1A2B1D`), Pine Slate (`#3B4D3D`), Moss Border (`#556854`), Canopy Green (`#1D5E2A`), Harvest Amber (`#8A4500`), Pebble Slate (`#434E44`).
- Added `scripts/check_contrast.py` verifying all 20 UI/text/border/focus pairs pass WCAG AA (`11.91:1`, `13.64:1`, `10.73:1`, `11.66:1`, etc., while `#789575` on `#E5E8CE` at `2.64:1` is confined strictly to `aria-hidden` display text and decorative circles).
- Replaced `@fontsource/bitter` with `@fontsource/anton` (`5.3.0`) + `@fontsource/ibm-plex-sans` (`5.3.0`); replaced persistent left sidebar with top bar + focus-trapped slide-over `History` drawer; added `HeroSection.tsx` (`CLEARER` / `MEETINGS` + original SVG stylized transcript card + 3 circular badges), accessible drag-and-drop `IntakeSheet` drop zone + file chip, `RecentNotes.tsx`, pill filters/badges, and Export pill menu (`server/`, `src/`, `app/` completely untouched).
- Verified: `npm.cmd run build` (`402ms`), `node --test` (`8/8`), `scripts/check_contrast.py` (`20/20 PASS`), `57` Python tests (`48` core + `9` API/UI), and `frontend/dist` scan (`20` React/SVG XML namespace/react.dev error strings, `0` external asset URLs, `0` `AIza`, `2` UI label occurrences of `"GEMINI_API_KEY"`). Live visual appearance is NOT VISUALLY VERIFIED yet (awaiting user screenshots).

## Deployment and Verification

### Phase Checklist
- [x] Phase D0: Audit and plan (`docs/DEPLOYMENT_PLAN.md`, `docs/TEST_PLAN.md`)
- [x] Phase D1: Baseline verification & split `requirements.txt` / `requirements-dev.txt`
- [x] Phase D1b: Remove Streamlit (`app/`, `tests/test_ui.py`, dev deps; React + FastAPI only)
- [x] Phase D2: Production hardening (`server/` & `frontend/` auth, rate limits, headers, startup)
- [x] Phase D3: Render packaging (`Dockerfile`, `.dockerignore`, `render.yaml`, `scripts/smoke_test.py`, `docs/DEPLOY_RENDER.md`)
- [ ] Phase D4: Evaluation & full testing campaign (`eval/cases_extra/`, WER, latency, chunking, robustness, `docs/RESULTS_PACK.md`)
- [ ] Phase D5: Live Render verification & final delivery (`v2.0` tag on `deploy/render`)

### Phase D0 — Audit and Plan (2026-12-05)
- Verified `feature/react-ui` contained R0–R6 (`19ff824`) with a clean working tree and created local branch `deploy/render`.
- Re-verified official Render documentation (`render.com/docs/free`, `web-services`, `docker`, `python-version`, `blueprint-spec`, `how-render-handles-ddos-attacks`) and Gemini API Terms (`ai.google.dev/terms`).
- Audited `requirements.txt` (64 lines mixing `pytest`, `streamlit`, `pandas`, `pyarrow`, and Windows-only `colorama==0.4.6`) and recorded `D-020` choosing a multi-stage `Dockerfile` (`node:24-slim` + `python:3.14-slim`, single Uvicorn worker).
- Created `docs/DEPLOYMENT_PLAN.md` (15-row risk & mitigation table) and `docs/TEST_PLAN.md` (20-row verification matrix and 150-call Gemini API budget allocation). No application code modified; 0 live Gemini API calls used.

### Phase D1 — Baseline Verification & Requirements Split (2026-12-05)
- **Doc Fixes:** Replaced unverified 30s Render edge timeout note in `docs/DEPLOYMENT_PLAN.md` with verbatim Render quotes (100-minute HTTP response limit from `render-vs-heroku-comparison` / `why-does-my-render-app-time-out-after-30-seconds`; `750 Free instance hours`, `0.1 CPU / 512 MB RAM`, 15-min idle spin-down, ~1-min spin-up, ephemeral filesystem from `render.com/docs/free`; `X-Forwarded-Proto` marked UNVERIFIED). Updated `docs/TEST_PLAN.md` real-audio budget for up to 5 files (`0–30` calls, total `66–98 / 150`).
- **Environment Recorded:** Windows `10.0.26300.0`, Python `3.14.7`, Node `v24.19.0`, `npm.cmd` `11.17.0`, `Docker not installed`.
- **Requirements Split (`D-021`):** Split `requirements.txt` (37 runtime-only pinned packages, zero `colorama`/dev/Streamlit) and `requirements-dev.txt` (`-r requirements.txt` + 27 dev/test/Streamlit packages with `colorama==0.4.6; sys_platform == "win32"`). Verified clean runtime-only venv booted `server.app:app` (`/api/health` `200 OK`) and clean dev venv passed `57 passed, 2 deselected in 11.30s`.
- **Suites, Audits, Coverage & Memory:** Core pytest `48 passed, 2 deselected`, API+UI pytest `9 passed` (`57` total), Node frontend tests `8/8`, `tsc --noEmit` exit `0`, `vite build` (`419ms`, 45 modules), `compileall` exit `0`, `scripts/check_contrast.py` `20/20`, `npm audit` `0` vulnerabilities, `pip-audit` `No known vulnerabilities found` (runtime & dev), `pyflakes` `5` unused imports (`src/`/`scripts/` untouched), pure-Python `coverage --timid` `87%` (`2098` stmts, `283` missed across `src/` & `server/`), secret scan (`0` real keys / external URLs), `npm ci` clean (`added 27 packages in 3s`), and `Get-Process` server memory (`119.92 MB` idle, `120.55 MB` after list, `132.79 MB` after `52,881`-byte PDF export; all `< 300 MB`). `0` live Gemini calls used.

### Phase D1b — Remove Streamlit (React + FastAPI Only, 2026-12-05)
- **Files Deleted:** Removed `app/` (`app/main.py`, `app/.gitkeep`) and `tests/test_ui.py` (`D-022`). `master` (`v1.0`) retains the original Streamlit prototype untouched in git history.
- **Dependencies Cleaned:** Recomputed `requirements-dev.txt` closure without Streamlit — kept `-r requirements.txt` (unchanged at 37 runtime packages) + `pytest==9.2.0`, `httpx==0.29.0`, `httpcore==1.0.9`, `coverage==7.18.0`, `pyflakes==4.1.0`, `iniconfig==2.3.1`, `packaging==26.4`, `pluggy==1.7.0`, `Pygments==2.21.0`, and `colorama==0.4.6; sys_platform == "win32"`; removed `streamlit`, `pandas`, `pyarrow`, `pydeck`, `altair`, `watchdog`, and 12 other Streamlit-only deps.
- **Docs Updated:** Updated `README.md`, `CONTEXT.md`, `PROGRESS.md`, `DECISIONS.md` (`D-022`), `docs/ARCHITECTURE.md`, `docs/DEMO_SCRIPT.md`, `docs/VIVA_QA.md`, `docs/TEST_PLAN.md` (removed `T-03`, totals `55` Python + `8` frontend), and `docs/DEPLOYMENT_PLAN.md` (audited `GEMINI.md`, `RULES.md`, `pytest.ini`, `.gitignore` — 0 Streamlit references).
- **Working-Tree Audit:** 48 remaining `streamlit`/`app/main.py`/`AppTest`/`pandas` matches verified across the working tree — all in preserved historical sections (`PROGRESS.md`, `PLAN.md`, `DECISIONS.md`), explicit historical v1.0 notes (`CONTEXT.md`, `README.md`, `docs/ARCHITECTURE.md`, `docs/VIVA_QA.md`), or untouched `src/logger.py:19` comment (`0` Streamlit imports in `src/` or `server/`).
- **Verification:** Clean `requirements-dev.txt` venv (`pip list` free of Streamlit/`pandas`) passed `55 passed, 2 deselected` (`48` core + `7` FastAPI), pure-Python `coverage --timid` `86%` (`2098` stmts, `284` missed), `pyflakes` `5` pre-existing unused imports (`src/`/`scripts/`), `pip-audit` `0` vulnerabilities (`requirements.txt` and `requirements-dev.txt` env); frontend `tsc --noEmit`, `vite build` (`408ms`), and Node unit tests (`8 / 8`); `compileall` exit `0`; clean runtime-only venv booted `GET /api/health` (`200`). `0` live Gemini calls used.

### Phase D2 — Production Hardening (`server/` & `frontend/`, 2026-12-05)
- **Server Config & Startup (`server/config.py`, `server/db.py`, `server/app.py`):** Added env config (`APP_ENV`, `HOST`, `PORT`, `DATABASE_PATH`, `APP_PASSCODE`, `ALLOW_OPEN_ACCESS`, `SESSION_SECRET`, `DEMO_READONLY`, `DAILY_JOB_LIMIT`, login/job rate limits, `TRUSTED_PROXY_HOPS`, `CSP_MODE`, `SEED_DEMO`), fail-closed startup guard in production without `APP_PASSCODE`, ephemeral `SESSION_SECRET` warning (without printing secret), SQLite directory creation + `WAL`/`busy_timeout=5000` + empty-DB `SEED_DEMO`, request-ID access logging (`0` secrets/transcript text logged), `/docs`/`/redoc`/`/openapi.json` returning `404` (including SPA catch-all exclusion) + cross-origin CORS disabled in production, and security headers (`Content-Security-Policy` / `Report-Only`, `nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`, HTTPS-only `HSTS`, asset/API cache policies).
- **Auth, CSRF & Bounded Limiters (`server/security.py`, `server/routes.py`, `server/schemas.py`):** Implemented HMAC-SHA256 `HttpOnly` `SameSite=Strict` (`Secure` over HTTPS, 8h TTL) cookies (`mn_session`), `GET /api/auth/status`, `POST /api/auth/login` (constant-time passcode check + per-IP failure lockout), `POST /api/auth/logout`, `Origin`/`Referer`/`Host` + `Sec-Fetch-Site` CSRF check on all `POST`/`PUT`/`DELETE`, right-hand `TRUSTED_PROXY_HOPS` `X-Forwarded-For` parsing, bounded LRU `SlidingWindowLimiter` / `LoginThrottle` (`<= 2048` IPs), constant-memory `DailyJobCounter` (UTC midnight + restart reset), and `DEMO_READONLY` `403` guards.
- **React UI (`frontend/`):** Added `LoginScreen` (+ CSS matching Editorial Sage palette, zero inline styles), `Sign out` pill button, `DEMO_READONLY` disabled write controls (viewing & exports preserved), deployed-mode privacy & ephemeral-storage warning banner, `getAuthStatus` startup check, `401` session-expired return-to-login handling, and `frontend/src/utils/auth.ts` (`frontend/tests/auth.test.ts`).
- **Verification:** `62` offline Python tests (`48` core + `7` API + `7` D2 security in `tests/test_security.py`, including automated `frontend/dist` strict-CSP scan), `11 / 11` frontend Node tests (`8` existing + `3` auth), `tsc --noEmit` + Vite build (`48 modules`, `356ms`), `compileall` exit `0`, and `10 / 10` live-server HTTP security probes against real local production Uvicorn processes (`0` live Gemini calls).

### Phase D2 Follow-ups — Proxy/HTTPS CSRF, Uvicorn `--no-proxy-headers`, Lockout & Readonly UI (2026-12-06)
- **Proxy/HTTPS & Uvicorn Non-Conflict (`server/security.py`, `server/app.py`):** Kept `verify_same_origin_csrf` strictly host-only (never comparing `Origin`/`Referer` URL scheme against app internal `http` behind Render TLS termination); configured `uvicorn` with `proxy_headers=False` (`--no-proxy-headers`) so `ProxyHeadersMiddleware` does not rewrite `scope["client"]` or `scope["scheme"]` before `resolve_client_ip`.
- **Login Lockout Config (`server/config.py`, `.env.example`, `docs/DEPLOYMENT_PLAN.md`):** Renamed env settings to `LOGIN_MAX_ATTEMPTS` (default `5`), `LOGIN_WINDOW_SECONDS` (default `300`), and `LOGIN_LOCKOUT_SECONDS` (default `300`); documented shared-bucket risk if `TRUSTED_PROXY_HOPS` is misconfigured.
- **`DEMO_READONLY` Write Controls (`frontend/src/utils/auth.ts`, `IntakeSheet.tsx`, `ActionItemsSection.tsx`, `HistoryRail.tsx`):** Extracted pure helpers (`getIntakeWriteControls`, `canEditOrAddActionItem`, `canDeleteMeeting`) and wired `inputsDisabled` / `submitDisabled` across all Intake, Action Item, and History write controls.
- **Verification:** `65 passed, 2 deselected` offline Python tests (`+3` in `tests/test_security.py`), `11 / 11` frontend Node tests (with expanded `DEMO_READONLY` assertions across all 3 write components), `tsc --noEmit` + Vite build (`48 modules`, `377ms`), `compileall` exit `0`, `pyflakes` `0` warnings in `server/` & `tests/` (`5` pre-existing unused imports in `src/` & `scripts/summarize_cli.py`), and `11 / 11` live HTTP security probes including simulated `X-Forwarded-Proto: https` + `--no-proxy-headers` (`0` live Gemini calls).

### Phase D3 — Render Packaging, Smoke Script & Staged Rehearsal (2026-12-06)
- **Container & Blueprint Packaging (`Dockerfile`, `.dockerignore`, `render.yaml`):** Created multi-stage `Dockerfile` (`node:24-slim` builds `frontend/dist`, `python:3.14-slim` installs `requirements.txt`, copies `src/`, `server/`, `samples/demo_seed_meeting.json`, `frontend/dist/`, runs non-root `appuser` with `--workers 1 --no-proxy-headers`, `DATABASE_PATH=/tmp/meetings.db`). Created `.dockerignore` (retaining `frontend/package-lock.json` and `samples/demo_seed_meeting.json`) and `render.yaml` (`type: web`, `runtime: docker`, `plan: free`, `autoDeployTrigger: "off"`, `healthCheckPath: /api/health`, `sync: false` for `GEMINI_API_KEY`/`APP_PASSCODE`, `generateValue: true` for `SESSION_SECRET`, verified against `render.com/docs/blueprint-spec.md`). Updated `.gitignore` (`data/*` + `!data/.gitkeep`, `samples/real/`, `eval/real/`, media extensions).
- **Smoke Test & Docs (`scripts/smoke_test.py`, `docs/DEPLOY_RENDER.md`, `README.md`, `DECISIONS.md` `D-024`):** Added stdlib smoke runner reading `BASE_URL` and `SMOKE_PASSCODE` from env vars (never printed) and checking health, headers, `/docs` `404`, `401`, `HttpOnly`/`SameSite=Strict` cookie login, HTTPS-proxy `Secure`/`HSTS`, CSRF `403`, seeded/live exports, `evidence_span`, `PUT` edit, cleanup delete, and logout. Added `docs/DEPLOY_RENDER.md` covering push workflow, Blueprint setup, secret entry, cold starts, build logs, key rotation, and `DEMO_READONLY`.
- **Rehearsal (`DOCKER BUILD NOT TESTED`):** Docker is not installed locally; verified all `8` `Dockerfile` `COPY`/stage paths exist, staged a clean temp runtime directory containing only runtime image files, installed `requirements.txt` in a fresh temp virtualenv, booted `--workers 1 --no-proxy-headers` production Uvicorn, and passed `scripts/smoke_test.py` (`16 / 16 PASSED`; `2 / 150` live Gemini calls logged to `data/api_calls.log`, `148` remaining).
- **Offline Verification:** `65 passed, 2 deselected` Python tests, `11 / 11` frontend Node tests, `tsc --noEmit` + Vite build, `compileall`, and `pyflakes`. `src/` remains completely untouched.

### Phase D3b — Blueprint Branch & Deployment Guide Additions (2026-12-06)
- **`render.yaml`:** Added explicit `branch: deploy/render` on the `clearer-meetings` web service and re-verified all fields (`services`, `type`, `runtime`, `name`, `branch`, `plan`, `autoDeployTrigger`, `healthCheckPath`, `envVars`, `key`, `value`, `sync`, `generateValue`) against `https://render.com/docs/blueprint-spec.md`.
- **`docs/DEPLOY_RENDER.md`:** Added **"Before You Push"** (`git remote -v` + `git remote add origin ...`, full list of tracked public sample/audio files `samples/sample_meeting.ext.mpeg`, `samples/demo_seed_meeting.json`, `eval/`, and login lockout + `TRUSTED_PROXY_HOPS` warning before D5 calibration), **"If Render Asks for Payment Details for a Blueprint"** (manual `New > Web Service` steps verified against Render docs with full non-secret + placeholder env var table and `Auto-Deploy: Off`), and the **First-Build & Deploy Troubleshooting Table** covering wheel builds, `npm ci`, health checks/ports, `502`, login loops, and CSP console errors. No application code modified; `0` live Gemini calls used.

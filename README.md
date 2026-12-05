# AI-Powered Meeting Summarization and Action Item Extraction

Final-year capstone project built with a **React + TypeScript + FastAPI** web workspace. It converts meeting audio files or text/subtitle transcripts into structured, evidence-grounded summaries, key decisions, and prioritized action items (`task`, `owner`, `deadline_text`, `priority`), persists history locally in SQLite, highlights supporting quotes inline inside the transcript (**Evidence Trail**), supports human editing, and exports reports to Markdown, PDF, and JSON.

*(Historical note: the initial `v1.0` capstone prototype on branch `master` used a Streamlit frontend and remains preserved in git history under tag `v1.0`.)*

---

## Privacy Notice

> **Important:** Uploaded meeting audio files and transcript text are transmitted over HTTPS to **Google's Gemini API** for transcription and structured extraction. Processed meeting records and transcripts are stored in SQLite (`data/meetings.db` locally, or ephemeral temp storage in cloud demos). Temporary upload files are deleted immediately after processing. Never commit your `.env` file or API keys.

---

## Features

- **Multiple Input Paths:**
  - **Audio upload** (`.wav`, `.mp3`, `.mpeg`, `.mpga`, `.aac`, `.aiff`, `.ogg`, `.flac`, `.m4a`, `.opus`, `.webm`) via `GeminiAudioTranscriber` behind an abstract `Transcriber` interface.
  - **Transcript file upload** (`.txt`, `.vtt`, `.srt`) parsed offline (handles UTF-8 & UTF-8-BOM, strips cue headers/numbers, preserves timestamps and `Speaker: text` labels without inventing missing ones).
  - **Pasted plain text** with offline preview parsing even when `GEMINI_API_KEY` is not configured.
- **Structured & Grounded LLM Extraction:**
  - Strict JSON schema validation with Pydantic (`RawMeetingAnalysis` -> verified `MeetingAnalysis`), up to 3 validation-feedback retries, and exponential backoff on `429`/5xx/network errors.
  - **Anti-hallucination safeguards:** prompt-level data-boundary delimiters (`<<<BEGIN_MEETING_TRANSCRIPT_DATA>>>`), deterministic quote grounding (`difflib` sliding-window ratio `>= 0.90`), and deterministic owner verification (unverified owners cleared to `None` and flagged).
  - Segment-aligned chunking (`CHUNK_CHAR_LIMIT=400000`, configurable) for exceptionally long transcripts.
- **React + FastAPI Editorial Web UI (`frontend/`, `server/`):**
  - Top-bar navigation with a focus-trapped slide-over **History** drawer (`data/meetings.db`), title search, and `<dialog>` delete confirmation.
  - Accessible drag-and-drop 3-mode intake with 15 MB browser pre-check, streaming 15 MB server cap, and live `Transcribing -> Analyzing -> Saving` stage polling.
  - **Evidence Trail:** `"Show in transcript"` scrolls to and highlights the exact server-computed character `evidence_span` inside the transcript via safe React `<mark>` slices.
  - Filterable (`All | Unassigned | Needs checking`) inline action-item editor with Undo and self-hosted `@fontsource/anton` + `@fontsource/ibm-plex-sans` fonts (zero external browser requests).
- **Exports:** One-click download of **Markdown (`.md`)**, **PDF (`.pdf` via `fpdf2`)**, and **JSON (`.json`)** with zero extra API calls.

---

## Architecture Overview

1. **Ingestion (`src/transcriber.py`):** Abstract `Transcriber` interface with offline parsers (`PlainTextTranscriber`, `VttTranscriber`, `SrtTranscriber`) and `GeminiAudioTranscriber` (inline `types.Part.from_bytes` up to 15 MB raw bytes).
2. **LLM Extraction & Grounding (`src/summarizer.py`, `src/prompts.py`, `src/schemas.py`):** Extracts `RawMeetingAnalysis` at `temperature=0.1`, verifies evidence quotes and owner names deterministically in Python, and produces `MeetingAnalysis` + `GroundingStats`.
3. **Orchestration (`src/pipeline.py`):** `MeetingPipeline` coordinates `Transcribing -> Analyzing -> Saving`, sanitizes filenames, cleans up temp upload files in `finally`, and maps failures to user-friendly `PipelineError`.
4. **Storage (`src/storage.py`):** Parameterized `sqlite3` persistence with context-managed connections and Pydantic re-validation on read.
5. **Export (`src/exporter.py`):** Pure `to_markdown`, `to_pdf_bytes`, and `to_json` formatters.
6. **Backend API (`server/`):** FastAPI wrapper exposing `/api/health`, `/api/jobs/audio`, `/api/jobs/text`, `/api/jobs/{job_id}`, `/api/meetings`, action-item replacement (`apply_action_item_edits`), and exports, serving `frontend/dist` on the same origin.
7. **Frontend (`frontend/`):** React 19 + TypeScript + Vite editorial sage workspace.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/UI_DESIGN.md](docs/UI_DESIGN.md), and [docs/API.md](docs/API.md) for architecture, visual design, and REST API specs.

---

## Windows Setup (Step by Step)

Verified on **Windows 11** with **Python 3.14.7** and **Node.js v24.19.0**.

1. **Clone / open the repository** in PowerShell and move into the project folder.
2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Install pinned dependencies:**
   - Runtime only (production API + pipeline):
     ```powershell
     python -m pip install -r requirements.txt
     ```
   - Development & testing (includes `pytest`, `httpx`, `coverage`, `pyflakes`):
     ```powershell
     python -m pip install -r requirements-dev.txt
     ```
4. **Configure environment variables:**
   Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item .env.example .env
   ```
   Open `.env` and set your Gemini API key (and optional overrides):
   ```env
   GEMINI_API_KEY=your_api_key_here
   LLM_MODEL=gemini-2.5-flash
   TRANSCRIBE_MODEL=gemini-2.5-flash
   CHUNK_CHAR_LIMIT=400000
   ```
   > **Never commit `.env` to Git.** It is already listed in `.gitignore`.
5. **(Optional) Verify API connectivity:**
   ```powershell
   .\.venv\Scripts\python.exe scripts/check_api.py
   ```

---

## How to Run the App (React + FastAPI)

*(Note: invoke `npm.cmd` in PowerShell if execution policy blocks `npm.ps1`.)*

1. **Build the React frontend bundle:**
   ```powershell
   cd frontend
   npm.cmd ci
   npm.cmd run build
   cd ..
   ```
2. **Start the local FastAPI server (serves both `/api/*` and `frontend/dist`):**
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

*(For active frontend development with Vite HMR: run Uvicorn on port `8000` in one terminal and `cd frontend; npm.cmd run dev` in a second terminal, then open `http://127.0.0.1:5173`.)*

### CLI Utilities
- Transcribe audio/text file to `data/transcripts/`:
  ```powershell
  .\.venv\Scripts\python.exe scripts/transcribe_cli.py samples/sample_meeting.ext.mpeg
  ```
- Summarize saved transcript JSON or `.txt`/`.vtt`/`.srt` to `data/analyses/`:
  ```powershell
  .\.venv\Scripts\python.exe scripts/summarize_cli.py data/transcripts/sample_meeting.ext_transcript.json
  ```
- Seed a pre-saved real demo record into SQLite without calling the API (backup for live demos):
  ```powershell
  .\.venv\Scripts\python.exe scripts/seed_demo.py
  ```

---

## How to Run Tests

### Offline Unit, API & Frontend Tests (No API Calls)
Requires `requirements-dev.txt` installed (`65` offline Python tests = `48` core + `7` FastAPI API + `10` D2/proxy/lockout security):
```powershell
.\.venv\Scripts\python.exe -m pytest -v -m "not integration"
```
Frontend TypeScript check, Vite build & Node unit tests (`11` tests):
```powershell
cd frontend
npm.cmd run build
node --test tests/*.test.ts
cd ..
```
*(Note: If running inside a restricted sandbox where Starlette `TestClient` blocks local socket pairs, run `tests/test_api.py` directly outside the sandbox.)*

### Live API Integration Tests (Uses API Quota)
Requires `GEMINI_API_KEY` in `.env` and `samples/sample_meeting.*` (plus `data/transcripts/sample_meeting.ext_transcript.json` for the ground-truth summarizer test):
```powershell
.\.venv\Scripts\python.exe -m pytest -v -m integration
```

---

## How to Run the Evaluation

The frozen 5-case synthetic evaluation suite lives in `eval/` (see `eval/README.md` for metric definitions) and writes results to [docs/EVALUATION.md](docs/EVALUATION.md):

- **Run live evaluation (5 API calls, 1 per case):**
  ```powershell
  .\.venv\Scripts\python.exe scripts/run_eval.py
  ```
- **Recompute report from saved raw runs in `data/eval_runs/` (0 API calls):**
  ```powershell
  .\.venv\Scripts\python.exe scripts/run_eval.py --recompute
  ```

---

## Deploying to Render (Free Tier)

The project includes a multi-stage `Dockerfile` (`node:24-slim` + `python:3.14-slim`), `.dockerignore`, and a `render.yaml` Blueprint (`runtime: docker`, `plan: free`, `autoDeployTrigger: "off"`, `/api/health` readiness check).

- Never commit real/private audio files: keep them in gitignored `samples/real/` or `eval/real/` (`samples/sample_meeting.ext.mpeg` is the synthetic tracked sample).
- Store `GEMINI_API_KEY` and `APP_PASSCODE` only as Render Dashboard secret environment variables (`SESSION_SECRET` is auto-generated).
- After deployment, verify the public URL with `scripts/smoke_test.py` (`SMOKE_PASSCODE` in env, never printed).

See [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md) for full push, Blueprint setup, cold-start, log inspection, and key-rotation steps.

---

## Project Structure

```text
.
├── .dockerignore                # Keeps container lean; excludes .env, data/, samples/real/, tests/
├── .env.example                 # Environment variable placeholders (never commit .env)
├── .gitignore                   # Excludes .env, .venv, caches, data/* (except .gitkeep), samples/real/, eval/real/, frontend/dist
├── Dockerfile                   # Multi-stage build (node:24-slim -> python:3.14-slim, non-root, --workers 1 --no-proxy-headers)
├── render.yaml                  # Render Free Tier Docker Blueprint (manual deploy trigger)
├── pytest.ini                   # Pytest config & integration marker
├── requirements.txt             # Pinned runtime-only Python dependencies
├── requirements-dev.txt         # Dev & testing Python dependencies (-r requirements.txt + pytest/httpx/coverage/pyflakes)
├── README.md                    # Project documentation
├── CONTEXT.md                   # Architecture, schemas, and constraints memory
├── DECISIONS.md                 # Engineering decisions log (D-001..D-024)
├── PLAN.md                      # Initial v1.0 phase plan
├── PROGRESS.md                  # Phase checklist and project status
├── RULES.md                     # Anti-hallucination engineering rules
├── server/                      # FastAPI REST API wrapping src/
├── frontend/                    # React 19 + TypeScript + Vite editorial web UI
├── docs/
│   ├── API.md                   # FastAPI 9-endpoint specification
│   ├── UI_DESIGN.md             # Editorial sage UI tokens, layout & WCAG contrast audit
│   ├── ARCHITECTURE.md          # Mermaid component, sequence, and safety diagrams
│   ├── DEMO_SCRIPT.md           # 6-7 minute viva demo guide + offline backup plan
│   ├── DEPLOY_RENDER.md         # Step-by-step Render free-tier Blueprint deployment guide
│   ├── DEPLOYMENT_PLAN.md       # Render free-tier plan & risk matrix
│   ├── TEST_PLAN.md             # Verification matrix & Gemini call budget
│   ├── EVALUATION.md            # Measured 5-case evaluation results and limitations
│   ├── VIVA_QA.md               # 20 examiner Q&As grounded in project artifacts
│   └── screenshots/             # UI screenshot placeholders (to be added by author)
├── eval/
│   ├── README.md                # Frozen matching rules & metric definitions
│   ├── cases/                   # 5 synthetic evaluation transcripts
│   └── ground_truth/            # 5 frozen ground-truth JSON expectations
├── samples/
│   ├── sample_meeting.ext.mpeg  # Sample meeting audio (1.13 MB)
│   └── demo_seed_meeting.json   # Pre-saved real sample output for offline demo fallback
├── scripts/
│   ├── check_api.py             # Gemini model listing & tiny text smoke test
│   ├── check_contrast.py        # WCAG 2.1 contrast checker for UI tokens
│   ├── transcribe_cli.py        # CLI transcription helper
│   ├── summarize_cli.py         # CLI summarization helper
│   ├── run_eval.py              # Frozen evaluation runner & report generator
│   ├── seed_demo.py             # Offline SQLite demo seeder
│   └── smoke_test.py            # Production HTTP & cookie/CSRF smoke test (local or Render URL)
├── src/
│   ├── __init__.py
│   ├── config.py                # .env loader & Settings
│   ├── logger.py                # Safe stdlib logger
│   ├── schemas.py               # Pydantic transcript & analysis models
│   ├── prompts.py               # System instructions & delimiter templates
│   ├── transcriber.py           # Transcriber ABC, text/VTT/SRT parsers, Gemini audio
│   ├── summarizer.py            # Gemini extraction, chunking, grounding & owner checks
│   ├── pipeline.py              # UI-independent pipeline & temp file cleanup
│   ├── storage.py               # SQLite CRUD & action-item edit logic
│   ├── exporter.py              # Markdown, PDF (fpdf2), and JSON export
│   └── evaluator.py             # Evaluation matcher & metric aggregation
└── tests/
    ├── fixtures/                # Synthetic unit fixtures + ground_truth_sample_meeting.json
    ├── test_transcriber.py
    ├── test_summarizer.py
    ├── test_storage.py
    ├── test_pipeline.py
    ├── test_exporter.py
    ├── test_eval.py
    └── test_api.py
```

---

## Screenshots

*(Placeholders below in `docs/screenshots/` — screenshots will be captured and added by the author before final presentation.)*

- `docs/screenshots/01_hero_and_intake.png` — Editorial sage hero, 3-mode intake card, and Recent notes.
- `docs/screenshots/02_evidence_trail.png` — Results ledger with highlighted transcript Evidence Trail and status badges.
- `docs/screenshots/03_edit_and_export.png` — Inline action-item editor (`Edited by you`) and Markdown/PDF/JSON export menu.

---

## Known Limitations

- **15 MB inline audio limit:** `GeminiAudioTranscriber` sends audio bytes inline (`types.Part.from_bytes`) and rejects files above 15 MB to stay under Gemini's 20 MB inline request ceiling; long audio chunking and the Gemini Files API are not implemented yet.
- **No speaker diarization guarantee:** Gemini audio transcription labels `Speaker 1`, `Speaker 2` only when voices are clearly distinguishable; overlapping or similar voices may omit speaker labels.
- **PDF Devanagari/complex-script limitation:** `src/exporter.py` uses `C:\Windows\Fonts\arial.ttf` when present (or core `Helvetica` Latin-1 fallback). Standard Windows `arial.ttf` lacks Hindi/Devanagari glyphs, so Devanagari text may not render in exported PDFs (non-BMP characters are replaced with `?`, and export never crashes).
- **Windows Smart App Control compatibility:** On Windows 11 with Smart App Control enforced (`VerifiedAndReputablePolicyState=1`), unsigned Cython/native binaries in `av` (`faster-whisper`) are blocked, so audio transcription uses Gemini API (`D-005`).
- **LLM non-determinism:** Even at `temperature=0.1`, LLM extraction can occasionally vary across runs (`D-011`).

## Future Work

- **Gemini Files API & long-audio support:** Upload audio >15 MB via `client.files.upload()` (up to 2 GB) or split long recordings cleanly.
- **Optional local Whisper backend:** Plug a local `faster-whisper` implementation into the existing `Transcriber` interface in environments without Smart App Control restrictions for fully offline processing.
- **External task & calendar integrations:** Export action items directly to Jira, Linear, Trello, or Google Calendar.
- **Configurable output language & Unicode PDF fonts:** Bundle/configure Noto Sans / Nirmala-compatible TTF font subsets and explicit translation controls for multilingual teams.

# AI-Powered Meeting Summarization and Action Item Extraction

Final-year capstone project built in Python with a **React + FastAPI** web workspace (and a preserved **Streamlit** fallback UI in `app/main.py`). It converts meeting audio files or text/subtitle transcripts into structured, evidence-grounded summaries, key decisions, and prioritized action items (`task`, `owner`, `deadline_text`, `priority`), persists history locally in SQLite, highlights supporting quotes inline inside the transcript, supports human editing, and exports reports to Markdown, PDF, and JSON.

---

## Privacy Notice

> **Important:** Uploaded meeting audio files and transcript text are transmitted over HTTPS to **Google's Gemini API** for transcription and structured extraction. Processed meeting records and transcripts are stored locally on your machine in SQLite (`data/meetings.db`). Temporary upload files are deleted immediately after processing. Never commit your `.env` file or API keys.

---

## Features

- **Multiple Input Paths:**
  - **Audio upload** (`.wav`, `.mp3`, `.mpeg`, `.mpga`, `.aac`, `.aiff`, `.ogg`, `.flac`, `.m4a`, `.opus`, `.webm`) via `GeminiAudioTranscriber` behind an abstract `Transcriber` interface.
  - **Transcript file upload** (`.txt`, `.vtt`, `.srt`) parsed offline (handles UTF-8 & UTF-8-BOM, strips cue headers/numbers, preserves timestamps and `Speaker: text` labels without inventing missing ones).
  - **Pasted plain text** with offline preview parsing even when `GEMINI_API_KEY` is not set.
- **Structured & Grounded LLM Extraction:**
  - Strict JSON schema validation with Pydantic (`RawMeetingAnalysis` -> verified `MeetingAnalysis`), up to 3 validation-feedback retries, and exponential backoff on `429`/5xx/network errors.
  - **Anti-hallucination safeguards:** prompt-level data-boundary delimiters (`<<<BEGIN_MEETING_TRANSCRIPT_DATA>>>`), deterministic quote grounding (`difflib` sliding-window ratio `>= 0.90`), and deterministic owner verification (unverified owners cleared to `None` and flagged).
  - Segment-aligned chunking (`CHUNK_CHAR_LIMIT=400000`, configurable) for exceptionally long transcripts.
- **Human-in-the-Loop UI & Local History:**
  - **React + FastAPI Web UI (`frontend/`, `server/`):** Responsive History Rail (`data/meetings.db`) with title search and `<dialog>` delete confirmation, 3-mode intake with 15 MB browser pre-check and live `Transcribing -> Analyzing -> Saving` stage tracker, **Evidence Trail** (`"Show in transcript"` highlighting exact character offsets inside the transcript), filterable (`All | Unassigned | Needs checking`) inline action-item editor with Undo, and self-hosted `@fontsource` fonts (zero external browser requests).
  - **Streamlit Fallback UI (`app/main.py`):** Preserved `v1.0` interface with sidebar SQLite history, `st.form` action-item editor, and download buttons.
- **Exports:** One-click download of **Markdown (`.md`)**, **PDF (`.pdf` via `fpdf2`)**, and **JSON (`.json`)**.

---

## Architecture Overview

1. **Ingestion (`src/transcriber.py`):** Abstract `Transcriber` interface with offline parsers (`PlainTextTranscriber`, `VttTranscriber`, `SrtTranscriber`) and `GeminiAudioTranscriber` (inline `types.Part.from_bytes` up to 15 MB raw bytes).
2. **LLM Extraction & Grounding (`src/summarizer.py`, `src/prompts.py`, `src/schemas.py`):** Extracts `RawMeetingAnalysis` at `temperature=0.1`, verifies evidence quotes and owner names deterministically in Python, and produces `MeetingAnalysis` + `GroundingStats`.
3. **Orchestration (`src/pipeline.py`):** `MeetingPipeline` coordinates `Transcribing -> Analyzing -> Saving`, sanitizes filenames, cleans up temp upload files in `finally`, and maps failures to user-friendly `PipelineError`.
4. **Storage (`src/storage.py`):** Parameterized `sqlite3` persistence with context-managed connections and Pydantic re-validation on read.
5. **Export (`src/exporter.py`):** Pure `to_markdown`, `to_pdf_bytes`, and `to_json` formatters.
6. **Backend API (`server/`):** FastAPI wrapper exposing `/api/health`, `/api/jobs/audio`, `/api/jobs/text`, `/api/jobs/{job_id}`, `/api/meetings`, action-item replacement, and exports, bound strictly to `127.0.0.1`.
7. **Frontend (`frontend/` & fallback `app/main.py`):** React 19 + TypeScript + Vite editorial workspace (`frontend/`) alongside the original Streamlit app (`app/main.py`).

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/UI_DESIGN.md](docs/UI_DESIGN.md), and [docs/API.md](docs/API.md) for architecture, visual design, and REST API specs.

---

## Windows Setup (Step by Step)

Verified on **Windows 11** with **Python 3.14.7**.

1. **Clone / open the repository** in PowerShell and move into the project folder.
2. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
3. **Install pinned dependencies:**
   ```powershell
   python -m pip install -r requirements.txt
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

## How to Run the App

### Option A: React + FastAPI Web App (Recommended)

Verified on **Windows 11** with **Python 3.14.7** and **Node.js v24.19.0** *(note: invoke `npm.cmd` if PowerShell blocks `npm.ps1`)*.

1. **Build the React frontend bundle:**
   ```powershell
   cd frontend
   npm.cmd install
   npm.cmd run build
   cd ..
   ```
2. **Start the local FastAPI server (serves both `/api/*` and `frontend/dist`):**
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

*(For active frontend development with Vite HMR: run Uvicorn on port `8000` in one terminal and `cd frontend; npm.cmd run dev` in a second terminal, then open `http://127.0.0.1:5173`.)*

### Option B: Streamlit Fallback UI (`v1.0`)

From the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app/main.py
```

Open the local URL printed in the terminal (typically `http://localhost:8501`).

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
```powershell
.\.venv\Scripts\python.exe -m pytest -v -m "not integration"
```
Frontend TypeScript build & Node unit tests:
```powershell
cd frontend
npm.cmd run build
node --test tests/validation.test.ts tests/evidence.test.ts
cd ..
```
*(Note: If running inside a restricted sandbox where Starlette `TestClient` or Streamlit `AppTest` blocks local socket pairs, run `tests/test_api.py` and `tests/test_ui.py` directly outside the sandbox.)*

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

## Project Structure

```text
.
├── .env.example                 # Environment variable placeholders
├── .gitignore                   # Excludes .env, .venv, caches, data/*.db, eval_runs, etc.
├── pytest.ini                   # Pytest config & integration marker
├── requirements.txt             # Pinned Python dependencies
├── README.md                    # Project documentation
├── CONTEXT.md                   # Architecture, schemas, and constraints memory
├── DECISIONS.md                 # Engineering decisions log (D-001..D-018)
├── PLAN.md                      # Phase-by-phase plan and acceptance criteria
├── PROGRESS.md                  # Phase checklist and final project status
├── RULES.md                     # Anti-hallucination engineering rules
├── app/
│   └── main.py                  # Preserved Streamlit fallback web UI
├── server/                      # FastAPI REST API wrapping src/ (Phase R1)
├── frontend/                    # React 19 + TypeScript + Vite web UI (Phases R2-R5)
├── docs/
│   ├── API.md                   # FastAPI 9-endpoint specification
│   ├── UI_DESIGN.md             # Editorial UI tokens, wireframes & accessibility rules
│   ├── ARCHITECTURE.md          # Mermaid component, sequence, and safety diagrams
│   ├── DEMO_SCRIPT.md           # 6-7 minute viva demo guide + offline backup plan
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
│   ├── transcribe_cli.py        # CLI transcription helper
│   ├── summarize_cli.py         # CLI summarization helper
│   ├── run_eval.py              # Frozen evaluation runner & report generator
│   └── seed_demo.py             # Offline SQLite demo seeder
├── src/
│   ├── __init__.py
│   ├── config.py                # .env loader & Settings
│   ├── logger.py                # Rerun-safe stdlib logger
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
    ├── test_api.py
    └── test_ui.py
```

---

## Screenshots

*(Placeholders below in `docs/screenshots/` — screenshots will be captured and added by the author before final presentation.)*

- `docs/screenshots/01_upload_and_paste.png` — Main input tabs (`Upload audio`, `Upload transcript`, `Paste text`) and privacy notice.
- `docs/screenshots/02_results_and_grounding.png` — Summary, Decisions, Action Items table with verification badges, and Transcript tabs.
- `docs/screenshots/03_edit_and_export.png` — Editable action items form (`edited by you`) and Markdown/PDF/JSON download buttons.

---

## Known Limitations

- **15 MB inline audio limit:** `GeminiAudioTranscriber` sends audio bytes inline (`types.Part.from_bytes`) and rejects files above 15 MB to stay under Gemini's 20 MB inline request ceiling; long audio chunking and the Gemini Files API are not implemented yet.
- **No speaker diarization guarantee:** Gemini audio transcription labels `Speaker 1`, `Speaker 2` only when voices are clearly distinguishable; overlapping or similar voices may omit speaker labels.
- **PDF Devanagari/complex-script limitation:** `src/exporter.py` uses `C:\Windows\Fonts\arial.ttf` when present (or core `Helvetica` Latin-1 fallback). Standard Windows `arial.ttf` lacks Hindi/Devanagari glyphs, so Devanagari text may not render in exported PDFs (non-BMP characters are replaced with `?`, and export never crashes).
- **Windows Smart App Control compatibility:** On Windows 11 with Smart App Control enforced (`VerifiedAndReputablePolicyState=1`), unsigned Cython/native binaries in `av` (`faster-whisper`) and `pandas._libs._cyutility` (`st.dataframe`/`st.table`) are blocked. Consequently, audio transcription uses Gemini API (`D-005`) and the UI renders tables via escaped Markdown (`D-010`).
- **LLM non-determinism:** Even at `temperature=0.1`, LLM extraction can occasionally vary across runs (for example, Phase 4's end-to-end audio run dropped one decision before the Phase 5 rule 6 clarification, `D-011`).

## Future Work

- **Gemini Files API & long-audio support:** Upload audio >15 MB via `client.files.upload()` (up to 2 GB) or split long recordings cleanly.
- **Optional local Whisper backend:** Plug a local `faster-whisper` implementation into the existing `Transcriber` interface in environments without Smart App Control restrictions for fully offline processing.
- **External task & calendar integrations:** Export action items directly to Jira, Linear, Trello, or Google Calendar.
- **Configurable output language & Unicode PDF fonts:** Bundle/configure Noto Sans / Nirmala-compatible TTF font subsets and explicit translation controls for multilingual teams.

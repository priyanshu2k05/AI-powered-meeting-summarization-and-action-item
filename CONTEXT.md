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
- **Language**: Python 3.11+ (environment check: `Python 3.14.7` observed at `C:\Python314\python.exe`), virtual environment (`venv`)
- **Transcription**: `faster-whisper` (local execution, zero API cost)
- **Summarization & Action Item Extraction**: LLM via API (**Gemini API** by default); API key loaded from `.env`, never hardcoded
- **Structured Output Validation**: Pydantic (strict JSON schema validation + retry on malformed output)
- **UI**: Streamlit
- **Storage**: SQLite (meeting history)
- **Export**: Markdown + PDF
- **Testing**: `pytest`

## 3. Architecture Overview
Linear, modular pipeline orchestrated by a single service layer and presented through Streamlit:

1. **Ingestion Layer (`src/transcriber.py`)**:
   - Path A (Audio/Video): Accepts uploaded audio/video file, extracts/normalizes audio (via `ffmpeg` or `PyAV` as verified in Phase 1/2), runs `faster-whisper`, and outputs timestamped segments + full transcript text.
   - Path B (Text): Accepts pasted transcript directly and normalizes whitespace/metadata.
2. **LLM Intelligence Layer (`src/llm_extractor.py`, `src/schemas.py`)**:
   - Handles long transcripts via chunking + synthesis/merge.
   - Calls Gemini API with strict instructions for JSON output matching Pydantic schemas.
   - Enforces non-hallucination for missing fields (e.g., `"Unassigned"` / `"Not specified"` when owner or deadline is not mentioned in transcript).
   - Validates response with Pydantic and retries on validation/parse failure.
3. **Persistence Layer (`src/storage.py`)**:
   - Stores processed meetings, transcripts, summaries, decisions, and editable action items in SQLite.
4. **Export Layer (`src/exporter.py`)**:
   - Renders meeting notes (transcript optional or included, summary, decisions, action items) to downloadable Markdown (`.md`) and PDF (`.pdf`).
5. **Presentation Layer (`app/streamlit_app.py`)**:
   - Upload audio/video or paste transcript, show progress, inspect results in tabs (Transcript, Summary & Decisions, Action Items), edit action items, browse SQLite history, and export Markdown/PDF.

## 4. Planned Folder Structure
```text
.
├── CONTEXT.md          # Project context, architecture, schemas, constraints
├── PROGRESS.md         # Live checklist and phase-by-phase status
├── RULES.md            # Mandatory engineering & anti-hallucination rules
├── DECISIONS.md        # Log of technical decisions and rejected alternatives
├── PLAN.md             # Full 7-phase plan (Phase 0..6) with acceptance criteria
├── README.md           # Project documentation (stub until Phase 6)
├── GEMINI.md           # Workspace agent rules pointing to memory files
├── app/                # Streamlit UI entrypoint and UI helpers
├── src/                # Modular backend package (config, logger, pipeline, etc.)
├── tests/              # pytest test suite
├── data/               # Local SQLite database and transient uploads (gitignored)
└── samples/            # Sample transcripts/audio for tests & evaluation
```

## 5. Planned Data Schemas (Conceptual — finalized in Phase 3)
- **TranscriptSegment**: `start_time` (float, seconds), `end_time` (float, seconds), `text` (str)
- **ActionItem**: `task` (str), `owner` (str, default `"Unassigned"` if omitted), `deadline` (str, default `"Not specified"` if omitted), `priority` (Literal `"High" | "Medium" | "Low"`, default `"Medium"` if omitted or inferred clearly—exact rule finalized in Phase 3)
- **MeetingExtraction**: `summary` (str), `key_decisions` (list[str]), `action_items` (list[ActionItem])
- **MeetingRecord (SQLite)**: `id`, `title`, `created_at`, `source_type` (`"audio_video"` | `"text"`), `source_name`, `transcript_text`, `transcript_segments_json`, `summary`, `decisions_json`, `action_items_json`, `model_name`, `whisper_model`

## 6. Key Decisions Summary
*(See `DECISIONS.md` for full log.)*
- **D-001**: Modular flat `src/` layout + `app/` + `tests/` for simplicity and easy viva explanation.
- **D-002**: Workspace `GEMINI.md` created to enforce reading `RULES.md`, `CONTEXT.md`, `PROGRESS.md`, `DECISIONS.md` at session/phase start.

## 7. Known Constraints & Environment Notes
- **Timeline**: 2 days total; prioritize working end-to-end reliability over extra features.
- **Python Version**: `Python 3.14.7` is installed (`C:\Python314\python.exe`). Package wheel compatibility (especially `faster-whisper`, `ctranslate2`, `av`, `streamlit`, `pydantic`) must be verified in Phase 1 during `venv` installation.
- **ffmpeg**: `where.exe ffmpeg` returned not found on `PATH` during Phase 0. Phase 1/2 must verify whether `faster-whisper`'s bundled `av` (PyAV) handles target audio/video formats or if an `ffmpeg` binary must be installed/documented.
- **No Secrets**: `.env` must remain local and gitignored; `.env.example` provides placeholders only.
- **No Unverified Claims**: Every library API, Gemini model ID, and test metric must be verified by running commands or inspecting installed packages.

## 8. Definition of Done (Final Capstone)
1. Clean `venv` setup reproducible via `requirements.txt` and `.env.example`.
2. Both audio/video upload (`faster-whisper`) and pasted-transcript flows work end-to-end in Streamlit.
3. Gemini API outputs validated via Pydantic JSON schema with retry and safe fallback for unmentioned owners/deadlines.
4. Meeting history persists in SQLite and action items can be edited in the UI.
5. Export to Markdown and PDF produces clean, readable files.
6. `pytest` suite passes with real executed tests (no fabricated results).
7. Real evaluation run on 3–5 sample meetings documented with measured results.
8. `README.md`, Mermaid architecture diagram, demo script, and limitations/future work complete, with all phases committed cleanly in git.

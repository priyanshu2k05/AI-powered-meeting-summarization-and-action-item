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
- **UI**: Streamlit
- **Storage**: SQLite (meeting history)
- **Export**: Markdown + PDF (`fpdf2`)
- **Testing**: `pytest`

## 3. Architecture Overview
Linear, modular pipeline orchestrated by a single service layer and presented through Streamlit:

1. **Ingestion Layer (`src/transcriber.py`)**:
   - Path A (Audio): Accepts uploaded audio file and transcribes via a `Transcriber` interface backed by Gemini API audio understanding (pluggable for future backends).
   - Path B (Text): Accepts pasted transcript or `.txt`, `.vtt`, `.srt` files and parses/normalizes segments and text.
2. **LLM Intelligence Layer (`src/summarizer.py`, `src/schemas.py`)**:
   - Handles long transcripts via chunking + synthesis/merge.
   - Calls Gemini API with strict instructions for JSON output matching Pydantic schemas.
   - Enforces non-hallucination for missing fields (e.g., `"Unassigned"` / `"Not specified"` when owner or deadline is not mentioned in transcript).
   - Validates response with Pydantic and retries on validation/parse failure.
3. **Persistence Layer (`src/storage.py`)**:
   - Stores processed meetings, transcripts, summaries, decisions, and editable action items in SQLite.
4. **Export Layer (`src/exporter.py`)**:
   - Renders meeting notes (transcript optional or included, summary, decisions, action items) to downloadable Markdown (`.md`) and PDF (`.pdf`).
5. **Presentation Layer (`app/main.py`)**:
   - Upload audio or paste/upload transcript, show progress, inspect results in tabs (Transcript, Summary & Decisions, Action Items), edit action items, browse SQLite history, and export Markdown/PDF.

## 4. Folder Structure
```text
.
├── .env                # Local API key & model overrides (gitignored, never committed)
├── .env.example        # Placeholder environment variable template
├── .gitignore          # Excludes .env, .venv, caches, data/*.db, media, scratch
├── .venv/              # Python 3.14.7 virtual environment (gitignored)
├── requirements.txt    # Pinned dependencies from pip freeze
├── CONTEXT.md          # Project context, architecture, schemas, constraints
├── PROGRESS.md         # Live checklist and phase-by-phase status
├── RULES.md            # Mandatory engineering & anti-hallucination rules
├── DECISIONS.md        # Log of technical decisions and rejected alternatives
├── PLAN.md             # Full 7-phase plan (Phase 0..6) with acceptance criteria
├── README.md           # Project documentation (stub until Phase 6)
├── GEMINI.md           # Workspace agent rules pointing to memory files
├── pytest.ini          # Pytest configuration and integration marker registration
├── app/
│   └── main.py         # Streamlit UI entrypoint (hello-world skeleton in Phase 1)
├── scripts/
│   ├── check_api.py    # Gemini API model discovery and tiny text smoke test
│   └── transcribe_cli.py # CLI tool to transcribe audio/text files and save JSON to data/
├── src/
│   ├── __init__.py
│   ├── config.py       # .env loader, Settings dataclass, API key validation
│   ├── logger.py       # Stdlib logging setup (Streamlit rerun-safe)
│   ├── schemas.py      # Pydantic data models (TranscriptSegment, Transcript; Phase 3 extractions)
│   ├── transcriber.py  # Transcriber interface + Gemini audio & text/subtitle parsers
│   ├── summarizer.py   # Prompting, chunking, Gemini JSON extraction + retry (Phase 3)
│   ├── storage.py      # SQLite meeting persistence (Phase 4)
│   └── exporter.py     # Markdown and PDF export (Phase 5)
├── tests/
│   ├── fixtures/       # Synthetic text/VTT/SRT fixtures for offline unit tests
│   └── test_transcriber.py # Unit tests + @pytest.mark.integration audio test
├── data/               # Local SQLite database, transcripts, and transient uploads (gitignored)
└── samples/            # Sample transcripts/audio for tests & evaluation
```

## 5. Planned Data Schemas (Conceptual — finalized in Phase 3)
- **TranscriptSegment**: `start` (float | None, seconds), `end` (float | None, seconds), `speaker` (str | None), `text` (non-empty str)
- **Transcript**: `segments` (non-empty list of `TranscriptSegment`), `source_type` (`"audio" | "text" | "vtt" | "srt" | "pasted"`), `source_name` (str), `full_text` (property)
- **ActionItem**: `task` (str), `owner` (str, default `"Unassigned"` if omitted), `deadline` (str, default `"Not specified"` if omitted), `priority` (Literal `"High" | "Medium" | "Low"`, default `"Medium"` if omitted or inferred clearly—exact rule finalized in Phase 3)
- **MeetingExtraction**: `summary` (str), `key_decisions` (list[str]), `action_items` (list[ActionItem])
- **MeetingRecord (SQLite)**: `id`, `title`, `created_at`, `source_type` (`"audio"` | `"text"`), `source_name`, `transcript_text`, `transcript_segments_json`, `summary`, `decisions_json`, `action_items_json`, `llm_model`, `transcribe_model`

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
- **No Secrets**: `.env` must remain local and gitignored; `.env.example` provides placeholders only.
- **No Unverified Claims**: Every library API, Gemini model ID, and test metric must be verified by running commands or inspecting installed packages.

## 8. Definition of Done (Final Capstone)
1. Clean `.venv` setup reproducible via `requirements.txt` and `.env.example`.
2. Both audio upload (Gemini `Transcriber`) and text/transcript (`.txt`, `.vtt`, `.srt`, pasted text) flows work end-to-end in Streamlit.
3. Gemini API outputs validated via Pydantic JSON schema with retry and safe fallback for unmentioned owners/deadlines.
4. Meeting history persists in SQLite and action items can be edited in the UI.
5. Export to Markdown and PDF produces clean, readable files.
6. `pytest` suite passes with real executed tests (no fabricated results).
7. Real evaluation run on 3–5 sample meetings documented with measured results.
8. `README.md`, Mermaid architecture diagram, demo script, and limitations/future work complete, with all phases committed cleanly in git.

# Project Plan & Phase Acceptance Criteria

**Timeline**: 2 Days  
**Execution Policy**: Execute **one phase at a time**, commit to git at the end of each phase, output the mandatory `PHASE REPORT`, and wait for user approval before starting the next phase.

---

## Phase 0: Bootstrap
**Scope**: Create persistent memory files (`CONTEXT.md`, `PROGRESS.md`, `RULES.md`, `DECISIONS.md`, `PLAN.md`, `README.md`), workspace rule (`GEMINI.md`), and empty folder structure (`app/`, `src/`, `tests/`, `data/`, `samples/`). **No application code.**
- **Acceptance Criteria**:
  1. All 6 required memory files + `GEMINI.md` exist and are complete.
  2. `RULES.md` contains all 11 rules verbatim.
  3. Folder structure exists with no application code written.
  4. Git repository is initialized and Phase 0 is committed.

## Phase 1: Skeleton
**Scope**: Set up Python 3.14.7 `.venv`, `requirements.txt`, `.env.example`, `.gitignore`, config module (`src/config.py`), logging module (`src/logger.py`), importable skeleton modules (`src/transcriber.py`, `src/summarizer.py`, `src/schemas.py`, `src/storage.py`, `src/exporter.py`), API smoke test (`scripts/check_api.py`), and a minimal "hello world" Streamlit app (`app/main.py`).
- **Acceptance Criteria**:
  1. `.gitignore` created first and verified (`git check-ignore .env`).
  2. Virtual environment (`.venv`) created on Python 3.14.7 and dependencies installed/pinned via `pip freeze`.
  3. `.env.example` documents required environment variables without secrets.
  4. Config, logging, and skeleton modules import cleanly without errors.
  5. `scripts/check_api.py` verifies available Gemini models and runs a minimal text call.
  6. Streamlit "hello world" app launches headless and responds cleanly.
  7. Git commit completed for Phase 1 without `.env`.

## Phase 2: Transcription
**Scope**: Implement `Transcriber` interface and Gemini API audio transcription (`src/transcriber.py`), plus text/subtitle parsing & normalization for pasted text, `.txt`, `.vtt`, and `.srt` files, and tests with short sample files.
- **Acceptance Criteria**:
  1. Text input path parses and normalizes pasted transcripts, `.txt`, `.vtt`, and `.srt` files.
  2. Gemini audio transcription path implements the `Transcriber` interface and handles supported audio files cleanly.
  3. Graceful error handling for unsupported/corrupt/empty inputs and API failures.
  4. `pytest` tests pass using sample text/subtitle files and audio transcription tests.
  5. Git commit completed for Phase 2.

## Phase 3: LLM Intelligence
**Scope**: Design Gemini API prompt, define Pydantic schemas (`summary`, `key_decisions`, `action_items` with `task`, `owner`, `deadline`, `priority`), implement long-transcript chunking + merge, JSON validation with retry, and strict handling of unmentioned owners/deadlines without fabricating names. Write unit/integration tests.
- **Acceptance Criteria**:
  1. Pydantic schemas enforce required structure and valid priority levels.
  2. Prompt and validation logic prevent inventing owner names or deadlines when absent from transcript.
  3. Long transcripts exceeding chunk threshold are split and merged coherently.
  4. Malformed JSON responses trigger retry logic and fail cleanly with clear error messages if retries exhaust.
  5. `pytest` tests pass (covering schema validation, retry logic, missing-owner behavior, chunking, and verified API integration if key present / mocked unit tests).
  6. Git commit completed for Phase 3.

## Phase 4: Integration
**Scope**: Connect transcription and LLM pipelines to the Streamlit UI (file upload / transcript paste tabs, progress feedback, structured results tabs), implement SQLite meeting history (`src/storage.py`), and add error handling for bad files and API failures.
- **Acceptance Criteria**:
  1. End-to-end flow works in Streamlit for pasted/uploaded text (`.txt`, `.vtt`, `.srt`) and audio upload.
  2. Results display cleanly across tabs (Transcript, Summary & Decisions, Action Items).
  3. Meetings save to SQLite and can be reloaded from history sidebar/view.
  4. Bad inputs, missing API keys, and API errors show user-friendly messages without crashing Streamlit.
  5. `pytest` tests for storage and pipeline integration pass.
  6. Git commit completed for Phase 4.

## Phase 5: Export and Quality
**Scope**: Implement Markdown and PDF export (`src/exporter.py`), support editing action items in the Streamlit UI (persisting edits to SQLite), evaluate the pipeline on 3 to 5 sample meetings with real measured results, and ensure full `pytest` suite passes.
- **Acceptance Criteria**:
  1. Export to `.md` and `.pdf` produces well-formatted, readable documents matching current (including edited) action items.
  2. Action items can be edited in the Streamlit UI and saved back to SQLite.
  3. Evaluation run executed on 3–5 sample meetings with real measured outputs/metrics recorded (latency, schema validity, qualitative/checklist review — zero fabricated numbers).
  4. All `pytest` tests pass.
  5. Git commit completed for Phase 5.

## Phase 6: Final Delivery
**Scope**: Finalize `README.md`, add Mermaid architecture diagram, write live demo script (for viva/presentation), verify `requirements.txt` and setup instructions, clean up temporary artifacts, and document limitations and future work.
- **Acceptance Criteria**:
  1. `README.md` covers overview, architecture (with Mermaid diagram), setup, usage, tests, limitations, and future work.
  2. Demo script is clear and verified against the running app.
  3. `requirements.txt` matches installed environment; repo is clean of temporary/untracked junk.
  4. Final `pytest` run passes after cleanup.
  5. Git commit completed for Phase 6.

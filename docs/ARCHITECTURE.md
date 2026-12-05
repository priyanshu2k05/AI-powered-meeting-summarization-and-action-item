# System Architecture

This document illustrates the React + FastAPI components, runtime data flow, and layered anti-hallucination safeguards implemented in the system. *(Note: the initial `v1.0` prototype on branch `master` used a Streamlit frontend preserved in git history.)*

---

## 1. Component Architecture

```mermaid
flowchart TD
    User["User Browser (React 19 + Vite UI)"] -->|"HTTP /api/* (Same-Origin)"| API["server/app.py + server/routes.py (FastAPI)"]
    API -->|"Serves Static Bundle"| Dist["frontend/dist (Built React App)"]
    API -->|"Async Jobs (Single Lock + TTL)"| Jobs["server/jobs.py (JobManager)"]
    Jobs -->|"Audio / File / Pasted Text"| Pipe["src/pipeline.py (MeetingPipeline)"]
    API -->|"List / Get / Delete / Update"| Store["src/storage.py (SQLite CRUD)"]
    API -->|"Compute Quote Character Offsets"| Evid["server/evidence.py"]
    API -->|"Export Request (No API Call)"| Exp["src/exporter.py (Markdown, PDF, JSON)"]

    Pipe -->|"Choose Backend"| Trans["src/transcriber.py (Transcriber ABC)"]
    Trans -->|"Offline Parsers"| Txt["PlainText / VTT / SRT Parsers"]
    Trans -->|"Inline Audio (<= 15 MB)"| GeminiAudio["GeminiAudioTranscriber"]
    GeminiAudio -->|"HTTPS + GEMINI_API_KEY"| Gemini["Google Gemini API (gemini-2.5-flash)"]

    Pipe -->|"Transcript"| Sum["src/summarizer.py (MeetingSummarizer)"]
    Sum -->|"System Prompt + Delimiters"| Prompts["src/prompts.py"]
    Sum -->|"RawMeetingAnalysis Schema"| Gemini
    Sum -->|"Deterministic Checks"| Checks["Quote Grounding + Owner Verification"]
    Sum -->|"Verified MeetingAnalysis"| Pipe

    Pipe -->|"Save Record"| Store
    Store -->|"Parameterized SQL"| DB["data/meetings.db (SQLite)"]
    Store -->|"MeetingRecord"| Exp

    Cfg["src/config.py (.env Settings)"] -.-> Pipe
    Cfg -.-> Trans
    Cfg -.-> Sum
    Cfg -.-> Store
```

---

## 2. End-to-End Data Flow (Audio to Export)

```mermaid
sequenceDiagram
    actor U as User
    participant UI as "React UI (frontend/)"
    participant API as "FastAPI Server (server/)"
    participant P as "MeetingPipeline (src/pipeline.py)"
    participant T as "GeminiAudioTranscriber"
    participant G as "Gemini API (gemini-2.5-flash)"
    participant S as "MeetingSummarizer"
    participant DB as "SQLite (data/meetings.db)"
    participant E as "Exporter (src/exporter.py)"

    U->>UI: Drop or pick audio file and submit
    UI->>API: POST /api/jobs/audio (multipart <= 15 MB streamed)
    API-->>UI: 202 Accepted { job_id }
    Note over P: Sanitize filename & write to TemporaryDirectory
    API->>P: process_uploaded_bytes(data, filename)
    P-->>API: Stage = Transcribing
    P->>T: transcribe(temp_path)
    T->>G: Part.from_bytes(audio, mime_type) + verbatim prompt
    G-->>T: JSON segments
    T-->>P: Validated Transcript
    Note over P: Temp audio file deleted on exit (even on error)

    P-->>API: Stage = Analyzing
    P->>S: summarize(transcript)
    S->>G: Delimited transcript + RawMeetingAnalysis schema
    G-->>S: Structured JSON response
    S->>S: Pydantic validation (+ up to 3 error-feedback retries)
    S->>S: Deterministic quote grounding (difflib >= 0.90) & owner verification
    S-->>P: Verified MeetingAnalysis + GroundingStats

    P-->>API: Stage = Saving
    P->>DB: save_meeting(transcript, analysis)
    DB-->>P: meeting_id
    P-->>API: meeting_id

    UI->>API: GET /api/jobs/{job_id} -> status: done
    UI->>API: GET /api/meetings/{meeting_id}
    API->>DB: get_meeting(meeting_id) + compute evidence_span
    DB-->>API: Re-validated MeetingRecord
    API-->>UI: JSON MeetingDetailResponse
    UI-->>U: Render Summary, Decisions, Action Items, Transcript & Evidence Trail

    U->>UI: Click Export -> Markdown / PDF / JSON
    UI->>API: GET /api/meetings/{id}/export?format=md|pdf|json
    API->>E: to_markdown / to_pdf_bytes / to_json(record)
    E-->>U: Downloadable file bytes (0 API calls)
```

---

## 3. Anti-Hallucination & Verification Layers

```mermaid
flowchart TD
    L1["Layer 1: Prompt Rules & Data Delimiters (src/prompts.py)"] --> L2["Layer 2: Restricted Raw Schema (RawMeetingAnalysis omits grounded/owner_verified)"]
    L2 --> L3["Layer 3: Pydantic Validation & Error-Feedback Retry (up to 3 attempts)"]
    L3 --> L4["Layer 4: Deterministic Quote Grounding (difflib >= 0.90 sliding window)"]
    L4 --> L5["Layer 5: Deterministic Owner Verification (clear unverified owners to None)"]
    L5 --> L6["Layer 6: Visible React Badges & Export Flags (Unassigned, Check this one / needs verification)"]
    L6 --> L7["Layer 7: Human-in-the-Loop Editing (PUT /api/meetings/{id}/action-items + user_edited; evidence unchanged)"]
```

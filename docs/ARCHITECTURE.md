# System Architecture

This document illustrates the components, runtime data flow, and layered anti-hallucination safeguards implemented in the capstone system.

---

## 1. Component Architecture

```mermaid
flowchart TD
    User["User (Streamlit Browser UI)"] --> UI["app/main.py (Streamlit App)"]
    UI -->|"Audio / File / Pasted Text"| Pipe["src/pipeline.py (MeetingPipeline)"]
    UI -->|"Open / Delete / Edit Actions"| Store["src/storage.py (SQLite CRUD)"]
    UI -->|"Download Request (No API Call)"| Exp["src/exporter.py (Markdown, PDF, JSON)"]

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
    Exp -->|"Report Bytes"| UI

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
    participant UI as "Streamlit UI (app/main.py)"
    participant P as "MeetingPipeline (src/pipeline.py)"
    participant T as "GeminiAudioTranscriber"
    participant G as "Gemini API (gemini-2.5-flash)"
    participant S as "MeetingSummarizer"
    participant DB as "SQLite (data/meetings.db)"
    participant E as "Exporter (src/exporter.py)"

    U->>UI: Upload audio and click Process Audio
    UI->>P: process_uploaded_bytes(data, filename)
    Note over P: Sanitize filename & write to TemporaryDirectory
    P-->>UI: Stage = Transcribing
    P->>T: transcribe(temp_path)
    T->>G: Part.from_bytes(audio, mime_type) + verbatim prompt
    G-->>T: JSON segments
    T-->>P: Validated Transcript
    Note over P: Temp audio file deleted on exit (even on error)

    P-->>UI: Stage = Analyzing
    P->>S: summarize(transcript)
    S->>G: Delimited transcript + RawMeetingAnalysis schema
    G-->>S: Structured JSON response
    S->>S: Pydantic validation (+ up to 3 error-feedback retries)
    S->>S: Deterministic quote grounding (difflib >= 0.90) & owner verification
    S-->>P: Verified MeetingAnalysis + GroundingStats

    P-->>UI: Stage = Saving
    P->>DB: save_meeting(transcript, analysis)
    DB-->>P: meeting_id
    P-->>UI: meeting_id

    UI->>DB: get_meeting(meeting_id)
    DB-->>UI: Re-validated MeetingRecord
    UI-->>U: Render Summary, Decisions, Action Items, Transcript

    U->>UI: Click Download Markdown / PDF / JSON
    UI->>E: to_markdown / to_pdf_bytes / to_json(record)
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
    L5 --> L6["Layer 6: Visible UI & Export Flags (Unassigned, needs verification)"]
    L6 --> L7["Layer 7: Human-in-the-Loop Editing (st.form + user_edited flag; evidence unchanged)"]
```

# Live Capstone Demo Script (6–7 Minutes)

This script walks through a live demonstration of the React + FastAPI web app using `samples/sample_meeting.ext.mpeg` and includes an offline backup plan if the API or internet connection fails during presentation.

---

## Pre-Demo Checklist (5 Minutes Before Presenting)

- [ ] `.env` exists in the project root with a valid `GEMINI_API_KEY` (never open `.env` on screen).
- [ ] Internet connection is active and quota is available: run `.\.venv\Scripts\python.exe scripts/check_api.py` once before entering the room.
- [ ] Ensure `frontend/dist` is built (`cd frontend; npm.cmd run build`) and launch the single-origin server in advance:
  ```powershell
  .\.venv\Scripts\python.exe -m uvicorn server.app:app --host 127.0.0.1 --port 8000
  ```
- [ ] Close unrelated browser tabs, messaging apps, and `.env` editor tabs so no key or clutter is visible.
- [ ] Know the backup command in case Wi-Fi drops:
  ```powershell
  .\.venv\Scripts\python.exe scripts/seed_demo.py
  ```

---

## Step-by-Step Demo Flow

### 0:00 – 1:00 | Problem & Architecture Overview
- **On screen:** Show the React home screen (`http://127.0.0.1:8000`) with the editorial hero and intake card.
- **Point out:**
  - The visible **Privacy Notice** on the intake panel (`"Audio and transcripts are sent to Google's Gemini API for processing."`).
  - The three intake tabs: **Upload audio**, **Upload transcript (.txt/.vtt/.srt)**, and **Paste text**.
- **What to say:**
  > "This capstone turns raw meeting audio or transcripts into structured summaries, decisions, and verified action items. Instead of trusting an LLM blindly, every decision and action item must pass deterministic Python quote-grounding and owner-verification checks before display, and everything persists locally in SQLite behind FastAPI."

### 1:00 – 2:30 | Live Audio Upload & Processing
- **Clicks:**
  1. Stay on the **Upload audio** tab.
  2. Drag/drop or choose `samples/sample_meeting.ext.mpeg` (1.13 MB) — note the 15 MB client + streaming server check.
  3. Click **Summarize meeting**.
- **Point out while polling runs:**
  - Live stage updates: `Transcribing` -> `Analyzing` -> `Saving` (polled cleanly via `/api/jobs/{job_id}`).
  - Mention that uploaded bytes are streamed to an isolated `TemporaryDirectory` with sanitized filenames and deleted immediately after processing.
- **What to say:**
  > "Step 1 sends the audio inline via `GeminiAudioTranscriber` using `gemini-2.5-flash`. Step 2 runs `MeetingSummarizer` with strict JSON schema validation and data-boundary delimiters. Step 3 saves the validated record to local SQLite and computes exact character `evidence_span` offsets."

### 2:30 – 4:15 | Inspecting Results & the Evidence Trail
- **Clicks & talking points in the Meeting workspace:**
  1. **Summary & Key Points:** Show the concise summary, key points, open questions, `Next Meeting` (`Monday at 10`), and verification badge counts.
  2. **Decisions & Evidence Trail:** Click **"Show in transcript"** on a decision or action item to watch the Transcript pane scroll to and highlight the exact supporting quote (`<mark>`) inside `Transcript.full_text`.
  3. **Action items:** Point out `"Quote found in the transcript"` vs `"Check this one"` badges, filters (`All | Unassigned | Needs checking`), and `"Unassigned"` on *"Email the client about the delay"* (neither the model nor the verifier guesses an owner).
  4. **Transcript pane:** Show the timestamped segments (`[00:01 - 00:02]`, etc.) from the audio file.

### 4:15 – 5:30 | Human-in-the-Loop Editing & Persistence
- **Clicks:**
  1. Click **Edit** on an action item, assign `Rahul` (or change priority to `high`), and save (`PUT /api/meetings/{id}/action-items`).
  2. Point out the **`Edited by you`** badge and explain that `src.storage.apply_action_item_edits` keeps original `grounded` and `evidence_quote` immutable for auditability.
  3. Open the **History** drawer from the top bar (or refresh the browser page) and reopen the meeting to prove SQLite persistence.

### 5:30 – 6:30 | Exporting Reports & Closing
- **Clicks:**
  1. Open the **Export** pill menu and download **Markdown (.md)** and **PDF (.pdf)** (or **JSON (.json)**).
  2. Open the downloaded `.md` or `.pdf` briefly to show that the `edited by you` action item, `"Unassigned"` labels, decisions, and full transcript are included with zero extra API calls.
- **Closing line:**
  > "Exports are pure functions with no extra LLM cost, and every claim in the UI traces directly back to the source transcript."

---

## BACKUP PLAN (If Network or Gemini API Fails During the Demo)

If Wi-Fi fails or Gemini returns a `429`/network error during the live run:

1. **Point out the graceful error handling** in the UI (the pipeline deletes the temporary upload and displays a plain-language error without crashing).
2. **Demonstrate offline `.vtt`/`.srt`/pasted-text preview parsing** on the intake card (works in the browser with zero API/network access).
3. **Seed a real pre-saved meeting into SQLite** from another PowerShell terminal:
   ```powershell
   .\.venv\Scripts\python.exe scripts/seed_demo.py
   ```
4. **Refresh the browser (`F5`)**, click **Quick Sync** in **Recent notes** or the **History** drawer, and continue the demo seamlessly from **2:30** onward (Summary, Evidence Trail, Editing, and Markdown/PDF/JSON Export all work 100% offline!).

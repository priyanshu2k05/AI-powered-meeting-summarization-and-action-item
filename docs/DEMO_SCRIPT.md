# Live Capstone Demo Script (6–7 Minutes)

This script walks through a live demonstration using `samples/sample_meeting.ext.mpeg` and includes an offline backup plan if the API or internet connection fails during presentation.

---

## Pre-Demo Checklist (5 Minutes Before Presenting)

- [ ] `.env` exists in the project root with a valid `GEMINI_API_KEY` (never open `.env` on screen).
- [ ] Internet connection is active and quota is available: run `.\.venv\Scripts\python.exe scripts/check_api.py` once before entering the room.
- [ ] Run one warm-up test or launch Streamlit in advance:
  ```powershell
  .\.venv\Scripts\python.exe -m streamlit run app/main.py
  ```
- [ ] Close unrelated browser tabs, messaging apps, and `.env` editor tabs so no key or clutter is visible.
- [ ] Know the backup command in case Wi-Fi drops:
  ```powershell
  .\.venv\Scripts\python.exe scripts/seed_demo.py
  ```

---

## Step-by-Step Demo Flow

### 0:00 – 1:00 | Problem & Architecture Overview
- **On screen:** Show the Streamlit home screen (`app/main.py`).
- **Point out:**
  - The visible **Privacy Notice** at the top (`"Audio and transcripts are sent to Google's Gemini API for processing."`).
  - The three input tabs: **Upload audio**, **Upload transcript (.txt/.vtt/.srt)**, and **Paste text**.
- **What to say:**
  > "This capstone turns raw meeting audio or transcripts into structured summaries, decisions, and verified action items. Instead of trusting an LLM blindly, every decision and action item must pass deterministic Python quote-grounding and owner-verification checks before display, and everything persists locally in SQLite."

### 1:00 – 2:30 | Live Audio Upload & Processing
- **Clicks:**
  1. Stay on the **Upload audio** tab.
  2. Click **Browse files** and select `samples/sample_meeting.ext.mpeg` (1.13 MB).
  3. Click **Process Audio**.
- **Point out while `st.status` runs:**
  - Live stage updates: `Transcribing` -> `Analyzing` -> `Saving`.
  - Mention that uploaded bytes are written to an isolated `TemporaryDirectory` with sanitized filenames and deleted immediately after processing.
- **What to say:**
  > "Step 1 sends the audio inline via `GeminiAudioTranscriber` using `gemini-2.5-flash`. Step 2 runs `MeetingSummarizer` with strict JSON schema validation and data-boundary delimiters. Step 3 saves the validated record to local SQLite."

### 2:30 – 4:15 | Inspecting Results & Anti-Hallucination Design
- **Clicks & talking points across the 4 result tabs:**
  1. **Summary tab:** Show the concise summary, key points, open question (`Who will email the client about the delay?`), `Next Meeting` (`Monday at 10`), and the **Verification stats** caption (`Grounded` / `Ungrounded` / `Owners verified` / `Owners cleared`).
  2. **Decisions tab:** Show extracted decisions (beta launch + budget approval) and their verbatim `Evidence` quotes.
  3. **Action items tab:** Point out the 3 rows:
     - `Rahul` -> `Wednesday`
     - `Priya` -> `Thursday evening`
     - `Email the client about the delay` -> **`Unassigned`** (the meeting literally said *"someone needs to email the client, but we haven't decided who"* — the model and verifier do **not** guess an owner).
  4. **Transcript tab:** Show the timestamped segments (`[00:01 - 00:02]`, etc.) from the audio file.

### 4:15 – 5:30 | Human-in-the-Loop Editing & Persistence
- **Clicks:**
  1. Scroll to **Edit Action Items** inside the **Action items** tab.
  2. On Item 3 (`Email the client about the delay`), type `Rahul` (or `Team Lead`) in **Owner**, or change priority to `high`, and click **Save Action Items**.
  3. Point out the **`edited by you`** badge in the table and note that `grounded` and `evidence_quote` remain unchanged for auditability.
  4. Click another meeting (or refresh the browser page) and reopen the meeting from the **Meeting History** sidebar to prove SQLite persistence.

### 5:30 – 6:30 | Exporting Reports & Closing
- **Clicks:**
  1. Click **Download Markdown (.md)** and **Download PDF (.pdf)** (or **Download JSON (.json)**) at the top of the results section.
  2. Open the downloaded `.md` or `.pdf` briefly to show that the `edited by you` action item, `"Unassigned"` labels, decisions, and full transcript are included with zero extra API calls.
- **Closing line:**
  > "Exports are pure functions with no extra LLM cost, and the system degrades gracefully offline with text/subtitle parsing and clear error handling."

---

## BACKUP PLAN (If Network or Gemini API Fails During the Demo)

If Wi-Fi fails or Gemini returns a `429`/network error during the live run:

1. **Point out the graceful error handling** in the UI (the pipeline deletes the temporary upload and displays `"Could not reach the Gemini API. Check your internet connection."` or the `429` message without crashing).
2. **Demonstrate offline `.vtt`/`.srt`/pasted-text parsing** using the **Parse Text Offline** button on the **Paste text** tab (works with zero API/network access).
3. **Seed a real pre-saved meeting into SQLite** from another PowerShell terminal:
   ```powershell
   .\.venv\Scripts\python.exe scripts/seed_demo.py
   ```
4. **Refresh the Streamlit browser page** (`F5`), click **Quick Sync** in the **Meeting History** sidebar, and continue the demo seamlessly from **2:30** onward (Summary, Decisions, Action Items, Editing, and Markdown/PDF/JSON Export all work 100% offline!).

# Deploying to Render (Free Tier Blueprint Guide)

This guide explains how to deploy **Clearer Meetings** (`React + FastAPI`) from local branch `deploy/render` to a public **Render Free Web Service** using `render.yaml` and `Dockerfile`.

---

## 1. Privacy, Data & Free-Tier Expectations

> **Important before sharing the URL:**
> - **Third-party LLM transmission:** Uploaded audio and transcript text are sent over HTTPS to **Google's Gemini API** for transcription and structured extraction.
> - **Shared workspace per passcode:** Anyone who holds `APP_PASSCODE` shares the same SQLite database (`/tmp/meetings.db`) and can view, edit, export, or delete notes stored in that instance. Do **not** upload confidential or personal recordings to a shared public demo.
> - **Ephemeral SQLite storage (`plan: free`):** Render's free tier does not attach a persistent disk. Data in `/tmp/meetings.db` resets cleanly on redeploys, restarts, and instance spin-downs (the app re-seeds `samples/demo_seed_meeting.json` whenever the DB starts empty with `SEED_DEMO=true`).
> - **Free-tier compute & limits:** `0.1 CPU`, `512 MB RAM`, `750` free instance hours per calendar month across your account (`render.com/docs/free`), automatic spin-down after 15 minutes of inactivity, and a ~1 minute cold start on the next request.
> - **Audio checked into Git:** Only `samples/sample_meeting.ext.mpeg` (the synthetic 1.13 MB sample) is tracked in git (`git ls-files`). Real/private audio files must stay in `.gitignore`-excluded folders (`samples/real/`, `eval/real/`) and are also excluded from Docker builds via `.dockerignore`.

---

## 2. Push `deploy/render` to GitHub (User Step)

Local commits remain on branch `deploy/render`. Inspect your commits and push only `deploy/render` when ready:

```powershell
git log -n 5 --oneline
git status
git push -u origin deploy/render
```

Keep `master` and tag `v1.0` untouched so the original Streamlit prototype remains preserved in git history.

---

## 3. Connect the Render Blueprint (`render.yaml`)

`render.yaml` follows Render's official Blueprint specification (`https://render.com/docs/blueprint-spec.md`) with `runtime: docker`, `plan: free`, `autoDeployTrigger: "off"`, and `healthCheckPath: /api/health`.

1. Sign in to the [Render Dashboard](https://dashboard.render.com/).
2. Click **New +** -> **Blueprint**.
3. Select your GitHub repository.
4. Choose branch **`deploy/render`** when prompted (never `master`).
5. Confirm Blueprint name and review the generated **`clearer-meetings`** web service.

---

## 4. Enter Secrets Safely in Render Dashboard

`render.yaml` keeps all secrets out of Git (`sync: false` for user secrets, `generateValue: true` for `SESSION_SECRET`). During Blueprint creation (or later under **Service -> Environment**):

1. Set **`GEMINI_API_KEY`** to your Google AI Studio API key.
2. Set **`APP_PASSCODE`** to a strong passphrase (share this only with authorized evaluators/reviewers).
3. Leave **`SESSION_SECRET`** alone—Render generates a 256-bit random secret automatically.
4. Keep **`AUTO_DEPLOY`** disabled (`autoDeployTrigger: "off"` in `render.yaml`) so pushes never consume unexpected free build minutes or restart active sessions unannounced.

> Never paste secrets into `render.yaml`, `.env.example`, Git commits, or chat logs.

---

## 5. First Deploy, Cold Starts & Build Logs

1. Click **Apply** / **Create Blueprint**.
2. Watch **Events -> Deploy -> Build Logs**:
   - Stage 1 builds the React frontend (`node:24-slim`: `npm ci && npm run build`).
   - Stage 2 installs pinned Python packages (`python:3.14-slim`: `pip install --no-cache-dir -r requirements.txt`), copies `src/`, `server/`, `samples/demo_seed_meeting.json`, and `frontend/dist`, and starts:
     ```sh
     uvicorn server.app:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-proxy-headers
     ```
3. Once `/api/health` returns `200`, your service URL (`https://<your-service>.onrender.com`) goes **Live**.
4. **Expect cold starts:** After 15 minutes with zero traffic, Render spins the free container down. The next visit takes roughly **30–60 seconds** while the container boots and seeds the demo meeting.
5. **If a build or deploy fails:** Open **Logs -> Build** (or **Deploy**) in Render Dashboard and copy **the failing step + last ~40 lines around the error** (check first that zero secret environment values appear in the snippet before sharing).

---

## 6. Post-Deploy Verification (Phase D5)

Run the included production smoke test from PowerShell against your live Render URL (passcode stays in `$env:SMOKE_PASSCODE` and is never echoed):

```powershell
$env:SMOKE_PASSCODE = "<your-render-app-passcode>"
.\.venv\Scripts\python.exe scripts\smoke_test.py --base-url https://<your-service>.onrender.com
Remove-Item Env:SMOKE_PASSCODE
```

This checks `/api/health`, strict security headers, `/docs` disabled (`404`), unauthenticated `401`, cookie login flags (`HttpOnly`, `Secure`, `SameSite=Strict`), CSRF mismatch rejection (`403`), seeded meeting export (`%PDF`), optional live summarization (`1` Gemini call) + action-item edit + delete cleanup, and logout.

Also calibrate `TRUSTED_PROXY_HOPS` (default `1`) in Phase D5 by checking the `X-Forwarded-For` proxy chain depth from a real request so per-IP rate limiting isolates individual clients rather than sharing a proxy IP bucket.

---

## 7. Ongoing Operations

- **Manual redeploy:** In Render Dashboard, open **`clearer-meetings`** -> **Manual Deploy -> Deploy latest commit** (necessary because `autoDeployTrigger: "off"`).
- **Rotate `GEMINI_API_KEY` or `APP_PASSCODE`:** Update the value under **Environment -> Edit**, save changes, and allow Render to restart cleanly. To invalidate all active sessions immediately, also replace or regenerate `SESSION_SECRET`.
- **Freeze UI for public/examiner previews (`DEMO_READONLY`):** Set `DEMO_READONLY=true` under **Environment** and restart. Visitors can log in, inspect notes, click `"Show in transcript"`, and export `.md`/`.pdf`/`.json`, while uploads, text analysis, action-item edits, and deletions are blocked cleanly (`403` + disabled UI controls) with zero Gemini API spend.

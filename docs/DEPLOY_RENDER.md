# Deploying to Render (Free Tier Guide)

This guide explains how to deploy **Clearer Meetings** (`React + FastAPI`) from local branch `deploy/render` to a public **Render Free Web Service** using `render.yaml` and `Dockerfile`.

---

## 1. Privacy, Data & Free-Tier Expectations

> **Important before sharing the URL:**
> - **Third-party LLM transmission:** Uploaded audio and transcript text are sent over HTTPS to **Google's Gemini API** for transcription and structured extraction.
> - **Shared workspace per passcode:** Anyone who holds `APP_PASSCODE` shares the same SQLite database (`/tmp/meetings.db`) and can view, edit, export, or delete notes stored in that instance. Do **not** upload confidential or personal recordings to a shared public demo.
> - **Ephemeral SQLite storage (`plan: free`):** Render's free tier does not attach a persistent disk. Data in `/tmp/meetings.db` resets cleanly on redeploys, restarts, and instance spin-downs (the app re-seeds `samples/demo_seed_meeting.json` whenever the DB starts empty with `SEED_DEMO=true`).
> - **Free-tier compute & limits:** `0.1 CPU`, `512 MB RAM`, `750` free instance hours per calendar month across your account (`https://render.com/docs/free`), automatic spin-down after 15 minutes of inactivity, and a ~1 minute cold start on the next request.

---

## 2. Before You Push

1. **Check Git remotes (`origin`):**
   ```powershell
   git remote -v
   ```
   If no `origin` remote is configured, add it first:
   ```powershell
   git remote add origin https://github.com/priyanshu2k05/AI-powered-meeting-summarization-and-action-item.git
   ```

2. **Know what becomes public if the GitHub repository is public (`git ls-files samples/ eval/`):**
   - `samples/sample_meeting.ext.mpeg` (synthetic 1.13 MB sample meeting recording)
   - `samples/demo_seed_meeting.json` (pre-saved transcript & summary JSON seeded on fresh container boots)
   - `eval/cases/case_01_clear_meeting.txt` .. `eval/cases/case_05_hinglish.txt` and `eval/ground_truth/case_01_clear_meeting.json` .. `eval/ground_truth/case_05_hinglish.json` (5 synthetic text evaluation cases)
   - Real/private recordings must **never** be committed; keep them only inside `.gitignore`-excluded `samples/real/` or `eval/real/` and run `git status` before pushing.

3. **Login lockout warning (before D5 calibration):**
   - By default, **`LOGIN_MAX_ATTEMPTS=5`** failed passcode attempts within **`LOGIN_WINDOW_SECONDS=300`** (5 minutes) lock logins for **`LOGIN_LOCKOUT_SECONDS=300`** (5 minutes).
   - `TRUSTED_PROXY_HOPS` defaults to `1` until Phase D5 measures the exact `Cloudflare + Render` proxy hop count from live traffic. If the real proxy chain has more hops than `TRUSTED_PROXY_HOPS`, **all users share one proxy IP bucket**—meaning 5 failed attempts from any browser lock out everyone for 5 minutes. Type `APP_PASSCODE` carefully until D5 calibrates `TRUSTED_PROXY_HOPS`.

4. **Push only `deploy/render` to GitHub:**
   ```powershell
   git log -n 5 --oneline
   git status
   git push -u origin deploy/render
   ```
   Keep `master` and tag `v1.0` untouched so the original Streamlit prototype stays preserved in git history.

---

## 3. Connect the Render Blueprint (`render.yaml`)

`render.yaml` is verified against Render's official [Blueprint YAML Reference](https://render.com/docs/blueprint-spec.md) (`type: web`, `runtime: docker`, `name: clearer-meetings`, `branch: deploy/render`, `plan: free`, `autoDeployTrigger: "off"`, `healthCheckPath: /api/health`, `envVars` with `key`/`value`/`sync`/`generateValue`, defaulting `dockerfilePath` to `./Dockerfile`).

1. Sign in to the [Render Dashboard](https://dashboard.render.com/).
2. Click **New +** -> **Blueprint**.
3. Select your GitHub repository (`AI-powered-meeting-summarization-and-action-item`).
4. Choose branch **`deploy/render`** when prompted (never `master`).
5. Review the **`clearer-meetings`** service (`branch: deploy/render`, `runtime: docker`, `plan: free`).

---

## 4. Enter Secrets Safely in Render Dashboard

`render.yaml` keeps all secrets out of Git (`sync: false` for user secrets, `generateValue: true` for `SESSION_SECRET`). During Blueprint creation (or later under **Service -> Environment**):

1. Set **`GEMINI_API_KEY`** to your Google AI Studio API key.
2. Set **`APP_PASSCODE`** to a strong passphrase (share this only with authorized evaluators/reviewers).
3. Leave **`SESSION_SECRET`** alone—Render generates a 256-bit base64 secret automatically (`generateValue: true`).
4. Keep **Auto-Deploy** disabled (`autoDeployTrigger: "off"`) so pushes never trigger unscheduled deploys or burn free build minutes.

> Never paste secrets into `render.yaml`, `.env.example`, Git commits, or chat logs.

---

## 5. If Render Asks for Payment Details for a Blueprint

If the Blueprint flow prompts for billing/card details on your account, create the exact same Free web service manually from the Dashboard instead (verified against Render's [Web Services](https://render.com/docs/web-services.md#deploy-your-own-code), [Docker on Render](https://render.com/docs/docker.md#building-from-a-dockerfile), [Configuring Auto-Deploys](https://render.com/docs/deploys.md#configuring-auto-deploys), and [Environment Variables](https://render.com/docs/configure-environment-variables.md) docs):

1. Open [Render Dashboard](https://dashboard.render.com/) -> click **New > Web Service**.
2. Choose **Git Provider** and connect `priyanshu2k05/AI-powered-meeting-summarization-and-action-item`.
3. Fill out the service creation form:
   - **Name:** `clearer-meetings`
   - **Branch:** `deploy/render`
   - **Language:** `Docker` *(select Docker, not Python, so the multi-stage `Dockerfile` builds both React and FastAPI)*
   - **Compute Plan:** `Free` (`0.1 CPU`, `512 MB RAM`)
4. Under **Advanced**:
   - **Dockerfile Path:** `./Dockerfile`
   - **Health Check Path:** `/api/health`
5. Add every **Environment Variable** matching `render.yaml`:

   | Key | Value (Placeholders Only for Secrets) |
   | :--- | :--- |
   | `APP_ENV` | `production` |
   | `DATABASE_PATH` | `/tmp/meetings.db` |
   | `SEED_DEMO` | `true` |
   | `DEMO_READONLY` | `false` |
   | `DAILY_JOB_LIMIT` | `50` |
   | `RATE_LIMIT_JOB_MAX` | `10` |
   | `RATE_LIMIT_JOB_WINDOW_SECONDS` | `3600` |
   | `LOGIN_MAX_ATTEMPTS` | `5` |
   | `LOGIN_WINDOW_SECONDS` | `300` |
   | `LOGIN_LOCKOUT_SECONDS` | `300` |
   | `TRUSTED_PROXY_HOPS` | `1` |
   | `CSP_MODE` | `enforce` |
   | `GEMINI_API_KEY` | `<PASTE_YOUR_GEMINI_API_KEY>` |
   | `APP_PASSCODE` | `<SET_STRONG_APP_PASSCODE>` |
   | `SESSION_SECRET` | `<CLICK_GENERATE_OR_64_RANDOM_HEX_CHARS>` |

6. Click **Deploy web service**.
7. Once created, open the service's **Settings** page -> **Auto-Deploy** -> set it to **Off** so deploys stay manual.

---

## 6. First Deploy, Cold Starts & Troubleshooting

1. Watch **Events -> Deploy -> Build Logs**:
   - Stage 1 builds the React frontend (`node:24-slim`: `npm ci && npm run build`).
   - Stage 2 installs pinned Python packages (`python:3.14-slim`: `pip install --no-cache-dir -r requirements.txt`), copies `src/`, `server/`, `samples/demo_seed_meeting.json`, and `frontend/dist/`, and runs:
     ```sh
     uvicorn server.app:app --host 0.0.0.0 --port ${PORT:-10000} --workers 1 --no-proxy-headers
     ```
2. Once `/api/health` returns `200`, your service URL (`https://<your-service>.onrender.com`) goes **Live**.
3. **Expect cold starts:** After 15 minutes with zero traffic, Render spins the free container down. The next visit takes roughly **30–60 seconds** while the container boots and seeds the demo meeting.

### First-Build & Deploy Troubleshooting Table

*(Always verify no secret values appear in log snippets before sharing them.)*

| Symptom | Likely Cause | What to Paste Back |
| :--- | :--- | :--- |
| **`pip` building a wheel from source** (`error: Microsoft Visual C++` / `gcc` not found) | A dependency in `requirements.txt` lacks a Linux `cp314` `manylinux` wheel on Python 3.14 slim, and `python:3.14-slim` intentionally excludes compilers. | The failing `pip install` package name, wheel filename attempted, and the last ~30 lines of Build Logs. |
| **`npm ci` failing in Stage 1 (`node:24-slim`)** | Lockfile drift between `frontend/package.json` and `frontend/package-lock.json`, `.dockerignore` excluding lockfile, or transient npm registry error. | The exact `npm ci` `ERR!` lines from Stage 1 Build Logs (last ~30 lines). |
| **Health check failing or wrong port** | Container didn't bind `0.0.0.0:${PORT:-10000}`, `APP_PASSCODE` was missing in `production` (startup refused boot), or **Health Check Path** isn't `/api/health`. | The startup lines from **Deploy Logs** (showing startup errors or Uvicorn `Uvicorn running on ...`) plus `Health Check Path` setting. |
| **`502 Bad Gateway` after deploy** | Container crashed (OOM on `512 MB` RAM), wrong `--workers` setting, or port mismatch on Render proxy handoff. | The **Deploy Logs** crash stack/exit code (exclude any secret values) and **Metrics** memory spike if shown. |
| **Login loop** (200 on `/api/auth/login` then immediate 401 or CSRF 403) | `SESSION_SECRET` changed/missing across restarts, `Host`/`Origin` mismatch on CSRF, `X-Forwarded-Proto: https` missing (`Secure` cookie dropped), or `--proxy-headers` fighting `TRUSTED_PROXY_HOPS`. | DevTools Network status codes (`POST /api/auth/login`, `GET /api/auth/status`), `Set-Cookie` attribute flags (redact cookie value!), and `req_id` lines from Deploy Logs. |
| **CSP errors in the browser console** | `Content-Security-Policy` blocking an unexpected external font/script URL or inline `<style>`/`<script>` (`CSP_MODE=enforce`). Temporarily switching `CSP_MODE=report-only` diagnoses without breaking the UI. | Exact browser console CSP error message (`blocked-uri` and `violated-directive`) verbatim. |

---

## 7. Post-Deploy Verification (Phase D5)

Run the included production smoke test from PowerShell against your live Render URL (passcode stays in `$env:SMOKE_PASSCODE` and is never echoed):

```powershell
$env:SMOKE_PASSCODE = "<your-render-app-passcode>"
.\.venv\Scripts\python.exe scripts\smoke_test.py --base-url https://<your-service>.onrender.com
Remove-Item Env:SMOKE_PASSCODE
```

This verifies `/api/health`, strict security headers, `/docs` disabled (`404`), unauthenticated `401`, cookie login flags (`HttpOnly`, `Secure`, `SameSite=Strict`), CSRF mismatch rejection (`403`), seeded meeting detail + `.md`/`.pdf` export, optional live text job (`1` Gemini call) + action-item edit + delete cleanup, and logout.

Also calibrate `TRUSTED_PROXY_HOPS` (default `1`) in Phase D5 by checking the `X-Forwarded-For` proxy chain depth from a real Render request so per-IP rate limiting isolates individual clients rather than sharing a proxy IP bucket.

---

## 8. Ongoing Operations

- **Manual redeploy:** In Render Dashboard, open **`clearer-meetings`** -> **Manual Deploy -> Deploy latest commit** (necessary because auto-deploy is set to `Off`).
- **Rotate `GEMINI_API_KEY` or `APP_PASSCODE`:** Update the value under **Environment -> Edit**, save with **Save and deploy**, and verify `/api/health`. To invalidate all active sessions immediately, also replace or regenerate `SESSION_SECRET`.
- **Freeze UI for public/examiner previews (`DEMO_READONLY`):** Set `DEMO_READONLY=true` under **Environment** and deploy. Visitors can log in, inspect notes, click `"Show in transcript"`, and export `.md`/`.pdf`/`.json`, while uploads, text analysis, action-item edits, and deletions are blocked cleanly (`403` + disabled UI controls) with zero Gemini API spend.

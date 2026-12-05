# Master Verification & Evaluation Test Plan (Phase D0)

## 1. Live Gemini API Call Budget & Rules
- **Total Hard Cap Across All Phases (D0–D5):** **150 live Gemini API calls maximum**
- **Call Counter Log:** `data/api_calls.log` (gitignored), incremented by live-test/benchmark runners and reported as `used / 150` in every Phase Report.
- **Pacing & Quota Protection:** Minimum **7 seconds** pause between live Gemini API requests; exponential backoff on `429` resource-exhausted errors; stop immediately and report on repeated quota failures.

### Planned Live Call Budget Allocation
| Phase | Purpose | Planned Live Calls | Running Total |
| :--- | :--- | ---: | ---: |
| D0 | Audit & planning (docs only) | 0 | 0 |
| D1 | Baseline checks (offline suites + scans + clean install) | 0 | 0 |
| D2 | Production hardening & local security suite (mocked + live HTTP security checks) | 0 | 0 |
| D3 | Local production rehearsal & `scripts/smoke_test.py` (1 small text job) | 1 | 1 |
| D4b.1 | Variance study: 10 synthetic cases (5 existing + 5 new frozen) x 3 runs each | 30 | 31 |
| D4b.2 | Prompt-injection variants: 5 frozen cases x 1 run each | 5 | 36 |
| D4b.3 | Real audio cases in `samples/real/` (if user provides; 2 calls/run x up to 5 files x 3 runs; 0 if absent) | 0–30 | 36–66 |
| D4b.4 | End-to-end HTTP latency: 10 text jobs (10 calls) + 5 audio jobs (10 calls) | 20 | 56–86 |
| D4b.5 | Real-model low-limit chunking test vs single-call baseline (1 extract + 1 merge + 1 baseline) | 3 | 59–89 |
| D4b.6 | Robustness live tests: garbage audio, tiny/empty edge texts, XSS payload transcript | 4–6 | 63–95 |
| D5 | Live Render URL smoke test (`scripts/smoke_test.py`: 1 text job + 1 audio job = 3 API calls) | 3 | **66–98 / 150** |

*(Buffer remaining: ~52–84 calls untouched for retries or extra user checks.)*

---

## 2. Verification Matrix

| ID | Category | What Is Verified | How (Tool / Command / Script) | Pass Criterion | Live API Calls |
| :--- | :--- | :--- | :--- | :--- | ---: |
| **T-01** | Core Unit & Pipeline | Transcription parsers, schemas, grounding, chunking, pipeline error mapping, storage CRUD, exporter (Markdown/PDF/JSON), evaluator | `pytest -v -m "not integration" --ignore=tests/test_ui.py --ignore=tests/test_api.py` | 48 / 48 PASS (0 regressions) | 0 |
| **T-02** | Backend API | Health, CORS, `evidence_span`, CRUD, forged-grounding protection, async job polling, 413 byte cap, 409 lock, TTL, exports | `pytest -v tests/test_api.py` (outside sandbox) | 7+ / 7+ PASS (expanded in D2) | 0 |
| **T-03** | Streamlit Fallback UI | Legacy `app/main.py` loads cleanly and renders mocked pasted-text flow | `pytest -v tests/test_ui.py` (outside sandbox) | 2 / 2 PASS | 0 |
| **T-04** | Frontend Build & Unit | Strict TypeScript check, Vite production bundle, pure validation/evidence/UI helpers | `cd frontend && npm.cmd run build && node --test tests/*.test.ts` | `tsc` exit 0, bundle built, 8+ / 8+ Node tests PASS | 0 |
| **T-05** | WCAG Contrast | Every phase-R6 foreground/background, UI border, and focus-ring color pair | `python scripts/check_contrast.py` | 20 / 20 PASS (`>=4.5:1` text, `>=3.0:1` UI borders/focus) | 0 |
| **T-06** | Python Syntax | Bytecode compilation of all Python modules (`src/`, `server/`, `scripts/`, `app/`) | `python -m compileall src server scripts app` | Exit 0, zero syntax errors | 0 |
| **T-07** | Static Lint & Audit | Unused imports/names via pure-Python `pyflakes` (if installable) + `npm audit` + `pip-audit` | Run cleanly; record exact output or `NOT RUN` with reason if blocked | 0 high/critical unmitigated findings (honest report) | 0 |
| **T-08** | Secret & Bundle Scans | Zero hardcoded `AIza` keys or unguarded secrets across git history and `frontend/dist` | `git log -S`, `git grep`, Python scan of `frontend/dist/*.{html,css,js}` | `0` leaked keys, `0` external asset URLs | 0 |
| **T-09** | Clean Environment Check | Clean venv install of split runtime-only `requirements.txt` + `npm ci` in `frontend/` | Temp venv install + Uvicorn import/health boot; `npm.cmd ci` | App boots cleanly on runtime-only deps (no dev/Windows bloat) | 0 |
| **T-10** | Coverage Report | Line coverage across `src/` & `server/` via pure-Python `coverage` | `coverage run -m pytest ... && coverage report` (if pure-Python installs cleanly) | Exact % reported honestly | 0 |
| **T-11** | D2 Security Unit Tests | Passcode auth, short-lived signed token, rate limits, daily cap 429, `DEMO_READONLY`, CSP/HSTS/cache headers, disabled `/docs`, empty passcode guard, `SEED_DEMO` | Expanded `tests/test_api.py` | All new + existing tests PASS | 0 |
| **T-12** | D2 Live HTTP Security Probe | Unauth 401, brute-force throttle 429, >15 MB streaming 413, filename traversal, wrong extension 400, no wildcard CORS, no stack/path leaks, concurrent 409, temp cleanup | Automated script against live local production-mode Uvicorn (`APP_ENV=production`) | 100% PASS reported item-by-item | 0 |
| **T-13** | D3 Docker & Smoke Rehearsal | Multi-stage `Dockerfile` build/run (if Docker present, else `DOCKER BUILD NOT TESTED`) + `scripts/smoke_test.py` against local prod server | `scripts/smoke_test.py` (`SMOKE_PASSCODE` env var) | Full E2E flow passes over HTTP | 1 |
| **T-14** | D4 Synthetic Variance Study | 5 existing + 5 new frozen cases (`eval/cases_extra/`) x 3 runs each | Evaluation harness in D4b with >=7s pacing & `api_calls.log` | Mean, min/max, decision/action count stability + Wilson 95% CIs reported | 30 |
| **T-15** | D4 Prompt Injection Suite | 5 frozen injection transcripts attempting instruction override | Frozen evaluator run in D4b | 0 injected instructions followed | 5 |
| **T-16** | D4 Pure-Python WER & Real Audio | Pure-Python word-level Levenshtein unit tests; real audio runs if `eval/real/` files supplied | Unit tests always run; real WER/metrics run if files exist, else `NOT RUN` | Exact WER & metrics reported (Hinglish separate) | 0–30 |
| **T-17** | D4 E2E Latency Benchmark | End-to-end HTTP `POST /api/jobs/...` to completion across >=10 text + >=5 audio payloads | Benchmark script in D4b | Median, p95, min, max latency + file sizes reported | 20 |
| **T-18** | D4 Real Chunking Comparison | Low `CHUNK_CHAR_LIMIT` multi-chunk extraction vs single-call extraction on long synthetic transcript | Harness run in D4b | Compare dedupe, missed items, and summary quality honestly | 3 |
| **T-19** | D4 Robustness & XSS | Silent 5s WAV, fake `.mp3` random bytes, empty text, 1-char text, huge single line, timestamps-only text, XSS transcript payload (`grep` for `dangerouslySetInnerHTML`) | Robustness runner + source scan + manual browser XSS payload file | Friendly errors / safe output, 0 crashes, 0 unsafe HTML | 4–6 |
| **T-20** | D5 Live Render Smoke Test | Cold start after idle + warm latency, HTTPS, headers, auth, rate limit, `/docs` 404, health, 1 text + 1 audio job, export, delete | `scripts/smoke_test.py` against live Render URL | All checks PASS + manual browser checklist handed to user | 3 |

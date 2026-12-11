# Hirescope

A job portal for one job seeker at a time. A user signs up, describes the job they want (titles, skills, years, cities, remote, salary, companies to hide) or fills it from a resume, then picks sources. The dashboard lists jobs from those sources, scored 0-100 by fit, with an apply link and a small application tracker.

This is also a DevOps portfolio project, so how it is built and shipped matters as much as the features. Website first, then Android and iOS (Expo) on the same API.

## Layout

```
backend/          FastAPI API + ingest worker (same image), Alembic migrations
frontend/         Next.js 15 App Router website
deploy/helm/      Helm chart (api, web, ingest CronJob, Postgres StatefulSet, ingress, ServiceMonitor, PrometheusRule, Grafana dashboard, PDBs)
```

### Backend (`backend/`)
- Python 3.12+ (the owner runs 3.14). FastAPI, SQLAlchemy 2.0, pydantic-settings, PyJWT, cryptography, bcrypt, httpx, prometheus-client.
- SQLite by default (`sqlite:///./hirescope.db`), Postgres via `DATABASE_URL` (psycopg 3). Schema: Alembic (`backend/migrations/`, `alembic upgrade head`) wherever `AUTO_CREATE_TABLES=false` (cluster, docker-compose). Local SQLite and tests keep `create_all` plus `db.ADDED_COLUMNS`. Any model change needs a migration: `.venv/bin/alembic revision --autogenerate -m "..."` against a database at head, then review it. `migrations/env.py` takes a Postgres advisory lock so parallel pods migrate one at a time.
- `app/config.py` settings from env or `backend/.env`: `APP_ENV` (`dev` default; the Docker image sets `prod`, and outside dev the API refuses to start unless `JWT_SECRET` is non-default and at least 32 chars; the ingest worker doesn't check it), `DATABASE_URL`, `JWT_SECRET`, `DATA_KEY` (Fernet key for the application kit; dev derives one from `JWT_SECRET`, outside dev the API refuses to start without a valid one), `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `COMPANIES_FILE`, `JOB_TTL_DAYS` (21, drops jobs not seen in that long).
- `app/routers/auth.py`: `/api/auth/register`, `/api/auth/login` (form), `/api/auth/me`.
- `app/routers/profile.py`: `GET/PUT /api/profile`, `POST /api/profile/resume` (multipart, PDF/DOCX/TXT, 2 MB, parsed in memory, never stored), `GET/PUT /api/sources`, `GET /api/quick-links?hours=` (link sources in priority order LinkedIn, Naukri, Wellfound, Indeed, Instahyre; LinkedIn gets `f_TPR=r<hours*3600>`, Naukri `jobAge` and Indeed `fromage` round up to whole days).
- `app/routers/kit.py`: application kit. `GET/PUT/DELETE /api/kit` (phone, city, LinkedIn/GitHub/portfolio, notice, current/expected CTC in LPA, work authorization, relocate, intro, up to 20 custom Q&A), stored as one Fernet-encrypted blob (`app/crypto.py`, `ApplicationKit` table). `GET /api/jobs/{id}/kit` returns copy-ready fields (name/email from the account, years/skills from the profile, job's skills first) and a cover note drafted from facts only (`draft_note`).
- `app/routers/referral.py`: `GET /api/jobs/{id}/referral` drafts a referral message and a connection note (300 chars max, LinkedIn's limit) from facts only, plus a link to LinkedIn's own people search for the company (1st/2nd connections). `PUT`/`DELETE` mark or unmark "asked" (`ReferralAsk`: date and company only, never who). The feed's `referral_asked_at` is the latest ask at that company. Hirescope never reads LinkedIn or sends anything; the user picks the person and sends it.
- `app/routers/jobs.py`: `GET /api/jobs` (tab, q, remote_only, min_score, `posted_within_hours` 1-168, `sources` and `levels` comma lists, `max_years` + `include_unstated` for years asked, `region` = `india_first` (default; jobs whose location names India or an Indian city come first, each group by fit) / `india` / `anywhere`, limit, offset), `PUT /api/jobs/{id}/status`, `GET /api/jobs/stats`. Each job carries `first_seen_at` (when we fetched it), `level`, `years_min`, `years_max`.
- `app/enrich.py`: reads each posting once at ingest: skills it asks for (the `resume.SKILLS` dictionary), years wanted (only numbers near words like "experience") and a level (`entry`/`mid`/`senior`/`lead`, from the title, else from years). Stored on `Job`; `ingest.backfill` fills older rows.
- `app/matching.py`: transparent score. 45 skills (average of the posting's skills you cover and your skills it uses), 30 title, 15 location, 10 experience (stored years, else level, else a regex). Returns matched skills, missing skills (asked for by the job, not in your profile), reasons and a per-factor `breakdown`.
- `app/resume.py`: rule-based resume parser (skills dictionary, titles, Indian cities, years from "N years" or merged date ranges). No LLM, no network.
- `app/sources/`: Lever postings are read whole (`descriptionPlain` + every `lists` section + `additional`), since requirements and years sit in the lists. Adzuna (needs free keys, country `in`, last 7 days) and public Greenhouse/Lever/Ashby board APIs listed in `companies.yaml`. Greenhouse "posted" is `first_published` (`updated_at` changes on every edit); a re-fetch updates `posted_at`. Link-only "quick search" URLs for LinkedIn, Naukri, Indeed, Instahyre, Wellfound: those sites have no public job API and scraping them breaks their terms, so never scrape them.
- `app/ingest.py`: `python -m app.ingest` runs once, `--loop --interval 3600` keeps polling. Dedupe by fingerprint (company|title|city); the feed keeps the best-scoring copy.
- `app/check_companies.py`: checks every slug in `companies.yaml`. All 27 boards answered in December 2026; dead ones are listed at the top of the file.
- `DATABASE_URL` accepts hosted-style `postgres://` / `postgresql://` URLs and switches them to psycopg 3. Every `/api` response carries `Cache-Control: no-store` (Vercel proxies `/api` on the live site).
- `/healthz`, `/readyz`, `/metrics` (Prometheus): `hirescope_http_requests_total`, `hirescope_http_request_duration_seconds`, and ingest gauges from `app/metrics.py` (`IngestCollector` reads the latest `ingest_runs` row per source at scrape time, because the ingest CronJob exits and can't be scraped): `hirescope_ingest_last_run_success`, `hirescope_ingest_last_success_timestamp_seconds`, `hirescope_ingest_last_run_fetched`, `hirescope_jobs`. Every API replica reports the same values; aggregate with `max`.
- Tests: `.venv/bin/pytest -q` (65 pass). Lint: `.venv/bin/ruff check .` (line length 120).

### Frontend (`frontend/`)
- Next.js 15.5, React 19, TypeScript, plain CSS in `src/app/globals.css`, icons from `lucide-react`, fonts from `geist`.
- `/api/*` is proxied to `API_INTERNAL_URL` (default `http://127.0.0.1:8000`) by a rewrite in `next.config.mjs`; in Kubernetes the ingress routes `/api` instead. `output: standalone`.
- JWT kept in localStorage (`hirescope_token`); `src/lib/api.ts` is the only API client.
- Pages: `/login`, `/signup` (form beside `Sift`, a looping canvas: graphite dots fall, a 0-100 ruler fades them, only teal fits pass), `/onboarding` (step 1 profile + resume upload, step 2 sources), `/kit` (edit the application kit), `/kit/[jobId]` (small pop-up window opened by the Answers button on a card: every answer with a copy button, editable cover note, "Open application"; meant to sit beside the employer's form), `/referral/[jobId]` (pop-up from the Referral button: people-search link, first-name field that fills the greeting and stays in the browser, editable message and connection note with copy buttons, "I asked for a referral"; marks reach the dashboard by `postMessage`), `/dashboard` (sidebar filters: search, minimum fit, posted within, remote, experience level, years asked, platform; pipeline counts, quick-search links; tabs; job list). Cards show level and years, posted time, and "From <platform> · fetched <time>". The platform filter only lists feed sources; LinkedIn and the other link-only sites never have jobs in the feed.

### Design rules (from an unslop pass, keep them)
- Graphite neutrals, one accent: teal `#0f766e`, only for the primary action, the selected tab and strong scores.
- Geist for text, Geist Mono for numbers. Weights 400/500, sentence case, no trailing periods on labels or buttons, no exclamation marks, no emoji.
- 4px spacing grid; radius 8 for controls, 12 for cards.
- Signature: a score is a mono number over a thin 0-100 ruler (`Reading` in `components/Brand.tsx`). The best match (score >= 70) opens into a per-factor breakdown.
- Motion only on hover/press, one curve `cubic-bezier(0.22, 1, 0.36, 1)`. Two exceptions: the dashboard's first-load skeleton pulses (off under `prefers-reduced-motion`), because a frozen grey block reads as broken. The sign-in side's `Sift` canvas loops too (asked for by the owner); under `prefers-reduced-motion` it draws one still frame.

## Run locally

```bash
cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --port 8000
cd frontend && npm install && API_INTERNAL_URL=http://127.0.0.1:8000 npm run dev
cd backend && .venv/bin/python -m app.ingest      # load jobs
```

## Run with Docker

```bash
cp .env.example .env                      # optional; fill secrets for APP_ENV=prod
docker compose up --build -d --wait       # db (postgres:17), api, worker (hourly ingest), web
WEB_PORT=3100 API_PORT=8100 docker compose up --build -d --wait   # if the dev servers hold 3000/8000
docker compose down -v                    # stop and drop the database volume
```

`frontend/Dockerfile` builds the Next.js standalone output (node:22-alpine, non-root); `API_INTERNAL_URL` is a build arg because the rewrite is fixed at build time. A blank `JWT_SECRET=` falls back to the default, which `APP_ENV=prod` rejects.

## CI (`.github/workflows/ci.yml`)

On every PR and push to main: backend ruff + pytest (Python 3.12), frontend typecheck + build (Node 22), both images built natively for amd64 (`ubuntu-24.04`) and arm64 (`ubuntu-24.04-arm`) and scanned with Trivy on each (SARIF to the Security tab; fixable HIGH/CRITICAL fail), and a compose smoke test (stack up, health checks, register a synthetic user through the web proxy). On main each build is pushed by digest and the `manifest` job joins them into multi-arch `ghcr.io/<owner>/hirescope-api|web` tags `sha-<commit>` and `latest` (the Oracle Cloud VM is ARM). Actions are pinned to commit SHAs; `.github/dependabot.yml` updates pip, npm, actions and base images weekly. Also `helm lint`/`helm template` on the chart. After a main build, `bump-gitops` commits `sha-<commit>` into `gitops/values/hirescope.yaml` in the OpsPilot repo (needs repo secret `OPSPILOT_TOKEN`: fine-grained, Contents read/write on `rishabh30Gupta/opspilot` only; skipped with a notice if missing).

## Kubernetes (OpsPilot)

Chart: `deploy/helm/hirescope`. Deployed by ArgoCD from the OpsPilot repo (`~/opspilot`, `gitops/apps/hirescope.yaml`, multi-source: this chart + `gitops/values/hirescope.yaml` + `gitops/hirescope/` for the SealedSecret). The API pod runs `alembic upgrade head` in an init container. Secrets come only from the `hirescope-secrets` Secret (JWT_SECRET, DATA_KEY, POSTGRES_PASSWORD, optional ADZUNA_*), created by `opspilot/scripts/seal-hirescope-secrets.sh` (Sealed Secrets controller app in `gitops/apps/sealed-secrets.yaml`). URL: http://hirescope.localhost:8081. Monitoring: the chart ships a PrometheusRule (ingest source failing, ingest stale > 3h, CronJob not succeeding, API down, 5xx > 5%, p95 > 1s) and a Grafana dashboard "Hirescope" (ConfigMap with `grafana_dashboard: "1"`, JSON in `files/grafana-dashboard.json`). Alertmanager has no receiver yet, so alerts show in Prometheus/Alertmanager only. String columns have lengths that SQLite ignores and Postgres enforces: trim to the column size in `ingest.upsert`. GHCR packages are private by default: make them public or add an `imagePullSecrets` entry.

## Roadmap
0. Going live: `docs/GO-LIVE.md`. Live demo on Vercel (web) + Render free (API, `render.yaml`) + Neon (Postgres) + GitHub Actions ingest at :07 and :37 (`.github/workflows/ingest.yml`; GitHub delays and drops scheduled runs, hence twice an hour). Self-hosted Oracle plan (k3s on ARM, or `deploy/vm/` compose on the 1 GB micro VM) is ready but blocked on Oracle capacity.
1. `docs/PLAN.md` and `docs/ARCHITECTURE.md`.
2. Done: docker-compose, frontend Dockerfile, GitHub Actions CI. Left: bump the image tag in gitops values.
3. Done in code: Helm chart, ArgoCD app, Sealed Secrets, Alembic. Deployed on the k3d cluster, Grafana dashboard and alerts done. Left: an Alertmanager receiver (Telegram or email).
4. Features: "Newest first" sort, daily Telegram/email digest, company watchlist, tailored resume bullets (referral drafts done), salary insights, application analytics.
5. Browser extension (Chrome/Edge, Manifest V3) that fills Greenhouse, Lever and Ashby application forms from the kit; the user reviews and submits, it never submits by itself. Career pages can't be embedded (X-Frame-Options DENY) or filled across origins, so this is the way to autofill.
6. Mobile apps with Expo on the same API.

## Rules
- The owner works at Vetty (background screening, FCRA). Never put real PII, real resumes, credentials, API keys or tokens in code, tests, fixtures or commits. Use synthetic data (John Doe, example.com). Secrets go in `.env` (git-ignored) or Sealed Secrets on the cluster.
- Don't scrape LinkedIn, Naukri, Indeed or any site whose terms forbid it.
- Keep the score explainable; no hidden ranking.

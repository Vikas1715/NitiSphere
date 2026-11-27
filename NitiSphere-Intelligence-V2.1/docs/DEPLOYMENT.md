# Deployment guide: Vercel (frontend) + Render (backend) + Supabase (database, auth, storage)

Nothing here has been deployed on your behalf. The configuration is validated by tests and local builds only; follow these steps with your own accounts.

```
Browser ──► Vercel (React/Vite static)  ──► Render (FastAPI + embedded job worker) ──► Supabase Postgres / Auth / Storage
                    └──── Supabase Auth (anon key, public) ────────────────────────────────┘
```

## 0. Order of operations
1. Supabase  →  2. Render (needs Supabase values)  →  3. Vercel (needs the Render URL)  →  4. go back to Render and set the Vercel URL in `FRONTEND_ORIGINS` / `FRONTEND_BASE_URL`  →  5. Supabase redirect URLs  →  6. smoke test.

## 1. Supabase
1. Collect (Project Settings > API): **Project URL**, **anon key**, **service_role key**. For projects with asymmetric (ES256) JWT signing keys leave `SUPABASE_JWT_SECRET` empty; the backend validates tokens through the JWKS endpoint of `SUPABASE_URL`.
2. Project Settings > Database > Connection string > **Session pooler** (port 5432). Copy it as `DATABASE_URL`. Do **not** use `db.<ref>.supabase.co`: it is IPv6-only and Render cannot reach it. Do not use the Transaction pooler (6543) for migrations. `postgresql://` is accepted and converted to `postgresql+psycopg2://` automatically.
3. **Back up** the database (Dashboard > Database > Backups or `pg_dump`) before the first migration on an existing project. Migration `0002` upgrades V1 data in place.
4. After the first successful Render deploy (tables exist), run `scripts/supabase_setup.sql` once in the SQL editor (private `ria-files` bucket + deny-by-default RLS). Re-running is safe.
5. Authentication > URL Configuration: Site URL = your Vercel URL; add `https://<your-app>.vercel.app/**` (and your custom domain) to Redirect URLs. Keep the Email provider enabled.

## 2. Render (backend)
1. Push the repo to GitHub. Render > New > **Blueprint** > select the repo (reads `render.yaml`). Or New > Web Service: root directory `backend`, runtime Python, build `pip install -r requirements.txt`, start command exactly as in `render.yaml`.
2. Fill in the `sync: false` variables (full list in section 6). Leave `FRONTEND_ORIGINS` as a placeholder until the Vercel URL exists; **the server refuses to start in production if `FRONTEND_ORIGINS` is empty or localhost-only**, so enter your real Vercel URL (you can pick the project name first, or temporarily set any `https://placeholder.vercel.app` and fix it in step 4).
3. Deploy. The start command is `alembic upgrade head && uvicorn app.main:app --workers 1 …`:
   - **Migrations run on every start, before the server accepts traffic.** They are idempotent; if the database is unreachable or a migration fails, the deploy fails instead of serving a broken app. Check the logs for `Running upgrade …`.
   - **Exactly one worker process** (`--workers 1`): the job worker thread and the in-memory rate limiter live in the API process.
4. Check `https://<service>.onrender.com/health` → `{"status":"ok"}`. The startup log shows `AI mode: real providers | auth: supabase | storage: supabase`. Any `PRODUCTION CONFIG:` or `CONFIGURATION OVERRIDE:` lines are things to fix.
5. **OCR:** Render's native Python runtime has no Tesseract; scanned PDFs report "OCR not available". To enable it, switch the service to Docker runtime using `backend/Dockerfile` (installs Tesseract).

### Background jobs
- Default `EMBEDDED_WORKER=true`: a worker thread in the web process pulls jobs from the database queue. Jobs are durable: a restart re-queues stale `running` jobs after `JOB_STALE_SECONDS`.
- **Free tier caveat:** a sleeping instance runs no worker. Jobs enqueued while it is awake are processed; after sleeping, the first request wakes it and the worker resumes pending jobs. Long AI runs started right before the instance idles out may be interrupted and are retried automatically.
- Always-on / scaling: upgrade the web service to a paid plan, or set `EMBEDDED_WORKER=false` on the web service and add a **Background Worker** running `python -m app.jobs.worker` with the same environment variables. Never run more than one web worker process with the embedded worker enabled unless you accept concurrent workers (the queue uses row claiming, so this is safe but multiplies provider RPM).

## 3. Vercel (frontend)
1. Vercel > Add New > Project > import the repo. **Root Directory: `frontend`**. Framework preset Vite is detected; `frontend/vercel.json` supplies build/output settings, SPA rewrites (deep links such as `/projects/<id>` work on refresh), long-lived caching for `/assets/*` and security headers.
2. Environment variables (Production and Preview): `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` (section 6). They are inlined **at build time**: change one → redeploy.
3. Deploy, copy the production URL, then go to Render and set `FRONTEND_ORIGINS` and `FRONTEND_BASE_URL` to it (several origins: comma-separated, e.g. a custom domain too) and let Render redeploy. Preview deployments get different URLs; add them to `FRONTEND_ORIGINS` only if you need to test against them.

## 4. Smoke test after deploying
1. Open the Vercel URL, sign up / log in (Supabase Auth). Make sure the browser console shows no CORS errors.
2. Create a project, upload a small document → status "extracted" (exercises Storage + job queue).
3. Run a stage → output appears (exercises the AI providers). If it fails, the stage shows the provider error honestly; see "AI providers" below.
4. From any machine with your `.env`: `python backend/scripts/verify_setup.py` (Windows: `.\scripts\verify_setup.ps1`) checks DB, migrations, JWKS, Storage and providers with PASS/FAIL/WARN.

## 5. Operational notes and limits
- **Render free:** sleeps after ~15 min idle (first request 30-60 s; the frontend retries GETs automatically and shows a "may be waking up" message), 512 MB RAM, ephemeral disk (files live in Supabase Storage).
- **Supabase free:** projects pause after a week of inactivity; limited size; no guaranteed backups.
- **AI providers:** free tiers have RPM/daily limits and can return 429/503 at any time. The provider manager applies per-provider cooldowns, retries transient errors, degrades heavy→light model, then falls back to the second provider. If **all** providers fail, the stage is marked failed with the real error; it is never reported as a fallback success. Free models may use prompts for training: do not upload confidential data unless the provider's terms permit. Verify models/limits at https://ai.google.dev/gemini-api/docs/rate-limits and https://openrouter.ai/docs/api-reference/limits.
- **No token streaming:** AI work runs as durable background jobs and the UI polls progress (with backoff, paused on hidden tabs). Streaming through a job queue and a sleeping free-tier host would not be reliable, so it was deliberately not added.
- **Rate limiter** is in-memory (single instance).
- Windows environment variables override `.env` locally; `verify_setup.ps1 -ClearOverrides` clears them.

## 6. Environment variables

### Vercel (all public; never put secrets here)
| Variable | Value |
|---|---|
| `VITE_API_URL` | `https://<service>.onrender.com` (no trailing slash) |
| `VITE_SUPABASE_URL` | `https://<ref>.supabase.co` |
| `VITE_SUPABASE_ANON_KEY` | Supabase **anon** key |

### Render (secrets only in the dashboard)
| Variable | Required | Value |
|---|---|---|
| `ENVIRONMENT` | yes | `production` (preset by `render.yaml`) |
| `AUTH_MODE` | yes | `supabase` (preset) |
| `STORAGE_BACKEND` | yes | `supabase` (preset) |
| `AI_MOCK_MODE` | yes | `false` (preset) |
| `DATABASE_URL` | yes | Supabase **Session pooler** URI |
| `SUPABASE_URL` | yes | `https://<ref>.supabase.co` |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | service_role / `sb_secret_…` key (backend only) |
| `SUPABASE_JWT_SECRET` | only for HS256 projects | JWT secret; blank for ES256/JWKS |
| `FRONTEND_ORIGINS` | yes | Vercel origin(s), comma-separated, no `*` |
| `FRONTEND_BASE_URL` | yes | Vercel URL (email links) |
| `ADMIN_EMAILS` | yes | comma-separated emails that become Admin |
| `GEMINI_API_KEY` | yes (primary AI) | Google AI Studio key |
| `OPENROUTER_API_KEY` | recommended | fallback provider key |
| `SMTP_HOST`/`SMTP_PORT`/`SMTP_USER`/`SMTP_PASSWORD`/`SMTP_FROM` | optional | email; without it the app shows copyable invite links |
| `GEMINI_MODEL_HEAVY`/`_LIGHT`, `OPENROUTER_MODEL_*`, `*_RPM`, `*_DAILY_LIMIT`, `GEMINI_TIMEOUT_SECONDS`, `EMBEDDED_WORKER`, `LOG_LEVEL` | optional | defaults in `backend/.env.example` |

### Supabase (dashboard settings, not env vars)
| Where | Setting |
|---|---|
| Authentication > URL Configuration | Site URL = Vercel URL; Redirect URLs include `https://<app>.vercel.app/**` |
| Authentication > Providers | Email enabled |
| SQL editor | run `scripts/supabase_setup.sql` once (private bucket `ria-files`, RLS) |
| Settings > API | copy URL, anon key (→ Vercel), service_role key (→ Render only) |
| Settings > Database | Session pooler URI (→ Render `DATABASE_URL`) |

## 7. Rollback and migrations
- Roll back the frontend from the Vercel deployments list (instant). Roll back the backend by redeploying a previous commit on Render. Alembic migrations are forward-only; take a Supabase backup before releases that add a migration. To run a migration manually: `cd backend && alembic upgrade head` with the production `DATABASE_URL` exported.

## 8. Local development
See `README.md`. `docker-compose.yml` starts PostgreSQL + backend in mock/dev-auth mode for local use only. Profiling: `python backend/scripts/profile_api.py` prints SQL statement counts and timings per endpoint.

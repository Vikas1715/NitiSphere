# NitiSphere Intelligence

*Intelligence. Evidence. Impact.*

A multi-user web application that helps teams run structured **RIA** assessments across six fixed stages: **Rationale, Objective, Appraisal, Monitoring, Evaluation, Feedback**. Users upload documents, a Document Intelligence Agent builds a sourced evidence library, six specialised agents (coordinated by a LangGraph orchestrator) draft each stage, and the team reviews, comments, edits and exports a PDF / Word report.

> The platform supports expert analysis. It does not replace human judgement or make policy decisions. AI output is a draft that needs expert verification, especially any legal or regulatory reference.

## What is new in V2
See `CHANGELOG.md`. Highlights: NitiSphere branding and a redesigned interface; reliable per-stage status and progress; persistent notifications with a notification centre and per-user preferences; structured @mentions; avatars; email invitations and role changes; human-readable activity timeline; tasks; global search; project lifecycle; a 29-topic Help Centre (`?` in the top bar, guide in `docs/USER_GUIDE.md`); a durable database-backed job queue; hybrid retrieval; branded PDF/Word reports. Honest limits: email is sent only when SMTP is configured; live Supabase, real AI keys and SMTP were **not** exercised in the build environment (see `docs/TESTING_REPORT.md`).

## 1. Main features
- Supabase Auth (signup, login, logout, password reset), protected routes, profile, admin role.
- Projects with dashboard, history, resume-from-last-stage, confirmed deletion.
- Team collaboration: owner / editor / reviewer / viewer roles enforced **on the backend**, threaded comments, Draft / In Review / Approved status.
- Uploaded documents (PDF, DOCX, TXT, CSV, XLSX; optional OCR via Tesseract) as the **primary evidence**. Page/section references preserved; failures are reported, never silently ignored.
- Optional per-project **external research**, clearly labelled and kept separate from uploaded evidence.
- Evidence library with gaps and conflicts flagged.
- Six stage agents + orchestrator; rerun a single stage with extra instructions; approved outputs are never silently overwritten; every edit/rerun creates a new version.
- Every statement is tagged by basis (uploaded evidence / external / methodological guidance / Indian regulatory reference / AI analysis / assumption).
- 13-section report, editable, versioned, PDF and DOCX export; indicative work plan and timelines.
- Multi-provider AI manager (Gemini primary, OpenRouter fallback, Mock for development) with limits, fallback, usage and error tracking; Admin panel.

## 2. Technology stack
Frontend: React 18, Vite, TypeScript, React Router, plain CSS + CSS Modules (no Tailwind), supabase-js, lucide-react.
Backend: Python 3.12+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, LangGraph, PyMuPDF, python-docx, openpyxl, reportlab.
Data: PostgreSQL + Auth + Storage on Supabase. Deploy: Vercel (frontend), Render (backend), GitHub.

## 3. Folder structure
```
NitiSphere-Intelligence/
  frontend/            React app (src/components, pages, layouts, services, hooks, styles, types, utils)
  backend/
    app/api            FastAPI routers          app/agents          six stage agents
    app/core           config, auth, roles      app/orchestrator    LangGraph workflow
    app/models         SQLAlchemy models        app/document_processing  extraction, chunking, intelligence
    app/schemas        Pydantic API schemas     app/ai_providers    Gemini, OpenRouter, Mock, manager
    app/services       storage, audit, search   app/reports         report builder, PDF/DOCX renderers
    alembic/           migrations               tests/              pytest suite
  docs/                ARCHITECTURE, DATABASE_SCHEMA, API_DOCUMENTATION, DEPLOYMENT
  scripts/             dev start scripts, Supabase SQL     sample_data/   fictional demo document
  docker-compose.yml   local Postgres + backend           render.yaml    Render blueprint
```

## 4. Prerequisites
Python 3.12+, Node.js 20+, Git. Optional: Tesseract OCR (Windows installer from the UB Mannheim build; macOS `brew install tesseract`; Linux `apt install tesseract-ocr`), Docker.
Accounts for production: Supabase, Render, Vercel, GitHub; optional Google AI Studio and OpenRouter keys.

## 5. Quick start: no accounts, no API keys (Mock AI + dev login)
This runs the whole UI and workflow locally. Output is clearly labelled MOCK. **Dev login accepts any email without a password; it is refused when `ENVIRONMENT=production`.**

**Windows PowerShell**
```powershell
cd NitiSphere-Intelligence\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope Process Bypass
pip install -r requirements-dev.txt
$env:AUTH_MODE="dev"; $env:AI_MOCK_MODE="true"; $env:STORAGE_BACKEND="local"; $env:DATABASE_URL="sqlite:///./dev.db"; $env:ADMIN_EMAILS="admin@example.com"
uvicorn app.main:app --reload --port 8000
```
Second terminal:
```powershell
cd NitiSphere-Intelligence\frontend
copy .env.development.example .env.local
npm install
npm run dev
```
**macOS / Linux**
```bash
./scripts/dev_backend.sh        # backend (creates .venv, installs, starts on :8000)
cd frontend && cp .env.development.example .env.local && npm install && npm run dev
```
Open http://localhost:5173, log in as `admin@example.com` (gets the Admin role). Upload `sample_data/plastic_packaging_survey.txt`, choose *Start document analysis*, then *Run all six stages*.
(SQLite is used only for this local demo and tests; production uses PostgreSQL. `docker-compose.yml` offers a local PostgreSQL alternative.)

## 6. Full setup with Supabase + real AI providers
### 6.1 Supabase project, database and migrations
1. Create a project; collect URL, anon key, service_role key, JWT secret and the DB connection string (see `docs/DEPLOYMENT.md` section 1; use the **Session pooler** URI with scheme `postgresql+psycopg2://`).
2. Copy `backend/.env.example` to `backend/.env` and fill in the values (never commit it).
3. Run migrations:
```powershell
cd backend ; .\.venv\Scripts\Activate.ps1 ; alembic upgrade head
```
```bash
cd backend && source .venv/bin/activate && alembic upgrade head
```
4. In the Supabase SQL editor run `scripts/supabase_setup.sql` (private bucket `ria-files`, deny-by-default row-level security).

### 6.2 Supabase Auth
Authentication > URL Configuration: Site URL `http://localhost:5173` (production: your Vercel URL) and redirect URLs `.../reset-password`. Keep the Email provider enabled. Set `ADMIN_EMAILS` to your email so you become Admin on first login.

### 6.3 Supabase Storage
Bucket `ria-files` (name kept from V1 so existing deployments keep their files) must be **private** (the SQL script does this). Set `STORAGE_BACKEND=supabase` and `SUPABASE_SERVICE_ROLE_KEY` (backend only).

### 6.4 Gemini and OpenRouter keys
- Gemini: create a key at https://aistudio.google.com/apikey and set `GEMINI_API_KEY`.
- OpenRouter: create a key at https://openrouter.ai/keys and set `OPENROUTER_API_KEY`. Only models ending in `:free` are used unless `ALLOW_PAID_MODELS=true` (leave false).
- Set `AI_MOCK_MODE=false`.
Free tiers have strict limits and different data-use terms; check them before uploading anything sensitive (see section 12).

### 6.5 Provider / model configuration
Defaults live in `.env` (`GEMINI_MODEL_HEAVY/LIGHT`, `OPENROUTER_MODEL_HEAVY/LIGHT`, `PRIMARY_PROVIDER`, `FALLBACK_PROVIDER`, `*_RPM`, `*_DAILY_LIMIT`). **Model names and free-tier availability change; verify them at implementation time** (Google AI Studio rate-limit page, openrouter.ai model list) and update the values. Admins can change enabled/priority/models/limits at runtime in *Admin panel > AI providers*. "Heavy" models serve Appraisal, Evaluation and consolidation; "light" models serve extraction, classification and the other stages.

### 6.6 Run with real services
Backend: `uvicorn app.main:app --reload --port 8000`. Frontend: copy `frontend/.env.example` to `frontend/.env.local`, fill in `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, then `npm run dev`.

## 7. Environment variables
**Backend (`backend/.env.example`)**: `APP_NAME`, `FRONTEND_BASE_URL`, `SMTP_HOST/PORT/USER/PASSWORD/FROM/USE_TLS` (optional; no SMTP means no email is sent and nothing is reported as sent), `INVITE_TTL_DAYS`, `MAX_AVATAR_KB`, `EMBEDDED_WORKER`, `JOB_STALE_SECONDS`, `JOB_POLL_SECONDS`; `ENVIRONMENT` (production disables dev login/SQLite/API docs); `FRONTEND_ORIGINS` (CORS allow-list); `ADMIN_EMAILS`; `DATABASE_URL`; `AUTH_MODE` (`supabase`|`dev`); `SUPABASE_URL`, `SUPABASE_JWT_SECRET` (token validation), `SUPABASE_SERVICE_ROLE_KEY` (storage); `STORAGE_BACKEND` (`supabase`|`local`), `SUPABASE_STORAGE_BUCKET`, `MAX_UPLOAD_MB`, `SIGNED_URL_TTL_SECONDS`; `AI_MOCK_MODE`; `PRIMARY_PROVIDER`, `FALLBACK_PROVIDER`, `GEMINI_*`, `OPENROUTER_*`, `ALLOW_PAID_MODELS`; `EXTERNAL_SEARCH_PROVIDER` (`wikipedia`|`brave`|`none`), `BRAVE_SEARCH_API_KEY`.
**Frontend (`frontend/.env.example`)**: `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` (public anon key only).

## 8. Mock AI mode
`AI_MOCK_MODE=true` routes every AI call to the Mock provider. Everything is flagged MOCK (sidebar banner, badges, report banner). It exists to test the UI, orchestration and automated tests without keys or quota. Never use mock output as analysis.

## 9. Tests
```powershell
cd backend ; .\.venv\Scripts\Activate.ps1 ; python -m pytest -q          # backend tests (see docs/TESTING_REPORT.md)
cd ..\frontend ; npm test ; npm run build                                  # frontend unit tests + type-check + build
```
Browser smoke test: `frontend/e2e/smoke.cjs` (Playwright; needs backend in dev mode and `npm run dev` running). Backend tests cover authentication, role permissions, project CRUD, upload validation, extraction for every format, evidence storage, the orchestrated workflow, approved-output protection, provider failure/fallback, comments and membership, report generation and PDF/DOCX export, external-research labelling and the terminology rule. Tests that need real Supabase or AI keys are not automated; see section 10.

## 10. Manual integration checklist (needs your credentials)
1. Sign up in the UI -> confirmation email -> log in. 2. Create a project and upload a PDF; check the file appears in the Supabase bucket (private). 3. Start analysis with real keys; check *Admin > AI providers* shows usage. 4. Run stages, generate a report, download PDF and DOCX. 5. Invite a second user as Viewer and confirm they cannot edit.

## 11. Deployment
Step-by-step instructions for Vercel, Render and GitHub are in `docs/DEPLOYMENT.md`. Commands to publish the code:
```powershell
git init ; git add . ; git commit -m "Initial commit" ; git branch -M main
git remote add origin https://github.com/YOUR-USER/YOUR-REPO.git ; git push -u origin main
```

## 12. Security and data handling
- API keys only in backend environment variables; `.env` is git-ignored; the frontend only holds the public anon key.
- Every project endpoint checks membership and role server-side; non-members get 404.
- Private storage, authenticated downloads, upload type/size/content checks, rate limits, CORS allow-list, audit log. Document contents are not written to logs or audit entries.
- Text of excerpts is sent to the configured AI provider. **Free-tier providers may retain or train on prompts. Do not upload confidential, personal or classified material unless the provider's terms allow it, or run with a provider/contract that does.**
- Deleting a project removes its database rows and stored files. Audit logs remain (without document content). No retention schedule is enforced automatically; define one for your organisation.
- This project has not been audited and makes no claim of compliance with any certification or law.
- Methodology: the Green Book and Magenta Book are used as *general* methodological references, not as an India-specific framework. Indian regulatory requirements depend on the sector; the platform cites them only when they appear in your evidence and always marks them as requiring expert verification.

## 13. Free-tier limitations
Render free services sleep and restart (background jobs are lost on restart; re-run), Supabase free has storage/DB limits and no guaranteed backups, free AI tiers have low rate and daily limits and may change without notice. Large documents are analysed with a representative subset of sections per document to respect quota (the UI says so). See `docs/DEPLOYMENT.md`.

## 14. Troubleshooting
| Symptom | Fix |
|---|---|
| "Cannot reach the backend API" | Check `VITE_API_URL`, that the backend runs, and CORS: `FRONTEND_ORIGINS` must contain the exact frontend origin. Render free may need ~1 minute to wake. |
| 401 "Invalid authentication token" | Wrong `SUPABASE_JWT_SECRET`, or project uses asymmetric keys: clear the secret and set `SUPABASE_URL`. |
| `alembic` cannot connect | Use the Session-pooler URI with `postgresql+psycopg2://`; add `?sslmode=require` if needed. |
| Scripts disabled in PowerShell | `Set-ExecutionPolicy -Scope Process Bypass` |
| "OCR is not available" | Install Tesseract and ensure it is on PATH (or use the Docker deployment). |
| "All configured AI providers are unavailable" | Quota hit or keys missing: check *Admin > AI providers*; outputs already saved remain; retry later. |
| Startup error about SQLite / dev auth | Intended: `ENVIRONMENT=production` forbids them. |
| Password reset link goes to wrong page | Add `<site>/reset-password` to Supabase redirect URLs. |

## 15. Known limitations
- Live Supabase (Auth, Storage, Postgres), real Gemini/OpenRouter calls, real SMTP delivery and Windows PowerShell execution were not tested by the author of this package; they are verified only by code review and local simulation.
- Email: without SMTP, notifications are in-app only and invitations show a copyable link.
- The job queue is database-backed (durable across restarts) but the default worker runs inside the web process; on a sleeping free host jobs wait until it wakes. Use `python -m app.jobs.worker` for a separate worker.
- No real-time (websocket) collaboration: the notification bell polls.
- Daily-digest emails depend on the worker running and SMTP being configured.
- Retrieval is lexical (BM25 + trigram); there are no embeddings.
- The logo files are raster PNGs derived from the supplied images; no true vector SVG logo is provided.
- The Mock provider cannot demonstrate output quality; external research returns snippets to verify; regulatory references cannot be machine-verified.
- Not security-audited by a third party; no compliance claim; not claimed production-ready (see `docs/SECURITY_AUDIT.md`).

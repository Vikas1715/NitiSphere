# Changelog

## 2.1.0: Performance and production deployment

### Performance
- **Backend:** removed an unconditional database commit on every authenticated request (read-only requests now cost one fewer round trip); replaced per-request connection pre-ping with an idle-only ping (a dead pooled connection is still replaced transparently); eager-loaded evidence/chunk documents (N+1 → constant statement count); batched the team directory (14 → 4 statements); gzip responses; Postgres pool tuning and TCP keepalives.
- **Frontend:** route-level code splitting with idle-time prefetch of the main pages, vendor chunks, `preconnect` to the API; stale-while-revalidate cache for lists so revisited pages render instantly; silent background refreshes (no spinner flash or scroll jump); debounced search with stale-response protection; polling backoff that pauses on hidden tabs; GET requests retry on network failure/502-504 (free-tier cold start).
- New tests guard query counts, read-only commits and dead-connection recovery (`backend/tests/test_performance.py`); `backend/scripts/profile_api.py` measures statements and latency per endpoint.
- AI streaming was **not** added: generation runs as durable background jobs polled by the UI, and streaming through that queue on a sleeping free-tier host would not be reliable.

### Deployment
- `render.yaml` (single worker, migrations before start, pooler guidance), `frontend/vercel.json` (SPA rewrite, asset caching, security headers), rewritten `docs/DEPLOYMENT.md` with env-var tables for Vercel/Render/Supabase.
- Production startup validation: refuses `AUTH_MODE=dev`, SQLite, empty/localhost/`*` CORS origins and Supabase storage without credentials; warns about Supabase direct DB host, localhost `FRONTEND_BASE_URL`, missing AI keys/admin emails. `DATABASE_URL` scheme (`postgres://`, `postgresql://`) and trailing slashes on origins are normalised.
- `requirements.txt` bounded to tested major versions; CI caches dependencies; `.gitignore` hardened.

## 2.0.0: NitiSphere Intelligence

Upgrade of the V1 "RIA Agentic AI Platform". Existing data is preserved by migration `0002_v2_features` (adds columns with defaults, backfills project lifecycle and run status).

### Added
- **Branding and UI:** NitiSphere logo, favicon and app icons (derived from the supplied logo images); a new enterprise interface (light sidebar, top bar with global search, help, notification bell and account menu); responsive layout.
- **Stage status system:** server-derived status per stage (Not Started, Queued, Running, Completed, Needs Review, Approved, Failed) and separate execution, content, review and approval progress. Project lifecycle (Draft, Active, In review, Changes requested, Approved, Completed, Archived) is separate from run state; Approved/Completed require all six stages approved.
- **Durable jobs:** database-backed queue with retry, dedupe, heartbeat and stale-job recovery replaces in-process background tasks. Embedded worker by default; optional standalone `python -m app.jobs.worker`.
- **Notifications:** persisted per user with de-duplication, bell, notification centre (filters, read/unread, delete), 16 notification types in 12 preference groups.
- **Notification preferences:** in-app and email per group, immediate or daily digest, quiet hours, reset to defaults. Email only when SMTP is configured; statuses are honest (`sent`, `failed`, `not_configured`, `suppressed`).
- **Structured @mentions** with autocomplete restricted to authorised members; comment editing; reply notifications.
- **Collaboration:** member names and avatars, role changes with notifications, invitations by email (hashed token, expiry, resend, revoke, accept/decline), team directory, tasks with assignees and due dates, review requests, change-request notes.
- **Avatars:** upload, crop, remove; re-encoded to a 256x256 PNG; private, authenticated delivery; initials fallback.
- **Activity timeline:** human-readable events with category filters; the raw audit trail is unchanged.
- **Help Centre:** 29 articles, search, categories, FAQs, contextual links, and `docs/USER_GUIDE.md` generated from the same source.
- **Global search** across projects, documents, comments, tasks and people the user can access.
- **Optimistic concurrency** (409) on stage and report edits.
- **Hybrid retrieval:** BM25 plus trigram similarity, near-duplicate removal and a per-document cap.
- **Reports:** NitiSphere branding in PDF and Word, review status for reports.
- **Tests:** backend 49 + security suite, frontend unit tests, browser smoke test (`frontend/e2e/smoke.cjs`).

### Changed
- Reviewers/owners approve; editors can request review. Approving a project is blocked until all six stages are approved.
- `AgentRun.status` `pending` renamed `queued` (migrated).
- Project API returns `lifecycle`, `execution_status`, `progress` and `row_version`.

### Fixed (2.0.1)
- Pop-up forms (new task, invite, request review, etc.) lost input focus after every character because `Modal` re-ran its focus effect on each render. Fixed in `Modal.tsx` and `ConfirmDialog.tsx`.

- Collapsible icon-only sidebar (toggle beside the search box, remembered per browser, tooltips on hover, compact logo mark); on phones the same button opens the drawer.
- Notification badges (sidebar, bell, page) now share one counter and update instantly when you mark read, unread, delete or mark all; polling every 15 s and on tab focus.

- Help Centre redesigned in the NitiSphere theme: dark hero with search, category chips with icons, yellow-accent topic cards, article page with category side list, numbered step timeline, highlighted tips, accordion FAQs and previous/next navigation.

### Fixed (2.0.2): provider setup
- Gemini default models updated to `gemini-3.8-flash` / `gemini-3.5-flash-lite` (stable IDs per Google's model list). Gemini 3.x thinking tokens count against `maxOutputTokens`, so the adapter adds headroom (`GEMINI_THINKING_HEADROOM`) and sends `thinkingLevel` (`GEMINI_THINKING_LEVEL`, default `low`), dropping optional parameters if the API rejects them.
- Provider errors now include the API's own short message (keys redacted) instead of a bare status code; timeouts are configurable.
- OpenRouter: retries once without `response_format` when a free model rejects it.
- Supabase Storage: new-style `sb_secret_...` keys are sent in the `apikey` header only (they are not JWTs); legacy JWT keys unchanged.
- JWKS auth accepts only ES256/RS256/EdDSA; added an ES256 test.
- Startup now logs the effective AI mode and warns when a Windows/OS environment variable overrides `.env`.
- New `scripts/verify_setup.ps1` / `backend/scripts/verify_setup.py`: live checks for database, migrations, DB provider overrides, JWKS, Storage, jobs, API/CORS, real AI calls (text + JSON), fallback and usage logging.

### Security
- See `docs/SECURITY_AUDIT.md`.

# Testing report (V2)

## Executed and passed (build environment: Linux container, SQLite, Mock AI, dev auth)
- Backend pytest: 71 passed (as of 2.0.2; 56 at 2.0.0) (V1 regression, V2 features, retrieval, security). Re-run from the extracted ZIP in a clean virtualenv.
- Frontend: `tsc --noEmit` clean; vitest 12 passed; `npm run build` succeeded (also from the extracted ZIP).
- Browser smoke test (Playwright/Chromium, dev auth, Mock AI): 23 checks passed (`frontend/e2e/smoke.cjs`). Run during development, not repeated on the extracted ZIP.
- Migration: V1 (0001) database with data upgraded to 0002, data preserved, `pending` runs became `queued`, lifecycle backfilled; downgrade then upgrade round-trip worked (SQLite).
- ZIP scanned for common key patterns: none found; no node_modules, databases or .env files.

## Not executed
- Live Supabase Auth, Storage, Postgres and RLS; migration on real Postgres.
- Real Gemini or OpenRouter calls.
- Real SMTP delivery (email code paths are tested with the not-configured and a stubbed sender only).
- PowerShell commands on Windows; Vercel and Render deployments.
- Dependency vulnerability scans; independent penetration test.
- Visual check on real phones/other browsers (mobile viewport screenshot in Chromium only).

## Provider/infrastructure verification (2.0.2)
Provider adapters, JSON/thinking handling, key redaction, ES256 JWKS validation and storage headers are unit-tested with faked HTTP. The live checks (real Gemini/OpenRouter responses, Supabase Storage, JWKS endpoint, Postgres) are performed by `scripts/verify_setup.ps1` on the machine that has the credentials; they were never executed by the author because the build environment cannot reach those services.

## 2.1.0 (performance and deployment) results
- Backend: 87 tests pass (`cd backend && python -m pytest -q`), including `test_performance.py` (query counts, read-only commits, stale-connection recovery) and `test_production_config.py` (production startup validation).
- Frontend: `tsc --noEmit` clean, 12 unit tests pass, production build succeeds, Playwright smoke test 23/23 (against the local dev backend with mock AI).
- Not tested from this environment: Vercel and Render deployments, live Supabase and AI providers (verified earlier by the owner with `verify_setup`, except the fallback path which was blocked by OpenRouter 429s), SMTP, Windows PowerShell scripts.

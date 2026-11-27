# Security review (NitiSphere Intelligence 2.0)

This is an internal code-level review with automated tests (`backend/tests/test_security.py`, `test_v2.py`). It is **not** an independent audit or penetration test, and no compliance claim is made.

## Checked and covered by tests
| Area | Finding / control |
|---|---|
| Authentication | Every route except health and public invitation-by-token endpoints requires a valid token (test enumerates all OpenAPI paths). Dev auth and SQLite are refused when `ENVIRONMENT=production`. |
| Authorisation | Project routes return 404 to non-members; role checks are server-side. Editors cannot approve; only reviewers, owners and admins can. |
| Data exposure | Project, document, comment, task, notification and search listings are filtered by membership; mention autocomplete and team directory only return people the user shares a project with (admins excepted). |
| Invitations | Tokens are random, stored hashed, expire, rotate on resend, and are bound to the invited email on accept. |
| Avatars | Non-images and SVG rejected; re-encoded; size limited; private authenticated delivery. |
| Uploads | Type, size and magic-byte checks (V1). |
| Secrets | No keys in the repository; `.env` ignored; responses and headers contain no secrets (tested). |
| Email | Never reported as sent unless SMTP accepted the message. |
| Concurrency | Stale writes get 409. |
| Output integrity | Approved outputs are not silently overwritten. |

## Not verified here (needs your environment)
- Supabase Row-Level Security and bucket privacy on a live project (SQL provided in `scripts/supabase_setup.sql`).
- Real JWT validation against a live Supabase project (JWKS and HS256 paths are unit-tested with locally signed tokens only).
- TLS, host hardening, backups, logging retention.
- Rate limiting is in-memory per process; use a gateway or shared store when running more than one instance.
- Dependency vulnerability scanning (run `pip-audit` and `npm audit` in CI).
- Third-party penetration test.

## Residual risks
- Free-tier AI providers may retain prompts; do not upload confidential material.
- Notification polling and the embedded worker are simple by design; see limitations in the README.

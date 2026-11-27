# Architecture: NitiSphere Intelligence 2.0

```
React (Vite, CSS Modules)  --HTTPS/JSON-->  FastAPI backend  -->  PostgreSQL (Supabase)
  Vercel          Bearer JWT       Render              Supabase Storage (private bucket)
  Supabase Auth (browser)                         |
                                                  +--> AI Provider Manager --> Gemini | OpenRouter | Mock
                                                  +--> optional external search (Wikipedia / Brave)
```

## Layers (matches the reference deck)
1. **User input** - issue prompt, sector, context, multi-document upload.
2. **Document Intelligence Agent** (`app/document_processing/`) - extraction (PyMuPDF, python-docx, openpyxl, csv, text, optional Tesseract OCR), chunking with page/section preservation, LLM extraction of facts/statistics classified to the six stages, gap detection, conflict detection. Page/section references are copied from stored chunks, never produced by the model. Numbers in extracted findings must appear in the source chunk (grounding check).
3. **Six stage agents** (`app/agents/*.py`) - Rationale, Objective, Appraisal, Monitoring, Evaluation, Feedback. One `StageAgent` definition per module (purpose, responsibilities, output sections, model tier). Shared prompt/validation in `agents/base.py`.
4. **Central Orchestrator** (`app/orchestrator/graph.py`) - a LangGraph `StateGraph`: `rationale -> objective -> appraisal -> monitoring -> evaluation -> feedback -> consolidate`. Stages not requested are skipped (single-stage rerun). If providers become unavailable the run halts and consolidates what exists. Approved outputs are skipped unless the user explicitly confirms overwrite; overwrites create a new version.
5. **Outputs** - stage outputs (versioned), orchestrator consolidation + work plan, 13-section report (PDF via reportlab, DOCX via python-docx).

## Traceability rules (enforced in code, `agents/base.py: postprocess`)
- Agents see numbered evidence `[E#]` (library items) and `[S#]` (raw excerpts). Citations to unknown codes are dropped.
- Every finding has a `basis`: uploaded_evidence, external_evidence, methodological_guidance, indian_regulatory_reference, ai_analysis, assumption.
- A finding claiming `uploaded_evidence`/`external_evidence` without a matching valid citation is downgraded to `ai_analysis`, flagged "needs verification" and listed under unsupported statements.
- Regulatory references are never marked verified.
- Mock output is flagged `is_mock` on runs, outputs, evidence and reports and is shown with a MOCK banner.
- The abbreviation is never expanded: prompts forbid it and `scrub_obj` rewrites any expanded form in stored output.

## AI Provider Manager (`app/ai_providers/`)
- Adapters share `AIProvider.generate(request, model)`. Add a provider by implementing the interface and registering it in `manager.REGISTRY`.
- Two tiers: **heavy** (appraisal, evaluation, consolidation) and **light** (document extraction, conflicts, objective/monitoring/feedback).
- Chain = enabled + configured providers sorted by priority (primary/fallback from env, overridable in the Admin panel). Per-provider RPM and daily limits (your own safety limits), cool-down after 429, retry on transient errors, fallback to the next provider, usage rows in `usage_records`.
- OpenRouter models must end with `:free` unless `ALLOW_PAID_MODELS=true`. No account rotation. One key per provider.
- If all fail: `AllProvidersUnavailable` -> run marked failed with a clear message; existing outputs untouched.

## Retrieval
Hybrid, in-process (`document_processing/retrieval.py`): BM25 and character-trigram cosine similarity are fused with reciprocal-rank fusion, near-duplicates are dropped (Jaccard >= 0.85) and a per-document cap prevents one document dominating. No embeddings: a project holds tens of documents and embeddings would add cost and a dependency. Swap `hybrid_rank` if semantic search becomes necessary.

## V2 subsystems
- **Durable jobs** (`app/jobs/`): the `jobs` table is the queue (status, attempts, `dedupe_key` unique, heartbeat, run_after). Workers claim rows, heartbeat while running, retry with back-off, and `JOB_STALE_SECONDS` re-queues jobs whose worker died. Runners: embedded thread started in the FastAPI lifespan (`EMBEDDED_WORKER`), standalone `python -m app.jobs.worker`, or inline for tests (`JOBS_INLINE`). The worker loop also delivers pending emails and daily digests.
- **Progress** (`services/progress.py`): stage status is derived on the server from the latest run and output (not_started, queued, running, completed, failed, needs_review, approved); execution, content, review and approval are separate facts. Project lifecycle (draft, active, in_review, changes_requested, approved, completed, archived) is stored separately; approving or completing needs all six stages approved.
- **Notifications** (`services/notifications.py`): `notify()` writes a row per recipient with a dedupe key, checks that the recipient still has access, applies preferences (12 groups; in-app, email, immediate or digest, quiet hours) and queues email. Email status is one of `not_configured`, `pending`, `sent`, `failed`, `suppressed`; it is never faked.
- **Mentions**: comments store structured `{user_id, display}` mentions; the server verifies each user is a member and that the `@display` text appears in the body. Autocomplete only offers members.
- **Invitations**: a random token is shown once and stored as a sha256 hash; resend rotates it; 7-day expiry; accept requires the invited email.
- **Avatars**: decoded, validated and re-encoded to a 256x256 PNG; stored privately; served by an authenticated endpoint limited to self, people sharing a project, and admins. SVG is rejected.
- **Concurrency**: stage outputs and reports carry `row_version`; clients send `base_version` and receive 409 on conflict.
- **Activity timeline** (`services/activity.py`): readable events derived from the audit trail with category filters; the audit log itself is unchanged.
- **Help Centre**: single source `scripts/help_content.py` generates the in-app JSON and `docs/USER_GUIDE.md`. `scripts/gen_docs.py` generates API and schema docs from the code.

## Security model
- Supabase JWT (HS256 secret or JWKS) verified on every request; profile row auto-provisioned; `ADMIN_EMAILS` get the admin role.
- `project_access(min_role)` dependency on every project endpoint: non-members receive 404. Roles: viewer < reviewer < editor < owner < admin.
- Files in a private bucket; downloads go through authenticated endpoints (or short-lived signed URLs).
- In-memory rate limiting on sensitive endpoints, CORS allow-list, security headers, upload type/size/magic-byte validation, ORM-only queries, audit log. Production refuses to start with dev auth or SQLite.

"""Generate docs/API_DOCUMENTATION.md and docs/DATABASE_SCHEMA.md from the code so they cannot drift.
Run from repo root:  python scripts/gen_docs.py   (needs backend requirements installed)"""
import pathlib, sys
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402

TAGS = {}
for path, ops in sorted(app.openapi()["paths"].items()):
    for m, op in ops.items():
        TAGS.setdefault((op.get("tags") or ["other"])[0], []).append((m.upper(), path, (op.get("summary") or "").replace("_", " "), (op.get("description") or "").strip().split("\n")[0]))
lines = ["# API documentation", "", "Generated from the FastAPI OpenAPI schema (`python scripts/gen_docs.py`). Interactive docs are served at `/docs` when running the backend.", "",
         "**Authentication:** every endpoint except `/health`, `/api/config` and the dev-only `/api/auth/dev-login` requires `Authorization: Bearer <Supabase access token>` (or the dev token when `AUTH_MODE=dev`).",
         "**Authorisation:** project routes require a minimum role (viewer < reviewer < editor < owner < admin). Non-members receive `404`, not `403`, so private projects are not revealed.",
         "**Errors:** JSON `{\"detail\": \"...\"}`. `409` = edit conflict or invalid state transition, `422` = validation, `429` = rate limit.", ""]
for tag, rows in sorted(TAGS.items()):
    lines += [f"## {tag}", "", "| Method | Path | Summary |", "|---|---|---|"]
    lines += [f"| {m} | `{p}` | {s or d} |" for m, p, s, d in rows]
    lines.append("")
(ROOT / "docs/API_DOCUMENTATION.md").write_text("\n".join(lines))

out = ["# Database schema", "", "Generated from the SQLAlchemy models (`python scripts/gen_docs.py`). Migrations: `backend/alembic/versions` (0001 initial schema, 0002 V2 features with backfill of existing rows).", "",
       "PostgreSQL (Supabase) is the production database. SQLite is supported only for local development and tests.", ""]
for t in Base.metadata.sorted_tables:
    out += [f"## `{t.name}`", "", "| Column | Type | Null | Default / key |", "|---|---|---|---|"]
    for c in t.columns:
        extra = []
        if c.primary_key: extra.append("PK")
        for fk in c.foreign_keys: extra.append(f"FK {fk.target_fullname}")
        if c.unique: extra.append("unique")
        if c.server_default is not None: extra.append(f"default {c.server_default.arg}")
        out.append(f"| {c.name} | {c.type} | {'yes' if c.nullable else 'no'} | {', '.join(extra)} |")
    cons = [f"unique({', '.join(c.name for c in k.columns)})" for k in t.constraints if k.__class__.__name__ == "UniqueConstraint"]
    if cons: out += ["", "Constraints: " + "; ".join(cons)]
    out.append("")
(ROOT / "docs/DATABASE_SCHEMA.md").write_text("\n".join(out))
print("docs generated")

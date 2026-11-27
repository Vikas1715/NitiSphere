"""Measure SQL statement count and wall time for the main GET endpoints on a seeded throw-away SQLite database.

    python scripts/profile_api.py

Why statement count matters: with Supabase (remote Postgres) every statement costs a network round trip (typically 10-80 ms),
so "number of queries per request" predicts production latency far better than local milliseconds. Uses mock AI only."""
import os, sys, tempfile, time, uuid
from pathlib import Path

tmp = tempfile.mkdtemp(prefix="nitisphere-prof-")
os.environ.update({"DATABASE_URL": f"sqlite:///{tmp}/p.db", "AUTH_MODE": "dev", "ENVIRONMENT": "development", "STORAGE_BACKEND": "local",
                   "LOCAL_STORAGE_DIR": f"{tmp}/s", "AI_MOCK_MODE": "true", "ADMIN_EMAILS": "boss@example.com", "EXTERNAL_SEARCH_PROVIDER": "none",
                   "JOBS_INLINE": "true", "SMTP_HOST": "", "GEMINI_API_KEY": "", "OPENROUTER_API_KEY": "", "EMBEDDED_WORKER": "false"})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient
from sqlalchemy import event
from app.core.security import make_dev_token
from app.database.session import engine
from app.main import app

counter = {"n": 0}
@event.listens_for(engine, "before_cursor_execute")
def _c(*a, **k): counter["n"] += 1

N_PROJECTS = int(os.environ.get("N_PROJECTS", 12))
with TestClient(app) as c:
    uid = str(uuid.uuid4()); H = {"Authorization": "Bearer " + make_dev_token(uid, "boss@example.com", "Boss")}
    c.get("/api/me", headers=H)
    pids = []
    for i in range(N_PROJECTS):
        r = c.post("/api/projects", headers=H, json={"title": f"Project {i}", "sector": "Health", "issue": "Rural clinic access", "description": "d", "prompt": "p", "context": "c"})
        pids.append(r.json()["id"])
    for pid in pids[:3]:
        c.post(f"/api/projects/{pid}/runs", headers=H, json={})
        c.post(f"/api/projects/{pid}/comments", headers=H, json={"body": "hello", "stage": "rationale"})
        c.post(f"/api/projects/{pid}/tasks", headers=H, json={"title": "Do thing"})
    pid = pids[0]
    paths = ["/api/me", "/api/notifications/unread-count", "/api/dashboard", "/api/projects", f"/api/projects/{pid}", f"/api/projects/{pid}/progress",
             f"/api/projects/{pid}/outputs", f"/api/projects/{pid}/runs", f"/api/projects/{pid}/comments", f"/api/projects/{pid}/members",
             f"/api/projects/{pid}/documents", f"/api/projects/{pid}/tasks", f"/api/projects/{pid}/activity", f"/api/projects/{pid}/reports",
             f"/api/projects/{pid}/agents", "/api/tasks", "/api/reports", "/api/notifications", "/api/team", "/api/search?q=project"]
    print(f"{'endpoint':52} {'status':>6} {'SQL stmts':>9} {'ms':>7}")
    rows = []
    for p in paths:
        c.get(p, headers=H)  # warm
        counter["n"] = 0; t = time.perf_counter(); r = c.get(p, headers=H); ms = (time.perf_counter() - t) * 1000
        rows.append((p.replace(pid, "{id}"), r.status_code, counter["n"], ms))
        print(f"{rows[-1][0]:52} {r.status_code:>6} {counter['n']:>9} {ms:>7.1f}")
    print(f"\nProjects seeded: {N_PROJECTS}. At ~30 ms per Supabase round trip the slowest endpoint above would cost about {max(r[2] for r in rows) * 30} ms in database latency alone.")

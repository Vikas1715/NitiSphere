"""Guards against performance regressions: query/commit counts must not grow with the amount of data."""
import os
import tempfile

from sqlalchemy import create_engine, event, text

from app.database.session import SessionLocal, engine


def _counter(eng=engine, kind="before_cursor_execute"):
    box = {"n": 0}
    def cb(*a, **k): box["n"] += 1
    event.listen(eng, kind, cb)
    return box, lambda: event.remove(eng, kind, cb)


def _seed(db, project_id, n_docs):
    from app.models import Document, DocumentChunk, EvidenceItem
    for i in range(n_docs):
        d = Document(project_id=project_id, filename=f"doc{i}.pdf", storage_path=f"x/{i}", status="extracted")
        db.add(d); db.flush()
        db.add(DocumentChunk(document_id=d.id, project_id=project_id, chunk_index=0, page_number=1, text=f"clinic access rural health {i}"))
        db.add(EvidenceItem(project_id=project_id, document_id=d.id, stage="rationale", kind="fact", text=f"rural clinics are far {i}", page_ref="1"))
        db.add(EvidenceItem(project_id=project_id, document_id=d.id, stage="objective", kind="finding", text=f"access gap {i}", page_ref="2"))
    db.commit()


def test_evidence_gathering_query_count_does_not_grow_with_documents(client, owner):
    from app.agents.registry import AGENTS
    from app.agents.base import gather_evidence
    from app.models import Project
    counts = []
    for n_docs in (2, 12):
        pid = client.post("/api/projects", headers=owner.headers, json={"title": f"Perf {n_docs}", "issue": "Rural clinic access"}).json()["id"]
        with SessionLocal() as db:
            _seed(db, pid, n_docs)
        with SessionLocal() as db:
            project = db.get(Project, pid)
            box, off = _counter()
            gather_evidence(db, project, AGENTS["rationale"], 12)
            off(); counts.append(box["n"])
    assert counts[1] <= counts[0] + 1, f"queries grew with document count: {counts}"   # no per-document lazy loads
    assert counts[1] <= 8


def test_authenticated_request_does_not_commit_when_nothing_changed(client, owner):
    client.get("/api/me", headers=owner.headers)           # first request may update last_login_at
    box, off = _counter(kind="commit")
    for _ in range(5):
        assert client.get("/api/notifications/unread-count", headers=owner.headers).status_code == 200
    off()
    assert box["n"] == 0, f"{box['n']} unnecessary COMMITs in 5 read-only requests"


def test_team_directory_query_count_is_flat(client, make_user):
    me = make_user("lead"); box_counts = []
    for n_projects in (1, 6):
        for i in range(n_projects):
            pid = client.post("/api/projects", headers=me.headers, json={"title": f"Team {n_projects}-{i}", "issue": "Rural clinic access"}).json()["id"]
            other = make_user("mate")
            client.post(f"/api/projects/{pid}/members", headers=me.headers, json={"email": other.email, "role": "editor"})
        box, off = _counter()
        assert client.get("/api/team", headers=me.headers).status_code == 200
        off(); box_counts.append(box["n"])
    assert box_counts[1] <= box_counts[0] + 1, box_counts


def test_idle_connection_that_died_is_replaced_transparently(monkeypatch):
    """The pool pings only connections idle > 30 s; a dead one must be discarded and replaced, not surface as an error."""
    from app.database import session as sess
    path = os.path.join(tempfile.mkdtemp(), "idle.db")
    eng = create_engine(f"sqlite:///{path}", pool_size=1, max_overflow=0)
    sess._install_idle_ping(eng)
    with eng.connect() as c:
        assert c.execute(text("select 1")).scalar() == 1
        raw = c.connection.dbapi_connection
    raw.close()                                              # simulate the pooler closing the idle connection
    real = sess.time.monotonic
    monkeypatch.setattr(sess.time, "monotonic", lambda: real() + 120)   # pretend 2 minutes passed
    with eng.connect() as c:
        assert c.execute(text("select 1")).scalar() == 1
    # a recently used connection is NOT pinged: no extra work on the hot path
    monkeypatch.setattr(sess.time, "monotonic", real)
    with eng.connect() as c:
        assert c.execute(text("select 1")).scalar() == 1

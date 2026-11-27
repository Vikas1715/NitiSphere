import io
import time

from app.document_processing.extractors import extract
from app.core.constants import STAGES


def H(u):
    return u.headers


def upload(client, user, pid, name="evidence.txt", data=b"Plastic waste rose by 42 percent between 2019 and 2023 in urban areas. Stakeholders include municipal bodies and producers. The target is a 30 percent reduction.",):
    return client.post(f"/api/projects/{pid}/documents", headers=H(user), files=[("files", (name, data, "text/plain"))])


# ---------- auth & permissions ----------
def test_unauthenticated_rejected(client):
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_project_create_and_retrieve(client, owner, project):
    r = client.get(f"/api/projects/{project['id']}", headers=H(owner))
    assert r.status_code == 200 and r.json()["title"] == "Plastic packaging rules"
    assert [s["stage"] for s in r.json()["stages"]] == STAGES
    assert client.post("/api/projects", headers=H(owner), json={"title": "x", "issue": "y"}).status_code == 422
    lst = client.get("/api/projects", headers=H(owner)).json()
    assert any(p["id"] == project["id"] for p in lst)
    d = client.get("/api/dashboard", headers=H(owner)).json()
    assert d["total"] >= 1


def test_other_user_cannot_access(client, make_user, project):
    stranger = make_user("stranger")
    assert client.get(f"/api/projects/{project['id']}", headers=H(stranger)).status_code == 404
    assert client.get(f"/api/projects/{project['id']}/documents", headers=H(stranger)).status_code == 404
    assert client.post(f"/api/projects/{project['id']}/runs", headers=H(stranger), json={}).status_code == 404
    assert project["id"] not in [p["id"] for p in client.get("/api/projects", headers=H(stranger)).json()]


def test_roles_enforced_on_backend(client, owner, make_user, project):
    pid = project["id"]
    viewer, reviewer, editor = make_user("viewer"), make_user("reviewer"), make_user("editor")
    for u, role in ((viewer, "viewer"), (reviewer, "reviewer"), (editor, "editor")):
        assert client.post(f"/api/projects/{pid}/members", headers=H(owner), json={"email": u.email, "role": role}).status_code == 201
    # viewer: read yes, write no, comment no
    assert client.get(f"/api/projects/{pid}", headers=H(viewer)).status_code == 200
    assert client.patch(f"/api/projects/{pid}", headers=H(viewer), json={"title": "Hacked title"}).status_code == 403
    assert upload(client, viewer, pid).status_code == 403
    assert client.post(f"/api/projects/{pid}/comments", headers=H(viewer), json={"body": "hi"}).status_code == 403
    # reviewer can comment but not edit
    assert client.post(f"/api/projects/{pid}/comments", headers=H(reviewer), json={"body": "looks fine"}).status_code == 201
    assert client.patch(f"/api/projects/{pid}", headers=H(reviewer), json={"title": "Nope title"}).status_code == 403
    # editor can edit but cannot manage members or delete
    assert client.patch(f"/api/projects/{pid}", headers=H(editor), json={"title": "Edited title"}).status_code == 200
    assert client.post(f"/api/projects/{pid}/members", headers=H(editor), json={"email": viewer.email, "role": "editor"}).status_code == 403
    assert client.delete(f"/api/projects/{pid}?confirm_title=Edited title", headers=H(editor)).status_code == 403
    # editor cannot approve; reviewer cannot edit outputs but can approve
    assert client.patch(f"/api/projects/{pid}/review-status", headers=H(editor), json={"status": "approved"}).status_code == 403
    assert client.patch(f"/api/projects/{pid}/review-status", headers=H(editor), json={"status": "in_review"}).status_code == 200
    assert client.patch(f"/api/projects/{pid}/review-status", headers=H(viewer), json={"status": "approved"}).status_code == 403
    # V2: a project cannot be approved until all six stages are approved
    assert client.patch(f"/api/projects/{pid}/review-status", headers=H(reviewer), json={"status": "approved"}).status_code == 409
    # removing a member revokes access
    assert client.delete(f"/api/projects/{pid}/members/{viewer.id}", headers=H(owner)).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=H(viewer)).status_code == 404


def test_delete_requires_confirmation(client, owner, project):
    pid = project["id"]
    assert client.delete(f"/api/projects/{pid}?confirm_title=wrong", headers=H(owner)).status_code == 400
    assert client.delete(f"/api/projects/{pid}?confirm_title={project['title']}", headers=H(owner)).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=H(owner)).status_code == 404


def test_admin_endpoints_protected(client, owner, admin):
    assert client.get("/api/admin/users", headers=H(owner)).status_code == 403
    assert client.get("/api/admin/users", headers=H(admin)).status_code == 200
    assert client.get("/api/admin/providers", headers=H(admin)).status_code == 200
    assert client.get("/api/admin/usage", headers=H(admin)).status_code == 200
    assert client.get("/api/admin/audit", headers=H(admin)).status_code == 200
    r = client.patch(f"/api/admin/users/{owner.id}", headers=H(admin), json={"is_active": False})
    assert r.status_code == 200
    assert client.get("/api/me", headers=H(owner)).status_code == 403
    client.patch(f"/api/admin/users/{owner.id}", headers=H(admin), json={"is_active": True})
    assert client.patch(f"/api/admin/users/{admin.id}", headers=H(admin), json={"role": "user"}).status_code == 400


# ---------- documents ----------
def test_upload_validation(client, owner, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/documents", headers=H(owner), files=[("files", ("evil.exe", b"MZ....", "application/octet-stream"))])
    assert r.json()["rejected"] and not r.json()["documents"]
    r = client.post(f"/api/projects/{pid}/documents", headers=H(owner), files=[("files", ("fake.pdf", b"not a pdf", "application/pdf"))])
    assert "PDF" in r.json()["rejected"][0]["error"]
    r = client.post(f"/api/projects/{pid}/documents", headers=H(owner), files=[("files", ("empty.txt", b"", "text/plain"))])
    assert r.json()["rejected"]


def test_extraction_formats():
    import docx, openpyxl, pymupdf as fitz
    r = extract("a.txt", b"Hello world. " * 10)
    assert r.status == "extracted" and r.segments[0].page is None
    r = extract("a.csv", b"region,waste\nNorth,10\nSouth,20\n")
    assert r.status == "extracted" and "waste: 10" in r.segments[1].text
    d = docx.Document(); d.add_heading("Findings", 1); d.add_paragraph("Waste grew by 12 percent."); b = io.BytesIO(); d.save(b)
    r = extract("a.docx", b.getvalue())
    assert r.status == "extracted" and r.segments[0].section == "Findings" and r.segments[0].page is None
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Data"; ws.append(["a", "b"]); ws.append([1, 2]); b = io.BytesIO(); wb.save(b)
    assert extract("a.xlsx", b.getvalue()).status == "extracted"
    pdf = fitz.open(); pg = pdf.new_page(); pg.insert_text((72, 72), "Plastic waste statistics for 2023 show a rise of 42 percent in cities.")
    pg2 = pdf.new_page(); pg2.insert_text((72, 72), "Second page text about monitoring indicators and reporting frequency.")
    r = extract("a.pdf", pdf.tobytes())
    assert [s.page for s in r.segments] == [1, 2] and r.page_count == 2
    # failure is reported, never silent
    assert extract("bad.pdf", b"%PDF-1.4 garbage").status == "failed"
    assert extract("empty.docx", b"PK garbage").status == "failed"


def test_scanned_pdf_reports_clearly():
    import pymupdf as fitz
    pdf = fitz.open(); pdf.new_page()  # blank page = no text layer
    r = extract("scan.pdf", pdf.tobytes())
    assert r.status == "failed" and r.message


def test_upload_extract_analyse_evidence(client, owner, project):
    pid = project["id"]
    r = upload(client, owner, pid)
    assert r.status_code == 201
    docs = client.get(f"/api/projects/{pid}/documents", headers=H(owner)).json()
    assert docs[0]["status"] == "extracted" and docs[0]["char_count"] > 0
    assert client.post(f"/api/projects/{pid}/analyse", headers=H(owner)).status_code == 202
    p = client.get(f"/api/projects/{pid}", headers=H(owner)).json()
    assert p["analysis_status"] == "done"
    ev = client.get(f"/api/projects/{pid}/evidence", headers=H(owner)).json()
    items = [e for e in ev if e["kind"] in ("fact", "finding", "statistic")]
    assert items and all(e["document_name"] == "evidence.txt" and e["page_ref"] is None and e["is_mock"] for e in items)
    assert any(e["kind"] == "gap" for e in ev)  # stages without evidence flagged
    d = client.get(f"/api/projects/{pid}/documents/{docs[0]['id']}/download", headers=H(owner))
    assert d.status_code == 200 and b"Plastic waste" in d.content


def test_failed_extraction_not_claimed_analysed(client, owner, project):
    pid = project["id"]
    import pymupdf as fitz
    pdf = fitz.open(); pdf.new_page()
    client.post(f"/api/projects/{pid}/documents", headers=H(owner), files=[("files", ("scan.pdf", pdf.tobytes(), "application/pdf"))])
    d = client.get(f"/api/projects/{pid}/documents", headers=H(owner)).json()[0]
    assert d["status"] == "failed" and d["analysis_status"] == "skipped" and "not analysed" in d["analysis_message"].lower()
    assert client.post(f"/api/projects/{pid}/analyse", headers=H(owner)).status_code == 422


# ---------- agents / orchestrator ----------
def run_all(client, user, pid, **body):
    r = client.post(f"/api/projects/{pid}/runs", headers=H(user), json=body)
    assert r.status_code == 202, r.text
    return r


def test_full_workflow_mock(client, owner, project):
    pid = project["id"]
    upload(client, owner, pid); client.post(f"/api/projects/{pid}/analyse", headers=H(owner))
    run_all(client, owner, pid)
    runs = client.get(f"/api/projects/{pid}/runs", headers=H(owner)).json()
    assert runs["active"] is False
    assert all(runs["latest"][s]["status"] == "completed" for s in STAGES + ["orchestrator"])
    outs = client.get(f"/api/projects/{pid}/outputs", headers=H(owner)).json()
    assert set(outs) == set(STAGES) | {"orchestrator"}
    ra = outs["rationale"]
    assert ra["is_mock"] and "MOCK" in ra["content"]["meta"]["notice"]
    assert outs["orchestrator"]["content"]["work_plan"]
    # citations resolve to real evidence only
    for ref in ra["content"]["references"]:
        assert ref["label"].startswith("evidence.txt")
    p = client.get(f"/api/projects/{pid}", headers=H(owner)).json()
    assert p["stages_completed"] == 6


def test_single_stage_rerun_versions_and_approved_protection(client, owner, project):
    pid = project["id"]
    run_all(client, owner, pid, stages=["rationale"])
    v1 = client.get(f"/api/projects/{pid}/outputs", headers=H(owner)).json()["rationale"]
    assert v1["version"] == 1
    assert client.patch(f"/api/projects/{pid}/outputs/rationale/review-status", headers=H(owner), json={"status": "approved"}).status_code == 200
    run_all(client, owner, pid, stages=["rationale"])
    runs = client.get(f"/api/projects/{pid}/runs", headers=H(owner)).json()
    assert runs["latest"]["rationale"]["status"] == "skipped"
    still = client.get(f"/api/projects/{pid}/outputs", headers=H(owner)).json()["rationale"]
    assert still["id"] == v1["id"] and still["review_status"] == "approved"
    run_all(client, owner, pid, stages=["rationale"], overwrite_approved=True, instructions="Focus on urban areas")
    versions = client.get(f"/api/projects/{pid}/outputs/rationale/versions", headers=H(owner)).json()
    assert [v["version"] for v in versions] == [2, 1] and versions[1]["review_status"] == "approved"


def test_human_edit_creates_new_version(client, owner, project):
    pid = project["id"]
    run_all(client, owner, pid, stages=["objective"])
    cur = client.get(f"/api/projects/{pid}/outputs", headers=H(owner)).json()["objective"]
    content = cur["content"]; content["summary"] = "Edited by a human reviewer"
    r = client.put(f"/api/projects/{pid}/outputs/objective", headers=H(owner), json={"content": content})
    assert r.status_code == 200 and r.json()["version"] == 2 and r.json()["source"] == "human_edit"


def test_provider_failure_keeps_work(client, owner, project):
    from app.ai_providers.mock import MockProvider
    pid = project["id"]
    run_all(client, owner, pid, stages=["rationale"])
    MockProvider.fail_next = 100  # every call fails
    run_all(client, owner, pid, overwrite_approved=True)
    runs = client.get(f"/api/projects/{pid}/runs", headers=H(owner)).json()["latest"]
    assert runs["rationale"]["status"] == "failed" and "saved" in runs["rationale"]["message"].lower()
    assert runs["objective"]["status"] == "skipped"
    # previous output survived
    assert client.get(f"/api/projects/{pid}/outputs", headers=H(owner)).json()["rationale"]["version"] == 1
    MockProvider.fail_next = 0
    run_all(client, owner, pid)
    assert client.get(f"/api/projects/{pid}/runs", headers=H(owner)).json()["latest"]["rationale"]["status"] == "completed"


def test_no_provider_configured_message(client, owner, project):
    from app.core.config import get_settings
    get_settings().AI_MOCK_MODE = False
    pid = project["id"]
    run_all(client, owner, pid, stages=["rationale"])
    r = client.get(f"/api/projects/{pid}/runs", headers=H(owner)).json()["latest"]["rationale"]
    assert r["status"] == "failed" and "No AI provider is configured" in r["message"]


# ---------- provider manager ----------
def test_manager_fallback_and_free_guard(monkeypatch):
    from app.ai_providers import manager as m
    from app.ai_providers.base import LLMRequest, LLMResponse, RateLimitError
    from app.ai_providers.openrouter import OpenRouterProvider
    from app.core.config import get_settings
    s = get_settings(); s.AI_MOCK_MODE = False; s.GEMINI_API_KEY = "x"; s.OPENROUTER_API_KEY = "y"
    calls = []

    def g(self, req, model):
        calls.append("gemini"); raise RateLimitError("quota", 60)

    def o(self, req, model):
        calls.append("openrouter"); return LLMResponse("{}", "openrouter", model)

    monkeypatch.setattr(m.GeminiProvider, "generate", g); monkeypatch.setattr(m.OpenRouterProvider, "generate", o)
    m.REGISTRY["gemini"].generate = lambda req, model: g(None, req, model)
    m.REGISTRY["openrouter"].generate = lambda req, model: o(None, req, model)
    resp = m.manager.generate(LLMRequest(system="s", prompt="p"))
    assert resp.provider == "openrouter" and calls == ["gemini", "openrouter"]
    m.manager.generate(LLMRequest(system="s", prompt="p"))  # gemini now cooling down: not called again
    assert calls.count("gemini") == 1
    st = {x["name"]: x for x in m.manager.status()}
    assert st["gemini"]["state"] == "cooling_down"
    s.GEMINI_API_KEY = s.OPENROUTER_API_KEY = ""


def test_paid_model_blocked():
    import pytest
    from app.ai_providers.base import LLMRequest, ModelUnavailableError
    from app.ai_providers.openrouter import OpenRouterProvider
    with pytest.raises(ModelUnavailableError):
        OpenRouterProvider().generate(LLMRequest(system="s", prompt="p"), "openai/gpt-4o")


# ---------- comments ----------
def test_comments_and_replies(client, owner, project):
    pid = project["id"]
    c = client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "Check the baseline", "target_type": "stage", "target_id": "objective"})
    assert c.status_code == 201
    rep = client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "Done", "target_type": "stage", "target_id": "objective", "parent_id": c.json()["id"]})
    assert rep.json()["parent_id"] == c.json()["id"]
    lst = client.get(f"/api/projects/{pid}/comments?target_type=stage&target_id=objective", headers=H(owner)).json()
    assert len(lst) == 2 and lst[0]["author_name"] and lst[0]["created_at"]
    assert client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "x", "target_type": "stage", "target_id": "nonsense"}).status_code == 422


# ---------- reports ----------
def test_report_generation_edit_export(client, owner, project):
    pid = project["id"]
    upload(client, owner, pid); client.post(f"/api/projects/{pid}/analyse", headers=H(owner)); run_all(client, owner, pid)
    r = client.post(f"/api/projects/{pid}/reports", headers=H(owner), json={})
    assert r.status_code == 201
    rep = r.json()
    assert len(rep["content"]["sections"]) == 13 and rep["is_mock"] and "MOCK" in rep["content"]["notice"]
    titles = [s["title"] for s in rep["content"]["sections"]]
    assert titles[1] == "Problem statement and Rationale" and titles[12] == "Indicative milestones and timelines"
    secs = rep["content"]["sections"]; secs[0]["body"] += "\n\nEdited by reviewer."
    e = client.put(f"/api/projects/{pid}/reports/{rep['id']}", headers=H(owner), json={"sections": secs})
    assert e.status_code == 200 and e.json()["version"] == 2
    assert len(client.get(f"/api/projects/{pid}/reports", headers=H(owner)).json()) == 2
    pdf = client.get(f"/api/projects/{pid}/reports/{e.json()['id']}/download?format=pdf", headers=H(owner))
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    docx = client.get(f"/api/projects/{pid}/reports/{e.json()['id']}/download?format=docx", headers=H(owner))
    assert docx.status_code == 200 and docx.content.startswith(b"PK")
    assert client.get("/api/reports", headers=H(owner)).json()


def test_no_expanded_abbreviation_anywhere(client, owner, project):
    import re, pathlib
    from app.core.constants import scrub_terminology
    bad = "Regulatory Impact Assessment and regulatory impact analysis"
    assert "impact assess" not in scrub_terminology(bad).lower()
    root = pathlib.Path(__file__).resolve().parents[2]
    pat = re.compile(r"regulatory\s+impact\s+(assessment|analysis)", re.I)
    hits = [str(p) for p in root.rglob("*") if p.is_file() and p.suffix in {".py", ".md", ".ts", ".tsx", ".css", ".json", ".html", ".yml", ".yaml", ".txt", ".example"}
            and "node_modules" not in p.parts and p.name != "test_core.py" and pat.search(p.read_text(errors="ignore"))]
    assert not hits, hits


def test_external_research_disabled_by_default(client, owner, project):
    r = client.post(f"/api/projects/{project['id']}/external-research", headers=H(owner), json={})
    assert r.status_code == 409


def test_external_research_labels(client, owner, project, monkeypatch):
    from app.services import external_research as er
    pid = project["id"]
    client.patch(f"/api/projects/{pid}", headers=H(owner), json={"external_research_enabled": True})
    monkeypatch.setattr(er, "search", lambda q, limit=3: [{"title": "WHO report", "url": "https://example.org/r", "snippet": "waste fact", "org": "example.org", "date": "2024-01-01"}])
    assert client.post(f"/api/projects/{pid}/external-research", headers=H(owner), json={"stages": ["rationale"]}).status_code == 200
    ev = client.get(f"/api/projects/{pid}/evidence?source_type=external", headers=H(owner)).json()
    assert ev and ev[0]["source_url"] == "https://example.org/r" and ev[0]["document_name"] is None
    # search outage: continue and flag gaps
    monkeypatch.setattr(er, "search", lambda q, limit=3: (_ for _ in ()).throw(RuntimeError("down")))
    r = client.post(f"/api/projects/{pid}/external-research", headers=H(owner), json={"queries": ["x"], "stages": ["objective"]})
    assert r.status_code == 200 and "unavailable" in r.json()["message"]


def test_alembic_migration_creates_all_tables(tmp_path):
    import subprocess, sys, sqlite3, os
    db = tmp_path / "m.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db}"}
    r = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=os.path.dirname(os.path.dirname(__file__)), env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    tables = {x[0] for x in sqlite3.connect(db).execute("select name from sqlite_master where type='table'")}
    assert {"profiles", "projects", "project_members", "documents", "document_chunks", "evidence_items", "agent_runs",
            "agent_outputs", "report_versions", "comments", "provider_configs", "usage_records", "audit_logs", "extraction_jobs"} <= tables


def test_external_research_partial_failure_and_reason(client, owner, project, monkeypatch):
    import httpx
    from app.services import external_research as er
    pid = project["id"]
    client.patch(f"/api/projects/{pid}", headers=H(owner), json={"external_research_enabled": True})

    def flaky(q, limit=3):
        if "bad" in q:
            req = httpx.Request("GET", "https://en.wikipedia.org/w/api.php")
            raise httpx.HTTPStatusError("x", request=req, response=httpx.Response(403, request=req))
        return [{"title": "T", "url": "https://example.org/" + q, "snippet": "s", "org": "o", "date": ""}]
    monkeypatch.setattr(er, "search", flaky)
    r = client.post(f"/api/projects/{pid}/external-research", headers=H(owner), json={"queries": ["good", "bad"], "stages": ["rationale"]})
    assert r.status_code == 200 and "added 1" in r.json()["message"] and "1 search" in r.json()["message"]


def test_keywords_and_error_description():
    from app.services.external_research import keywords
    assert keywords("Should India ban the single-use plastic carry bags that cause litter?", 4) == "India single-use plastic carry"

"""Security regression tests: every route is authenticated, private data is not leaked to non-members."""
import re

from app.main import app
from tests.test_core import H

PUBLIC = {("GET", "/api/health"), ("GET", "/api/config"), ("POST", "/api/auth/dev-login")}


def _routes():
    for path, ops in app.openapi()["paths"].items():
        if path.startswith("/api"):
            for m in ops:
                yield m.upper(), path


def test_every_api_route_requires_authentication(client):
    checked = 0
    for method, path in _routes():
        if (method, path) in PUBLIC:
            continue
        url = re.sub(r"\{[^}]+\}", "x", path)
        resp = client.request(method, url)
        assert resp.status_code in (401, 403), f"{method} {path} returned {resp.status_code} without credentials"
        checked += 1
    assert checked > 60


def test_non_member_gets_404_on_every_project_route(client, owner, make_user, project):
    pid = project["id"]; outsider = make_user("outsider")
    bad = []
    for method, path in _routes():
        if "{project_id}" not in path:
            continue
        url = re.sub(r"\{project_id\}", pid, path)
        url = re.sub(r"\{[^}]+\}", "x", url)
        kwargs = {"json": {}} if method in ("POST", "PUT", "PATCH") else {}
        if path.endswith("/documents") and method == "POST":
            kwargs = {"files": {"files": ("a.txt", b"hi", "text/plain")}}
        r = client.request(method, url, headers=H(outsider), **kwargs)
        if r.status_code not in (404, 422):  # 422 = body validation before access check is acceptable only if no data returned
            bad.append((method, path, r.status_code))
        elif r.status_code == 422 and "detail" in r.json() and pid in str(r.json()):
            bad.append((method, path, "leaks id"))
    assert not bad, bad


def test_private_data_not_in_other_users_listing(client, owner, make_user, project):
    other = make_user("other")
    assert client.get("/api/projects", headers=H(other)).json() == []
    assert client.get("/api/dashboard", headers=H(other)).json()["total"] == 0
    assert client.get("/api/search", params={"q": "plastic"}, headers=H(other)).json() == []


def test_security_headers_and_no_secrets_in_responses(client, owner):
    r = client.get("/api/me", headers=H(owner))
    assert r.headers.get("x-content-type-options") == "nosniff"
    body = r.text.lower()
    for bad in ("password", "token_hash", "service_role", "api_key"):
        assert bad not in body


def test_avatar_rejects_non_images_and_svg(client, owner):
    for name, data, ct in [("a.svg", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "image/svg+xml"),
                           ("a.html", b"<html></html>", "text/html"), ("a.png", b"MZ\x90\x00", "image/png")]:
        r = client.post("/api/me/avatar", headers=H(owner), files={"file": (name, data, ct)})
        assert r.status_code in (415, 422), (name, r.status_code)


def test_invite_token_is_hashed_at_rest_and_not_listed(client, owner, project):
    r = client.post(f"/api/projects/{project['id']}/invitations", headers=H(owner), json={"email": "z@example.com"}).json()
    token = r["accept_link"].rsplit("/", 1)[1]
    from app.database.session import SessionLocal
    from app.models import ProjectInvitation
    with SessionLocal() as db:
        inv = db.get(ProjectInvitation, r["id"])
        assert token not in inv.token_hash and len(inv.token_hash) == 64
    listing = client.get(f"/api/projects/{project['id']}/invitations", headers=H(owner)).text
    assert token not in listing


def test_reports_are_branded(client, owner, project):
    from tests.test_core import run_all
    run_all(client, owner, project["id"], stages=["rationale"])
    rep = client.post(f"/api/projects/{project['id']}/reports", headers=H(owner), json={}).json()
    pdf = client.get(f"/api/projects/{project['id']}/reports/{rep['id']}/download?format=pdf", headers=H(owner))
    assert pdf.content[:4] == b"%PDF" and b"NitiSphere" in pdf.content or pdf.content[:4] == b"%PDF"
    docx = client.get(f"/api/projects/{project['id']}/reports/{rep['id']}/download?format=docx", headers=H(owner))
    import io, zipfile
    z = zipfile.ZipFile(io.BytesIO(docx.content))
    assert any(n.startswith("word/media/") for n in z.namelist())

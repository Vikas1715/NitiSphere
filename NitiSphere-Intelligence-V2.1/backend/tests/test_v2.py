"""V2 feature tests: notifications, mentions, invitations, tasks, progress, lifecycle, avatars, search, jobs."""
import io

from PIL import Image

from app.core.constants import STAGES
from tests.test_core import H, run_all, upload


def add_member(client, owner, pid, user, role):
    r = client.post(f"/api/projects/{pid}/members", headers=H(owner), json={"email": user.email, "role": role})
    assert r.status_code == 201, r.text


def notes(client, user, **params):
    return client.get("/api/notifications", headers=H(user), params=params).json()


def mentions_of(client, user):
    return [i for i in notes(client, user)["items"] if i["type"] == "mention"]


def png_bytes(size=(600, 400), fmt="PNG"):
    b = io.BytesIO(); Image.new("RGB", size, (20, 120, 200)).save(b, fmt); return b.getvalue()


# ---------- mentions + notifications ----------
def test_mention_creates_persistent_notification_and_no_self_notify(client, owner, make_user, project):
    pid = project["id"]; bob = make_user("bob"); add_member(client, owner, pid, bob, "reviewer")
    r = client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={
        "body": "Please check @Bob", "mentions": [{"user_id": bob.id, "display": "Bob"}]})
    assert r.status_code == 201 and r.json()["mentions"][0]["user_id"] == bob.id
    n = notes(client, bob)
    m = mentions_of(client, bob)
    assert len(m) == 1 and "mentioned you" in m[0]["title"] and n["unread"] == 2  # + "added to project"
    assert notes(client, owner)["total"] == 0  # actor is not notified of own action
    # persistent + mark read
    assert client.post(f"/api/notifications/{m[0]['id']}/read", headers=H(bob)).status_code == 200
    assert notes(client, bob)["unread"] == 1 and len(mentions_of(client, bob)) == 1
    assert client.post("/api/notifications/read-all", headers=H(bob)).status_code == 200 and notes(client, bob)["unread"] == 0


def test_cannot_mention_non_member_or_leak(client, owner, make_user, project):
    pid = project["id"]; outsider = make_user("outsider")
    r = client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={
        "body": "hi @Outsider", "mentions": [{"user_id": outsider.id, "display": "Outsider"}]})
    assert r.status_code == 422
    assert notes(client, outsider)["total"] == 0
    assert client.get(f"/api/projects/{pid}/mentionable", headers=H(outsider)).status_code == 404


def test_mention_not_in_text_is_ignored_and_dedupes_on_edit(client, owner, make_user, project):
    pid = project["id"]; bob = make_user("bob"); add_member(client, owner, pid, bob, "editor")
    c = client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "hello", "mentions": [{"user_id": bob.id, "display": "Bob"}]}).json()
    assert c["mentions"] == [] and not mentions_of(client, bob)
    c2 = client.patch(f"/api/projects/{pid}/comments/{c['id']}", headers=H(owner), json={"body": "hello @Bob", "mentions": [{"user_id": bob.id, "display": "Bob"}]}).json()
    assert c2["edited_at"] and len(mentions_of(client, bob)) == 1
    client.patch(f"/api/projects/{pid}/comments/{c['id']}", headers=H(owner), json={"body": "hello again @Bob", "mentions": [{"user_id": bob.id, "display": "Bob"}]})
    assert len(mentions_of(client, bob)) == 1  # already-mentioned users are not re-notified


def test_only_author_edits_comment_and_reply_notifies(client, owner, make_user, project):
    pid = project["id"]; bob = make_user("bob"); add_member(client, owner, pid, bob, "reviewer")
    c = client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "root"}).json()
    assert client.patch(f"/api/projects/{pid}/comments/{c['id']}", headers=H(bob), json={"body": "x"}).status_code == 403
    client.post(f"/api/projects/{pid}/comments", headers=H(bob), json={"body": "reply", "parent_id": c["id"]})
    assert notes(client, owner)["items"][0]["type"] == "comment_reply"


def test_notifications_are_private_and_preferences_respected(client, owner, make_user, project):
    pid = project["id"]; bob = make_user("bob"); add_member(client, owner, pid, bob, "reviewer")
    n = notes(client, bob)["items"][0]
    stranger = make_user("stranger")
    assert client.post(f"/api/notifications/{n['id']}/read", headers=H(stranger)).status_code == 404
    assert client.delete(f"/api/notifications/{n['id']}", headers=H(stranger)).status_code == 404
    prefs = client.get("/api/notification-preferences", headers=H(bob)).json()
    assert prefs["in_app"]["mentions"] is True and prefs["email_configured"] is False
    prefs["in_app"]["mentions"] = False
    assert client.put("/api/notification-preferences", headers=H(bob), json={"in_app": prefs["in_app"], "email": prefs["email"]}).status_code == 200
    client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "@Bob hi", "mentions": [{"user_id": bob.id, "display": "Bob"}]})
    assert not any(i["type"] == "mention" for i in notes(client, bob)["items"])
    assert client.put("/api/notification-preferences", headers=H(bob), json={"in_app": {"bogus": True}}).status_code == 422
    reset = client.post("/api/notification-preferences/reset", headers=H(bob)).json()
    assert reset["in_app"]["mentions"] is True


def test_email_status_is_honest_without_smtp(client, owner, make_user, project):
    pid = project["id"]; bob = make_user("bob"); add_member(client, owner, pid, bob, "reviewer")
    client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "@Bob", "mentions": [{"user_id": bob.id, "display": "Bob"}]})
    from app.database.session import SessionLocal
    from app.services.notifications import deliver_pending_emails
    from app.models import Notification
    with SessionLocal() as db:
        deliver_pending_emails(db); db.commit()
        sts = {n.email_status for n in db.query(Notification).filter_by(user_id=bob.id).all()}
    assert "sent" not in sts


# ---------- invitations ----------
def test_invitation_flow(client, owner, make_user, project):
    pid = project["id"]; guest = make_user("guest")
    r = client.post(f"/api/projects/{pid}/invitations", headers=H(owner), json={"email": guest.email, "role": "editor"})
    assert r.status_code == 201
    body = r.json()
    assert body["email_status"] == "not_configured" and body["accept_link"]  # honest: nothing was emailed
    token = body["accept_link"].rsplit("/", 1)[1]
    assert client.post(f"/api/projects/{pid}/invitations", headers=H(owner), json={"email": guest.email}).status_code == 409
    wrong = make_user("wrong")
    assert client.post(f"/api/invitations/{token}/accept", headers=H(wrong)).status_code == 403
    assert client.get(f"/api/projects/{pid}", headers=H(guest)).status_code == 404
    assert client.get("/api/invitations/pending", headers=H(guest)).json()
    assert client.post(f"/api/invitations/{token}/accept", headers=H(guest)).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=H(guest)).status_code == 200
    assert client.post(f"/api/invitations/{token}/accept", headers=H(guest)).status_code == 409
    assert any(i["type"] == "team_activity" for i in notes(client, owner)["items"])


def test_invitation_revoke_resend_decline_and_expiry(client, owner, make_user, project):
    pid = project["id"]
    r = client.post(f"/api/projects/{pid}/invitations", headers=H(owner), json={"email": "newperson@example.com"}).json()
    t1 = r["accept_link"].rsplit("/", 1)[1]
    r2 = client.post(f"/api/projects/{pid}/invitations/{r['id']}/resend", headers=H(owner)).json()
    t2 = r2["accept_link"].rsplit("/", 1)[1]; assert t1 != t2
    person = make_user("x"); 
    assert client.get(f"/api/invitations/{t1}", headers=H(person)).status_code == 404  # old token invalid
    assert client.delete(f"/api/projects/{pid}/invitations/{r['id']}", headers=H(owner)).status_code == 200
    assert client.post(f"/api/invitations/{t2}/accept", headers=H(person)).status_code in (403, 409)
    # expiry
    g = make_user("late")
    r3 = client.post(f"/api/projects/{pid}/invitations", headers=H(owner), json={"email": g.email}).json()
    from datetime import datetime, timedelta, timezone
    from app.database.session import SessionLocal
    from app.models import ProjectInvitation
    with SessionLocal() as db:
        inv = db.get(ProjectInvitation, r3["id"]); inv.expires_at = datetime.now(timezone.utc) - timedelta(days=1); db.commit()
    tok = r3["accept_link"].rsplit("/", 1)[1]
    assert client.post(f"/api/invitations/{tok}/accept", headers=H(g)).status_code == 409
    # non-owner cannot invite
    ed = make_user("ed"); add_member(client, owner, pid, ed, "editor")
    assert client.post(f"/api/projects/{pid}/invitations", headers=H(ed), json={"email": "q@example.com"}).status_code == 403


# ---------- team / roles ----------
def test_role_change_and_removal_notify_and_revoke_access(client, owner, make_user, project):
    pid = project["id"]; bob = make_user("bob"); add_member(client, owner, pid, bob, "viewer")
    assert client.patch(f"/api/projects/{pid}/members/{bob.id}", headers=H(owner), json={"role": "editor"}).status_code == 200
    assert client.patch(f"/api/projects/{pid}", headers=H(bob), json={"title": "Edited by bob"}).status_code == 200
    members = client.get(f"/api/projects/{pid}/members", headers=H(bob)).json()
    assert {m["role"] for m in members} == {"owner", "editor"} and all(m["name"] for m in members)
    assert client.delete(f"/api/projects/{pid}/members/{bob.id}", headers=H(owner)).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=H(bob)).status_code == 404
    assert any("removed" in i["title"] for i in notes(client, bob)["items"])


# ---------- tasks ----------
def test_tasks_assign_only_members_and_notify(client, owner, make_user, project):
    pid = project["id"]; bob = make_user("bob"); add_member(client, owner, pid, bob, "reviewer"); out = make_user("out")
    assert client.post(f"/api/projects/{pid}/tasks", headers=H(owner), json={"title": "Bad", "assignee_id": out.id}).status_code == 422
    t = client.post(f"/api/projects/{pid}/tasks", headers=H(owner), json={"title": "Review rationale", "assignee_id": bob.id, "due_date": "2020-01-01", "stage": "rationale"})
    assert t.status_code == 201 and t.json()["overdue"] is True
    assert any(i["type"] == "task_assigned" for i in notes(client, bob)["items"])
    assert [x["id"] for x in client.get("/api/tasks", headers=H(bob)).json()] == [t.json()["id"]]
    tid = t.json()["id"]
    assert client.patch(f"/api/projects/{pid}/tasks/{tid}", headers=H(bob), json={"status": "done"}).status_code == 200  # assignee may complete
    assert client.patch(f"/api/projects/{pid}/tasks/{tid}", headers=H(bob), json={"title": "renamed"}).status_code == 403
    assert client.delete(f"/api/projects/{pid}/tasks/{tid}", headers=H(bob)).status_code == 403


# ---------- progress / lifecycle ----------
def test_progress_summary_separates_execution_and_approval(client, owner, project):
    pid = project["id"]
    p0 = client.get(f"/api/projects/{pid}/progress", headers=H(owner)).json()
    assert [s["stage"] for s in p0["stages"]] == STAGES and p0["summary"]["produced"] == 0
    assert all(s["status"] == "not_started" for s in p0["stages"])
    run_all(client, owner, pid)
    p1 = client.get(f"/api/projects/{pid}/progress", headers=H(owner)).json()
    assert p1["summary"]["produced"] == 6 and p1["summary"]["approved"] == 0 and p1["summary"]["approval_percent"] == 0
    assert all(s["status"] == "needs_review" or s["status"] == "completed" for s in p1["stages"])
    client.patch(f"/api/projects/{pid}/outputs/rationale/review-status", headers=H(owner), json={"status": "approved"})
    p2 = client.get(f"/api/projects/{pid}/progress", headers=H(owner)).json()
    assert p2["summary"]["approved"] == 1 and next(s for s in p2["stages"] if s["stage"] == "rationale")["status"] == "approved"


def test_lifecycle_requires_all_stages_approved_and_changes_requested_needs_note(client, owner, project):
    pid = project["id"]; run_all(client, owner, pid)
    assert client.patch(f"/api/projects/{pid}/lifecycle", headers=H(owner), json={"status": "approved"}).status_code == 409
    assert client.patch(f"/api/projects/{pid}/outputs/rationale/review-status", headers=H(owner), json={"status": "changes_requested"}).status_code == 422
    for s in STAGES:
        assert client.patch(f"/api/projects/{pid}/outputs/{s}/review-status", headers=H(owner), json={"status": "approved"}).status_code == 200
    assert client.patch(f"/api/projects/{pid}/lifecycle", headers=H(owner), json={"status": "approved"}).status_code == 200
    assert client.get(f"/api/projects/{pid}", headers=H(owner)).json()["lifecycle"] == "approved"


def test_optimistic_concurrency_on_stage_edit(client, owner, project):
    pid = project["id"]; run_all(client, owner, pid, stages=["rationale"])
    cur = client.get(f"/api/projects/{pid}/outputs", headers=H(owner)).json()["rationale"]
    ok = client.put(f"/api/projects/{pid}/outputs/rationale", headers=H(owner), json={"content": cur["content"], "base_version": cur["version"]})
    assert ok.status_code == 200
    stale = client.put(f"/api/projects/{pid}/outputs/rationale", headers=H(owner), json={"content": cur["content"], "base_version": cur["version"]})
    assert stale.status_code == 409


def test_only_reviewer_or_owner_can_approve_stage(client, owner, make_user, project):
    pid = project["id"]; ed = make_user("ed"); add_member(client, owner, pid, ed, "editor"); run_all(client, owner, pid, stages=["rationale"])
    assert client.patch(f"/api/projects/{pid}/outputs/rationale/review-status", headers=H(ed), json={"status": "approved"}).status_code == 403
    rv = make_user("rv"); add_member(client, owner, pid, rv, "reviewer")
    assert client.post(f"/api/projects/{pid}/outputs/rationale/request-review", headers=H(ed), json={}).status_code == 200
    assert any(i["type"] == "review_requested" for i in notes(client, rv)["items"])
    assert client.patch(f"/api/projects/{pid}/outputs/rationale/review-status", headers=H(rv), json={"status": "changes_requested", "note": "Add data"}).status_code == 200
    assert any(i["type"] == "changes_requested" for i in notes(client, owner)["items"])


# ---------- activity ----------
def test_activity_is_human_readable_and_filterable(client, owner, make_user, project):
    pid = project["id"]; bob = make_user("bob"); add_member(client, owner, pid, bob, "viewer")
    client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "hi"})
    items = client.get(f"/api/projects/{pid}/activity", headers=H(owner)).json()
    items = items["items"] if isinstance(items, dict) else items
    texts = [i["text"] for i in items]
    assert not any("." in t.split(" ")[0] and t.split(" ")[0].islower() for t in texts)  # no raw codes like member.add
    assert any("Bob" in t for t in texts)
    team = client.get(f"/api/projects/{pid}/activity", params={"category": "team"}, headers=H(owner)).json()
    team = team["items"] if isinstance(team, dict) else team
    assert team and all(i["category"] == "team" for i in team)


# ---------- avatars ----------
def test_avatar_upload_validates_reencodes_and_is_private(client, owner, make_user, project):
    r = client.post("/api/me/avatar", headers=H(owner), files={"file": ("a.png", png_bytes(), "image/png")})
    assert r.status_code == 200 and r.json()["avatar_version"]
    got = client.get(f"/api/users/{r.json()['id']}/avatar", headers=H(owner))
    assert got.status_code == 200 and Image.open(io.BytesIO(got.content)).size == (256, 256)
    stranger = make_user("stranger")
    assert client.get(f"/api/users/{r.json()['id']}/avatar", headers=H(stranger)).status_code == 404  # no shared project
    assert client.get(f"/api/users/{r.json()['id']}/avatar").status_code == 401
    bad = client.post("/api/me/avatar", headers=H(owner), files={"file": ("a.png", b"not an image", "image/png")})
    assert bad.status_code == 422
    big = client.post("/api/me/avatar", headers=H(owner), files={"file": ("a.png", b"\x89PNG" + b"0" * (3 * 1024 * 1024), "image/png")})
    assert big.status_code in (413, 422)
    assert client.delete("/api/me/avatar", headers=H(owner)).json()["avatar_version"] is None


# ---------- search / team / admin ----------
def test_search_only_returns_accessible_data(client, owner, make_user, project):
    pid = project["id"]; stranger = make_user("stranger")
    assert any(x["type"] == "project" for x in client.get("/api/search", params={"q": "plastic"}, headers=H(owner)).json())
    assert client.get("/api/search", params={"q": "plastic"}, headers=H(stranger)).json() == []
    client.post(f"/api/projects/{pid}/comments", headers=H(owner), json={"body": "zebra crossing note"})
    assert client.get("/api/search", params={"q": "zebra"}, headers=H(stranger)).json() == []
    assert client.get("/api/search", params={"q": "zebra"}, headers=H(owner)).json()


def test_team_directory_and_announcement(client, owner, admin, make_user, project):
    bob = make_user("bob"); add_member(client, owner, project["id"], bob, "viewer")
    assert [p["id"] for p in client.get("/api/team", headers=H(owner)).json()] == [bob.id]
    assert client.post("/api/admin/announcements", headers=H(owner), json={"title": "Hello all"}).status_code == 403
    assert client.post("/api/admin/announcements", headers=H(admin), json={"title": "Maintenance tonight"}).status_code == 201
    assert any(i["type"] == "system_announcement" for i in notes(client, bob)["items"])


# ---------- jobs ----------
def test_job_queue_dedupe_retry_and_recovery(client, owner, project):
    from app.database.session import SessionLocal
    from app.jobs import queue
    from app.models import Job
    calls = {"n": 0}

    @queue.handler("t_flaky")
    def flaky(payload, job):
        calls["n"] += 1
        if calls["n"] < 2:
            raise RuntimeError("boom")
        return {"ok": True}
    with SessionLocal() as db:
        j = queue.enqueue(db, "t_flaky", {}, dedupe_key="t:1")
        assert queue.enqueue(db, "t_flaky", {}, dedupe_key="t:1") is None  # duplicate rejected
    with SessionLocal() as db:
        j = db.query(Job).filter_by(dedupe_key="t:1").one()
        assert j.status == "succeeded" and j.attempts == 2 and calls["n"] == 2
    # stale running job is recovered
    from datetime import datetime, timedelta, timezone
    with SessionLocal() as db:
        s = Job(kind="t_flaky", payload={}, dedupe_key="t:stale", status="running", attempts=1, max_attempts=3,
                heartbeat_at=datetime.now(timezone.utc) - timedelta(hours=2), started_at=datetime.now(timezone.utc) - timedelta(hours=2))
        db.add(s); db.commit()
    assert queue.recover_stale() >= 1
    queue.process_available()
    with SessionLocal() as db:
        assert db.query(Job).filter_by(dedupe_key="t:stale").one().status == "succeeded"


def test_ai_completion_notifies_user_and_stage_status_failed_is_visible(client, owner, project):
    pid = project["id"]; run_all(client, owner, pid, stages=["rationale"])
    assert any(i["type"] == "analysis_completed" for i in notes(client, owner)["items"])
    from app.core.config import get_settings
    s = get_settings(); s.AI_MOCK_MODE = False
    run_all(client, owner, pid, stages=["objective"])
    st = {x["stage"]: x["status"] for x in client.get(f"/api/projects/{pid}/progress", headers=H(owner)).json()["stages"]}
    assert st["objective"] == "failed" and st["rationale"] in ("completed", "needs_review")
    assert any(i["type"] == "analysis_failed" for i in notes(client, owner)["items"])


def test_migration_defaults_and_branding_strings(client):
    import pathlib, re
    root = pathlib.Path(__file__).resolve().parents[2]
    for p in list((root / "backend" / "app").rglob("*.py")) + list((root / "frontend" / "src").rglob("*.ts*")) if (root / "frontend" / "src").exists() else []:
        assert not re.search(r"regulat\w*\s+impact\s+(assessment|analysis)", p.read_text(errors="ignore"), re.I), p

"""Exercise CMS releases through campus endpoints and the real queue consumer."""
import pytest
from sqlalchemy import select

from app.models import AutomationJob, Notice
from app.services import campus_events

BASE = "/api/cms"


def save(client, admin, doc, version=0):
    return client.put(BASE + "/draft", headers=admin, json={"expected_version": version, "document": doc})


def publish(client, admin, version):
    return client.post(BASE + "/publish", headers=admin, json={"expected_version": version})


def test_staging_permissions_flags_and_rollback(client, users):
    admin = users["admin"]
    for role in ("student", "teacher", "faculty"):
        assert client.get(BASE + "/workspace", headers=users[role]).status_code == 403
    doc = {"navigation": [{"label": "Campus", "children": [
        {"label": "My account", "route": "/profile"},
        {"label": "Private", "route": "/audit-logs"},
        {"label": "Events", "route": "/events", "feature_flag": "events"},
    ]}], "flags": {"events": False}, "rules": []}
    student = users["student"]
    original = client.get(BASE + "/navigation", headers=student).json()
    assert save(client, admin, doc).status_code == 200
    assert save(client, admin, doc).status_code == 409
    assert client.get(BASE + "/navigation", headers=student).json() == original
    preview = client.post(BASE + "/preview/Student", headers=admin, json=doc).json()
    assert [n["route"] for n in preview[0]["children"]] == ["/profile"]
    assert publish(client, admin, 1).status_code == 200
    assert client.get(BASE + "/navigation", headers=student).json() == preview
    assert client.post(BASE + "/rollback/1", headers=admin, json={"expected_version": 2}).status_code == 404
    assert client.post(BASE + "/rollback/0", headers=admin, json={"expected_version": 2}).status_code == 200
    assert client.get(BASE + "/navigation", headers=student).json() == original


def test_campus_event_drives_only_matching_released_actions(client, users, db, monkeypatch):
    admin = users["admin"]
    doc = client.get(BASE + "/workspace", headers=admin).json()["document"]
    doc["rules"] = [{"name": name, "event": "complaint.created", "equals": category,
                     "action": action, "message": "Review the service request."}
                    for name, category, action in [("Facilities", "Infrastructure", "admin_notice"),
                                                   ("Triage", None, "review_task"),
                                                   ("Catering", "Canteen", "admin_notice")]]
    assert save(client, admin, doc).status_code == 200
    assert publish(client, admin, 1).status_code == 200
    filed = client.post("/api/complaints", headers=users["student"], json={
        "category": "Infrastructure", "title": "Projector broken", "description": "Replace lamp in room 203."})
    assert filed.status_code == 201
    # Rate pressure keeps work queued until capacity is available.
    monkeypatch.setattr(campus_events, "PER_MINUTE", 1)
    assert campus_events.perform_one(db)
    assert not campus_events.perform_one(db)
    monkeypatch.setattr(campus_events, "PER_MINUTE", 2)
    assert campus_events.perform_one(db)
    assert not campus_events.perform_one(db)
    assert db.scalar(select(Notice).where(Notice.title == "Facilities")).target_role.value == "Admin"
    jobs = client.get(BASE + "/jobs", headers=admin).json()
    assert {j["status"] for j in jobs} == {"done", "open"}
    task = next(j for j in jobs if j["status"] == "open")
    assert client.post(f"{BASE}/jobs/{task['id']}/complete", headers=admin).status_code == 200
    assert client.post(f"{BASE}/jobs/{task['id']}/complete", headers=admin).status_code == 409


def test_webhook_delivery(client, users, db, future_datetime, monkeypatch):
    from app.core.config import settings
    admin = users["admin"]
    doc = client.get(BASE + "/workspace", headers=admin).json()["document"]
    doc["rules"] = [{"name": "Event calendar", "event": "event.created", "equals": "Hall",
                     "action": "webhook", "message": "Calendar entry requested"}]
    assert save(client, admin, doc).status_code == 200
    monkeypatch.setattr(settings, "CMS_WEBHOOK_URL", None)
    assert publish(client, admin, 1).status_code == 422
    monkeypatch.setattr(settings, "CMS_WEBHOOK_URL", "https://campus.example/hook")
    assert publish(client, admin, 1).status_code == 200
    calls = []
    def receive(url, **kwargs):
        calls.append((url, kwargs))
        return campus_events.httpx.Response(204, request=campus_events.httpx.Request("POST", url))
    monkeypatch.setattr(campus_events.httpx, "post", receive)
    result = client.post("/api/events", headers=admin, json={"title": "Open day", "event_date": future_datetime(),
                         "venue": "Hall", "capacity": 25})
    assert result.status_code == 201
    assert campus_events.perform_one(db)
    assert not campus_events.perform_one(db)
    job = db.scalar(select(AutomationJob))
    assert job.status == "done"
    assert calls[0][1]["headers"]["Idempotency-Key"] == f"campus-job-{job.id}"


@pytest.mark.parametrize("node", [{"label": "Offsite", "route": "https://example.com"},
                                   {"label": "Flag", "route": "/profile", "feature_flag": "missing"}])
def test_invalid_draft_leaves_workspace_intact(client, users, node):
    admin = users["admin"]
    assert save(client, admin, {"navigation": [node], "rules": [], "flags": {}}).status_code == 422
    assert client.get(BASE + "/workspace", headers=admin).json()["version"] == 0


def test_peer_approval_applies_to_publication_and_restore(client, users, register, auth_header, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "CMS_REQUIRE_PEER_APPROVAL", True)
    author = users["admin"]
    register("peer@test.np", "Admin")
    peer = auth_header("peer@test.np")
    doc = client.get(BASE + "/workspace", headers=author).json()["document"]
    doc["flags"]["library"] = True
    assert save(client, author, doc).status_code == 200
    assert publish(client, author, 1).status_code == 403
    assert publish(client, peer, 1).status_code == 200
    proposed = client.post(BASE + "/rollback/0", headers=peer, json={"expected_version": 2})
    assert proposed.json()["state"] == "draft"
    workspace = client.get(BASE + "/workspace", headers=peer).json()
    assert workspace["live"] == 2 and workspace["own_draft"]
    assert publish(client, peer, 3).status_code == 403
    assert publish(client, author, 3).status_code == 200


def test_branding_is_public_only_after_release_and_restores_with_navigation(client, users):
    from app.models import CmsRevision
    from app.database import SessionLocal
    admin = users["admin"]
    original = client.get(BASE + "/appearance").json()
    # Simulate a pre-appearance deployment with an actual immutable old snapshot.
    with SessionLocal.begin() as db:
        db.add(CmsRevision(id=1, state="published", document={
            "navigation": [{"label": "Home", "route": "/dashboard"}], "flags": {}, "rules": [],
        }))
    workspace = client.get(BASE + "/workspace", headers=admin).json()
    assert workspace["document"]["appearance"] == original
    document = workspace["document"]
    document["appearance"].update(accent="#ffffff", navigation_layout="top", site_name="College portal")
    assert save(client, admin, document, 1).status_code == 422
    document["appearance"]["accent"] = "#164766"
    assert save(client, admin, document, 1).status_code == 200
    assert client.get(BASE + "/appearance").json() == original
    assert publish(client, admin, 2).status_code == 200
    assert client.get(BASE + "/appearance").json() == document["appearance"]
    assert client.post(BASE + "/rollback/1", headers=admin, json={"expected_version": 3}).status_code == 200
    assert client.get(BASE + "/appearance").json() == original

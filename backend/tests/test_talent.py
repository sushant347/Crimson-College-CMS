from app.models import AutomationJob
from sqlalchemy import select


def test_submission_moderation_and_withdrawal(client, users, db):
    admin, faculty, owner = users["admin"], users["faculty"], users["student"]
    data = {"title": "Accessible timetable", "skill": "Design", "summary": "A timetable with high-contrast room labels.",
            "evidence": "Evaluated with volunteers during the project exhibition."}
    assert client.get("/api/talent").status_code == 401
    doc = client.get("/api/cms/workspace", headers=admin).json()["document"]
    doc["rules"] = [{"name": "Notify exhibition lead", "event": "talent.approved", "equals": "Design",
                     "action": "review_task", "message": "Consider this project for the exhibition."}]
    assert client.put("/api/cms/draft", headers=admin, json={"expected_version": 0, "document": doc}).status_code == 200
    assert client.post("/api/cms/publish", headers=admin, json={"expected_version": 1}).status_code == 200
    result = client.post("/api/talent", headers=owner, json=data)
    assert result.status_code == 201
    path = "/api/talent/" + str(result.json()["id"])
    def listing(headers, **params):
        return client.get("/api/talent", params=params, headers=headers).json()["items"]
    assert listing(owner) == []
    assert listing(users["student2"], view="mine") == []
    assert listing(users["faculty_other"], view="review") == []
    assert listing(faculty, view="review")[0]["evidence"] == data["evidence"]
    assert client.get("/api/talent?view=review", headers=users["teacher"]).status_code == 403
    decision = {"status": "approved", "feedback": "Reviewed at the exhibition."}
    assert client.post(path + "/review", headers=users["faculty_other"], json=decision).status_code == 409
    assert client.post(path + "/review", headers=faculty, json=decision).status_code == 200
    assert client.post(path + "/review", headers=admin, json=decision).status_code == 409
    assert len(db.scalars(select(AutomationJob)).all()) == 1
    assert client.post(path + "/curate/feature", headers=faculty).status_code == 403
    assert client.post(path + "/curate/feature", headers=admin).status_code == 200
    public = listing(users["teacher"], featured=True, q="design")[0]
    assert public["author"] == "Student 1" and "evidence" not in public and "feedback" not in public
    assert listing(owner, q="%") == []
    assert client.post(path + "/withdraw", headers=users["student2"]).status_code == 409
    assert client.post(path + "/withdraw", headers=owner).status_code == 200
    assert listing(owner) == []
    assert listing(owner, view="mine")[0]["status"] == "withdrawn"


def test_declined_project_feedback_stays_private(client, users):
    owner = users["student"]
    result = client.post("/api/talent", headers=owner, json={
        "title": "Field project", "skill": "Ecology", "summary": "A study of local biodiversity.",
        "evidence": "Field notes taken during the semester."})
    path = f"/api/talent/{result.json()['id']}/review"
    assert client.post(path, headers=users["faculty"], json={"status": "declined", "feedback": "Add observations."}).status_code == 200
    assert client.get("/api/talent", headers=owner).json()["items"] == []
    mine = client.get("/api/talent?view=mine", headers=owner).json()["items"]
    assert mine[0]["feedback"] == "Add observations."

import json

import pytest

from family_faces import handler
from family_faces.rekognition import PhotoUnreadable


def api_event(method, path, body=None, sub="user-1", raw=None):
    return {
        "requestContext": {
            "http": {"method": method, "path": path},
            "authorizer": {"jwt": {"claims": {"sub": sub}}},
        },
        "body": raw if raw is not None else (json.dumps(body) if body is not None else None),
    }


class FakeTable:
    """Keeps rows in memory. A photo exists once its META row is written."""

    def __init__(self, rows=None):
        self.rows = {}
        self.items = []
        for row in rows or []:
            self.rows[(row["pk"], row["sk"])] = row

    def put_item(self, Item):
        self.items.append(Item)
        self.rows[(Item["pk"], Item["sk"])] = Item

    def get_item(self, Key):
        row = self.rows.get((Key["pk"], Key["sk"]))
        return {"Item": row} if row else {}

    def update_item(self, Key, UpdateExpression, ExpressionAttributeValues):
        row = self.rows[(Key["pk"], Key["sk"])]
        row["caption"] = ExpressionAttributeValues[":c"]


PHOTO = {"pk": "PHOTO#photos/a.jpeg", "sk": "META", "createdAt": 1764518400}  # 30 Nov 2025 UTC


@pytest.fixture
def table(monkeypatch):
    fake = FakeTable([PHOTO])
    monkeypatch.setattr(handler, "_table", lambda: fake)
    monkeypatch.setenv("TABLE_NAME", "t")
    monkeypatch.setenv("PHOTO_BUCKET", "b")
    return fake


class FakeS3:
    def generate_presigned_url(self, op, Params, ExpiresIn):
        return f"https://signed/{Params['Key']}"


@pytest.fixture
def s3(monkeypatch):
    monkeypatch.setattr(handler, "_s3", lambda: FakeS3())


class FakeFaces:
    def __init__(self, enroll_result=None, suggestions=None, unreadable=False):
        self.enroll_result = enroll_result or {"ok": True, "face_id": "f1"}
        self.suggestions = suggestions or []
        self.unreadable = unreadable
        self.enrolled = []

    def ensure_collection(self):
        pass

    def enroll(self, member_id, photo_key):
        self.enrolled.append((member_id, photo_key))
        return self.enroll_result

    def identify(self, photo_key):
        if self.unreadable:
            raise PhotoUnreadable(photo_key)
        return self.suggestions


@pytest.fixture
def faces(monkeypatch):
    fake = FakeFaces()
    monkeypatch.setattr(handler, "_face_service", lambda: fake)
    return fake


@pytest.fixture(autouse=True)
def fake_faces_everywhere(monkeypatch):
    # No test reaches real AWS. Each test that needs faces sets its own answers.
    monkeypatch.setattr(handler, "_face_service", lambda: FakeFaces())


@pytest.fixture
def no_caption(monkeypatch):
    monkeypatch.setattr(handler, "write_caption", lambda photo_key, member_id: None)


def test_upload_rejects_non_image(table, s3):
    resp = handler.lambda_handler(api_event("POST", "/api/uploads", {"contentType": "application/pdf"}), None)
    assert resp["statusCode"] == 400


def test_upload_returns_key_and_url_and_records_owner(table, s3):
    resp = handler.create_upload(api_event("POST", "/api/uploads", {"contentType": "image/jpeg"}, sub="mom-sub"))
    body = json.loads(resp["body"])
    assert resp["statusCode"] == 200
    assert body["key"].startswith("photos/") and body["key"].endswith(".jpeg")
    assert body["url"] == f"https://signed/{body['key']}"
    assert table.items[-1]["uploadedBy"] == "mom-sub"


def test_bad_json_is_a_400_not_a_crash(table):
    resp = handler.lambda_handler(api_event("POST", "/api/tags", raw="{not json"), None)
    assert resp["statusCode"] == 400


def test_teach_enrolls_known_member_on_known_photo(table, faces):
    resp = handler.lambda_handler(
        api_event("POST", "/api/teach", {"memberId": "mom", "photoKey": "photos/a.jpeg"}), None
    )
    assert resp["statusCode"] == 200
    assert faces.enrolled == [("mom", "photos/a.jpeg")]


def test_teach_rejects_unknown_member(table, faces):
    resp = handler.lambda_handler(
        api_event("POST", "/api/teach", {"memberId": "uncle", "photoKey": "photos/a.jpeg"}), None
    )
    assert resp["statusCode"] == 400
    assert faces.enrolled == []


def test_find_returns_suggestions(table, faces):
    faces.suggestions = [{"member_id": "dad", "similarity": 97.5}]
    resp = handler.lambda_handler(api_event("POST", "/api/find", {"photoKey": "photos/a.jpeg"}), None)
    assert json.loads(resp["body"])["suggestions"] == [{"member_id": "dad", "similarity": 97.5}]


def test_find_says_when_a_photo_cannot_be_read(table, monkeypatch):
    monkeypatch.setattr(handler, "_face_service", lambda: FakeFaces(unreadable=True))
    resp = handler.lambda_handler(api_event("POST", "/api/find", {"photoKey": "photos/a.jpeg"}), None)
    assert resp["statusCode"] == 422


def test_tag_on_unknown_photo_is_rejected(table, no_caption):
    resp = handler.lambda_handler(api_event("POST", "/api/tags", {"photoKey": "photos/nope.jpeg", "memberId": "girl"}), None)
    assert resp["statusCode"] == 400
    assert not any(item["sk"] == "TAG#girl" for item in table.items)


def test_tag_accepts_known_member_and_photo(table, no_caption):
    resp = handler.lambda_handler(api_event("POST", "/api/tags", {"photoKey": "photos/a.jpeg", "memberId": "girl"}), None)
    assert resp["statusCode"] == 200
    assert table.items[-1]["sk"] == "TAG#girl"


def test_tag_rejects_path_outside_photos(table, no_caption):
    resp = handler.lambda_handler(api_event("POST", "/api/tags", {"photoKey": "../secret", "memberId": "mom"}), None)
    assert resp["statusCode"] == 400


def test_caption_failure_does_not_fail_the_tag(table, monkeypatch):
    def boom(photo_key, member_id):
        raise RuntimeError("model down")

    # write_caption catches its own errors, so the real function must return None.
    monkeypatch.setattr("family_faces.agent.build_caption_agent", boom)
    resp = handler.lambda_handler(api_event("POST", "/api/tags", {"photoKey": "photos/a.jpeg", "memberId": "mom"}), None)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["caption"] is None


def test_season_names():
    from datetime import datetime

    assert handler.season_for(datetime(2026, 11, 26)) == "Thanksgiving season"
    assert handler.season_for(datetime(2026, 12, 25)) == "Christmas season"
    assert handler.season_for(datetime(2027, 1, 1)) == "New Year"
    assert handler.season_for(datetime(2026, 6, 1)) is None


def test_confirmed_tag_teaches_the_face_model(table, faces, no_caption):
    resp = handler.lambda_handler(api_event("POST", "/api/tags", {"photoKey": "photos/a.jpeg", "memberId": "mom"}), None)
    assert faces.enrolled == [("mom", "photos/a.jpeg")]
    assert json.loads(resp["body"])["learned"] is True


def test_group_photo_tag_is_saved_but_does_not_teach(table, no_caption, monkeypatch):
    # enroll() refuses a photo with two faces. The tag still saves.
    group = FakeFaces(enroll_result={"ok": False, "reason": "2 faces found"})
    monkeypatch.setattr(handler, "_face_service", lambda: group)
    resp = handler.lambda_handler(api_event("POST", "/api/tags", {"photoKey": "photos/a.jpeg", "memberId": "mom"}), None)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["learned"] is False
    assert any(item["sk"] == "TAG#mom" for item in table.items)


def test_learning_failure_does_not_fail_the_tag(table, no_caption, monkeypatch):
    class Broken(FakeFaces):
        def enroll(self, member_id, photo_key):
            raise RuntimeError("rekognition down")

    monkeypatch.setattr(handler, "_face_service", lambda: Broken())
    resp = handler.lambda_handler(api_event("POST", "/api/tags", {"photoKey": "photos/a.jpeg", "memberId": "mom"}), None)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["learned"] is False


def test_unknown_route_is_404():
    assert handler.lambda_handler(api_event("GET", "/api/nope"), None)["statusCode"] == 404

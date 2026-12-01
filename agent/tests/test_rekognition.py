import io
import json

import pytest
from botocore.exceptions import ClientError
from PIL import Image

from family_faces import tools
from family_faces.rekognition import FaceService, best_matches, crop_face


def make_jpeg(width=200, height=100) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (120, 90, 60)).save(buf, format="JPEG")
    return buf.getvalue()


class FakeRekognition:
    """Stands in for the boto3 rekognition client.

    search_answers maps the crop size to the matches to return, so a test can say
    which face in a group photo matches which member.
    """

    def __init__(self, faces=None, index=None, search_answers=None, search_error=None):
        self.faces = faces if faces is not None else []
        self.index = index if index is not None else []
        self.search_answers = search_answers or []
        self.search_error = search_error
        self.searches = []

    def create_collection(self, CollectionId):
        pass

    def detect_faces(self, Image):
        return {"FaceDetails": self.faces}

    def index_faces(self, **kwargs):
        return {"FaceRecords": self.index}

    def search_faces_by_image(self, **kwargs):
        self.searches.append(kwargs)
        if self.search_error:
            raise self.search_error
        answer = self.search_answers[len(self.searches) - 1]
        return {"FaceMatches": answer}


class FakeS3:
    def __init__(self, body: bytes):
        self.body = body

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.body)}


def service(client, photo=None):
    return FaceService(client, FakeS3(photo or make_jpeg()), bucket="photos-bucket")


BOX_LEFT = {"BoundingBox": {"Left": 0.0, "Top": 0.0, "Width": 0.5, "Height": 1.0}}
BOX_RIGHT = {"BoundingBox": {"Left": 0.5, "Top": 0.0, "Width": 0.5, "Height": 1.0}}


def test_best_matches_drops_low_scores_and_keeps_one_per_member():
    matches = [
        {"Similarity": 99.1, "Face": {"ExternalImageId": "mom"}},
        {"Similarity": 95.0, "Face": {"ExternalImageId": "mom"}},
        {"Similarity": 89.9, "Face": {"ExternalImageId": "dad"}},
        {"Similarity": 97.0, "Face": {"ExternalImageId": "girl"}},
    ]
    assert best_matches(matches, threshold=90.0) == [
        {"member_id": "mom", "similarity": 99.1},
        {"member_id": "girl", "similarity": 97.0},
    ]


def test_identify_searches_every_face_in_a_group_photo():
    client = FakeRekognition(
        faces=[BOX_LEFT, BOX_RIGHT],
        search_answers=[
            [{"Similarity": 98.0, "Face": {"ExternalImageId": "mom"}}],
            [{"Similarity": 96.0, "Face": {"ExternalImageId": "boy"}}],
        ],
    )
    result = service(client).identify("photos/group.jpeg")

    assert len(client.searches) == 2, "each face must be searched, not just the largest"
    assert [r["member_id"] for r in result] == ["mom", "boy"]


def test_identify_returns_empty_when_no_face_found():
    assert service(FakeRekognition(faces=[])).identify("photos/none.jpeg") == []


def test_identify_skips_a_crop_rekognition_cannot_use():
    error = ClientError({"Error": {"Code": "InvalidParameterException", "Message": "no face"}}, "SearchFacesByImage")
    client = FakeRekognition(faces=[BOX_LEFT], search_error=error)
    assert service(client).identify("photos/odd.jpeg") == []


def test_identify_passes_other_errors_through():
    error = ClientError({"Error": {"Code": "AccessDeniedException", "Message": "nope"}}, "SearchFacesByImage")
    with pytest.raises(ClientError):
        service(FakeRekognition(faces=[BOX_LEFT], search_error=error)).identify("photos/x.jpeg")


def test_crop_face_cuts_the_box_out_of_the_photo():
    photo = Image.new("RGB", (200, 100))
    cropped = Image.open(io.BytesIO(crop_face(photo, BOX_LEFT["BoundingBox"], margin=0.0)))
    assert cropped.size == (100, 100)


def test_enroll_rejects_photo_with_two_faces():
    result = service(FakeRekognition(faces=[{}, {}])).enroll("boy", "photos/a.jpeg")
    assert result["ok"] is False
    assert "2 faces" in result["reason"]


def test_enroll_rejects_bad_member_id():
    result = service(FakeRekognition(faces=[{}])).enroll("bad id!", "photos/a.jpeg")
    assert result == {"ok": False, "reason": "invalid member id"}


def test_enroll_returns_face_id_on_success():
    client = FakeRekognition(faces=[{}], index=[{"Face": {"FaceId": "abc"}}])
    assert service(client).enroll("mom", "photos/a.jpeg") == {"ok": True, "face_id": "abc"}


def test_find_tool_returns_json_suggestions(monkeypatch):
    client = FakeRekognition(
        faces=[BOX_LEFT],
        search_answers=[[{"Similarity": 98.0, "Face": {"ExternalImageId": "dad"}}]],
    )
    tools.set_service(service(client))
    data = json.loads(tools.suggest_people_in_photo("photos/x.jpeg"))
    assert data == {"suggestions": [{"member_id": "dad", "similarity": 98.0}], "photo": "photos/x.jpeg"}


def test_identify_asks_for_one_match_per_face():
    client = FakeRekognition(faces=[BOX_LEFT], search_answers=[[]])
    service(client).identify("photos/x.jpeg")
    assert client.searches[0]["MaxFaces"] == 1

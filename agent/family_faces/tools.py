"""Tools the Strands agent can call. Each returns a JSON string the model reads."""

import json
import os

import boto3
from strands import tool

from family_faces import config
from family_faces.rekognition import FaceService

_service: FaceService | None = None


def get_service() -> FaceService:
    """Create the Rekognition client once, on first use."""
    global _service
    if _service is None:
        client = boto3.client("rekognition", region_name=config.REGION)
        s3 = boto3.client("s3", region_name=config.REGION)
        _service = FaceService(
            client,
            s3,
            bucket=os.environ["PHOTO_BUCKET"],
            collection_id=config.COLLECTION_ID,
        )
    return _service


def set_service(service: FaceService) -> None:
    """Swap in a service (used by tests)."""
    global _service
    _service = service


@tool
def enroll_member_photo(member_id: str, photo_key: str) -> str:
    """Teach the face model what one family member looks like.

    Call this once for each of the member's enrollment photos. The photo must show
    only that member.

    Args:
        member_id: The family member's id, such as "mom", "dad", "boy" or "girl".
        photo_key: The S3 object key of the photo.
    """
    service = get_service()
    service.ensure_collection()
    return json.dumps(service.enroll(member_id, photo_key))


@tool
def suggest_people_in_photo(photo_key: str) -> str:
    """Suggest which family members appear in a photo. Suggestions need family confirmation.

    Args:
        photo_key: The S3 object key of the photo to check.
    """
    matches = get_service().identify(photo_key)
    return json.dumps({"suggestions": matches, "photo": photo_key})

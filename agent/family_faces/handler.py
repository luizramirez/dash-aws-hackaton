"""Lambda entry point. API Gateway sends every /api request here.

Routes:
  POST /api/uploads    -> presigned S3 upload URL for one photo
  POST /api/teach      -> teach the face model one member (fixed step, no model call)
  POST /api/find       -> suggest who is in a photo (fixed step, no model call)
  POST /api/tags       -> a family member confirms a tag, then a caption is written
  POST /api/assistant  -> open question for the Strands agent
"""

import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone

import boto3

from family_faces import config
from family_faces.rekognition import FaceService, PhotoUnreadable

log = logging.getLogger(__name__)

ALLOWED_TYPES = {"image/jpeg": "jpeg", "image/png": "png"}
UPLOAD_URL_SECONDS = 300
MAX_BODY_CHARS = 4000


class BadRequest(Exception):
    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


def _response(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(body),
    }


def _claims_sub(event: dict) -> str:
    # API Gateway's JWT authorizer has already checked the token; read who it is.
    return event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]


def _read_json(event: dict) -> dict:
    raw = event.get("body") or "{}"
    if len(raw) > MAX_BODY_CHARS:
        raise BadRequest("request is too large")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as err:
        raise BadRequest("request body must be JSON") from err
    if not isinstance(data, dict):
        raise BadRequest("request body must be a JSON object")
    return data


def _s3():
    return boto3.client("s3")


def _table():
    return boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def _photo_key(body: dict) -> str:
    key = body.get("photoKey", "")
    if not isinstance(key, str) or not key.startswith("photos/") or ".." in key:
        raise BadRequest("unknown photo")
    if "META" not in _photo_item(key):
        raise BadRequest("unknown photo")
    return key


def _photo_item(key: str) -> dict:
    """Return the photo's metadata row, or an empty dict when there is none."""
    item = _table().get_item(Key={"pk": f"PHOTO#{key}", "sk": "META"}).get("Item")
    return {"META": item} if item else {}


def _member(body: dict) -> str:
    member_id = body.get("memberId", "")
    if member_id not in config.MEMBERS:
        raise BadRequest("unknown family member")
    return member_id


def _face_service() -> FaceService:
    from family_faces.tools import get_service

    return get_service()


def create_upload(event: dict) -> dict:
    body = _read_json(event)
    content_type = body.get("contentType", "")
    if content_type not in ALLOWED_TYPES:
        raise BadRequest("only JPEG or PNG photos")

    bucket = os.environ["PHOTO_BUCKET"]
    key = f"photos/{uuid.uuid4().hex}.{ALLOWED_TYPES[content_type]}"
    url = _s3().generate_presigned_url(
        "put_object",
        Params={"Bucket": bucket, "Key": key, "ContentType": content_type},
        ExpiresIn=UPLOAD_URL_SECONDS,
    )
    _table().put_item(
        Item={
            "pk": f"PHOTO#{key}",
            "sk": "META",
            "uploadedBy": _claims_sub(event),
            "createdAt": int(time.time()),
        }
    )
    return _response(200, {"key": key, "url": url, "contentType": content_type})


def teach(event: dict) -> dict:
    body = _read_json(event)
    member_id = _member(body)
    photo_key = _photo_key(body)

    service = _face_service()
    service.ensure_collection()
    result = service.enroll(member_id, photo_key)
    return _response(200, result)


def find(event: dict) -> dict:
    photo_key = _photo_key(_read_json(event))
    try:
        suggestions = _face_service().identify(photo_key)
    except PhotoUnreadable:
        return _response(422, {"error": "this photo could not be read; try a JPEG or PNG"})
    return _response(200, {"suggestions": suggestions, "photo": photo_key})


def record_tag(event: dict) -> dict:
    body = _read_json(event)
    member_id = _member(body)
    photo_key = _photo_key(body)

    _table().put_item(
        Item={
            "pk": f"PHOTO#{photo_key}",
            "sk": f"TAG#{member_id}",
            "memberId": member_id,
            "confirmedBy": _claims_sub(event),
            "confirmedAt": int(time.time()),
        }
    )
    learned = learn_from_tag(photo_key, member_id)
    caption = write_caption(photo_key, member_id)
    return _response(200, {"ok": True, "caption": caption, "learned": learned})


def learn_from_tag(photo_key: str, member_id: str) -> bool:
    """Add a confirmed photo to the face model. A failure here does not fail the tag.

    enroll() refuses photos with more than one face, so only single-person photos teach.
    """
    try:
        service = _face_service()
        service.ensure_collection()
        return bool(service.enroll(member_id, photo_key).get("ok"))
    except Exception:
        log.exception("learning from tag failed for %s", photo_key)
        return False


def season_for(when: datetime) -> str | None:
    """Name the holiday season a date falls in, or None for an ordinary month."""
    return config.SEASONS.get(when.month)


def write_caption(photo_key: str, member_id: str) -> str | None:
    """Ask the Strands agent for one short caption and save it on the photo.

    A caption is extra, so a failure here does not fail the tag.
    """
    try:
        from family_faces.agent import build_caption_agent

        created = int(_photo_item(photo_key)["META"].get("createdAt", time.time()))
        when = datetime.fromtimestamp(created, tz=timezone.utc)
        season = season_for(when)
        facts = [f"Member: {member_id.capitalize()}."]
        if season:
            facts.append(f"Season: {season}.")
        facts.append(f"Photo date: {when.date().isoformat()}.")
        agent = build_caption_agent()
        reply = str(agent(" ".join(facts) + " Write the caption.")).strip()
        _table().update_item(
            Key={"pk": f"PHOTO#{photo_key}", "sk": "META"},
            UpdateExpression="SET caption = :c",
            ExpressionAttributeValues={":c": reply[:300]},
        )
        return reply[:300]
    except Exception:
        log.exception("caption failed for %s", photo_key)
        return None


def ask_assistant(event: dict) -> dict:
    # Imported here so the fixed-step routes above don't load the agent library.
    from family_faces.agent import build_agent

    message = (_read_json(event).get("message") or "").strip()
    if not message or len(message) > 2000:
        raise BadRequest("send a message of 1 to 2000 characters")

    # A new agent per request, so one family member's chat never leaks into another's.
    agent = build_agent()
    return _response(200, {"reply": str(agent(message))})


ROUTES = {
    ("POST", "/api/uploads"): create_upload,
    ("POST", "/api/teach"): teach,
    ("POST", "/api/find"): find,
    ("POST", "/api/tags"): record_tag,
    ("POST", "/api/assistant"): ask_assistant,
}


def lambda_handler(event, context):
    method = event["requestContext"]["http"]["method"]
    path = event["requestContext"]["http"]["path"]
    route = ROUTES.get((method, path))
    if route is None:
        return _response(404, {"error": "not found"})
    try:
        return route(event)
    except BadRequest as err:
        return _response(400, {"error": err.message})

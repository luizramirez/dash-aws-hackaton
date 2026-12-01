"""Face enrollment and lookup with Amazon Rekognition.

Rekognition keeps a "collection": a private list of face records in this AWS account.
Enrolling a member adds their face to the collection with the member id attached.
Looking up a photo finds every face in it, searches each face on its own, and keeps
the best match per member.
"""

import io
import re

from botocore.exceptions import ClientError
from PIL import Image, ImageOps

DEFAULT_COLLECTION_ID = "family-photos-faces"
# Rekognition similarity is 0-100. Below this, a match is ignored.
DEFAULT_THRESHOLD = 90.0
# Cap how many faces one photo can search. Each face is one paid search.
MAX_FACES_PER_PHOTO = 10
# Extra space around each face crop, so Rekognition sees hair and chin.
CROP_MARGIN = 0.2
# ExternalImageId is the member id. Rekognition only accepts these characters.
_SAFE_MEMBER_ID = re.compile(r"^[0-9a-zA-Z_.\-]{1,255}$")


class PhotoUnreadable(Exception):
    """The photo is not a valid image Rekognition or Pillow can read."""


class FaceService:
    def __init__(self, client, s3_client, bucket: str, collection_id: str = DEFAULT_COLLECTION_ID):
        self.client = client
        self.s3 = s3_client
        self.bucket = bucket
        self.collection_id = collection_id

    def ensure_collection(self) -> None:
        try:
            self.client.create_collection(CollectionId=self.collection_id)
        except ClientError as err:
            if err.response["Error"]["Code"] != "ResourceAlreadyExistsException":
                raise

    def _s3_image(self, key: str) -> dict:
        return {"S3Object": {"Bucket": self.bucket, "Name": key}}

    def enroll(self, member_id: str, photo_key: str) -> dict:
        """Add one photo of a member to the collection.

        The photo must show exactly one face. Otherwise the wrong person could be learned.
        """
        if not _SAFE_MEMBER_ID.match(member_id):
            return {"ok": False, "reason": "invalid member id"}

        faces = self.client.detect_faces(Image=self._s3_image(photo_key))["FaceDetails"]
        if len(faces) == 0:
            return {"ok": False, "reason": "no face found"}
        if len(faces) > 1:
            return {"ok": False, "reason": f"{len(faces)} faces found; use a photo of only this member"}

        result = self.client.index_faces(
            CollectionId=self.collection_id,
            Image=self._s3_image(photo_key),
            ExternalImageId=member_id,
            MaxFaces=1,
            QualityFilter="AUTO",
        )
        indexed = result.get("FaceRecords", [])
        if not indexed:
            return {"ok": False, "reason": "face too unclear to learn"}
        return {"ok": True, "face_id": indexed[0]["Face"]["FaceId"]}

    def identify(self, photo_key: str, threshold: float = DEFAULT_THRESHOLD) -> list[dict]:
        """Return the members who appear in a photo, best match first.

        Finds each face, crops it out, and searches the crop. Group photos therefore
        check everyone, not just the largest face.
        """
        faces = self.client.detect_faces(Image=self._s3_image(photo_key))["FaceDetails"]
        if not faces:
            return []

        photo = self._load(photo_key)
        all_matches: list[dict] = []
        for face in faces[:MAX_FACES_PER_PHOTO]:
            crop = crop_face(photo, face["BoundingBox"])
            try:
                response = self.client.search_faces_by_image(
                    CollectionId=self.collection_id,
                    Image={"Bytes": crop},
                    FaceMatchThreshold=threshold,
                    # One face is one person: keep only its single closest match.
                    MaxFaces=1,
                )
            except ClientError as err:
                # Rekognition cannot find a usable face in this crop. Skip it.
                if err.response["Error"]["Code"] == "InvalidParameterException":
                    continue
                raise
            all_matches.extend(response.get("FaceMatches", []))
        return best_matches(all_matches, threshold)

    def _load(self, photo_key: str) -> Image.Image:
        body = self.s3.get_object(Bucket=self.bucket, Key=photo_key)["Body"].read()
        try:
            image = Image.open(io.BytesIO(body))
            # Phone photos store rotation in metadata. Apply it so crops match what people see.
            return ImageOps.exif_transpose(image).convert("RGB")
        except Exception as err:
            raise PhotoUnreadable(f"could not read {photo_key}") from err


def crop_face(photo: Image.Image, box: dict, margin: float = CROP_MARGIN) -> bytes:
    """Cut one face out of a photo and return it as JPEG bytes.

    Rekognition gives face boxes as fractions of the photo size, from 0 to 1.
    """
    width, height = photo.size
    pad_x = box["Width"] * margin
    pad_y = box["Height"] * margin
    left = max(0.0, box["Left"] - pad_x)
    top = max(0.0, box["Top"] - pad_y)
    right = min(1.0, box["Left"] + box["Width"] + pad_x)
    bottom = min(1.0, box["Top"] + box["Height"] + pad_y)

    region = photo.crop((int(left * width), int(top * height), int(right * width), int(bottom * height)))
    out = io.BytesIO()
    region.save(out, format="JPEG", quality=90)
    return out.getvalue()


def best_matches(face_matches: list[dict], threshold: float = DEFAULT_THRESHOLD) -> list[dict]:
    """Keep one entry per member, above the threshold, highest similarity first."""
    best: dict[str, float] = {}
    for match in face_matches:
        member_id = match.get("Face", {}).get("ExternalImageId")
        similarity = match.get("Similarity", 0.0)
        if not member_id or similarity < threshold:
            continue
        best[member_id] = max(best.get(member_id, 0.0), similarity)
    ranked = sorted(best.items(), key=lambda item: item[1], reverse=True)
    return [{"member_id": member_id, "similarity": round(score, 1)} for member_id, score in ranked]

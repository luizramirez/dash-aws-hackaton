"""Settings that change per family or per deployment. Read from environment variables.

Each default matches the value this project was first built with, so local runs work
without setting anything.
"""

import os

COLLECTION_ID = os.environ.get("FACE_COLLECTION_ID", "family-photos-faces")
MEMBERS = tuple(m.strip() for m in os.environ.get("FAMILY_MEMBERS", "boy,girl,mom,dad").split(",") if m.strip())
MODEL_ID = os.environ.get("MODEL_ID", "us.anthropic.claude-sonnet-5")
REGION = os.environ.get("AWS_REGION", "us-east-1")

# Holiday seasons named in captions, by calendar month. Other months get no season.
SEASONS = {11: "Thanksgiving season", 12: "Christmas season", 1: "New Year"}

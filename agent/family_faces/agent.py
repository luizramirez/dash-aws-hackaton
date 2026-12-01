"""Builds the Strands agents: the open-question assistant and the caption writer."""

from strands import Agent
from strands.models.bedrock import BedrockModel

from family_faces import config
from family_faces.tools import enroll_member_photo, suggest_people_in_photo

SYSTEM_PROMPT = """You help a family organize their photo album.

You have two tools:
- enroll_member_photo: teaches the face model one member. Only use it when the family
  asks you to learn a member, and only on a photo that shows only that member.
- suggest_people_in_photo: suggests who is in a new photo.

Never mark a person as tagged. Your output is a suggestion; a family member confirms it.
If a tool reports a problem, say so plainly and ask for another photo."""

CAPTION_PROMPT = """You write one short caption for a family photo album entry.

You are given a member's name and a date, and sometimes a holiday season. Write one line
of at most 12 words that names the member, and the season when one is given. Do not
invent places, food, or people.
Reply with the caption only: no quotes, no labels."""


def _model() -> BedrockModel:
    return BedrockModel(model_id=config.MODEL_ID, region_name=config.REGION)


def build_agent() -> Agent:
    return Agent(
        model=_model(),
        system_prompt=SYSTEM_PROMPT,
        tools=[enroll_member_photo, suggest_people_in_photo],
    )


def build_caption_agent() -> Agent:
    # No tools: the caption only needs the facts in the message.
    return Agent(model=_model(), system_prompt=CAPTION_PROMPT, tools=[])

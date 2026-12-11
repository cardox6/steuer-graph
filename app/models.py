"""What the API accepts and answers.

The response models are the contract with the voice agent: exactly the fields
Lena may read. FastAPI filters every answer through them, so a private field
(an id kept for the stage's event feed) can never reach her.
"""

from typing import Annotated

from fastapi import Path
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

from app.feed import valid_call_id


def _call_id(value: str) -> str:
    if not valid_call_id(value):
        raise ValueError("bad call id: letters, digits, _ and - only, at most 80, no Windows device name")
    return value

# ---------------------------------------------------------------- inputs

MandantName = Annotated[
    str,
    Path(min_length=2, max_length=100, description="Client id (M002) or the name as heard, umlauts optional."),
]
ParagraphNr = Annotated[
    str,
    Path(max_length=12, description='EStG paragraph, e.g. "9", "35a" or "§ 35a".'),
]
CallId = Annotated[str, Path(description="A call id as the agent made it."), AfterValidator(_call_id)]


class InteractionIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    mandant: str = Field(min_length=2, max_length=100)
    zusammenfassung: str = Field(min_length=1, max_length=2000)


class EventIn(BaseModel):
    """One event from the agent. Event-specific fields pass through to the feed."""

    model_config = ConfigDict(extra="allow")
    call: Annotated[str, AfterValidator(_call_id)]
    type: Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,40}$")]
    ts: float
    src: Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,20}$")] = "agent"


# ---------------------------------------------------------------- answers


class Beleg(BaseModel):
    art: str | None = None
    status: str | None = None


class Frist(BaseModel):
    art: str | None = None
    datum: str | None = None


class Fall(BaseModel):
    fall: str
    art: str | None = None
    status: str | None = None
    belege: list[Beleg] = []
    fristen: list[Frist] = []
    paragraphen: list[str] = []


class Anruf(BaseModel):
    datum: str | None = None
    zusammenfassung: str | None = None


class StatusOut(BaseModel):
    mandant_id: str
    name: str
    typ: str | None = None
    faelle: list[Fall] = []
    letzte_anrufe: list[Anruf] = []


class OffenerPunkt(BaseModel):
    name: str
    fall: str
    fall_art: str | None = None
    fehlende_belege: list[str] = []
    fristen: list[Frist] = []


class MissingOut(BaseModel):
    mandant: str
    offene_punkte: list[OffenerPunkt]


class BetroffenerFall(BaseModel):
    fall: str
    art: str | None = None
    mandant: str | None = None


class WhyOut(BaseModel):
    paragraph: str
    titel: str | None = None
    thema: str | None = None
    verweist_auf: list[str] = []
    verwiesen_von: list[str] = []
    betroffene_faelle: list[BetroffenerFall] = []


class InteractionOut(BaseModel):
    mandant_id: str
    interaction_id: str
    datum: str


class Health(BaseModel):
    status: str
    database: str

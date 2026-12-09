"""Pydantic request/response models (shown in /docs)."""

from pydantic import BaseModel, Field


class ConfirmedLine(BaseModel):
    raw_text: str = Field(max_length=300, examples=["Tab. Augmentin 625 1-0-1 x 5 days"])
    model_guess: str = Field(default="", max_length=200)
    medicine: str = Field(min_length=2, max_length=200, examples=["Augmentin Duo"])
    strength: str | None = Field(default=None, max_length=40, examples=["625"])
    form: str | None = Field(default=None, max_length=40)
    morning: float = Field(default=0, ge=0, le=10)
    afternoon: float = Field(default=0, ge=0, le=10)
    night: float = Field(default=0, ge=0, le=10)
    duration_days: int | None = Field(default=None, ge=1, le=365)
    instructions: str | None = Field(default=None, max_length=200)
    confidence: float = Field(default=1.0, ge=0, le=1)


class ConfirmRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64, description="Any stable id for this visitor")
    doctor: str | None = Field(default=None, max_length=200)
    date: str | None = Field(default=None, max_length=40)
    lines: list[ConfirmedLine] = Field(min_length=1, max_length=30)


class DoseRequest(BaseModel):
    text: str = Field(max_length=200, examples=["1-0-1 x 5 days after food", "TDS", "SOS"])


class AskDocsRequest(BaseModel):
    session_id: str = Field(min_length=8, max_length=64)
    question: str = Field(min_length=4, max_length=400)

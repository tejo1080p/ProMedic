"""SQLAlchemy 2.0 models. No photos are ever stored; only confirmed text records and corrections."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

JsonType = JSON().with_variant(JSONB(), "postgresql")


class Base(DeclarativeBase):
    pass


class Medicine(Base):
    """Indian medicine brands (Kaggle A-Z Medicine Dataset of India), cleaned."""

    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    brand: Mapped[str] = mapped_column(String(120), index=True)  # name without strength/form words
    norm: Mapped[str] = mapped_column(String(200), index=True)  # lowercase, letters and digits only
    manufacturer: Mapped[str | None] = mapped_column(String(160))
    form: Mapped[str | None] = mapped_column(String(40))  # tablet, capsule, syrup, injection...
    composition: Mapped[str | None] = mapped_column(String(300))
    strengths: Mapped[str | None] = mapped_column(String(120))  # e.g. "500mg|650mg"
    pack: Mapped[str | None] = mapped_column(String(120))
    price_inr: Mapped[float | None] = mapped_column(Float)


class Prescription(Base):
    __tablename__ = "prescriptions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    doctor: Mapped[str | None] = mapped_column(String(200))
    rx_date: Mapped[str | None] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(20), default="upload")  # upload | sample
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    lines: Mapped[list["PrescriptionLine"]] = relationship(back_populates="prescription", cascade="all, delete-orphan")


class PrescriptionLine(Base):
    __tablename__ = "prescription_lines"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    prescription_id: Mapped[str] = mapped_column(ForeignKey("prescriptions.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    raw_text: Mapped[str] = mapped_column(String(300))
    medicine: Mapped[str] = mapped_column(String(200))
    strength: Mapped[str | None] = mapped_column(String(40))
    form: Mapped[str | None] = mapped_column(String(40))
    morning: Mapped[float] = mapped_column(Float, default=0)
    afternoon: Mapped[float] = mapped_column(Float, default=0)
    night: Mapped[float] = mapped_column(Float, default=0)
    duration_days: Mapped[int | None] = mapped_column(Integer)
    instructions: Mapped[str | None] = mapped_column(String(200))
    confidence: Mapped[float] = mapped_column(Float)
    was_corrected: Mapped[bool] = mapped_column(Boolean, default=False)
    prescription: Mapped[Prescription] = relationship(back_populates="lines")


class Correction(Base):
    """What the model read vs what the human confirmed. Becomes future test data. Text only."""

    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    raw_text: Mapped[str] = mapped_column(String(300))
    model_guess: Mapped[str] = mapped_column(String(200))
    confirmed: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class LlmCache(Base):
    __tablename__ = "llm_cache"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(80))
    response: Mapped[dict] = mapped_column(JsonType)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


Index("ix_lines_medicine", PrescriptionLine.medicine)

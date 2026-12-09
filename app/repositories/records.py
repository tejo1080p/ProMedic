"""Save confirmed prescriptions and corrections. Photos are never stored."""

from sqlalchemy import func, select

from app.core.db import session_scope
from app.models import Correction, Prescription, PrescriptionLine


def save_confirmed(session_id: str, header: dict, lines: list[dict], source: str = "upload") -> str:
    with session_scope() as s:
        rx = Prescription(
            session_id=session_id,
            doctor=(header.get("doctor") or None),
            rx_date=(header.get("date") or None),
            source=source,
        )
        for pos, ln in enumerate(lines):
            corrected = ln["model_guess"].strip().lower() != ln["medicine"].strip().lower()
            rx.lines.append(
                PrescriptionLine(
                    position=pos,
                    raw_text=ln["raw_text"][:300],
                    medicine=ln["medicine"][:200],
                    strength=ln.get("strength") or None,
                    form=ln.get("form") or None,
                    morning=ln["morning"],
                    afternoon=ln["afternoon"],
                    night=ln["night"],
                    duration_days=ln.get("duration_days"),
                    instructions=(ln.get("instructions") or None),
                    confidence=ln["confidence"],
                    was_corrected=corrected,
                )
            )
            if corrected and ln["model_guess"]:
                s.add(
                    Correction(
                        raw_text=ln["raw_text"][:300],
                        model_guess=ln["model_guess"][:200],
                        confirmed=ln["medicine"][:200],
                    )
                )
        s.add(rx)
        s.flush()
        return rx.id


def list_for_session(session_id: str, limit: int = 20) -> list[dict]:
    with session_scope() as s:
        rows = s.scalars(
            select(Prescription)
            .where(Prescription.session_id == session_id)
            .order_by(Prescription.created_at.desc())
            .limit(limit)
        ).all()
        return [
            {
                "id": r.id,
                "doctor": r.doctor,
                "date": r.rx_date,
                "created_at": r.created_at.isoformat(),
                "lines": [
                    {
                        "medicine": ln.medicine,
                        "strength": ln.strength,
                        "morning": ln.morning,
                        "afternoon": ln.afternoon,
                        "night": ln.night,
                        "duration_days": ln.duration_days,
                        "instructions": ln.instructions,
                    }
                    for ln in sorted(r.lines, key=lambda x: x.position)
                ],
            }
            for r in rows
        ]


def corrections_count() -> int:
    with session_scope() as s:
        return s.scalar(select(func.count()).select_from(Correction)) or 0

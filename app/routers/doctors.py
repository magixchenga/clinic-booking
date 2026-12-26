from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.deps import current_doctor
from app.models import Doctor
from app.services import booking

router = APIRouter(prefix="/doctors", tags=["doctors"])


@router.get("", response_model=list[schemas.DoctorOut])
def list_doctors(db: Session = Depends(get_db)):
    return list(db.scalars(select(Doctor).order_by(Doctor.id)))


@router.get("/me/appointments", response_model=list[schemas.DoctorAppointmentOut])
def my_appointments(
    scope: Literal["upcoming", "earlier"] = "upcoming",
    doctor: Doctor = Depends(current_doctor),
    db: Session = Depends(get_db),
):
    """A doctor's own schedule, with patient name and phone. Scoped to the token's doctor, never a path id."""
    return booking.doctor_appointments(db, doctor.id, scope)


@router.get("/{doctor_id}/availability", response_model=schemas.AvailabilityOut)
def availability(doctor_id: schemas.PathId, date: date, db: Session = Depends(get_db)):
    slots = booking.get_availability(db, doctor_id, date)
    return {
        "doctor_id": doctor_id,
        "date": date.isoformat(),
        "slots": [{"start_time": s, "end_time": e} for s, e in slots],
    }

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.deps import optional_patient
from app.errors import Forbidden
from app.models import Appointment, Patient
from app.services import booking

router = APIRouter(prefix="/appointments", tags=["appointments"])


def _owns(db: Session, appointment_id: int, patient: Patient | None) -> None:
    """If the caller is signed in they may only touch their own appointments. Anonymous = original open API."""
    if patient is None:
        return
    appt = db.get(Appointment, appointment_id)
    if appt and appt.patient_id != patient.id:
        raise Forbidden("This appointment belongs to another patient.")


@router.post("", response_model=schemas.AppointmentOut, status_code=201)
def create(body: schemas.AppointmentCreate, db: Session = Depends(get_db), patient: Patient | None = Depends(optional_patient)):
    if patient and body.patient_id != patient.id:
        raise Forbidden("You can only book appointments for yourself.")
    return booking.book(db, body.doctor_id, body.patient_id, body.start_time)


@router.patch("/{appointment_id}/cancel", response_model=schemas.AppointmentOut)
def cancel(appointment_id: int, body: schemas.CancelRequest, db: Session = Depends(get_db), patient: Patient | None = Depends(optional_patient)):
    _owns(db, appointment_id, patient)
    return booking.cancel(db, appointment_id, body.reason)


@router.patch("/{appointment_id}/reschedule", response_model=schemas.AppointmentOut)
def reschedule(appointment_id: int, body: schemas.RescheduleRequest, db: Session = Depends(get_db), patient: Patient | None = Depends(optional_patient)):
    _owns(db, appointment_id, patient)
    return booking.reschedule(db, appointment_id, body.start_time, body.doctor_id)

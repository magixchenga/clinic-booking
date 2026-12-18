from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.services import booking

router = APIRouter(prefix="/appointments", tags=["appointments"])


@router.post("", response_model=schemas.AppointmentOut, status_code=201)
def create(body: schemas.AppointmentCreate, db: Session = Depends(get_db)):
    return booking.book(db, body.doctor_id, body.patient_id, body.start_time)


@router.patch("/{appointment_id}/cancel", response_model=schemas.AppointmentOut)
def cancel(appointment_id: int, body: schemas.CancelRequest, db: Session = Depends(get_db)):
    return booking.cancel(db, appointment_id, body.reason)


@router.patch("/{appointment_id}/reschedule", response_model=schemas.AppointmentOut)
def reschedule(appointment_id: int, body: schemas.RescheduleRequest, db: Session = Depends(get_db)):
    return booking.reschedule(db, appointment_id, body.start_time, body.doctor_id)

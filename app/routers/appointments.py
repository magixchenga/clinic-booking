from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.deps import Principal, current_user
from app.errors import Forbidden, NotFound
from app.models import Appointment
from app.services import booking

router = APIRouter(prefix="/appointments", tags=["appointments"])


def _authorize(db: Session, appointment_id: int, user: Principal, *, doctor_may: bool) -> None:
    """Object-level access control. Anyone who isn't a party to the appointment gets the same 404 as a
    non-existent id, so IDs can't be probed (no IDOR, no enumeration)."""
    appt = db.get(Appointment, appointment_id)
    if appt:
        if user.role == "patient" and appt.patient_id == user.patient.id:
            return
        if user.role == "doctor" and appt.doctor_id == user.doctor.id:
            if doctor_may:
                return
            raise Forbidden("Doctors can't reschedule patient appointments. Cancel it instead.", "doctor_cannot_reschedule")
    raise NotFound(f"Appointment {appointment_id} not found", "appointment_not_found")


@router.post("", response_model=schemas.AppointmentOut, status_code=201)
def create(body: schemas.AppointmentCreate, db: Session = Depends(get_db), user: Principal = Depends(current_user)):
    if user.role != "patient":
        raise Forbidden("Only patients can book appointments.", "patient_only")
    if body.patient_id is not None and body.patient_id != user.patient.id:
        raise Forbidden("You can only book appointments for yourself.", "not_your_account")
    return booking.book(db, body.doctor_id, user.patient.id, body.start_time)


@router.patch("/{appointment_id}/cancel", response_model=schemas.AppointmentOut)
def cancel(appointment_id: schemas.PathId, body: schemas.CancelRequest, db: Session = Depends(get_db), user: Principal = Depends(current_user)):
    _authorize(db, appointment_id, user, doctor_may=True)
    return booking.cancel(db, appointment_id, body.reason)


@router.patch("/{appointment_id}/reschedule", response_model=schemas.AppointmentOut)
def reschedule(appointment_id: schemas.PathId, body: schemas.RescheduleRequest, db: Session = Depends(get_db), user: Principal = Depends(current_user)):
    _authorize(db, appointment_id, user, doctor_may=False)
    return booking.reschedule(db, appointment_id, body.start_time, body.doctor_id)

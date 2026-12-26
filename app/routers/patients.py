from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.deps import current_patient
from app.errors import NotFound
from app.models import Patient
from app.services import booking

router = APIRouter(prefix="/patients", tags=["patients"])


@router.get("/{patient_id}/appointments", response_model=list[schemas.AppointmentOut])
def upcoming(patient_id: schemas.PathId, db: Session = Depends(get_db), me: Patient = Depends(current_patient)):
    # Someone else's id looks exactly like a missing one.
    if patient_id != me.id:
        raise NotFound(f"Patient {patient_id} not found", "patient_not_found")
    return booking.upcoming_for_patient(db, patient_id)

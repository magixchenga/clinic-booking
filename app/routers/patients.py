from fastapi import APIRouter, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.deps import optional_patient
from app.errors import Forbidden, NotFound, SlotTaken
from app.models import Patient
from app.services import booking

router = APIRouter(prefix="/patients", tags=["patients"])


@router.post("", response_model=schemas.PatientOut, status_code=201)
def create_patient(body: schemas.PatientCreate, db: Session = Depends(get_db)):
    data = body.model_dump()
    if data.get("email"):
        data["email"] = data["email"].strip().lower()
    patient = Patient(**data)
    db.add(patient)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise SlotTaken("A patient with this email already exists.", "email_taken")
    return patient


@router.get("/{patient_id}", response_model=schemas.PatientOut)
def get_patient(patient_id: int, db: Session = Depends(get_db)):
    patient = db.get(Patient, patient_id)
    if not patient:
        raise NotFound(f"Patient {patient_id} not found", "patient_not_found")
    return patient


@router.get("/{patient_id}/appointments", response_model=list[schemas.AppointmentOut])
def upcoming(patient_id: int, db: Session = Depends(get_db), me: Patient | None = Depends(optional_patient)):
    if me and me.id != patient_id:
        raise Forbidden("You can only view your own appointments.")
    return booking.upcoming_for_patient(db, patient_id)

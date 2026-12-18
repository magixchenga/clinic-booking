from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.errors import NotFound
from app.models import Patient
from app.services import booking

router = APIRouter(prefix="/patients", tags=["patients"])


@router.post("", response_model=schemas.PatientOut, status_code=201)
def create_patient(body: schemas.PatientCreate, db: Session = Depends(get_db)):
    patient = Patient(**body.model_dump())
    db.add(patient)
    db.commit()
    return patient


@router.get("/{patient_id}", response_model=schemas.PatientOut)
def get_patient(patient_id: int, db: Session = Depends(get_db)):
    patient = db.get(Patient, patient_id)
    if not patient:
        raise NotFound(f"Patient {patient_id} not found", "patient_not_found")
    return patient


@router.get("/{patient_id}/appointments", response_model=list[schemas.AppointmentOut])
def upcoming(patient_id: int, db: Session = Depends(get_db)):
    return booking.upcoming_for_patient(db, patient_id)

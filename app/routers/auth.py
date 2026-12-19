from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.deps import required_patient
from app.errors import SlotTaken, Unauthorized
from app.models import Patient
from app.security import hash_password, make_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


class EmailTaken(SlotTaken):
    code = "email_taken"


@router.post("/register", response_model=schemas.AuthOut, status_code=201)
def register(body: schemas.RegisterRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if db.scalar(select(Patient.id).where(func.lower(Patient.email) == email)):
        raise EmailTaken("An account with this email already exists.")
    patient = Patient(name=body.name.strip(), phone=body.phone.strip(), email=email, password_hash=hash_password(body.password))
    db.add(patient)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise EmailTaken("An account with this email already exists.")
    return {"token": make_token(patient.id), "patient": patient}


@router.post("/login", response_model=schemas.AuthOut)
def login(body: schemas.LoginRequest, db: Session = Depends(get_db)):
    patient = db.scalar(select(Patient).where(func.lower(Patient.email) == body.email.strip().lower()))
    if not patient or not verify_password(body.password, patient.password_hash):
        raise Unauthorized("Incorrect email or password.", "bad_credentials")  # same message either way
    return {"token": make_token(patient.id), "patient": patient}


@router.get("/me", response_model=schemas.PatientOut)
def me(patient: Patient = Depends(required_patient)):
    return patient

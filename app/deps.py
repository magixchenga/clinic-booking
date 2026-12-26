from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import Forbidden, Unauthorized
from app.models import Doctor, Patient
from app.security import read_token

bearer = HTTPBearer(auto_error=False, description="Token from POST /auth/login")


@dataclass
class Principal:
    role: str  # "patient" | "doctor"
    patient: Patient | None = None
    doctor: Doctor | None = None


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Principal:
    if not creds:
        raise Unauthorized("Sign in required.", "login_required")
    parsed = read_token(creds.credentials)
    if parsed:
        sub, role = parsed
        if role == "patient" and (p := db.get(Patient, sub)):
            return Principal("patient", patient=p)
        if role == "doctor" and (d := db.get(Doctor, sub)):
            return Principal("doctor", doctor=d)
    raise Unauthorized("Invalid or expired token. Please sign in again.", "invalid_token")


def current_patient(user: Principal = Depends(current_user)) -> Patient:
    if user.role != "patient":
        raise Forbidden("A patient account is required for this action.", "patient_only")
    return user.patient


def current_doctor(user: Principal = Depends(current_user)) -> Doctor:
    if user.role != "doctor":
        raise Forbidden("A doctor account is required for this action.", "doctor_only")
    return user.doctor

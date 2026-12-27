from dataclasses import dataclass

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app import demo
from app.db import get_db
from app.errors import Forbidden, Unauthorized
from app.models import Doctor, Patient
from app.security import read_token

bearer = HTTPBearer(auto_error=False, description="Token from POST /auth/login (or the reviewer demo token)")


@dataclass
class Principal:
    role: str  # "patient" | "doctor" | "demo" (the demo token = Demo Patient + Dr. Demo, nothing else)
    patient: Patient | None = None
    doctor: Doctor | None = None


def current_user(creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Principal:
    if not creds:
        raise Unauthorized("Sign in required.", "login_required")
    if demo.is_demo_token(creds.credentials):
        accounts = demo.demo_accounts(db)
        if accounts:
            return Principal("demo", patient=accounts[0], doctor=accounts[1])
    parsed = read_token(creds.credentials)
    if parsed:
        sub, role = parsed
        if role == "patient" and (p := db.get(Patient, sub)):
            return Principal("patient", patient=p)
        if role == "doctor" and (d := db.get(Doctor, sub)):
            return Principal("doctor", doctor=d)
    raise Unauthorized("Invalid or expired token. Please sign in again.", "invalid_token")


def current_patient(user: Principal = Depends(current_user)) -> Patient:
    if user.patient is None:
        raise Forbidden("A patient account is required for this action.", "patient_only")
    return user.patient


def current_doctor(user: Principal = Depends(current_user)) -> Doctor:
    if user.doctor is None:
        raise Forbidden("A doctor account is required for this action.", "doctor_only")
    return user.doctor

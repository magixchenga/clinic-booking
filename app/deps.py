from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import Unauthorized
from app.models import Patient
from app.security import read_token


def optional_patient(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> Patient | None:
    """Auth is additive: no header = anonymous (the original open API). A header, if sent, must be valid."""
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    pid = read_token(token) if scheme.lower() == "bearer" else None
    patient = db.get(Patient, pid) if pid else None
    if not patient:
        raise Unauthorized("Invalid or expired token. Please sign in again.", "invalid_token")
    return patient


def required_patient(patient: Patient | None = Depends(optional_patient)) -> Patient:
    if not patient:
        raise Unauthorized("Sign in required.", "login_required")
    return patient

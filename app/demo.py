"""Optional single demo credential for reviewers (enabled only when DEMO_TOKEN is set on the server).

One bearer string authenticates as TWO fake accounts - "Demo Patient" and "Dr. Demo" - so a reviewer can book as
a patient and see it on the doctor's schedule. It is NOT an admin key: it can only act as those two accounts, the
normal ownership checks still apply, and the accounts have no password (they can't be logged into or claimed).
Remove the DEMO_TOKEN variable and it stops working immediately.
"""
import hmac
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Doctor, Patient
from app.seed import add_default_hours

DEMO_PATIENT_EMAIL = "demo.patient@clinic.invalid"
DEMO_DOCTOR_EMAIL = "demo.doctor@clinic.invalid"
LOCKED = "!demo-account-no-password"  # not a valid hash: password login impossible, profile can't be claimed
MIN_LEN = 24  # weak tokens are ignored


def configured_token() -> str | None:
    token = os.getenv("DEMO_TOKEN", "").strip()
    return token if len(token) >= MIN_LEN else None


def is_demo_token(candidate: str) -> bool:
    token = configured_token()
    return bool(token) and hmac.compare_digest(candidate.encode(), token.encode())


def ensure_demo_accounts(db: Session) -> None:
    if not configured_token():
        return
    if not db.scalar(select(Patient.id).where(Patient.email == DEMO_PATIENT_EMAIL)):
        db.add(Patient(name="Demo Patient", phone="0700000000", email=DEMO_PATIENT_EMAIL, password_hash=LOCKED))
    if not db.scalar(select(Doctor.id).where(Doctor.email == DEMO_DOCTOR_EMAIL)):
        doctor = Doctor(name="Dr. Demo", specialty="Demonstration", email=DEMO_DOCTOR_EMAIL, password_hash=LOCKED)
        add_default_hours(doctor)
        db.add(doctor)
    db.commit()


def demo_accounts(db: Session) -> tuple[Patient, Doctor] | None:
    patient = db.scalar(select(Patient).where(Patient.email == DEMO_PATIENT_EMAIL))
    doctor = db.scalar(select(Doctor).where(Doctor.email == DEMO_DOCTOR_EMAIL))
    return (patient, doctor) if patient and doctor else None

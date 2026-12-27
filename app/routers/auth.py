import hmac
import os
import re

from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import schemas
from app.db import get_db
from app.deps import Principal, current_user
from app.errors import Conflict, Forbidden, NotFound, TooManyRequests, Unauthorized
from app.models import Doctor, Patient
from app.ratelimit import client_ip, limiter
from app.seed import add_default_hours
from app.security import DUMMY_HASH, hash_password, make_token, verify_password

LOCKOUT_FAILS, LOCKOUT_WINDOW = 5, 15 * 60


def ip_limit(request: Request) -> None:
    if not limiter.allow(f"ip:{client_ip(request)}", 30, 60):
        raise TooManyRequests("Too many requests. Please slow down.", 60)


router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(ip_limit)])


class EmailTaken(Conflict):
    code = "email_taken"


class DoctorClaimed(Conflict):
    code = "doctor_claimed"


def _email_in_use(db: Session, email: str) -> bool:
    return bool(
        db.scalar(select(Patient.id).where(func.lower(Patient.email) == email))
        or db.scalar(select(Doctor.id).where(func.lower(Doctor.email) == email))
    )


def _doctor_name(raw: str) -> str:
    name = " ".join(raw.split())
    return name if re.match(r"(?i)^dr\.?\s", name) else f"Dr. {name}"


def _user_out(role: str, obj) -> dict:
    out = {"role": role, "id": obj.id, "name": obj.name, "email": obj.email}
    if role == "patient":
        out["phone"] = obj.phone
    else:
        out["specialty"] = obj.specialty
    return out


@router.post("/register", response_model=schemas.AuthOut, status_code=201)
def register(body: schemas.RegisterRequest, db: Session = Depends(get_db)):
    """Patient sign-up. Role is never taken from the request."""
    email = body.email.strip().lower()
    if _email_in_use(db, email):
        raise EmailTaken("An account with this email already exists.")
    patient = Patient(name=body.name.strip(), phone=body.phone.strip(), email=email, password_hash=hash_password(body.password))
    db.add(patient)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise EmailTaken("An account with this email already exists.")
    return {"token": make_token(patient.id, "patient"), "user": _user_out("patient", patient)}


@router.post("/register-doctor", response_model=schemas.AuthOut, status_code=201)
def register_doctor(body: schemas.DoctorRegisterRequest, request: Request, db: Session = Depends(get_db)):
    """Doctor sign-up, gated by the clinic invite code (env DOCTOR_INVITE_CODE).
    New doctor: name + specialty create a fresh profile (default hours). Or `doctor_id` claims a seeded one."""
    code = os.getenv("DOCTOR_INVITE_CODE")
    if not code:
        raise Forbidden("Doctor sign-up is currently disabled.", "doctor_signup_disabled")
    key = f"invite:{client_ip(request)}"
    if limiter.failures(key, LOCKOUT_WINDOW) >= LOCKOUT_FAILS:
        raise TooManyRequests("Too many invalid invite codes. Try again later.", LOCKOUT_WINDOW)
    if not hmac.compare_digest(body.invite_code.encode(), code.encode()):
        limiter.fail(key)
        raise Forbidden("Invalid invite code.", "bad_invite_code")
    email = body.email.strip().lower()
    pw = hash_password(body.password)
    if body.doctor_id is not None:
        doctor = db.get(Doctor, body.doctor_id)
        if not doctor:
            raise NotFound("Doctor profile not found.", "doctor_not_found")
        if doctor.password_hash:
            raise DoctorClaimed("This doctor profile already has an account.")
        if _email_in_use(db, email):
            raise EmailTaken("An account with this email already exists.")
        doctor.email, doctor.password_hash = email, pw
    else:
        if _email_in_use(db, email):
            raise EmailTaken("An account with this email already exists.")
        doctor = Doctor(name=_doctor_name(body.name), specialty=" ".join(body.specialty.split()), email=email, password_hash=pw)
        add_default_hours(doctor)
        db.add(doctor)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise EmailTaken("An account with this email already exists.")
    return {"token": make_token(doctor.id, "doctor"), "user": _user_out("doctor", doctor)}


@router.post("/login", response_model=schemas.AuthOut)
def login(body: schemas.LoginRequest, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    key = f"fail:{email}"
    if limiter.failures(key, LOCKOUT_WINDOW) >= LOCKOUT_FAILS:
        raise TooManyRequests("Too many failed attempts. Try again in 15 minutes.", LOCKOUT_WINDOW)
    patient = db.scalar(select(Patient).where(func.lower(Patient.email) == email))
    doctor = db.scalar(select(Doctor).where(func.lower(Doctor.email) == email))
    candidates = [(r, u) for r, u in (("patient", patient), ("doctor", doctor)) if u and body.role in (None, r)]
    for role, user in candidates:
        if verify_password(body.password, user.password_hash):
            limiter.clear(key)
            return {"token": make_token(user.id, role), "user": _user_out(role, user)}
    if not candidates:
        verify_password(body.password, DUMMY_HASH)  # same work whether or not a matching account exists
    limiter.fail(key)
    raise Unauthorized("Incorrect email or password.", "bad_credentials")


@router.get("/me", response_model=schemas.UserOut)
def me(user: Principal = Depends(current_user)):
    out = _user_out("patient" if user.patient else "doctor", user.patient or user.doctor)
    out["role"] = user.role  # "demo" for the reviewer token
    return out

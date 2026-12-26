from datetime import datetime
from typing import Annotated

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field

_EMAIL = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

MAX_ID = 2**31 - 1  # keeps absurd ids from ever reaching the database driver
Id = Annotated[int, Field(ge=1, le=MAX_ID)]
PathId = Annotated[int, Path(ge=1, le=MAX_ID)]


class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    specialty: str
    claimed: bool = False


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(min_length=5, max_length=32)
    email: str = Field(pattern=_EMAIL, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class DoctorRegisterRequest(BaseModel):
    doctor_id: Id
    invite_code: str = Field(min_length=1, max_length=128)
    email: str = Field(pattern=_EMAIL, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    role: str
    id: int
    name: str
    email: str | None = None
    phone: str | None = None
    specialty: str | None = None


class AuthOut(BaseModel):
    token: str
    user: UserOut


class AppointmentCreate(BaseModel):
    doctor_id: Id
    patient_id: Id | None = Field(default=None, description="Optional. If sent it must be your own id; the server uses your token.")
    start_time: datetime = Field(description="ISO 8601. Naive = clinic local time (Africa/Nairobi).")


class CancelRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


class RescheduleRequest(BaseModel):
    start_time: datetime
    doctor_id: Id | None = Field(default=None, description="Optional: move to another doctor.")


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    doctor_id: int
    patient_id: int
    start_time: datetime
    end_time: datetime
    status: str
    cancel_reason: str | None = None
    cancelled_at: datetime | None = None


class PatientBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    phone: str


class DoctorAppointmentOut(AppointmentOut):
    patient: PatientBrief


class Slot(BaseModel):
    start_time: datetime
    end_time: datetime


class AvailabilityOut(BaseModel):
    doctor_id: int
    date: str
    slots: list[Slot]

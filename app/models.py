from datetime import date, datetime, time

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Time, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import clock
from app.db import Base

BOOKED = "booked"
CANCELLED = "cancelled"


class Doctor(Base):
    __tablename__ = "doctors"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    specialty: Mapped[str] = mapped_column(String(120), default="General practice")
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)  # set when the doctor claims the profile
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    working_hours: Mapped[list["WorkingHours"]] = relationship(back_populates="doctor", cascade="all, delete-orphan")

    __table_args__ = (Index("uq_doctor_email", "email", unique=True),)

    @property
    def claimed(self) -> bool:
        return self.password_hash is not None


class WorkingHours(Base):
    """One row = one block of hours on one weekday (0=Mon). Multiple rows/day allow lunch breaks."""

    __tablename__ = "working_hours"
    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    weekday: Mapped[int] = mapped_column(Integer)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    doctor: Mapped[Doctor] = relationship(back_populates="working_hours")


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)

    __table_args__ = (Index("uq_patient_email", "email", unique=True),)


class Appointment(Base):
    __tablename__ = "appointments"
    id: Mapped[int] = mapped_column(primary_key=True)
    doctor_id: Mapped[int] = mapped_column(ForeignKey("doctors.id"), index=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    start_time: Mapped[datetime] = mapped_column(DateTime)  # clinic-local, naive
    end_time: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(16), default=BOOKED)
    cancel_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=clock.now)
    patient: Mapped["Patient"] = relationship()

    # The DB - not application code - is the final guard against double booking:
    # only ONE 'booked' row may exist per (doctor, start). Cancelled rows are kept
    # for history and don't block the slot.
    __table_args__ = (
        Index(
            "uq_active_slot",
            "doctor_id",
            "start_time",
            unique=True,
            postgresql_where=text("status = 'booked'"),
            sqlite_where=text("status = 'booked'"),
        ),
    )

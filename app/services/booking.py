from datetime import date, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app import clock
from app.config import CLINIC_TZ, MAX_ACTIVE_APPOINTMENTS, MIN_LEAD_MINUTES, SLOT_MINUTES
from app.errors import InvalidState, NotFound, SlotTaken, ValidationFailed
from app.models import BOOKED, CANCELLED, Appointment, Doctor, Patient, WorkingHours

SLOT = timedelta(minutes=SLOT_MINUTES)
MAX_ACTIVE = MAX_ACTIVE_APPOINTMENTS
MAX_DAYS_AHEAD = 365


def normalize(dt: datetime) -> datetime:
    """Aware datetimes -> clinic local; naive are assumed already clinic local."""
    if dt.tzinfo is not None:
        dt = dt.astimezone(CLINIC_TZ).replace(tzinfo=None)
    return dt


def _get_doctor(db: Session, doctor_id: int) -> Doctor:
    doctor = db.get(Doctor, doctor_id)
    if not doctor:
        raise NotFound(f"Doctor {doctor_id} not found", "doctor_not_found")
    return doctor


def _get_appointment(db: Session, appointment_id: int) -> Appointment:
    appt = db.get(Appointment, appointment_id)
    if not appt:
        raise NotFound(f"Appointment {appointment_id} not found", "appointment_not_found")
    return appt


def _hours_for_day(db: Session, doctor_id: int, day: date) -> list[WorkingHours]:
    return list(
        db.scalars(
            select(WorkingHours)
            .where(WorkingHours.doctor_id == doctor_id, WorkingHours.weekday == day.weekday())
            .order_by(WorkingHours.start_time)
        )
    )


def _within_hours(db: Session, doctor_id: int, start: datetime) -> bool:
    end = start + SLOT
    if end.date() != start.date():
        return False
    return any(h.start_time <= start.time() and end.time() <= h.end_time for h in _hours_for_day(db, doctor_id, start.date()))


def _is_taken(db: Session, doctor_id: int, start: datetime, ignore_id: int | None = None) -> bool:
    q = select(Appointment.id).where(
        Appointment.doctor_id == doctor_id, Appointment.start_time == start, Appointment.status == BOOKED
    )
    if ignore_id is not None:
        q = q.where(Appointment.id != ignore_id)
    return db.scalar(q) is not None


def validate_slot(db: Session, doctor_id: int, start: datetime, ignore_id: int | None = None) -> datetime:
    start = normalize(start)
    if start.second or start.microsecond or start.minute % SLOT_MINUTES:
        raise ValidationFailed(
            f"Appointments start on a {SLOT_MINUTES}-minute boundary (e.g. 09:00, 09:30).", "misaligned_slot"
        )
    now = clock.now()
    if start <= now:
        raise ValidationFailed("Cannot book a slot in the past.", "slot_in_past")
    if start < now + timedelta(minutes=MIN_LEAD_MINUTES):
        raise ValidationFailed(
            f"Bookings must be made at least {MIN_LEAD_MINUTES} minutes in advance.", "too_soon"
        )
    if not _within_hours(db, doctor_id, start):
        raise ValidationFailed("Slot is outside the doctor's working hours.", "outside_working_hours")
    if _is_taken(db, doctor_id, start, ignore_id):
        raise SlotTaken("That slot is already booked.")
    return start


def get_availability(db: Session, doctor_id: int, day: date) -> list[tuple[datetime, datetime]]:
    _get_doctor(db, doctor_id)
    if day > clock.now().date() + timedelta(days=MAX_DAYS_AHEAD):
        raise ValidationFailed("Date is too far in the future.", "date_too_far")
    day_start = datetime.combine(day, datetime.min.time())
    booked = set(
        db.scalars(
            select(Appointment.start_time).where(
                Appointment.doctor_id == doctor_id,
                Appointment.status == BOOKED,
                Appointment.start_time >= day_start,
                Appointment.start_time < day_start + timedelta(days=1),
            )
        )
    )
    earliest = clock.now() + timedelta(minutes=MIN_LEAD_MINUTES)
    slots = []
    for h in _hours_for_day(db, doctor_id, day):
        cur, stop = datetime.combine(day, h.start_time), datetime.combine(day, h.end_time)
        while cur + SLOT <= stop:
            if cur not in booked and cur >= earliest:
                slots.append((cur, cur + SLOT))
            cur += SLOT
    return slots


def book(db: Session, doctor_id: int, patient_id: int, start: datetime) -> Appointment:
    _get_doctor(db, doctor_id)
    if not db.get(Patient, patient_id):
        raise NotFound(f"Patient {patient_id} not found", "patient_not_found")
    start = validate_slot(db, doctor_id, start)
    active = db.scalar(
        select(func.count()).select_from(Appointment).where(
            Appointment.patient_id == patient_id, Appointment.status == BOOKED, Appointment.start_time >= clock.now()
        )
    )
    if active >= MAX_ACTIVE:
        raise InvalidState(f"You can have at most {MAX_ACTIVE} upcoming appointments. Cancel one first.", "too_many_active")
    appt = Appointment(doctor_id=doctor_id, patient_id=patient_id, start_time=start, end_time=start + SLOT, status=BOOKED)
    db.add(appt)
    try:
        db.commit()
    except IntegrityError:  # lost a race with another request - DB index caught it
        db.rollback()
        raise SlotTaken("That slot was just booked by someone else.")
    return appt


def cancel(db: Session, appointment_id: int, reason: str) -> Appointment:
    appt = _get_appointment(db, appointment_id)
    if appt.status == CANCELLED:
        raise InvalidState("Appointment is already cancelled.", "already_cancelled")
    appt.status, appt.cancel_reason, appt.cancelled_at = CANCELLED, reason, clock.now()
    db.commit()
    return appt


def reschedule(db: Session, appointment_id: int, new_start: datetime, doctor_id: int | None = None) -> Appointment:
    appt = _get_appointment(db, appointment_id)
    if appt.status == CANCELLED:
        raise InvalidState("Cancelled appointments cannot be rescheduled. Book a new one.", "appointment_cancelled")
    target_doctor = doctor_id or appt.doctor_id
    _get_doctor(db, target_doctor)
    new_start = validate_slot(db, target_doctor, new_start, ignore_id=appt.id)
    if target_doctor == appt.doctor_id and new_start == appt.start_time:
        raise ValidationFailed("Appointment is already at that time.", "same_slot")
    appt.doctor_id, appt.start_time, appt.end_time = target_doctor, new_start, new_start + SLOT
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise SlotTaken("That slot was just booked by someone else.")
    return appt


def upcoming_for_patient(db: Session, patient_id: int) -> list[Appointment]:
    if not db.get(Patient, patient_id):
        raise NotFound(f"Patient {patient_id} not found", "patient_not_found")
    return list(
        db.scalars(
            select(Appointment)
            .where(Appointment.patient_id == patient_id, Appointment.status == BOOKED, Appointment.start_time >= clock.now())
            .order_by(Appointment.start_time)
        )
    )


def doctor_appointments(db: Session, doctor_id: int, scope: str) -> list[Appointment]:
    now = clock.now()
    q = select(Appointment).options(joinedload(Appointment.patient)).where(Appointment.doctor_id == doctor_id)
    if scope == "upcoming":
        q = q.where(Appointment.status == BOOKED, Appointment.start_time >= now).order_by(Appointment.start_time).limit(300)
    else:  # earlier: finished or cancelled, newest first
        q = q.where(or_(Appointment.status == CANCELLED, Appointment.start_time < now)).order_by(Appointment.start_time.desc()).limit(100)
    return list(db.scalars(q))

from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Doctor, WorkingHours

# (name, specialty, weekdays, blocks)
_DOCTORS = [
    ("Dr. Amina Wanjiru", "General practice", range(0, 5), [(time(8), time(12)), (time(14), time(17))]),
    ("Dr. Brian Otieno", "Paediatrics", range(0, 5), [(time(9), time(13)), (time(14), time(18))]),
    ("Dr. Cynthia Mutua", "Gynaecology", [0, 2, 4], [(time(8), time(16))]),
    ("Dr. David Kimani", "Dermatology", [1, 3], [(time(10), time(18))]),
    ("Dr. Esther Njeri", "Dentistry", range(0, 6), [(time(8), time(13))]),
]


def seed(db: Session) -> None:
    if db.scalar(select(Doctor.id).limit(1)):
        return
    for name, specialty, days, blocks in _DOCTORS:
        doc = Doctor(name=name, specialty=specialty)
        for d in days:
            for start, end in blocks:
                doc.working_hours.append(WorkingHours(weekday=d, start_time=start, end_time=end))
        db.add(doc)
    db.commit()


DEFAULT_BLOCKS = [(time(9), time(13)), (time(14), time(17))]


def add_default_hours(doctor: Doctor) -> None:
    """New doctors start Mon-Fri 09:00-13:00 and 14:00-17:00 (doctor-managed hours = future work)."""
    for day in range(5):
        for start, end in DEFAULT_BLOCKS:
            doctor.working_hours.append(WorkingHours(weekday=day, start_time=start, end_time=end))

from datetime import datetime

from app.config import CLINIC_TZ


def now() -> datetime:
    """Current clinic-local wall time (naive). Isolated so tests can freeze it."""
    return datetime.now(CLINIC_TZ).replace(tzinfo=None)

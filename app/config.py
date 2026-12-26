import os
from zoneinfo import ZoneInfo


def _db_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./clinic.db")
    # Render/Neon hand out postgres:// or postgresql:// - pin the psycopg2 driver.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    return url


DATABASE_URL = _db_url()
CLINIC_TZ = ZoneInfo(os.getenv("CLINIC_TZ", "Africa/Nairobi"))
SLOT_MINUTES = 30
MIN_LEAD_MINUTES = int(os.getenv("MIN_LEAD_MINUTES", "60"))

MAX_ACTIVE_APPOINTMENTS = int(os.getenv("MAX_ACTIVE_APPOINTMENTS", "20"))  # anti slot-hoarding
MAX_BODY_BYTES = 16 * 1024

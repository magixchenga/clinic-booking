from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import DATABASE_URL

_kwargs = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {"pool_pre_ping": True}
engine = create_engine(DATABASE_URL, **_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema() -> None:
    """create_all + tiny additive upgrades for DBs created by earlier versions (Alembic is the real answer)."""
    Base.metadata.create_all(engine)
    insp = inspect(engine)
    additions = {"patients": ["password_hash"], "doctors": ["email", "password_hash"]}
    for table, wanted in additions.items():
        have = {c["name"] for c in insp.get_columns(table)}
        for col in wanted:
            if col not in have:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} VARCHAR(255)"))  # constants only, no user input
    for name, table in (("uq_patient_email", "patients"), ("uq_doctor_email", "doctors")):
        try:
            with engine.begin() as conn:
                conn.execute(text(f"CREATE UNIQUE INDEX IF NOT EXISTS {name} ON {table} (email)"))
        except Exception:  # legacy duplicate emails: skip rather than refuse to boot
            pass

from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import clock
from app.db import Base, get_db
from app.main import app
from app.ratelimit import limiter
from app.seed import seed

NOW = datetime(2030, 1, 7, 7, 0)  # a Monday, 07:00 clinic time
MON = "2030-01-07"
TUE = "2030-01-08"
PASSWORD = "supersecret1"


@pytest.fixture(autouse=True)
def _fresh_limiter():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture()
def session_factory():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as db:
        seed(db)
    return factory


@pytest.fixture()
def now(monkeypatch):
    state = {"now": NOW}
    monkeypatch.setattr(clock, "now", lambda: state["now"])
    return state


@pytest.fixture()
def client(session_factory, now):
    def _get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db
    yield TestClient(app)  # no context manager -> lifespan (prod seed) not run
    app.dependency_overrides.clear()


def _pack(r):
    assert r.status_code == 201, r.text
    d = r.json()
    return {"id": d["user"]["id"], "role": d["user"]["role"], "token": d["token"], "headers": {"Authorization": f"Bearer {d['token']}"}}


def register_patient(client, email="jane@example.com", name="Jane Doe", phone="0712345678"):
    return _pack(client.post("/auth/register", json={"name": name, "phone": phone, "email": email, "password": PASSWORD}))


def register_doctor(client, monkeypatch, doctor_id=1, email=None):
    monkeypatch.setenv("DOCTOR_INVITE_CODE", "clinic-secret")
    body = {"doctor_id": doctor_id, "invite_code": "clinic-secret", "email": email or f"dr{doctor_id}@example.com", "password": PASSWORD}
    return _pack(client.post("/auth/register-doctor", json=body))


@pytest.fixture()
def patient(client):
    p = register_patient(client)
    client.headers.update(p["headers"])
    return p


def book(client, patient, start, doctor_id=1):
    return client.post(
        "/appointments",
        json={"doctor_id": doctor_id, "patient_id": patient["id"], "start_time": start},
        headers=patient["headers"],
    )

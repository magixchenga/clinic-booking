import pytest

from app.demo import DEMO_DOCTOR_EMAIL, DEMO_PATIENT_EMAIL, ensure_demo_accounts
from tests.conftest import MON, PASSWORD, book, register_doctor, register_patient

TOKEN = "demo_0123456789abcdef0123456789abcdef"


@pytest.fixture()
def demo(client, session_factory, monkeypatch):
    monkeypatch.setenv("DEMO_TOKEN", TOKEN)
    with session_factory() as db:
        ensure_demo_accounts(db)
    return {"Authorization": f"Bearer {TOKEN}"}


def test_demo_token_is_off_by_default(client, monkeypatch):
    monkeypatch.delenv("DEMO_TOKEN", raising=False)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 401


def test_weak_or_wrong_token_never_works(client, session_factory, monkeypatch):
    monkeypatch.setenv("DEMO_TOKEN", "short")  # < 24 chars is ignored entirely
    with session_factory() as db:
        ensure_demo_accounts(db)
    assert client.get("/auth/me", headers={"Authorization": "Bearer short"}).status_code == 401
    monkeypatch.setenv("DEMO_TOKEN", TOKEN)
    with session_factory() as db:
        ensure_demo_accounts(db)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {TOKEN}x"}).status_code == 401
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {TOKEN[:-1]}"}).status_code == 401


def test_one_token_does_patient_and_doctor_flows(client, demo):
    me = client.get("/auth/me", headers=demo).json()
    assert me["role"] == "demo" and me["name"] == "Demo Patient"
    doctors = {d["name"]: d["id"] for d in client.get("/doctors").json()}
    assert "Dr. Demo" in doctors
    appt = client.post("/appointments", headers=demo, json={"doctor_id": doctors["Dr. Demo"], "start_time": f"{MON}T09:00:00"})
    assert appt.status_code == 201
    mine = client.get(f"/patients/{me['id']}/appointments", headers=demo)
    assert mine.status_code == 200 and len(mine.json()) == 1
    sched = client.get("/doctors/me/appointments", headers=demo).json()  # same token, doctor side
    assert [a["patient"]["name"] for a in sched] == ["Demo Patient"]
    aid = appt.json()["id"]
    assert client.patch(f"/appointments/{aid}/reschedule", headers=demo, json={"start_time": f"{MON}T10:00:00"}).status_code == 200
    assert client.patch(f"/appointments/{aid}/cancel", headers=demo, json={"reason": "demo"}).status_code == 200


def test_demo_token_is_not_an_admin_key(client, demo, monkeypatch):
    other = register_patient(client, "real@example.com", "Real Person", "0733333333")
    theirs = book(client, other, f"{MON}T09:00:00", doctor_id=1).json()  # a real patient with a real doctor
    assert client.patch(f"/appointments/{theirs['id']}/cancel", headers=demo, json={"reason": "x"}).status_code == 404
    assert client.patch(f"/appointments/{theirs['id']}/reschedule", headers=demo, json={"start_time": f"{MON}T10:00:00"}).status_code == 404
    assert client.get(f"/patients/{other['id']}/appointments", headers=demo).status_code == 404
    assert client.get("/doctors/me/appointments", headers=demo).json() == []  # sees Dr. Demo only, not Dr. Amina's list
    assert client.post("/appointments", headers=demo, json={"doctor_id": 1, "patient_id": other["id"], "start_time": f"{MON}T10:00:00"}).status_code == 403


def test_demo_accounts_cannot_be_logged_into_or_claimed(client, demo, monkeypatch):
    assert client.post("/auth/login", json={"email": DEMO_PATIENT_EMAIL, "password": PASSWORD}).status_code == 401
    assert client.post("/auth/login", json={"email": DEMO_DOCTOR_EMAIL, "password": ""}).status_code == 401
    dr_demo = next(d["id"] for d in client.get("/doctors").json() if d["name"] == "Dr. Demo")
    monkeypatch.setenv("DOCTOR_INVITE_CODE", "clinic-secret")
    claim = client.post("/auth/register-doctor", json={"doctor_id": dr_demo, "invite_code": "clinic-secret", "email": "x@example.com", "password": PASSWORD})
    assert claim.status_code == 409 and claim.json()["code"] == "doctor_claimed"
    assert client.post("/auth/register", json={"name": "Z", "phone": "0700000000", "email": DEMO_PATIENT_EMAIL, "password": PASSWORD}).status_code == 409


def test_normal_accounts_unaffected_when_demo_enabled(client, demo, monkeypatch):
    p = register_patient(client)
    assert client.get("/auth/me", headers=p["headers"]).json()["role"] == "patient"
    d = register_doctor(client, monkeypatch, 1)
    assert client.get("/auth/me", headers=d["headers"]).json()["role"] == "doctor"

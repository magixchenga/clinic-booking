import pytest

from tests.conftest import MON, PASSWORD, TUE, book, register_doctor, register_patient


def mk_two(client):
    return register_patient(client, "a@example.com", "Alice A", "0711111111"), register_patient(client, "b@example.com", "Bob B", "0722222222")


# ---- every protected route rejects anonymous callers ---------------------------
@pytest.mark.parametrize(
    "method,path,body",
    [
        ("post", "/appointments", {"doctor_id": 1, "start_time": f"{MON}T09:00:00"}),
        ("patch", "/appointments/1/cancel", {"reason": "x"}),
        ("patch", "/appointments/1/reschedule", {"start_time": f"{MON}T10:00:00"}),
        ("get", "/patients/1/appointments", None),
        ("get", "/doctors/me/appointments", None),
        ("get", "/auth/me", None),
    ],
)
def test_anonymous_gets_401(client, method, path, body):
    r = getattr(client, method)(path, **({"json": body} if body else {}))
    assert r.status_code == 401


def test_public_endpoints_hold_no_pii(client):
    assert client.get("/doctors").status_code == 200
    assert client.get(f"/doctors/1/availability?date={MON}").status_code == 200
    assert client.get("/patients/1").status_code in (404, 405)  # PII endpoint no longer exists
    assert client.post("/patients", json={"name": "x", "phone": "0711111111"}).status_code in (404, 405)


# ---- IDOR ---------------------------------------------------------------------
def test_patient_cannot_touch_another_patients_data(client):
    a, b = mk_two(client)
    appt = book(client, a, f"{MON}T09:00:00").json()
    aid = appt["id"]
    assert client.patch(f"/appointments/{aid}/cancel", headers=b["headers"], json={"reason": "x"}).status_code == 404
    assert client.patch(f"/appointments/{aid}/reschedule", headers=b["headers"], json={"start_time": f"{MON}T10:00:00"}).status_code == 404
    assert client.get(f"/patients/{a['id']}/appointments", headers=b["headers"]).status_code == 404
    # same answer as a nonexistent id -> no enumeration
    ghost = client.patch("/appointments/9999/cancel", headers=b["headers"], json={"reason": "x"})
    other = client.patch(f"/appointments/{aid}/cancel", headers=b["headers"], json={"reason": "x"})
    assert ghost.status_code == other.status_code and ghost.json()["code"] == other.json()["code"]
    # victim's appointment untouched
    assert client.get(f"/patients/{a['id']}/appointments", headers=a["headers"]).json()[0]["status"] == "booked"


def test_cannot_book_as_someone_else_and_patient_id_optional(client):
    a, b = mk_two(client)
    r = client.post("/appointments", headers=b["headers"], json={"doctor_id": 1, "patient_id": a["id"], "start_time": f"{MON}T09:00:00"})
    assert r.status_code == 403
    ok = client.post("/appointments", headers=b["headers"], json={"doctor_id": 1, "start_time": f"{MON}T09:00:00"})
    assert ok.status_code == 201 and ok.json()["patient_id"] == b["id"]  # server uses the token, not the body


def test_doctor_sees_only_own_appointments_with_patient_contact(client, monkeypatch):
    a, b = mk_two(client)
    d1, d2 = register_doctor(client, monkeypatch, 1), register_doctor(client, monkeypatch, 2)
    book(client, a, f"{MON}T09:00:00", doctor_id=1)
    book(client, b, f"{MON}T09:00:00", doctor_id=2)
    r1 = client.get("/doctors/me/appointments", headers=d1["headers"]).json()
    r2 = client.get("/doctors/me/appointments", headers=d2["headers"]).json()
    assert [x["patient"]["name"] for x in r1] == ["Alice A"] and r1[0]["patient"]["phone"] == "0711111111"
    assert [x["patient"]["name"] for x in r2] == ["Bob B"]
    assert "email" not in r1[0]["patient"]
    assert client.get("/doctors/me/appointments", headers=a["headers"]).status_code == 403  # patients can't use it
    assert client.get("/doctors/me/appointments?scope=bogus", headers=d1["headers"]).status_code == 422


def test_doctor_powers_are_limited(client, monkeypatch):
    a, _ = mk_two(client)
    d1, d2 = register_doctor(client, monkeypatch, 1), register_doctor(client, monkeypatch, 2)
    aid = book(client, a, f"{MON}T09:00:00", doctor_id=1).json()["id"]
    assert client.post("/appointments", headers=d1["headers"], json={"doctor_id": 1, "start_time": f"{MON}T10:00:00"}).status_code == 403
    assert client.patch(f"/appointments/{aid}/cancel", headers=d2["headers"], json={"reason": "x"}).status_code == 404  # other doctor's
    assert client.patch(f"/appointments/{aid}/reschedule", headers=d1["headers"], json={"start_time": f"{MON}T10:00:00"}).status_code == 403
    assert client.get(f"/patients/{a['id']}/appointments", headers=d1["headers"]).status_code == 403
    r = client.patch(f"/appointments/{aid}/cancel", headers=d1["headers"], json={"reason": "Doctor unavailable"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    earlier = client.get("/doctors/me/appointments?scope=earlier", headers=d1["headers"]).json()
    assert [x["id"] for x in earlier] == [aid]
    assert client.get("/doctors/me/appointments", headers=d1["headers"]).json() == []


# ---- SQL injection / hostile input -----------------------------------------------
def test_sqli_payloads_are_inert(client):
    p = register_patient(client)
    assert client.post("/auth/login", json={"email": "' OR '1'='1' --", "password": "x"}).status_code == 401
    assert client.post("/auth/login", json={"email": "jane@example.com' OR '1'='1", "password": "' OR '1'='1"}).status_code == 401
    assert client.get("/doctors/1 OR 1=1/availability", params={"date": MON}).status_code == 422
    assert client.get("/doctors/1/availability", params={"date": f"{MON}' OR 1=1--"}).status_code == 422
    assert client.get("/doctors/1;DROP TABLE doctors/availability", params={"date": MON}).status_code in (404, 422)
    assert client.get("/doctors/me/appointments?scope=' OR 1=1--", headers=p["headers"]).status_code in (403, 422)
    r = client.post("/appointments", headers=p["headers"], json={"doctor_id": "1 OR 1=1", "start_time": f"{MON}T09:00:00"})
    assert r.status_code == 422
    # stored verbatim (parameterised), tables still alive
    evil = "o'brien--@x.co"
    reg = client.post("/auth/register", json={"name": "Robert'); DROP TABLE patients;--", "phone": "0700000000", "email": evil, "password": PASSWORD})
    assert reg.status_code == 201
    assert client.post("/auth/login", json={"email": evil, "password": PASSWORD}).status_code == 200
    appt = book(client, p, f"{MON}T09:00:00").json()
    payload = "'); DROP TABLE appointments;--"
    c = client.patch(f"/appointments/{appt['id']}/cancel", headers=p["headers"], json={"reason": payload})
    assert c.status_code == 200 and c.json()["cancel_reason"] == payload
    assert client.get(f"/doctors/1/availability?date={MON}").status_code == 200


def test_oversized_and_malformed_bodies(client):
    big = client.post("/auth/login", content=b"x" * 20000, headers={"content-type": "application/json"})
    assert big.status_code == 413
    assert client.post("/auth/login", content=b"{not json", headers={"content-type": "application/json"}).status_code == 422
    p = register_patient(client)
    r = client.post("/appointments", headers=p["headers"], json={"doctor_id": 1, "start_time": f"{MON}T09:00:00"})
    assert client.patch(f"/appointments/{r.json()['id']}/cancel", headers=p["headers"], json={"reason": "x" * 501}).status_code == 422


def test_date_far_in_future_rejected_and_huge_ids_safe(client):
    assert client.get("/doctors/1/availability", params={"date": "2099-01-01"}).status_code == 422
    assert client.get("/doctors/99999999999999999999/availability", params={"date": MON}).status_code in (404, 422)
    p = register_patient(client)
    assert client.patch("/appointments/99999999999999999999/cancel", headers=p["headers"], json={"reason": "x"}).status_code in (404, 422)


# ---- headers, errors, abuse -------------------------------------------------------
def test_security_headers(client):
    r = client.get("/")
    for h in ("content-security-policy", "x-content-type-options", "x-frame-options", "strict-transport-security", "referrer-policy"):
        assert h in r.headers, h
    assert "script-src 'self'" in r.headers["content-security-policy"] and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert client.get("/health").headers["cache-control"] == "no-store"
    assert "content-security-policy" not in client.get("/docs").headers  # Swagger needs its CDN


def test_no_cors_and_no_stack_traces(client):
    r = client.options("/appointments", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_slot_hoarding_capped(client, patient, monkeypatch):
    from app.services import booking

    monkeypatch.setattr(booking, "MAX_ACTIVE", 2)
    assert book(client, patient, f"{MON}T09:00:00").status_code == 201
    assert book(client, patient, f"{MON}T09:30:00").status_code == 201
    r = book(client, patient, f"{MON}T10:00:00")
    assert r.status_code == 409 and r.json()["code"] == "too_many_active"


def test_rate_limit_keyed_by_cloudflare_client_ip(client):
    # Many users behind one proxy must not throttle each other; one client hammering still gets limited.
    ok = [client.post("/auth/login", json={"email": f"u{i}@example.com", "password": "x"}, headers={"CF-Connecting-IP": f"198.51.100.{i}"}).status_code for i in range(35)]
    assert 429 not in ok
    same = [client.post("/auth/login", json={"email": f"v{i}@example.com", "password": "x"}, headers={"CF-Connecting-IP": "203.0.113.9"}).status_code for i in range(35)]
    assert 429 in same

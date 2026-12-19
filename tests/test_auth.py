from tests.conftest import MON, book

CREDS = {"name": "Ann Auth", "phone": "0700000001", "email": "ann@example.com", "password": "supersecret1"}


def register(client, **over):
    return client.post("/auth/register", json={**CREDS, **over})


def hdr(r):
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_register_login_me(client):
    r = register(client)
    assert r.status_code == 201 and r.json()["patient"]["email"] == "ann@example.com"
    assert "password" not in str(r.json()) and "hash" not in str(r.json())
    login = client.post("/auth/login", json={"email": "ANN@example.com", "password": CREDS["password"]})
    assert login.status_code == 200
    me = client.get("/auth/me", headers=hdr(login))
    assert me.status_code == 200 and me.json()["name"] == "Ann Auth"


def test_duplicate_email_409_case_insensitive(client):
    assert register(client).status_code == 201
    r = register(client, email="ANN@Example.com")
    assert r.status_code == 409 and r.json()["code"] == "email_taken"


def test_bad_login_and_validation(client):
    register(client)
    r = client.post("/auth/login", json={"email": "ann@example.com", "password": "wrong-pass"})
    assert r.status_code == 401 and r.json()["code"] == "bad_credentials"
    assert client.post("/auth/login", json={"email": "nobody@example.com", "password": "x"}).status_code == 401
    assert register(client, email="x@y.com", password="short").status_code == 422
    assert register(client, email="not-an-email").status_code == 422


def test_me_requires_valid_token(client):
    assert client.get("/auth/me").status_code == 401
    r = client.get("/auth/me", headers={"Authorization": "Bearer garbage.token"})
    assert r.status_code == 401 and r.json()["code"] == "invalid_token"
    tampered = hdr(register(client))["Authorization"][:-3] + "abc"
    assert client.get("/auth/me", headers={"Authorization": tampered}).status_code == 401


def test_signed_in_users_only_touch_their_own_appointments(client):
    a, b = register(client), register(client, email="bob@example.com", name="Bob")
    ha, hb = hdr(a), hdr(b)
    pa, pb = a.json()["patient"]["id"], b.json()["patient"]["id"]
    mk = lambda h, pid, t: client.post("/appointments", headers=h, json={"doctor_id": 1, "patient_id": pid, "start_time": t})
    appt = mk(ha, pa, f"{MON}T09:00:00")
    assert appt.status_code == 201
    assert mk(hb, pa, f"{MON}T10:00:00").status_code == 403  # booking for someone else
    aid = appt.json()["id"]
    assert client.patch(f"/appointments/{aid}/cancel", headers=hb, json={"reason": "x"}).status_code == 403
    assert client.patch(f"/appointments/{aid}/reschedule", headers=hb, json={"start_time": f"{MON}T10:00:00"}).status_code == 403
    assert client.get(f"/patients/{pa}/appointments", headers=hb).status_code == 403
    assert client.get(f"/patients/{pa}/appointments", headers=ha).status_code == 200
    assert client.patch(f"/appointments/{aid}/cancel", headers=ha, json={"reason": "x"}).status_code == 200


def test_anonymous_api_still_open_as_in_the_brief(client, patient):
    assert book(client, patient, f"{MON}T09:00:00").status_code == 201


def test_legacy_duplicate_patient_email_409(client):
    body = {"name": "A", "phone": "0711111111", "email": "dup@example.com"}
    assert client.post("/patients", json=body).status_code == 201
    assert client.post("/patients", json=body).status_code == 409

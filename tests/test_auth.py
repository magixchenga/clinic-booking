import base64
import json

from tests.conftest import PASSWORD, register_doctor, register_patient


def test_register_login_me_patient(client):
    p = register_patient(client)
    assert p["role"] == "patient"
    r = client.post("/auth/login", json={"email": "JANE@example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["role"] == "patient"
    assert "hash" not in r.text and PASSWORD not in r.text
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {r.json()['token']}"})
    assert me.status_code == 200 and me.json()["email"] == "jane@example.com"


def test_duplicate_email_409_case_insensitive_across_roles(client, monkeypatch):
    register_patient(client)
    assert client.post("/auth/register", json={"name": "X", "phone": "0700000000", "email": "JANE@Example.com", "password": PASSWORD}).status_code == 409
    register_doctor(client, monkeypatch, 1, "dr@example.com")
    r = client.post("/auth/register", json={"name": "X", "phone": "0700000000", "email": "dr@example.com", "password": PASSWORD})
    assert r.status_code == 409 and r.json()["code"] == "email_taken"


def test_validation_errors_dont_echo_passwords(client):
    r = client.post("/auth/register", json={"name": "X", "phone": "0700000000", "email": "bad", "password": "short-pw"})
    assert r.status_code == 422 and r.json()["code"] == "validation_error"
    assert "short-pw" not in r.text
    assert client.post("/auth/register", json={"name": "X", "phone": "0700000000", "email": "a@b.co", "password": "short"}).status_code == 422


def test_role_cannot_be_chosen_by_client(client):
    r = client.post("/auth/register", json={"name": "Eve", "phone": "0700000009", "email": "eve@example.com", "password": PASSWORD, "role": "doctor", "doctor_id": 1})
    assert r.status_code == 201 and r.json()["user"]["role"] == "patient"
    assert client.get("/doctors/me/appointments", headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 403


def test_forged_or_tampered_tokens_rejected(client):
    p = register_patient(client)
    payload, sig = p["token"].split(".")
    data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    data["role"] = "doctor"
    forged = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode() + "." + sig
    for bad in (forged, p["token"][:-3] + "abc", "garbage", "a.b"):
        r = client.get("/auth/me", headers={"Authorization": f"Bearer {bad}"})
        assert r.status_code == 401 and r.json()["code"] == "invalid_token"
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Basic abc"}).status_code == 401


def test_bad_login_is_generic(client):
    register_patient(client)
    a = client.post("/auth/login", json={"email": "jane@example.com", "password": "wrong-password"})
    b = client.post("/auth/login", json={"email": "nobody@example.com", "password": "wrong-password"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_login_lockout_after_5_failures(client):
    register_patient(client)
    for _ in range(5):
        assert client.post("/auth/login", json={"email": "jane@example.com", "password": "nope-nope"}).status_code == 401
    r = client.post("/auth/login", json={"email": "jane@example.com", "password": PASSWORD})  # even the right one
    assert r.status_code == 429 and "retry-after" in r.headers


def test_ip_rate_limit_on_auth(client):
    codes = [client.post("/auth/login", json={"email": f"u{i}@example.com", "password": "x"}).status_code for i in range(35)]
    assert 429 in codes and codes[0] == 401


# ---- doctor sign-up ------------------------------------------------------------
def test_doctor_signup_disabled_without_invite_code(client, monkeypatch):
    monkeypatch.delenv("DOCTOR_INVITE_CODE", raising=False)
    r = client.post("/auth/register-doctor", json={"doctor_id": 1, "invite_code": "x", "email": "d@example.com", "password": PASSWORD})
    assert r.status_code == 403 and r.json()["code"] == "doctor_signup_disabled"


def test_doctor_signup_needs_correct_code_and_locks_out_guessing(client, monkeypatch):
    monkeypatch.setenv("DOCTOR_INVITE_CODE", "clinic-secret")
    body = {"doctor_id": 1, "invite_code": "guess", "email": "d@example.com", "password": PASSWORD}
    for _ in range(5):
        assert client.post("/auth/register-doctor", json=body).status_code == 403
    assert client.post("/auth/register-doctor", json={**body, "invite_code": "clinic-secret"}).status_code == 429


def test_doctor_signup_login_and_claim_rules(client, monkeypatch):
    d = register_doctor(client, monkeypatch, 1, "dr1@example.com")
    assert d["role"] == "doctor"
    r = client.post("/auth/login", json={"email": "dr1@example.com", "password": PASSWORD})
    assert r.status_code == 200 and r.json()["user"]["role"] == "doctor" and r.json()["user"]["specialty"]
    again = client.post("/auth/register-doctor", json={"doctor_id": 1, "invite_code": "clinic-secret", "email": "other@example.com", "password": PASSWORD})
    assert again.status_code == 409 and again.json()["code"] == "doctor_claimed"
    missing = client.post("/auth/register-doctor", json={"doctor_id": 99, "invite_code": "clinic-secret", "email": "z@example.com", "password": PASSWORD})
    assert missing.status_code == 404
    claimed = {x["id"]: x["claimed"] for x in client.get("/doctors").json()}
    assert claimed[1] is True and claimed[2] is False
    assert "email" not in client.get("/doctors").json()[0]


# ---- new doctors create their own profile; role-aware sign-in -----------------------
def _new_doctor(client, monkeypatch, **over):
    monkeypatch.setenv("DOCTOR_INVITE_CODE", "clinic-secret")
    body = {"name": "Jane Mwangi", "specialty": "Cardiology", "invite_code": "clinic-secret", "email": "jane.doc@example.com", "password": PASSWORD}
    return client.post("/auth/register-doctor", json={**body, **over})


def test_new_doctor_gets_own_profile_with_default_hours(client, monkeypatch):
    r = _new_doctor(client, monkeypatch)
    assert r.status_code == 201
    u = r.json()["user"]
    assert u["role"] == "doctor" and u["name"] == "Dr. Jane Mwangi" and u["specialty"] == "Cardiology" and u["id"] == 6  # 5 seeded + new
    docs = client.get("/doctors").json()
    assert len(docs) == 6 and docs[-1]["name"] == "Dr. Jane Mwangi"
    assert len(client.get("/doctors/6/availability", params={"date": "2030-01-07"}).json()["slots"]) == 14  # Mon 09-13, 14-17
    assert client.get("/doctors/6/availability", params={"date": "2030-01-12"}).json()["slots"] == []  # Saturday


def test_doctor_title_not_doubled_and_name_required(client, monkeypatch):
    assert _new_doctor(client, monkeypatch, name="Dr Sam Otieno").json()["user"]["name"] == "Dr Sam Otieno"
    bad = _new_doctor(client, monkeypatch, email="x@example.com", name="  ")
    assert bad.status_code == 422 and bad.json()["code"] == "validation_error"
    assert _new_doctor(client, monkeypatch, email="y@example.com", specialty="").status_code == 422
    assert _new_doctor(client, monkeypatch, email="z@example.com", name="A" * 101).status_code == 422


def test_new_doctor_still_needs_invite_code_and_unique_email(client, monkeypatch):
    assert _new_doctor(client, monkeypatch, invite_code="nope").status_code == 403
    assert _new_doctor(client, monkeypatch).status_code == 201
    dup = _new_doctor(client, monkeypatch, name="Someone Else")
    assert dup.status_code == 409 and dup.json()["code"] == "email_taken"


def test_login_role_filter(client, monkeypatch):
    register_patient(client, "pat@example.com")
    _new_doctor(client, monkeypatch, email="doc@example.com")
    login = lambda e, role=None: client.post("/auth/login", json={"email": e, "password": PASSWORD, **({"role": role} if role else {})})
    assert login("doc@example.com", "doctor").json()["user"]["role"] == "doctor"
    assert login("pat@example.com", "patient").json()["user"]["role"] == "patient"
    assert login("doc@example.com").json()["user"]["role"] == "doctor"  # role optional
    wrong = login("pat@example.com", "doctor")
    assert wrong.status_code == 401 and wrong.json()["code"] == "bad_credentials"
    assert login("doc@example.com", "patient").status_code == 401
    assert client.post("/auth/login", json={"email": "doc@example.com", "password": PASSWORD, "role": "admin"}).status_code == 422


# ---- longer-lived demo tokens (scripts/make_token.py) --------------------------------
def test_long_lived_demo_token_works_and_expired_is_rejected(client):
    from app.security import make_token

    p = register_patient(client)
    demo = make_token(p["id"], "patient", ttl=14 * 86400)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {demo}"}).status_code == 200
    stale = make_token(p["id"], "patient", ttl=-5)
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {stale}"}).status_code == 401


def test_make_token_script_prints_a_usable_token(client):
    import subprocess
    import sys
    from pathlib import Path

    p = register_patient(client)
    root = Path(__file__).resolve().parent.parent
    out = subprocess.run([sys.executable, "scripts/make_token.py", "patient", str(p["id"]), "--days", "7"], cwd=root, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {out.stdout.strip()}"}).status_code == 200
    bad = subprocess.run([sys.executable, "scripts/make_token.py", "patient", "1", "--days", "99"], cwd=root, capture_output=True, text=True)
    assert bad.returncode != 0

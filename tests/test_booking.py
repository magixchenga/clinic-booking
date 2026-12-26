import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Appointment
from tests.conftest import MON, TUE, book


def slots(client, doctor_id, day):
    r = client.get(f"/doctors/{doctor_id}/availability", params={"date": day})
    assert r.status_code == 200
    return [s["start_time"] for s in r.json()["slots"]]


# ---- availability ----------------------------------------------------------
def test_availability_lists_30_min_slots_and_skips_lunch_break(client):
    s = slots(client, 1, MON)
    assert len(s) == 14  # 08-12 (8) + 14-17 (6)
    assert s[0] == f"{MON}T08:00:00" and f"{MON}T12:00:00" not in s and f"{MON}T14:00:00" in s


def test_availability_empty_on_non_working_day(client):
    assert slots(client, 1, "2030-01-12") == []  # Saturday


def test_availability_unknown_doctor_404(client):
    assert client.get("/doctors/999/availability", params={"date": MON}).status_code == 404


def test_availability_bad_date_422(client):
    assert client.get("/doctors/1/availability", params={"date": "nope"}).status_code == 422


# ---- booking ---------------------------------------------------------------
def test_book_success_removes_slot_from_availability(client, patient):
    r = book(client, patient, f"{MON}T09:00:00")
    assert r.status_code == 201
    assert r.json()["end_time"] == f"{MON}T09:30:00" and r.json()["status"] == "booked"
    assert f"{MON}T09:00:00" not in slots(client, 1, MON)


def test_double_booking_returns_409(client, patient):
    assert book(client, patient, f"{MON}T09:00:00").status_code == 201
    r = book(client, patient, f"{MON}T09:00:00")
    assert r.status_code == 409 and r.json()["code"] == "slot_taken"


def test_same_time_different_doctor_is_fine(client, patient):
    assert book(client, patient, f"{MON}T09:00:00", doctor_id=1).status_code == 201
    assert book(client, patient, f"{MON}T09:00:00", doctor_id=2).status_code == 201


@pytest.mark.parametrize(
    "start,code",
    [
        (f"{MON}T12:00:00", "outside_working_hours"),  # lunch
        (f"{MON}T17:00:00", "outside_working_hours"),  # after close
        (f"{MON}T16:30:00", None),  # last valid slot
        ("2030-01-12T09:00:00", "outside_working_hours"),  # Saturday
        (f"{MON}T09:15:00", "misaligned_slot"),
        ("2029-12-31T09:00:00", "slot_in_past"),
    ],
)
def test_validation_rules(client, patient, start, code):
    r = book(client, patient, start)
    if code is None:
        assert r.status_code == 201
    else:
        assert r.status_code == 422 and r.json()["code"] == code


def test_booking_within_one_hour_rejected(client, patient, now):
    from datetime import datetime

    now["now"] = datetime(2030, 1, 7, 8, 15)
    assert book(client, patient, f"{MON}T09:00:00").json()["code"] == "too_soon"
    assert book(client, patient, f"{MON}T09:30:00").status_code == 201
    assert f"{MON}T09:00:00" not in slots(client, 1, MON)  # availability agrees


def test_book_unknown_doctor_404_and_other_patient_403(client, patient):
    assert book(client, patient, f"{MON}T09:00:00", doctor_id=99).status_code == 404
    r = client.post("/appointments", json={"doctor_id": 1, "patient_id": 99, "start_time": f"{MON}T09:00:00"})
    assert r.status_code == 403  # can't book on behalf of another id


def test_timezone_aware_input_converted_to_clinic_time(client, patient):
    r = book(client, patient, f"{MON}T06:00:00Z")  # 06:00 UTC == 09:00 Nairobi
    assert r.status_code == 201 and r.json()["start_time"] == f"{MON}T09:00:00"


def test_db_unique_index_blocks_double_booking_even_if_app_check_is_bypassed(client, patient, session_factory):
    book(client, patient, f"{MON}T09:00:00")
    with session_factory() as db:
        first = db.get(Appointment, 1)
        db.add(Appointment(doctor_id=1, patient_id=1, start_time=first.start_time, end_time=first.end_time, status="booked"))
        with pytest.raises(IntegrityError):
            db.commit()


# ---- cancel ----------------------------------------------------------------
def test_cancel_frees_slot_and_allows_rebooking(client, patient):
    appt = book(client, patient, f"{MON}T09:00:00").json()
    r = client.patch(f"/appointments/{appt['id']}/cancel", json={"reason": "Feeling better"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled" and r.json()["cancel_reason"] == "Feeling better"
    assert f"{MON}T09:00:00" in slots(client, 1, MON)
    assert book(client, patient, f"{MON}T09:00:00").status_code == 201


def test_cancel_twice_409_and_missing_404_and_reason_required(client, patient):
    appt = book(client, patient, f"{MON}T09:00:00").json()
    assert client.patch(f"/appointments/{appt['id']}/cancel", json={}).status_code == 422
    assert client.patch(f"/appointments/{appt['id']}/cancel", json={"reason": "x"}).status_code == 200
    r = client.patch(f"/appointments/{appt['id']}/cancel", json={"reason": "x"})
    assert r.status_code == 409 and r.json()["code"] == "already_cancelled"
    assert client.patch("/appointments/999/cancel", json={"reason": "x"}).status_code == 404


# ---- reschedule ------------------------------------------------------------
def test_reschedule_moves_appointment_and_frees_old_slot(client, patient):
    appt = book(client, patient, f"{MON}T09:00:00").json()
    r = client.patch(f"/appointments/{appt['id']}/reschedule", json={"start_time": f"{MON}T10:00:00"})
    assert r.status_code == 200 and r.json()["start_time"] == f"{MON}T10:00:00"
    s = slots(client, 1, MON)
    assert f"{MON}T09:00:00" in s and f"{MON}T10:00:00" not in s


def test_reschedule_to_other_day_and_other_doctor(client, patient):
    appt = book(client, patient, f"{MON}T09:00:00").json()
    r = client.patch(f"/appointments/{appt['id']}/reschedule", json={"start_time": f"{TUE}T09:00:00", "doctor_id": 2})
    assert r.status_code == 200 and r.json()["doctor_id"] == 2


def test_reschedule_validates_like_fresh_booking(client, patient):
    a = book(client, patient, f"{MON}T09:00:00").json()
    book(client, patient, f"{MON}T10:00:00")
    url = f"/appointments/{a['id']}/reschedule"
    assert client.patch(url, json={"start_time": f"{MON}T10:00:00"}).status_code == 409  # taken
    assert client.patch(url, json={"start_time": f"{MON}T12:30:00"}).status_code == 422  # lunch
    assert client.patch(url, json={"start_time": "2020-01-01T09:00:00"}).status_code == 422  # past
    assert client.patch(url, json={"start_time": f"{MON}T09:00:00"}).json()["code"] == "same_slot"
    assert f"{MON}T09:00:00" not in slots(client, 1, MON)  # failed moves leave original intact


def test_reschedule_cancelled_409(client, patient):
    a = book(client, patient, f"{MON}T09:00:00").json()
    client.patch(f"/appointments/{a['id']}/cancel", json={"reason": "x"})
    r = client.patch(f"/appointments/{a['id']}/reschedule", json={"start_time": f"{MON}T10:00:00"})
    assert r.status_code == 409 and r.json()["code"] == "appointment_cancelled"


# ---- patient appointments (bonus) -------------------------------------------
def test_patient_upcoming_sorted_and_excludes_cancelled(client, patient):
    late = book(client, patient, f"{TUE}T11:00:00").json()
    early = book(client, patient, f"{MON}T09:00:00").json()
    gone = book(client, patient, f"{MON}T10:00:00").json()
    client.patch(f"/appointments/{gone['id']}/cancel", json={"reason": "x"})
    r = client.get(f"/patients/{patient['id']}/appointments")
    assert [a["id"] for a in r.json()] == [early["id"], late["id"]]


def test_patient_unknown_404(client, patient):
    assert client.get("/patients/99/appointments").status_code == 404

"""Guards the contract in the assessment brief and keeps the README honest."""
from pathlib import Path

BRIEF = [
    ("post", "/appointments"),
    ("get", "/doctors/{doctor_id}/availability"),
    ("patch", "/appointments/{appointment_id}/cancel"),
    ("patch", "/appointments/{appointment_id}/reschedule"),
    ("get", "/patients/{patient_id}/appointments"),  # bonus
]


def test_brief_endpoints_exist_with_exact_paths_and_methods(client):
    paths = client.get("/openapi.json").json()["paths"]
    for method, path in BRIEF:
        assert path in paths and method in paths[path], f"{method.upper()} {path} missing"


def test_every_route_is_documented_in_readme(client):
    readme = (Path(__file__).parent.parent / "README.md").read_text()
    for path, ops in client.get("/openapi.json").json()["paths"].items():
        for method in ops:
            assert f"{method.upper()} {path}" in readme, f"README does not document {method.upper()} {path}"


def test_brief_error_semantics(client, patient):
    from tests.conftest import MON, book

    a = book(client, patient, f"{MON}T09:00:00").json()
    url = f"/appointments/{a['id']}"
    assert client.patch(f"{url}/cancel", json={"reason": "x"}).status_code == 200
    assert client.patch(f"{url}/cancel", json={"reason": "x"}).status_code == 409  # already cancelled
    assert client.patch(f"{url}/reschedule", json={"start_time": f"{MON}T10:00:00"}).status_code == 409  # cancelled

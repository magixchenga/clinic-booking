def test_root_serves_frontend_and_assets(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Welcome to Clinic" in r.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200
    assert "<script>" not in r.text and "onclick=" not in r.text  # strict CSP: no inline script


def test_hospital_scene_and_role_toggle_present(client):
    html = client.get("/").text
    assert 'class="scene"' in html and 'class="amb"' in html  # animated ambulance scene
    assert 'id="roleSeg"' in html and "Doctor" in html and 'id="dsel"' not in html  # no pre-populated doctor list
    assert 'id="nm"' in html and 'value=' not in html.split('id="nm"')[1].split(">")[0]  # name field starts empty

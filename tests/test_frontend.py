def test_root_serves_frontend_and_assets(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Welcome to Clinic" in r.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200
    assert "<script>" not in r.text and "onclick=" not in r.text  # strict CSP: no inline script


def test_scene_sits_under_the_signin_card_only_and_role_toggle_present(client):
    html = client.get("/").text
    assert html.count('class="scene"') == 1
    assert html.index('id="authForm"') < html.index('class="scene"') < html.index('id="app"')  # under the card, not full-page
    assert 'class="amb"' in html and 'class="crew"' in html and 'class="ambB"' in html  # ambulances + stretcher crew
    assert 'id="roleSeg"' in html and 'id="dsel"' not in html  # role toggle; no pre-populated doctor list
    assert 'value=' not in html.split('id="nm"')[1].split(">")[0]  # name field starts empty

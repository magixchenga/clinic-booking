def test_root_serves_frontend_and_assets(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Welcome to Clinic" in r.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200
    assert "<script>" not in r.text and "onclick=" not in r.text  # strict CSP: no inline script


def test_fullscreen_scene_is_part_of_the_signin_page_only(client):
    import re

    html = client.get("/").text
    assert html.count('class="scene"') == 1
    assert html.index('id="auth"') < html.index('class="scene"') < html.index('id="authForm"') < html.index('id="app"')  # inside #auth, behind the card
    assert 'class="amb"' in html and 'class="crew"' in html and 'class="ambB"' in html  # ambulances + stretcher crew
    css = client.get("/static/app.css").text
    assert re.search(r"\.scene\{[^}]*position:fixed;inset:0;z-index:-1", css)  # covers the whole screen, behind content
    assert 'id="roleBtn"' in html and 'id="roleSeg"' not in html and 'id="dsel"' not in html  # small corner pill, no pre-populated doctor list
    assert 'value=' not in html.split('id="nm"')[1].split(">")[0]  # name field starts empty


def test_assets_are_cache_busted_and_revalidated(client):
    html = client.get("/").text
    assert "/static/app.css?v=" in html and "/static/app.js?v=" in html
    r = client.get("/static/app.css")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"


def test_card_is_compact_and_translucent(client):
    css = client.get("/static/app.css").text
    assert "max-width:340px" in css and "backdrop-filter:blur(26px)" in css and "var(--card) 50%" in css

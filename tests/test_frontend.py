def test_root_serves_frontend_and_assets(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Welcome to Clinic" in r.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200
    assert "<script>" not in r.text and "onclick=" not in r.text  # strict CSP: no inline script

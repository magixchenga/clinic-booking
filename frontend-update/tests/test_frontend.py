def test_root_serves_frontend(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Book your visit" in r.text

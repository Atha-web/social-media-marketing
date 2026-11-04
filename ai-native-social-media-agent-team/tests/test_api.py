import pytest
from fastapi.testclient import TestClient
from app.models import Item


def test_auth_and_approve_flow(fake):
    from app.main import app
    with TestClient(app) as c:
        r = c.get("/", follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login"
        assert c.post("/login", data={"password": "no"}).status_code == 401
        assert c.post("/login", data={"password": "pw"}, follow_redirects=False).status_code == 303
        assert c.get("/").status_code == 200
        assert c.get("/events").status_code == 200
        assert c.get("/results").status_code == 200
        assert c.get("/healthz").text == "ok"


def test_meta_webhook_rejects_bad_signature(fake):
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/webhooks/meta", content=b"{}", headers={"X-Hub-Signature-256": "sha256=x"}).status_code == 403

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

from app import users
from app.db import SessionLocal
from app.main import app
from app.routes.auth import failures
from app.services import auth

PASSWORD = "test-only-password"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-only-secret-that-is-long-enough-for-hs256")
    saved = dict(app.dependency_overrides)
    app.dependency_overrides.clear()  # real login for these tests
    failures.clear()
    with TestClient(app) as client:
        with SessionLocal() as session:
            for role in auth.ROLES:
                users.add(session, role, role, PASSWORD)
        yield client
    app.dependency_overrides.update(saved)


def sign_in(client, name, password=PASSWORD):
    return client.post("/api/auth/login", json={"username": name, "password": password})


def header(client, role):
    return {"Authorization": f"Bearer {sign_in(client, role).json()['token']}"}


def test_everything_needs_a_login(client):
    for path in ["/api/summary", "/api/products", "/api/forecast", "/api/pricing", "/api/news", "/api/auth/me"]:
        assert client.get(path).status_code == 401, path
    assert client.post("/api/assistant", json={"question": "hello"}).status_code == 401
    assert client.get("/api/summary", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    expired = jwt.encode(
        {"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)}, auth._secret(), algorithm="HS256")
    assert client.get("/api/summary", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_roles(client):
    inventory, purchasing = header(client, auth.INVENTORY), header(client, auth.PURCHASING)
    assert client.get("/api/summary", headers=inventory).status_code == 200
    assert client.get("/api/auth/me", headers=purchasing).json()["role"] == auth.PURCHASING
    for who in (inventory, purchasing):
        assert client.post("/api/import", headers=who, files={"file": ("a.csv", b"x")}).status_code == 403
    assert client.post("/api/forecast/run", headers=purchasing).status_code == 403
    assert client.post("/api/pricing/run", headers=inventory).status_code == 403
    assert client.post("/api/news/refresh", headers=inventory).status_code == 403
    assert client.delete("/api/news/adjustments/1", headers=inventory).status_code == 403
    admin = header(client, auth.ADMIN)
    assert client.post("/api/import", headers=admin, files={"file": ("a.csv", b"x")}).status_code == 422


def test_wrong_passwords_lock_the_name(client):
    assert sign_in(client, "nobody").status_code == 401
    for _ in range(5):
        assert sign_in(client, auth.ADMIN, "wrong-password").status_code == 401
    assert sign_in(client, auth.ADMIN).status_code == 429


def test_short_passwords_are_refused():
    with pytest.raises(ValueError):
        auth.hash_password("short")

import re
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import users
from app.db import SessionLocal
from app.main import app
from app.models import User
from app.routes import assistant, data, forecast, news, pricing
from app.routes.auth import failures
from app.services import auth

PASSWORD = "test-only-password"
OPEN_TO_ALL = ("/api/assistant",)  # asking a question changes no business data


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


ROUTES = [r for module in (assistant, data, forecast, news, pricing) for r in module.router.routes]

# Every route that changes something, and who besides the admin may use it.
CHANGES = [
    ("POST", "/api/import", None),
    ("POST", "/api/forecast/run", auth.INVENTORY),
    ("POST", "/api/pricing/run", auth.PURCHASING),
    ("PATCH", "/api/pricing/1", auth.PURCHASING),
    ("POST", "/api/news/refresh", auth.PURCHASING),
    ("POST", "/api/news/adjustments", auth.PURCHASING),
    ("DELETE", "/api/news/adjustments/1", auth.PURCHASING),
]


def test_roles(client):
    """Checks the permission alone, without running the slow or external work behind it."""
    listed = {(method, path.replace("/1", "/{}")) for method, path, _ in CHANGES}
    actual = {
        (method, re.sub(r"\{\w+\}", "{}", route.path))
        for route in ROUTES if route.path not in OPEN_TO_ALL
        for method in route.methods - {"GET", "HEAD"}
    }
    assert actual == listed  # a new route must be added to the table above

    for method, path, owner in CHANGES:
        route = next(
            r for r in ROUTES
            if method in r.methods and re.fullmatch(re.sub(r"\{\w+\}", r"\\d+", r.path), path)
        )
        checks = [d.call for d in route.dependant.dependencies if d.call.__name__ == "check"]
        assert len(checks) == 1, path
        for role in auth.ROLES:
            if role in (auth.ADMIN, owner):
                checks[0](User(role=role))
            else:
                with pytest.raises(HTTPException) as refused:
                    checks[0](User(role=role))
                assert refused.value.status_code == 403, (role, path)

    inventory = header(client, auth.INVENTORY)
    assert client.get("/api/summary", headers=inventory).status_code == 200
    assert client.get("/api/auth/me", headers=inventory).json()["role"] == auth.INVENTORY
    assert client.post("/api/pricing/run", headers=inventory).status_code == 403  # over HTTP too


def test_wrong_passwords_lock_the_name(client):
    assert sign_in(client, "nobody").status_code == 401
    for _ in range(5):
        assert sign_in(client, auth.ADMIN, "wrong-password").status_code == 401
    assert sign_in(client, auth.ADMIN).status_code == 429


def test_short_passwords_are_refused():
    with pytest.raises(ValueError):
        auth.hash_password("short")

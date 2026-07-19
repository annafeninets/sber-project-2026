from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.api.main import app
from app.config.settings import settings
from app.core.models import Base


@pytest.fixture
def client() -> Generator[TestClient]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine)
    Base.metadata.create_all(engine)

    def override_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        if settings.API_KEY:
            test_client.headers["X-API-Key"] = settings.API_KEY
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def test_register_login_refresh_and_me(client: TestClient) -> None:
    credentials = {"email": "User@Example.org", "password": "correct horse battery staple"}

    registered = client.post("/auth/register", json=credentials)
    assert registered.status_code == 201
    assert registered.json()["user"]["email"] == "user@example.org"
    assert registered.json()["accessToken"]
    assert registered.cookies.get("refresh")

    logged_in = client.post("/auth/login", json=credentials)
    assert logged_in.status_code == 200
    access_token = logged_in.json()["accessToken"]
    refresh_token = logged_in.cookies.get("refresh")
    assert refresh_token

    me = client.get("/auth/me", headers={"Authorization": f"Bearer {access_token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "user@example.org"

    refreshed = client.post("/auth/refresh", headers={"Cookie": f"refresh={refresh_token}"})
    assert refreshed.status_code == 200
    assert refreshed.json()["accessToken"] != access_token

    logged_out = client.post("/auth/logout", headers={"Cookie": f"refresh={refreshed.cookies.get('refresh')}"})
    assert logged_out.status_code == 204

    logged_in_again = client.post("/auth/login", json=credentials)
    assert logged_in_again.status_code == 200


def test_wrong_password_is_rejected(client: TestClient) -> None:
    client.post("/auth/register", json={"email": "user@example.org", "password": "correct password"})

    response = client.post("/auth/login", json={"email": "user@example.org", "password": "wrong password"})

    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Invalid email or password"


def test_authenticated_user_can_change_password(client: TestClient) -> None:
    credentials = {"email": "change@example.org", "password": "old correct password"}
    registered = client.post("/auth/register", json=credentials)
    token = registered.json()["accessToken"]

    changed = client.put(
        "/auth/password",
        json={"newPassword": "new correct password"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert changed.status_code == 204
    assert client.post("/auth/login", json=credentials).status_code == 401
    assert (
        client.post(
            "/auth/login",
            json={"email": credentials["email"], "password": "new correct password"},
        ).status_code
        == 200
    )

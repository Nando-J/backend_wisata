import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import auth
import main
from database import get_session
from models import Pengguna


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    monkeypatch.setattr(main, "engine", test_engine)
    monkeypatch.setattr(auth, "JWT_SECRET_KEY", "test-secret-key-with-at-least-32-bytes")

    def get_test_session():
        with Session(test_engine) as session:
            yield session

    main.app.dependency_overrides[get_session] = get_test_session
    try:
        with TestClient(main.app) as test_client:
            with Session(test_engine) as session:
                session.add(
                    Pengguna(
                        nama="Admin Test",
                        email="admin-test@example.test",
                        password_hash=auth.hash_password("admin-test-password"),
                        role="admin",
                    )
                )
                session.commit()
            yield test_client
    finally:
        main.app.dependency_overrides.pop(get_session, None)
        SQLModel.metadata.drop_all(test_engine)
        test_engine.dispose()


@pytest.fixture
def api_headers(client) -> dict[str, str]:
    assert client.get("/").status_code == 200
    with Session(main.engine) as session:
        admin = session.exec(
            select(Pengguna).where(Pengguna.email == "admin-test@example.test")
        ).one()
        token = auth.create_access_token(admin)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def user_headers(client) -> dict[str, str]:
    register = client.post(
        "/auth/register",
        json={
            "nama": "Pengunjung Test",
            "email": "visitor-test@example.test",
            "password": "visitor-test-password",
        },
    )
    assert register.status_code == 201
    login = client.post(
        "/auth/login",
        json={
            "email": "visitor-test@example.test",
            "password": "visitor-test-password",
        },
    )
    assert login.status_code == 200
    token = login.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}

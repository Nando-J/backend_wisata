def test_register_login_and_get_profile(client):
    registration = client.post(
        "/auth/register",
        json={
            "nama": "Siti Pengunjung",
            "email": "SITI@example.test",
            "password": "rahasia-12345",
        },
    )

    assert registration.status_code == 201
    user_data = registration.json()["data"]
    assert user_data["email"] == "siti@example.test"
    assert user_data["role"] == "pengunjung"
    assert "password" not in user_data
    assert "password_hash" not in user_data

    login = client.post(
        "/auth/login",
        json={"email": "siti@example.test", "password": "rahasia-12345"},
    )
    assert login.status_code == 200
    access_token = login.json()["data"]["access_token"]
    assert login.json()["data"]["token_type"] == "bearer"

    profile = client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert profile.status_code == 200
    assert profile.json()["data"]["id"] == user_data["id"]


def test_login_rejects_wrong_password(client):
    client.post(
        "/auth/register",
        json={
            "nama": "Akun Test",
            "email": "akun@example.test",
            "password": "rahasia-12345",
        },
    )

    response = client.post(
        "/auth/login",
        json={"email": "akun@example.test", "password": "password-salah"},
    )

    assert response.status_code == 401


def test_register_does_not_allow_admin_role(client):
    response = client.post(
        "/auth/register",
        json={
            "nama": "Pengunjung",
            "email": "pengunjung@example.test",
            "password": "rahasia-12345",
            "role": "admin",
        },
    )

    assert response.status_code == 201
    assert response.json()["data"]["role"] == "pengunjung"


def test_change_password_requires_current_password(client, user_headers):
    response = client.put(
        "/auth/password",
        headers=user_headers,
        json={
            "password_lama": "visitor-test-password",
            "password_baru": "new-visitor-password",
        },
    )
    assert response.status_code == 200

    old_password_login = client.post(
        "/auth/login",
        json={
            "email": "visitor-test@example.test",
            "password": "visitor-test-password",
        },
    )
    new_password_login = client.post(
        "/auth/login",
        json={
            "email": "visitor-test@example.test",
            "password": "new-visitor-password",
        },
    )
    assert old_password_login.status_code == 401
    assert new_password_login.status_code == 200


def test_invalid_bearer_token_is_rejected(client):
    response = client.get(
        "/auth/me",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )

    assert response.status_code == 401


def test_health_endpoint_is_public(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["message"] == "API Reservasi Wisata aktif"

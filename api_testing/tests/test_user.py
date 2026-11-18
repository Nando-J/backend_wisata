def test_admin_user_crud(client, api_headers):
    create_response = client.post(
        "/users",
        headers=api_headers,
        json={
            "nama": "Akun Baru",
            "email": "baru@example.test",
            "password": "password-12345",
            "role": "pengunjung",
            "aktif": True,
        },
    )
    assert create_response.status_code == 201
    user_id = create_response.json()["data"]["id"]

    all_response = client.get("/users", headers=api_headers)
    assert all_response.status_code == 200
    assert any(user["id"] == user_id for user in all_response.json()["data"])
    assert client.get(f"/users/{user_id}", headers=api_headers).status_code == 200

    update_response = client.put(
        f"/users/{user_id}",
        headers=api_headers,
        json={
            "nama": "Akun Diperbarui",
            "email": "baru@example.test",
            "role": "pengunjung",
            "aktif": True,
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["nama"] == "Akun Diperbarui"

    delete_response = client.delete(f"/users/{user_id}", headers=api_headers)
    assert delete_response.status_code == 200
    assert client.get(f"/users/{user_id}", headers=api_headers).status_code == 404


def test_admin_endpoint_requires_bearer_token(client):
    response = client.get("/users")

    assert response.status_code == 401


def test_regular_user_cannot_manage_categories(client, user_headers):
    response = client.post(
        "/kategori",
        headers=user_headers,
        json={"nama": "Alam", "deskripsi": "Wisata alam"},
    )

    assert response.status_code == 403

def test_crud_kategori(client, api_headers):
    create_response = client.post(
        "/kategori",
        headers=api_headers,
        json={"nama": "Alam", "deskripsi": "Wisata alam"},
    )
    assert create_response.status_code == 201
    kategori_id = create_response.json()["data"]["id"]

    all_response = client.get("/kategori", headers=api_headers)
    assert all_response.status_code == 200
    assert len(all_response.json()["data"]) == 1
    assert client.get(
        f"/kategori/{kategori_id}", headers=api_headers
    ).status_code == 200

    update_response = client.put(
        f"/kategori/{kategori_id}",
        headers=api_headers,
        json={"nama": "Alam Terbuka", "deskripsi": "Wisata alam terbuka"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["nama"] == "Alam Terbuka"

    delete_response = client.delete(
        f"/kategori/{kategori_id}",
        headers=api_headers,
    )
    assert delete_response.status_code == 200
    assert client.get(
        f"/kategori/{kategori_id}", headers=api_headers
    ).status_code == 404


def test_kategori_menolak_nama_duplikat(client, api_headers):
    payload = {"nama": "Alam", "deskripsi": "Wisata alam"}
    assert client.post("/kategori", headers=api_headers, json=payload).status_code == 201

    response = client.post("/kategori", headers=api_headers, json=payload)

    assert response.status_code == 409

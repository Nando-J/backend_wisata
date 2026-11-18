def test_crud_destinasi(client, api_headers):
    kategori_response = client.post(
        "/kategori",
        headers=api_headers,
        json={"nama": "Alam", "deskripsi": "Wisata alam"},
    )
    assert kategori_response.status_code == 201
    kategori_id = kategori_response.json()["data"]["id"]

    destinasi_response = client.post(
        "/destinasi",
        headers=api_headers,
        json={
            "kategori_id": kategori_id,
            "nama": "Pantai Contoh",
            "deskripsi": "Pantai untuk pengujian API",
            "lokasi": "Kabupaten Contoh",
        },
    )
    assert destinasi_response.status_code == 201
    destinasi_id = destinasi_response.json()["data"]["id"]

    list_response = client.get(
        "/destinasi",
        headers=api_headers,
        params={"kategori_id": kategori_id},
    )
    assert list_response.status_code == 200
    assert len(list_response.json()["data"]) == 1
    assert client.get(
        f"/destinasi/{destinasi_id}",
        headers=api_headers,
    ).status_code == 200

    update_response = client.put(
        f"/destinasi/{destinasi_id}",
        headers=api_headers,
        json={
            "kategori_id": kategori_id,
            "nama": "Pantai Contoh Baru",
            "deskripsi": "Pantai yang telah diperbarui",
            "lokasi": "Kota Contoh",
            "aktif": True,
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["nama"] == "Pantai Contoh Baru"

    delete_destinasi = client.delete(
        f"/destinasi/{destinasi_id}",
        headers=api_headers,
    )
    assert delete_destinasi.status_code == 200


def test_destinasi_menolak_kategori_yang_tidak_ada(client, api_headers):
    response = client.post(
        "/destinasi",
        headers=api_headers,
        json={
            "kategori_id": 9999,
            "nama": "Destinasi Contoh",
            "deskripsi": "Destinasi untuk pengujian API",
            "lokasi": "Kota Contoh",
        },
    )

    assert response.status_code == 404
    assert response.json()["message"] == "Kategori tidak ditemukan"

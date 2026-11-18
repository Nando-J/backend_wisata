from datetime import date, timedelta


def test_jadwal_mengelola_kuota(client, api_headers):
    kategori = client.post(
        "/kategori",
        headers=api_headers,
        json={"nama": "Sejarah", "deskripsi": "Wisata sejarah"},
    ).json()["data"]
    destinasi = client.post(
        "/destinasi",
        headers=api_headers,
        json={
            "kategori_id": kategori["id"],
            "nama": "Museum Contoh",
            "deskripsi": "Museum untuk pengujian API",
            "lokasi": "Kota Contoh",
        },
    ).json()["data"]
    tanggal = (date.today() + timedelta(days=7)).isoformat()

    response = client.post(
        "/jadwal",
        headers=api_headers,
        json={
            "destinasi_id": destinasi["id"],
            "tanggal_kunjungan": tanggal,
            "harga_tiket": 25000,
            "kuota": 20,
        },
    )
    assert response.status_code == 201
    jadwal = response.json()["data"]
    assert jadwal["kuota_tersedia"] == 20
    assert client.get("/jadwal", headers=api_headers).status_code == 200
    assert client.get(
        f"/jadwal/{jadwal['id']}", headers=api_headers
    ).status_code == 200

    update_response = client.put(
        f"/jadwal/{jadwal['id']}",
        headers=api_headers,
        json={
            "destinasi_id": destinasi["id"],
            "tanggal_kunjungan": tanggal,
            "harga_tiket": 30000,
            "kuota": 25,
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["kuota_tersedia"] == 25

    delete_response = client.delete(
        f"/jadwal/{jadwal['id']}",
        headers=api_headers,
    )
    assert delete_response.status_code == 200


def test_jadwal_menolak_tanggal_yang_sudah_lewat(client, api_headers):
    kategori = client.post(
        "/kategori",
        headers=api_headers,
        json={"nama": "Budaya", "deskripsi": "Wisata budaya"},
    ).json()["data"]
    destinasi = client.post(
        "/destinasi",
        headers=api_headers,
        json={
            "kategori_id": kategori["id"],
            "nama": "Desa Contoh",
            "deskripsi": "Desa untuk pengujian API",
            "lokasi": "Kabupaten Contoh",
        },
    ).json()["data"]

    response = client.post(
        "/jadwal",
        headers=api_headers,
        json={
            "destinasi_id": destinasi["id"],
            "tanggal_kunjungan": (date.today() - timedelta(days=1)).isoformat(),
            "harga_tiket": 0,
            "kuota": 10,
        },
    )

    assert response.status_code == 422
    assert response.json()["message"] == "Tanggal kunjungan tidak boleh lampau"

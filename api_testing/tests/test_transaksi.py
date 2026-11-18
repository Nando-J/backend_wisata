from datetime import date, timedelta


def buat_pemesanan(client, headers):
    kategori = client.post(
        "/kategori",
        headers=headers,
        json={"nama": "Alam", "deskripsi": "Wisata alam"},
    ).json()["data"]
    destinasi = client.post(
        "/destinasi",
        headers=headers,
        json={
            "kategori_id": kategori["id"],
            "nama": "Taman Contoh",
            "deskripsi": "Taman wisata untuk pengujian",
            "lokasi": "Kabupaten Contoh",
        },
    ).json()["data"]
    jadwal = client.post(
        "/jadwal",
        headers=headers,
        json={
            "destinasi_id": destinasi["id"],
            "tanggal_kunjungan": (date.today() + timedelta(days=7)).isoformat(),
            "harga_tiket": 50000,
            "kuota": 5,
        },
    ).json()["data"]
    response = client.post(
        "/pemesanan",
        headers=headers,
        json={
            "jadwal_id": jadwal["id"],
            "jumlah_tiket": 1,
        },
    )
    assert response.status_code == 201
    return response.json()["data"]


def test_crud_transaksi(client, api_headers):
    pemesanan = buat_pemesanan(client, api_headers)

    all_response = client.get(
        "/transaksi",
        headers=api_headers,
        params={"pemesanan_id": pemesanan["id"]},
    )
    assert all_response.status_code == 200
    assert len(all_response.json()["data"]) == 1

    create_response = client.post(
        "/transaksi",
        headers=api_headers,
        json={
            "pemesanan_id": pemesanan["id"],
            "jumlah": 75000,
            "status": "pembayaran",
        },
    )
    assert create_response.status_code == 201
    transaksi_id = create_response.json()["data"]["id"]
    assert client.get(
        f"/transaksi/{transaksi_id}", headers=api_headers
    ).status_code == 200

    update_response = client.put(
        f"/transaksi/{transaksi_id}",
        headers=api_headers,
        json={
            "pemesanan_id": pemesanan["id"],
            "jumlah": 80000,
            "status": "dikoreksi",
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["jumlah"] == 80000

    delete_response = client.delete(
        f"/transaksi/{transaksi_id}",
        headers=api_headers,
    )
    assert delete_response.status_code == 200
    assert client.get(
        f"/transaksi/{transaksi_id}", headers=api_headers
    ).status_code == 404

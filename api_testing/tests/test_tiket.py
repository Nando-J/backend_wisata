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
            "jumlah_tiket": 2,
        },
    )
    assert response.status_code == 201
    return response.json()["data"], jadwal


def test_crud_tiket(client, api_headers):
    pemesanan, jadwal = buat_pemesanan(client, api_headers)

    all_response = client.get("/tiket", headers=api_headers)
    assert all_response.status_code == 200
    assert len(all_response.json()["data"]) == 2
    tiket_id = pemesanan["tiket"][0]["id"]
    assert client.get(
        f"/tiket/{tiket_id}", headers=api_headers
    ).status_code == 200

    add_response = client.post(
        f"/pemesanan/{pemesanan['id']}/tiket",
        headers=api_headers,
        json={"jumlah_tiket": 1},
    )
    assert add_response.status_code == 201
    tiket_baru_id = add_response.json()["data"][0]["id"]

    cancel_response = client.put(
        f"/tiket/{tiket_baru_id}",
        headers=api_headers,
        json={"status": "dibatalkan"},
    )
    assert cancel_response.status_code == 200
    assert cancel_response.json()["data"]["status"] == "dibatalkan"

    reactivate_response = client.put(
        f"/tiket/{tiket_baru_id}",
        headers=api_headers,
        json={"status": "aktif"},
    )
    assert reactivate_response.status_code == 200

    delete_response = client.delete(
        f"/tiket/{tiket_baru_id}",
        headers=api_headers,
    )
    assert delete_response.status_code == 200
    assert client.get(
        f"/tiket/{tiket_baru_id}", headers=api_headers
    ).status_code == 404
    assert client.get(
        f"/jadwal/{jadwal['id']}", headers=api_headers
    ).json()["data"]["kuota_tersedia"] == 3

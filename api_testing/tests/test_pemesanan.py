from datetime import date, timedelta


def buat_jadwal(client, headers, kuota=10, harga_tiket=50000):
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
            "harga_tiket": harga_tiket,
            "kuota": kuota,
        },
    )
    assert jadwal.status_code == 201
    return jadwal.json()["data"]


def buat_pemesanan(client, headers, jadwal_id, jumlah_tiket):
    return client.post(
        "/pemesanan",
        headers=headers,
        json={
            "jadwal_id": jadwal_id,
            "jumlah_tiket": jumlah_tiket,
        },
    )


def test_pemesanan_membuat_tiket_dan_riwayat_transaksi(client, api_headers):
    jadwal = buat_jadwal(client, api_headers, kuota=5, harga_tiket=50000)

    response = buat_pemesanan(client, api_headers, jadwal["id"], 2)

    assert response.status_code == 201
    pemesanan = response.json()["data"]
    assert pemesanan["jumlah_tiket"] == 2
    assert pemesanan["total_harga"] == 100000
    assert pemesanan["status"] == "menunggu_pembayaran"
    assert len(pemesanan["tiket"]) == 2
    assert all(tiket["status"] == "aktif" for tiket in pemesanan["tiket"])

    transaksi_response = client.get(
        "/transaksi",
        headers=api_headers,
        params={"pemesanan_id": pemesanan["id"]},
    )
    assert transaksi_response.status_code == 200
    assert len(transaksi_response.json()["data"]) == 1

    tiket_response = client.get(
        f"/tiket/kode/{pemesanan['tiket'][0]['kode_tiket']}",
        headers=api_headers,
    )
    assert tiket_response.status_code == 200
    assert tiket_response.json()["data"]["pemesanan_id"] == pemesanan["id"]


def test_pemesanan_menolak_jumlah_tiket_melebihi_kuota(client, api_headers):
    jadwal = buat_jadwal(client, api_headers, kuota=1)

    response = buat_pemesanan(client, api_headers, jadwal["id"], 2)

    assert response.status_code == 409
    assert response.json()["message"] == "Kuota tiket tidak mencukupi"


def test_pembatalan_mengembalikan_kuota_dan_mencatat_transaksi(
    client, api_headers
):
    jadwal = buat_jadwal(client, api_headers, kuota=5)
    pemesanan_response = buat_pemesanan(client, api_headers, jadwal["id"], 2)
    pemesanan = pemesanan_response.json()["data"]

    cancel_response = client.put(
        f"/pemesanan/{pemesanan['id']}",
        headers=api_headers,
        json={
            "jadwal_id": pemesanan["jadwal_id"],
            "jumlah_tiket": pemesanan["jumlah_tiket"],
            "status": "dibatalkan",
        },
    )

    assert cancel_response.status_code == 200
    assert cancel_response.json()["data"]["status"] == "dibatalkan"
    assert all(
        tiket["status"] == "dibatalkan"
        for tiket in cancel_response.json()["data"]["tiket"]
    )

    jadwal_response = client.get(
        f"/jadwal/{jadwal['id']}",
        headers=api_headers,
    )
    assert jadwal_response.json()["data"]["kuota_tersedia"] == 5

    transaksi_response = client.get(
        "/transaksi",
        headers=api_headers,
        params={"pemesanan_id": pemesanan["id"]},
    )
    assert len(transaksi_response.json()["data"]) == 2


def test_status_pemesanan_tidak_boleh_diubah_setelah_dibatalkan(
    client, api_headers
):
    jadwal = buat_jadwal(client, api_headers)
    pemesanan = buat_pemesanan(client, api_headers, jadwal["id"], 1).json()["data"]
    payload = {
        "jadwal_id": pemesanan["jadwal_id"],
        "jumlah_tiket": pemesanan["jumlah_tiket"],
    }
    client.put(
        f"/pemesanan/{pemesanan['id']}",
        headers=api_headers,
        json={**payload, "status": "dibatalkan"},
    )

    response = client.put(
        f"/pemesanan/{pemesanan['id']}",
        headers=api_headers,
        json={**payload, "status": "terkonfirmasi"},
    )

    assert response.status_code == 409


def test_jumlah_tiket_harus_positif(client, api_headers):
    response = client.post(
        "/pemesanan",
        headers=api_headers,
        json={
            "jadwal_id": 1,
            "jumlah_tiket": 0,
        },
    )

    assert response.status_code == 422
    assert response.json()["success"] is False


def test_crud_pemesanan(client, api_headers):
    jadwal = buat_jadwal(client, api_headers, kuota=5)
    create_response = buat_pemesanan(client, api_headers, jadwal["id"], 2)
    assert create_response.status_code == 201
    pemesanan = create_response.json()["data"]
    pemesanan_id = pemesanan["id"]

    all_response = client.get("/pemesanan", headers=api_headers)
    assert all_response.status_code == 200
    assert len(all_response.json()["data"]) == 1
    assert client.get(
        f"/pemesanan/{pemesanan_id}", headers=api_headers
    ).status_code == 200

    update_response = client.put(
        f"/pemesanan/{pemesanan_id}",
        headers=api_headers,
        json={
            "jadwal_id": jadwal["id"],
            "jumlah_tiket": 3,
            "status": "menunggu_pembayaran",
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["jumlah_tiket"] == 3
    assert update_response.json()["data"]["total_harga"] == 150000
    assert len(update_response.json()["data"]["tiket"]) == 3

    delete_response = client.delete(
        f"/pemesanan/{pemesanan_id}",
        headers=api_headers,
    )
    assert delete_response.status_code == 200
    assert client.get(
        f"/pemesanan/{pemesanan_id}", headers=api_headers
    ).status_code == 404
    assert client.get(
        f"/jadwal/{jadwal['id']}", headers=api_headers
    ).json()["data"]["kuota_tersedia"] == jadwal["kuota"]
    assert client.get(
        "/transaksi",
        headers=api_headers,
        params={"pemesanan_id": pemesanan_id},
    ).json()["data"] == []


def test_pemesanan_hanya_bisa_dilihat_oleh_pemilik_atau_admin(
    client, api_headers, user_headers
):
    jadwal = buat_jadwal(client, api_headers, kuota=5)
    create_response = buat_pemesanan(client, user_headers, jadwal["id"], 1)
    assert create_response.status_code == 201
    pemesanan_id = create_response.json()["data"]["id"]

    other_registration = client.post(
        "/auth/register",
        json={
            "nama": "Pengunjung Lain",
            "email": "other-visitor@example.test",
            "password": "other-password-123",
        },
    )
    assert other_registration.status_code == 201
    other_login = client.post(
        "/auth/login",
        json={
            "email": "other-visitor@example.test",
            "password": "other-password-123",
        },
    )
    other_headers = {
        "Authorization": f"Bearer {other_login.json()['data']['access_token']}"
    }

    assert len(client.get("/pemesanan", headers=user_headers).json()["data"]) == 1
    assert client.get(
        f"/pemesanan/{pemesanan_id}", headers=other_headers
    ).status_code == 404
    assert len(client.get("/pemesanan", headers=other_headers).json()["data"]) == 0
    assert len(client.get("/pemesanan", headers=api_headers).json()["data"]) == 1

    tiket = create_response.json()["data"]["tiket"][0]
    transaksi = client.get(
        "/transaksi",
        headers=user_headers,
        params={"pemesanan_id": pemesanan_id},
    ).json()["data"][0]
    assert client.get(
        f"/tiket/{tiket['id']}", headers=other_headers
    ).status_code == 404
    assert client.get("/tiket", headers=other_headers).json()["data"] == []
    assert client.get(
        f"/transaksi/{transaksi['id']}", headers=other_headers
    ).status_code == 404
    assert client.get("/transaksi", headers=other_headers).json()["data"] == []


def test_pengunjung_tidak_bisa_mengonfirmasi_pesanannya_sendiri(
    client, user_headers, api_headers
):
    jadwal = buat_jadwal(client, api_headers, kuota=5)
    pemesanan = buat_pemesanan(client, user_headers, jadwal["id"], 1).json()["data"]
    payload = {
        "jadwal_id": pemesanan["jadwal_id"],
        "jumlah_tiket": pemesanan["jumlah_tiket"],
        "status": "terkonfirmasi",
    }

    response = client.put(
        f"/pemesanan/{pemesanan['id']}",
        headers=user_headers,
        json=payload,
    )

    assert response.status_code == 403

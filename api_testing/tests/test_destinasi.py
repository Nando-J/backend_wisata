from sqlalchemy import inspect, text
from sqlmodel import create_engine

import main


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
    assert list_response.json()["data"][0]["foto_url"] is None
    assert client.get(
        f"/destinasi/{destinasi_id}",
        headers=api_headers,
    ).json()["data"]["foto_url"] is None

    foto_url = "https://images.unsplash.com/photo-1596402184320-417e7178b2cd"
    update_response = client.put(
        f"/destinasi/{destinasi_id}",
        headers=api_headers,
        json={
            "kategori_id": kategori_id,
            "nama": "Pantai Contoh Baru",
            "deskripsi": "Pantai yang telah diperbarui",
            "lokasi": "Kota Contoh",
            "aktif": True,
            "foto_url": foto_url,
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["data"]["nama"] == "Pantai Contoh Baru"
    assert update_response.json()["data"]["foto_url"] == foto_url

    create_with_foto = client.post(
        "/destinasi",
        headers=api_headers,
        json={
            "kategori_id": kategori_id,
            "nama": "Candi Contoh",
            "deskripsi": "Candi untuk pengujian API",
            "lokasi": "Kabupaten Contoh",
            "foto_url": foto_url,
        },
    )
    assert create_with_foto.status_code == 201
    assert create_with_foto.json()["data"]["foto_url"] == foto_url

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


def test_migrasi_destinasi_lama_menambahkan_foto_url_nullable(
    monkeypatch,
):
    test_engine = create_engine("sqlite://")
    try:
        with test_engine.begin() as connection:
            connection.execute(
                text(
                    "CREATE TABLE destinasi ("
                    "id INTEGER PRIMARY KEY, "
                    "nama VARCHAR(150) NOT NULL)"
                )
            )
            connection.execute(
                text("INSERT INTO destinasi (id, nama) VALUES (1, 'Destinasi lama')")
            )

        monkeypatch.setattr(main, "engine", test_engine)
        main._migrate_existing_destinasi()
        main._migrate_existing_destinasi()

        columns = {
            column["name"]: column
            for column in inspect(test_engine).get_columns("destinasi")
        }
        assert columns["foto_url"]["nullable"] is True
        with test_engine.connect() as connection:
            foto_url = connection.execute(
                text("SELECT foto_url FROM destinasi WHERE id = 1")
            ).scalar_one()
        assert foto_url is None
    finally:
        test_engine.dispose()

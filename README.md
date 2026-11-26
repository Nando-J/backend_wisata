# API Reservasi Wisata

Backend REST API untuk kategori, destinasi, jadwal kunjungan, akun pengguna,
pemesanan tiket, dan transaksi. Pengguna masuk dengan email/password dan
mengakses endpoint terlindungi memakai Bearer access token.

## Konfigurasi dan menjalankan API

1. Pastikan MySQL aktif dan database sudah dibuat:

   ```sql
   CREATE DATABASE reservasi_wisata CHARACTER SET utf8mb4;
   ```

2. Salin `.env.example` menjadi `.env`, lalu sesuaikan konfigurasi database.
   Buat secret token acak dengan:

   ```powershell
   .\venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   Masukkan hasilnya ke `JWT_SECRET_KEY`. Isi `BOOTSTRAP_ADMIN_EMAIL` dan
   `BOOTSTRAP_ADMIN_PASSWORD` untuk membuat akun admin pertama. Jangan commit
   `.env`.
3. Aktifkan virtual environment dan pasang dependency:

   ```powershell
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

4. Jalankan API dari folder project:

   ```powershell
   uvicorn main:app --reload --host 127.0.0.1 --port 8001
   ```

5. Buka `http://127.0.0.1:8001/docs`. Jalankan `POST /auth/login`, salin
   `access_token` dari respons, lalu masukkan sebagai Bearer token melalui
   tombol **Authorize**.

Saat startup, tabel baru dibuat otomatis. Jika tabel `pemesanan` lama belum
memiliki kolom `user_id`, API menambahkannya sebagai kolom nullable agar data
lama tetap ada. Jika tabel `destinasi` lama belum memiliki kolom `foto_url`,
API juga menambahkannya sebagai kolom nullable; migrasi SQL manual tersedia di
`migrations/20261119_add_foto_url_to_destinasi.sql`. Pemesanan lama tanpa
pemilik hanya dapat dilihat admin.

Field `foto_url` pada destinasi bersifat opsional (maksimal 500 karakter).
Client dapat mengirimkannya saat membuat atau memperbarui destinasi; jika
tidak dikirim, nilai respons adalah `null`.

## Registrasi dan login

Registrasi publik selalu mendapat role `pengunjung`; pengguna tidak dapat
menjadikan dirinya admin lewat request registrasi. Akun admin pertama dibuat
dari variabel bootstrap di `.env`. Admin dapat mengelola akun berikutnya melalui
CRUD `/users`.

- `POST /auth/register`: daftar dengan `nama`, `email`, dan `password`.
- `POST /auth/login`: login dengan `email` dan `password`; respons memberi
  `access_token`.
- `GET /auth/me`: lihat akun aktif.
- `PUT /auth/me`: ubah `nama` dan `email`.
- `PUT /auth/password`: ubah password dengan mengirim `password_lama` dan
  `password_baru`.
- `GET/POST /users`, `GET/PUT/DELETE /users/{id}`: CRUD pengguna khusus admin.

Password disimpan dalam bentuk hash bcrypt, tidak pernah dikembalikan dalam
respons. Access token Bearer berlaku selama 8 jam. Perubahan data password
memerlukan login kembali setelah token kedaluwarsa.

## Endpoint

| Resource | GET all | GET by ID | POST | PUT | DELETE |
|---|---|---|---|---|---|
| Pengguna (admin) | `/users` | `/users/{id}` | `/users` | `/users/{id}` | `/users/{id}` |
| Kategori (tulis: admin) | `/kategori` | `/kategori/{id}` | `/kategori` | `/kategori/{id}` | `/kategori/{id}` |
| Destinasi (tulis: admin) | `/destinasi` | `/destinasi/{id}` | `/destinasi` | `/destinasi/{id}` | `/destinasi/{id}` |
| Jadwal (tulis: admin) | `/jadwal` | `/jadwal/{id}` | `/jadwal` | `/jadwal/{id}` | `/jadwal/{id}` |
| Pemesanan (pemilik/admin) | `/pemesanan` | `/pemesanan/{id}` | `/pemesanan` | `/pemesanan/{id}` | `/pemesanan/{id}` |
| Tiket (pemilik/admin) | `/tiket` | `/tiket/{id}` | `/pemesanan/{id}/tiket` | `/tiket/{id}` | `/tiket/{id}` |
| Transaksi (baca: pemilik/admin; tulis: admin) | `/transaksi` | `/transaksi/{id}` | `/transaksi` | `/transaksi/{id}` | `/transaksi/{id}` |

Kategori, destinasi, dan jadwal bisa dibaca tanpa login. Operasi lainnya
memerlukan `Authorization: Bearer <access_token>`. Pengunjung hanya dapat
membaca atau mengubah pemesanan, tiket, dan transaksi miliknya sendiri; admin
dapat mengakses seluruh data.

### Alur pemesanan

1. Ambil kategori, destinasi, dan jadwal. Misalnya `GET /jadwal?destinasi_id=1`.
2. Login, lalu buat pemesanan dengan `POST /pemesanan`:

   ```json
   {
     "jadwal_id": 1,
     "jumlah_tiket": 2
   }
   ```

   Identitas pemesan diambil dari akun Bearer yang login. Backend menghitung
   total harga, mengurangi kuota, membuat tiket, dan mencatat transaksi.
3. Tambah tiket tanpa mengirim ulang data pemesan melalui
   `POST /pemesanan/{id}/tiket` dengan body `{"jumlah_tiket": 1}`.
4. Ubah jumlah, jadwal, atau status melalui `PUT /pemesanan/{id}` dengan field
   `jadwal_id`, `jumlah_tiket`, dan `status`. Status: `menunggu_pembayaran`,
   `terkonfirmasi`, `dibatalkan`. Hanya admin yang dapat mengonfirmasi; pemilik
   dapat membatalkan. Pembatalan mengembalikan kuota.
5. Lihat tiket dengan `GET /pemesanan/{id}/tiket` dan transaksi dengan
   `GET /transaksi?pemesanan_id={id}`.

Menghapus pemesanan akan menghapus tiket dan transaksi terkait serta
mengembalikan kuota. CRUD transaksi mengubah catatan riwayat; gunakan
pengubahan/penghapusan transaksi dengan hati-hati. Integrasi payment gateway
belum termasuk.

## Menjalankan pengujian

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

Test memakai SQLite sementara, membuat token test, dan tidak mengakses MySQL.

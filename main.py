from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import date
import os
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import inspect, text
from sqlmodel import Session, SQLModel, select

from auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_admin,
    validate_auth_config,
    verify_password,
)
from database import engine, get_session
from models import (
    ApiResponse,
    Destinasi,
    DestinasiCreate,
    DestinasiRead,
    DestinasiUpdate,
    JadwalBase,
    JadwalKunjungan,
    JadwalRead,
    Kategori,
    KategoriBase,
    KategoriRead,
    LoginRequest,
    LoginResponse,
    PasswordUpdate,
    Pemesanan,
    PemesananCreate,
    PemesananRead,
    PemesananUpdate,
    Pengguna,
    PenggunaCreate,
    PenggunaRead,
    PenggunaUpdate,
    ProfilUpdate,
    RegisterRequest,
    Tiket,
    TiketRead,
    TiketTambah,
    TiketUpdate,
    Transaksi,
    TransaksiCreate,
    TransaksiRead,
    TransaksiUpdate,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    validate_auth_config()
    SQLModel.metadata.create_all(engine)
    _migrate_existing_bookings()
    _migrate_existing_destinasi()
    _create_bootstrap_admin()
    yield


app = FastAPI(
    title="API Reservasi Wisata",
    description=(
        "REST API untuk pengelolaan kategori, destinasi, jadwal kunjungan, "
        "pemesanan tiket, dan riwayat transaksi."
    ),
    version="1.0.0",
    openapi_tags=[
        {"name": "Umum"},
        {"name": "Autentikasi"},
        {"name": "Pengguna"},
        {"name": "Kategori"},
        {"name": "Destinasi"},
        {"name": "Jadwal Kunjungan"},
        {"name": "Pemesanan"},
        {"name": "Tiket"},
        {"name": "Transaksi"},
    ],
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "message": "Data tidak valid",
            "path": request.url.path,
            "detail": jsonable_encoder(exc.errors()),
        },
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(
    request: Request, exc: HTTPException
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "message": exc.detail,
            "path": request.url.path,
        },
        headers=exc.headers,
    )


def _pemesanan_read(session: Session, pemesanan: Pemesanan) -> dict:
    tiket = session.exec(
        select(Tiket).where(Tiket.pemesanan_id == pemesanan.id)
    ).all()
    return {
        "id": pemesanan.id,
        "kode_pemesanan": pemesanan.kode_pemesanan,
        "nama_pemesan": pemesanan.nama_pemesan,
        "email": pemesanan.email,
        "user_id": pemesanan.user_id,
        "jadwal_id": pemesanan.jadwal_id,
        "jumlah_tiket": pemesanan.jumlah_tiket,
        "total_harga": pemesanan.total_harga,
        "status": pemesanan.status,
        "dibuat_pada": pemesanan.dibuat_pada,
        "tiket": tiket,
    }


def _assert_booking_access(pemesanan: Pemesanan, current_user: Pengguna) -> None:
    if current_user.role != "admin" and pemesanan.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Pemesanan tidak ditemukan")


def _buat_transaksi(pemesanan: Pemesanan, status: str) -> Transaksi:
    if pemesanan.id is None:
        raise RuntimeError("Pemesanan harus disimpan sebelum transaksi dibuat")
    return Transaksi(
        kode_transaksi=f"TRX-{uuid4().hex[:16].upper()}",
        pemesanan_id=pemesanan.id,
        jumlah=pemesanan.total_harga,
        status=status,
    )


def _create_bootstrap_admin() -> None:
    email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
    name = os.getenv("BOOTSTRAP_ADMIN_NAME", "Administrator")
    if not email and not password:
        return
    if not email or len(password.encode("utf-8")) < 8 or len(password.encode("utf-8")) > 72:
        raise RuntimeError(
            "BOOTSTRAP_ADMIN_EMAIL dan password 8-72 byte harus diatur bersama"
        )

    with Session(engine) as session:
        existing = session.exec(
            select(Pengguna).where(Pengguna.email == email)
        ).first()
        if existing:
            if existing.role != "admin":
                raise RuntimeError(
                    "BOOTSTRAP_ADMIN_EMAIL sudah dipakai akun non-admin"
                )
            return

        admin = Pengguna(
            nama=name,
            email=email,
            password_hash=hash_password(password),
            role="admin",
        )
        session.add(admin)
        session.commit()


def _migrate_existing_bookings() -> None:
    inspector = inspect(engine)
    if "pemesanan" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("pemesanan")}
    if "user_id" in columns:
        return

    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE pemesanan ADD COLUMN user_id INTEGER NULL"))
        if engine.dialect.name == "mysql":
            connection.execute(
                text("CREATE INDEX ix_pemesanan_user_id ON pemesanan (user_id)")
            )
            connection.execute(
                text(
                    "ALTER TABLE pemesanan "
                    "ADD CONSTRAINT fk_pemesanan_user_id_pengguna "
                    "FOREIGN KEY (user_id) REFERENCES pengguna (id)"
                )
            )


def _migrate_existing_destinasi() -> None:
    inspector = inspect(engine)
    if "destinasi" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("destinasi")}
    if "foto_url" in columns:
        return

    with engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE destinasi ADD COLUMN foto_url VARCHAR(500) NULL")
        )


@app.get("/", tags=["Umum"])
def home() -> dict[str, str]:
    return {"message": "API Reservasi Wisata aktif"}


@app.post(
    "/auth/register",
    response_model=ApiResponse[PenggunaRead],
    status_code=201,
    tags=["Autentikasi"],
)
def register(payload: RegisterRequest, session: Session = Depends(get_session)) -> dict:
    existing = session.exec(
        select(Pengguna).where(Pengguna.email == payload.email)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email sudah terdaftar")

    user = Pengguna(
        nama=payload.nama,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="pengunjung",
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return {
        "success": True,
        "message": "Registrasi berhasil",
        "data": PenggunaRead.model_validate(user),
    }


@app.post(
    "/auth/login",
    response_model=ApiResponse[LoginResponse],
    tags=["Autentikasi"],
)
def login(payload: LoginRequest, session: Session = Depends(get_session)) -> dict:
    user = session.exec(
        select(Pengguna).where(Pengguna.email == payload.email)
    ).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email atau password salah")
    if not user.aktif:
        raise HTTPException(status_code=403, detail="Akun tidak aktif")

    return {
        "success": True,
        "message": "Login berhasil",
        "data": {
            "access_token": create_access_token(user),
            "token_type": "bearer",
            "user": PenggunaRead.model_validate(user),
        },
    }


@app.get(
    "/auth/me",
    response_model=ApiResponse[PenggunaRead],
    tags=["Autentikasi"],
)
def get_my_profile(current_user: Pengguna = Depends(get_current_user)) -> dict:
    return {
        "success": True,
        "message": "Data akun berhasil diambil",
        "data": PenggunaRead.model_validate(current_user),
    }


@app.put(
    "/auth/me",
    response_model=ApiResponse[PenggunaRead],
    tags=["Autentikasi"],
)
def update_my_profile(
    payload: ProfilUpdate,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    existing = session.exec(
        select(Pengguna).where(
            Pengguna.email == payload.email,
            Pengguna.id != current_user.id,
        )
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email sudah digunakan akun lain")

    current_user.nama = payload.nama
    current_user.email = payload.email
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return {
        "success": True,
        "message": "Profil berhasil diperbarui",
        "data": PenggunaRead.model_validate(current_user),
    }


@app.put(
    "/auth/password",
    response_model=ApiResponse[dict[str, bool]],
    tags=["Autentikasi"],
)
def update_my_password(
    payload: PasswordUpdate,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    if not verify_password(payload.password_lama, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Password lama tidak sesuai")
    if verify_password(payload.password_baru, current_user.password_hash):
        raise HTTPException(
            status_code=422,
            detail="Password baru harus berbeda dari password lama",
        )

    current_user.password_hash = hash_password(payload.password_baru)
    session.add(current_user)
    session.commit()
    return {
        "success": True,
        "message": "Password berhasil diperbarui",
        "data": {"updated": True},
    }


@app.get(
    "/users",
    response_model=ApiResponse[list[PenggunaRead]],
    tags=["Pengguna"],
    dependencies=[Depends(require_admin)],
)
def get_users(session: Session = Depends(get_session)) -> dict:
    users = session.exec(select(Pengguna).order_by(Pengguna.id)).all()
    return {
        "success": True,
        "message": "Data pengguna berhasil diambil",
        "data": [PenggunaRead.model_validate(user) for user in users],
    }


@app.post(
    "/users",
    response_model=ApiResponse[PenggunaRead],
    status_code=201,
    tags=["Pengguna"],
    dependencies=[Depends(require_admin)],
)
def create_user(
    payload: PenggunaCreate, session: Session = Depends(get_session)
) -> dict:
    existing = session.exec(
        select(Pengguna).where(Pengguna.email == payload.email)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email sudah terdaftar")

    user = Pengguna(
        nama=payload.nama,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        aktif=payload.aktif,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return {
        "success": True,
        "message": "Pengguna berhasil ditambahkan",
        "data": PenggunaRead.model_validate(user),
    }


@app.get(
    "/users/{user_id}",
    response_model=ApiResponse[PenggunaRead],
    tags=["Pengguna"],
    dependencies=[Depends(require_admin)],
)
def get_user(user_id: int, session: Session = Depends(get_session)) -> dict:
    user = session.get(Pengguna, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan")
    return {
        "success": True,
        "message": "Data pengguna berhasil diambil",
        "data": PenggunaRead.model_validate(user),
    }


@app.put(
    "/users/{user_id}",
    response_model=ApiResponse[PenggunaRead],
    tags=["Pengguna"],
)
def update_user(
    user_id: int,
    payload: PenggunaUpdate,
    current_admin: Pengguna = Depends(require_admin),
    session: Session = Depends(get_session),
) -> dict:
    user = session.get(Pengguna, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan")
    if user.id == current_admin.id and (not payload.aktif or payload.role != "admin"):
        raise HTTPException(
            status_code=409,
            detail="Admin tidak dapat menonaktifkan atau menurunkan role akunnya sendiri",
        )
    duplicate = session.exec(
        select(Pengguna).where(
            Pengguna.email == payload.email,
            Pengguna.id != user_id,
        )
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Email sudah digunakan akun lain")

    user.nama = payload.nama
    user.email = payload.email
    user.role = payload.role
    user.aktif = payload.aktif
    session.add(user)
    session.commit()
    session.refresh(user)
    return {
        "success": True,
        "message": "Pengguna berhasil diubah",
        "data": PenggunaRead.model_validate(user),
    }


@app.delete(
    "/users/{user_id}",
    response_model=ApiResponse[PenggunaRead],
    tags=["Pengguna"],
)
def delete_user(
    user_id: int,
    current_admin: Pengguna = Depends(require_admin),
    session: Session = Depends(get_session),
) -> dict:
    user = session.get(Pengguna, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan")
    if user.id == current_admin.id:
        raise HTTPException(status_code=409, detail="Admin tidak dapat menghapus akunnya sendiri")
    booking = session.exec(
        select(Pemesanan).where(Pemesanan.user_id == user_id)
    ).first()
    if booking:
        raise HTTPException(
            status_code=409,
            detail="Pengguna memiliki riwayat pemesanan dan tidak dapat dihapus",
        )

    data = PenggunaRead.model_validate(user)
    session.delete(user)
    session.commit()
    return {
        "success": True,
        "message": "Pengguna berhasil dihapus",
        "data": data,
    }


@app.get(
    "/kategori",
    response_model=ApiResponse[list[KategoriRead]],
    tags=["Kategori"],
)
def get_kategori(session: Session = Depends(get_session)) -> dict:
    data = session.exec(select(Kategori).order_by(Kategori.nama)).all()
    return {"success": True, "message": "Data kategori berhasil diambil", "data": data}


@app.post(
    "/kategori",
    response_model=ApiResponse[KategoriRead],
    status_code=201,
    tags=["Kategori"],
    dependencies=[Depends(require_admin)],
)
def create_kategori(
    payload: KategoriBase, session: Session = Depends(get_session)
) -> dict:
    existing = session.exec(
        select(Kategori).where(Kategori.nama == payload.nama)
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Nama kategori sudah digunakan")

    kategori = Kategori.model_validate(payload)
    session.add(kategori)
    session.commit()
    session.refresh(kategori)
    return {"success": True, "message": "Kategori berhasil ditambahkan", "data": kategori}


@app.get(
    "/kategori/{kategori_id}",
    response_model=ApiResponse[KategoriRead],
    tags=["Kategori"],
)
def get_kategori_by_id(
    kategori_id: int, session: Session = Depends(get_session)
) -> dict:
    kategori = session.get(Kategori, kategori_id)
    if not kategori:
        raise HTTPException(status_code=404, detail="Kategori tidak ditemukan")
    return {"success": True, "message": "Data kategori berhasil diambil", "data": kategori}


@app.put(
    "/kategori/{kategori_id}",
    response_model=ApiResponse[KategoriRead],
    tags=["Kategori"],
    dependencies=[Depends(require_admin)],
)
def update_kategori(
    kategori_id: int,
    payload: KategoriBase,
    session: Session = Depends(get_session),
) -> dict:
    kategori = session.get(Kategori, kategori_id)
    if not kategori:
        raise HTTPException(status_code=404, detail="Kategori tidak ditemukan")

    duplicate = session.exec(
        select(Kategori).where(
            Kategori.nama == payload.nama,
            Kategori.id != kategori_id,
        )
    ).first()
    if duplicate:
        raise HTTPException(status_code=409, detail="Nama kategori sudah digunakan")

    kategori.nama = payload.nama
    kategori.deskripsi = payload.deskripsi
    session.add(kategori)
    session.commit()
    session.refresh(kategori)
    return {"success": True, "message": "Kategori berhasil diubah", "data": kategori}


@app.delete(
    "/kategori/{kategori_id}",
    response_model=ApiResponse[KategoriRead],
    tags=["Kategori"],
    dependencies=[Depends(require_admin)],
)
def delete_kategori(
    kategori_id: int, session: Session = Depends(get_session)
) -> dict:
    kategori = session.get(Kategori, kategori_id)
    if not kategori:
        raise HTTPException(status_code=404, detail="Kategori tidak ditemukan")

    destination = session.exec(
        select(Destinasi).where(Destinasi.kategori_id == kategori_id)
    ).first()
    if destination:
        raise HTTPException(
            status_code=409,
            detail="Kategori masih digunakan oleh destinasi",
        )

    data = KategoriRead.model_validate(kategori)
    session.delete(kategori)
    session.commit()
    return {"success": True, "message": "Kategori berhasil dihapus", "data": data}


@app.get(
    "/destinasi",
    response_model=ApiResponse[list[DestinasiRead]],
    tags=["Destinasi"],
)
def get_destinasi(
    kategori_id: int | None = None,
    session: Session = Depends(get_session),
) -> dict:
    statement = select(Destinasi).order_by(Destinasi.nama)
    if kategori_id is not None:
        statement = statement.where(Destinasi.kategori_id == kategori_id)
    data = session.exec(statement).all()
    return {"success": True, "message": "Data destinasi berhasil diambil", "data": data}


@app.post(
    "/destinasi",
    response_model=ApiResponse[DestinasiRead],
    status_code=201,
    tags=["Destinasi"],
    dependencies=[Depends(require_admin)],
)
def create_destinasi(
    payload: DestinasiCreate, session: Session = Depends(get_session)
) -> dict:
    kategori = session.get(Kategori, payload.kategori_id)
    if not kategori:
        raise HTTPException(status_code=404, detail="Kategori tidak ditemukan")

    destinasi = Destinasi.model_validate(payload)
    session.add(destinasi)
    session.commit()
    session.refresh(destinasi)
    return {
        "success": True,
        "message": "Destinasi berhasil ditambahkan",
        "data": destinasi,
    }


@app.get(
    "/destinasi/{destinasi_id}",
    response_model=ApiResponse[DestinasiRead],
    tags=["Destinasi"],
)
def get_destinasi_by_id(
    destinasi_id: int, session: Session = Depends(get_session)
) -> dict:
    destinasi = session.get(Destinasi, destinasi_id)
    if not destinasi:
        raise HTTPException(status_code=404, detail="Destinasi tidak ditemukan")
    return {
        "success": True,
        "message": "Data destinasi berhasil diambil",
        "data": destinasi,
    }


@app.put(
    "/destinasi/{destinasi_id}",
    response_model=ApiResponse[DestinasiRead],
    tags=["Destinasi"],
    dependencies=[Depends(require_admin)],
)
def update_destinasi(
    destinasi_id: int,
    payload: DestinasiUpdate,
    session: Session = Depends(get_session),
) -> dict:
    destinasi = session.get(Destinasi, destinasi_id)
    if not destinasi:
        raise HTTPException(status_code=404, detail="Destinasi tidak ditemukan")
    if not session.get(Kategori, payload.kategori_id):
        raise HTTPException(status_code=404, detail="Kategori tidak ditemukan")

    destinasi.kategori_id = payload.kategori_id
    destinasi.nama = payload.nama
    destinasi.deskripsi = payload.deskripsi
    destinasi.lokasi = payload.lokasi
    destinasi.foto_url = payload.foto_url
    destinasi.aktif = payload.aktif
    session.add(destinasi)
    session.commit()
    session.refresh(destinasi)
    return {"success": True, "message": "Destinasi berhasil diubah", "data": destinasi}


@app.delete(
    "/destinasi/{destinasi_id}",
    response_model=ApiResponse[DestinasiRead],
    tags=["Destinasi"],
    dependencies=[Depends(require_admin)],
)
def delete_destinasi(
    destinasi_id: int, session: Session = Depends(get_session)
) -> dict:
    destinasi = session.get(Destinasi, destinasi_id)
    if not destinasi:
        raise HTTPException(status_code=404, detail="Destinasi tidak ditemukan")

    jadwal = session.exec(
        select(JadwalKunjungan).where(
            JadwalKunjungan.destinasi_id == destinasi_id
        )
    ).first()
    if jadwal:
        raise HTTPException(
            status_code=409,
            detail="Destinasi masih memiliki jadwal kunjungan",
        )

    data = DestinasiRead.model_validate(destinasi)
    session.delete(destinasi)
    session.commit()
    return {"success": True, "message": "Destinasi berhasil dihapus", "data": data}


@app.get(
    "/jadwal",
    response_model=ApiResponse[list[JadwalRead]],
    tags=["Jadwal Kunjungan"],
)
def get_jadwal(
    destinasi_id: int | None = None,
    tanggal: date | None = None,
    session: Session = Depends(get_session),
) -> dict:
    statement = select(JadwalKunjungan).order_by(JadwalKunjungan.tanggal_kunjungan)
    if destinasi_id is not None:
        statement = statement.where(JadwalKunjungan.destinasi_id == destinasi_id)
    if tanggal is not None:
        statement = statement.where(JadwalKunjungan.tanggal_kunjungan == tanggal)
    data = session.exec(statement).all()
    return {"success": True, "message": "Data jadwal berhasil diambil", "data": data}


@app.post(
    "/jadwal",
    response_model=ApiResponse[JadwalRead],
    status_code=201,
    tags=["Jadwal Kunjungan"],
    dependencies=[Depends(require_admin)],
)
def create_jadwal(
    payload: JadwalBase, session: Session = Depends(get_session)
) -> dict:
    destinasi = session.get(Destinasi, payload.destinasi_id)
    if not destinasi or not destinasi.aktif:
        raise HTTPException(status_code=404, detail="Destinasi aktif tidak ditemukan")
    if payload.tanggal_kunjungan < date.today():
        raise HTTPException(status_code=422, detail="Tanggal kunjungan tidak boleh lampau")

    jadwal = JadwalKunjungan.model_validate(
        {**payload.model_dump(), "kuota_tersedia": payload.kuota}
    )
    session.add(jadwal)
    session.commit()
    session.refresh(jadwal)
    return {"success": True, "message": "Jadwal berhasil ditambahkan", "data": jadwal}


@app.get(
    "/jadwal/{jadwal_id}",
    response_model=ApiResponse[JadwalRead],
    tags=["Jadwal Kunjungan"],
)
def get_jadwal_by_id(jadwal_id: int, session: Session = Depends(get_session)) -> dict:
    jadwal = session.get(JadwalKunjungan, jadwal_id)
    if not jadwal:
        raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan")
    return {"success": True, "message": "Data jadwal berhasil diambil", "data": jadwal}


@app.put(
    "/jadwal/{jadwal_id}",
    response_model=ApiResponse[JadwalRead],
    tags=["Jadwal Kunjungan"],
    dependencies=[Depends(require_admin)],
)
def update_jadwal(
    jadwal_id: int,
    payload: JadwalBase,
    session: Session = Depends(get_session),
) -> dict:
    jadwal = session.get(JadwalKunjungan, jadwal_id)
    if not jadwal:
        raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan")
    destinasi = session.get(Destinasi, payload.destinasi_id)
    if not destinasi or not destinasi.aktif:
        raise HTTPException(status_code=404, detail="Destinasi aktif tidak ditemukan")
    if payload.tanggal_kunjungan < date.today():
        raise HTTPException(status_code=422, detail="Tanggal kunjungan tidak boleh lampau")

    tiket_terjual = jadwal.kuota - jadwal.kuota_tersedia
    if payload.kuota < tiket_terjual:
        raise HTTPException(
            status_code=409,
            detail="Kuota baru tidak boleh kurang dari tiket yang sudah dipesan",
        )

    jadwal.destinasi_id = payload.destinasi_id
    jadwal.tanggal_kunjungan = payload.tanggal_kunjungan
    jadwal.harga_tiket = payload.harga_tiket
    jadwal.kuota = payload.kuota
    jadwal.kuota_tersedia = payload.kuota - tiket_terjual
    session.add(jadwal)
    session.commit()
    session.refresh(jadwal)
    return {"success": True, "message": "Jadwal berhasil diubah", "data": jadwal}


@app.delete(
    "/jadwal/{jadwal_id}",
    response_model=ApiResponse[JadwalRead],
    tags=["Jadwal Kunjungan"],
    dependencies=[Depends(require_admin)],
)
def delete_jadwal(jadwal_id: int, session: Session = Depends(get_session)) -> dict:
    jadwal = session.get(JadwalKunjungan, jadwal_id)
    if not jadwal:
        raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan")
    pemesanan = session.exec(
        select(Pemesanan).where(Pemesanan.jadwal_id == jadwal_id)
    ).first()
    if pemesanan:
        raise HTTPException(
            status_code=409,
            detail="Jadwal memiliki riwayat pemesanan dan tidak dapat dihapus",
        )

    data = JadwalRead.model_validate(jadwal)
    session.delete(jadwal)
    session.commit()
    return {"success": True, "message": "Jadwal berhasil dihapus", "data": data}


@app.get(
    "/pemesanan",
    response_model=ApiResponse[list[PemesananRead]],
    tags=["Pemesanan"],
)
def get_pemesanan(
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    statement = select(Pemesanan).order_by(Pemesanan.dibuat_pada.desc())
    if current_user.role != "admin":
        statement = statement.where(Pemesanan.user_id == current_user.id)
    pemesanan = session.exec(statement).all()
    data = [_pemesanan_read(session, item) for item in pemesanan]
    return {"success": True, "message": "Data pemesanan berhasil diambil", "data": data}


@app.post(
    "/pemesanan",
    response_model=ApiResponse[PemesananRead],
    status_code=201,
    tags=["Pemesanan"],
)
def create_pemesanan(
    payload: PemesananCreate,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    if current_user.id is None:
        raise HTTPException(status_code=401, detail="Akun tidak valid")
    jadwal = session.exec(
        select(JadwalKunjungan)
        .where(JadwalKunjungan.id == payload.jadwal_id)
        .with_for_update()
    ).first()
    if not jadwal:
        raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan")
    destinasi = session.get(Destinasi, jadwal.destinasi_id)
    if not destinasi or not destinasi.aktif:
        raise HTTPException(status_code=409, detail="Destinasi tidak aktif")
    if jadwal.tanggal_kunjungan < date.today():
        raise HTTPException(status_code=409, detail="Jadwal kunjungan sudah lewat")
    if payload.jumlah_tiket > jadwal.kuota_tersedia:
        raise HTTPException(status_code=409, detail="Kuota tiket tidak mencukupi")

    pemesanan = Pemesanan(
        kode_pemesanan=f"RSV-{uuid4().hex[:16].upper()}",
        nama_pemesan=current_user.nama,
        email=current_user.email,
        user_id=current_user.id,
        jadwal_id=payload.jadwal_id,
        jumlah_tiket=payload.jumlah_tiket,
        total_harga=jadwal.harga_tiket * payload.jumlah_tiket,
        status="menunggu_pembayaran",
    )
    jadwal.kuota_tersedia -= payload.jumlah_tiket
    session.add(pemesanan)
    session.add(jadwal)
    session.flush()
    if pemesanan.id is None:
        raise RuntimeError("Pemesanan tidak memperoleh ID setelah disimpan")

    tickets = [
        Tiket(
            kode_tiket=f"TKT-{uuid4().hex[:16].upper()}",
            pemesanan_id=pemesanan.id,
        )
        for _ in range(payload.jumlah_tiket)
    ]
    session.add_all(tickets)
    session.add(_buat_transaksi(pemesanan, "menunggu_pembayaran"))
    session.commit()
    session.refresh(pemesanan)
    return {
        "success": True,
        "message": "Pemesanan berhasil dibuat",
        "data": _pemesanan_read(session, pemesanan),
    }


@app.get(
    "/pemesanan/{pemesanan_id}",
    response_model=ApiResponse[PemesananRead],
    tags=["Pemesanan"],
)
def get_pemesanan_by_id(
    pemesanan_id: int,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    pemesanan = session.get(Pemesanan, pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=404, detail="Pemesanan tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)
    return {
        "success": True,
        "message": "Data pemesanan berhasil diambil",
        "data": _pemesanan_read(session, pemesanan),
    }


@app.put(
    "/pemesanan/{pemesanan_id}",
    response_model=ApiResponse[PemesananRead],
    tags=["Pemesanan"],
)
def update_pemesanan(
    pemesanan_id: int,
    payload: PemesananUpdate,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    pemesanan = session.get(Pemesanan, pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=404, detail="Pemesanan tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)
    allowed_status = {
        "menunggu_pembayaran": {
            "menunggu_pembayaran",
            "terkonfirmasi",
            "dibatalkan",
        },
        "terkonfirmasi": {"terkonfirmasi", "dibatalkan"},
    }
    if payload.status not in allowed_status.get(pemesanan.status, set()):
        raise HTTPException(
            status_code=409,
            detail=(
                f"Status {pemesanan.status} tidak dapat diubah "
                f"menjadi {payload.status}"
            ),
        )
    if payload.status == "terkonfirmasi" and current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Hanya admin yang dapat mengonfirmasi pemesanan",
        )

    jadwal_lama = session.get(JadwalKunjungan, pemesanan.jadwal_id)
    if not jadwal_lama:
        raise HTTPException(status_code=409, detail="Jadwal pemesanan tidak ditemukan")

    if pemesanan.status == "menunggu_pembayaran":
        jadwal_baru = session.get(JadwalKunjungan, payload.jadwal_id)
        if not jadwal_baru:
            raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan")
        destinasi = session.get(Destinasi, jadwal_baru.destinasi_id)
        if not destinasi or not destinasi.aktif:
            raise HTTPException(status_code=409, detail="Destinasi tidak aktif")
        if jadwal_baru.tanggal_kunjungan < date.today():
            raise HTTPException(status_code=409, detail="Jadwal kunjungan sudah lewat")

        if jadwal_lama.id == jadwal_baru.id:
            kuota_tersedia = jadwal_lama.kuota_tersedia + pemesanan.jumlah_tiket
            if payload.jumlah_tiket > kuota_tersedia:
                raise HTTPException(status_code=409, detail="Kuota tiket tidak mencukupi")
            jadwal_lama.kuota_tersedia = kuota_tersedia - payload.jumlah_tiket
        else:
            if payload.jumlah_tiket > jadwal_baru.kuota_tersedia:
                raise HTTPException(status_code=409, detail="Kuota tiket tidak mencukupi")
            jadwal_lama.kuota_tersedia += pemesanan.jumlah_tiket
            jadwal_baru.kuota_tersedia -= payload.jumlah_tiket
            session.add(jadwal_lama)

        tickets = session.exec(
            select(Tiket).where(
                Tiket.pemesanan_id == pemesanan_id,
                Tiket.status == "aktif",
            )
        ).all()
        if len(tickets) > payload.jumlah_tiket:
            for ticket in tickets[payload.jumlah_tiket:]:
                session.delete(ticket)
        elif len(tickets) < payload.jumlah_tiket:
            for _ in range(payload.jumlah_tiket - len(tickets)):
                session.add(
                    Tiket(
                        kode_tiket=f"TKT-{uuid4().hex[:16].upper()}",
                        pemesanan_id=pemesanan_id,
                    )
                )

        total_harga = jadwal_baru.harga_tiket * payload.jumlah_tiket
    else:
        if (
            payload.jadwal_id != pemesanan.jadwal_id
            or payload.jumlah_tiket != pemesanan.jumlah_tiket
        ):
            raise HTTPException(
                status_code=409,
                detail="Jadwal dan jumlah tiket hanya dapat diubah sebelum konfirmasi",
            )
        jadwal_baru = jadwal_lama
        total_harga = pemesanan.total_harga

    pemesanan.jadwal_id = payload.jadwal_id
    pemesanan.jumlah_tiket = payload.jumlah_tiket
    pemesanan.total_harga = total_harga
    pemesanan.status = payload.status

    if payload.status == "dibatalkan":
        jadwal_baru.kuota_tersedia = min(
            jadwal_baru.kuota,
            jadwal_baru.kuota_tersedia + pemesanan.jumlah_tiket,
        )
        tickets = session.exec(
            select(Tiket).where(Tiket.pemesanan_id == pemesanan_id)
        ).all()
        for ticket in tickets:
            ticket.status = "dibatalkan"
            session.add(ticket)

    session.add(jadwal_baru)
    session.add(pemesanan)
    transaction_status = (
        payload.status
        if payload.status != "menunggu_pembayaran"
        else "pemesanan_diubah"
    )
    session.add(_buat_transaksi(pemesanan, transaction_status))
    session.commit()
    session.refresh(pemesanan)
    return {
        "success": True,
        "message": "Pemesanan berhasil diubah",
        "data": _pemesanan_read(session, pemesanan),
    }


@app.delete(
    "/pemesanan/{pemesanan_id}",
    response_model=ApiResponse[PemesananRead],
    tags=["Pemesanan"],
)
def delete_pemesanan(
    pemesanan_id: int,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    pemesanan = session.get(Pemesanan, pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=404, detail="Pemesanan tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)

    data = _pemesanan_read(session, pemesanan)
    if pemesanan.status != "dibatalkan":
        jadwal = session.get(JadwalKunjungan, pemesanan.jadwal_id)
        if not jadwal:
            raise HTTPException(status_code=409, detail="Jadwal pemesanan tidak ditemukan")
        jadwal.kuota_tersedia = min(
            jadwal.kuota,
            jadwal.kuota_tersedia + pemesanan.jumlah_tiket,
        )
        session.add(jadwal)

    tickets = session.exec(
        select(Tiket).where(Tiket.pemesanan_id == pemesanan_id)
    ).all()
    transactions = session.exec(
        select(Transaksi).where(Transaksi.pemesanan_id == pemesanan_id)
    ).all()
    for ticket in tickets:
        session.delete(ticket)
    for transaction in transactions:
        session.delete(transaction)
    session.flush()
    session.delete(pemesanan)
    session.commit()
    return {
        "success": True,
        "message": "Pemesanan dan data terkait berhasil dihapus",
        "data": data,
    }


@app.get(
    "/pemesanan/{pemesanan_id}/tiket",
    response_model=ApiResponse[list[TiketRead]],
    tags=["Tiket"],
)
def get_tiket_pemesanan(
    pemesanan_id: int,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    pemesanan = session.get(Pemesanan, pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=404, detail="Pemesanan tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)
    tiket = session.exec(
        select(Tiket).where(Tiket.pemesanan_id == pemesanan_id)
    ).all()
    return {"success": True, "message": "Tiket berhasil diambil", "data": tiket}


@app.post(
    "/pemesanan/{pemesanan_id}/tiket",
    response_model=ApiResponse[list[TiketRead]],
    status_code=201,
    tags=["Tiket"],
)
def tambah_tiket_pemesanan(
    pemesanan_id: int,
    payload: TiketTambah,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    pemesanan = session.get(Pemesanan, pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=404, detail="Pemesanan tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)
    if pemesanan.status == "dibatalkan":
        raise HTTPException(
            status_code=409,
            detail="Tiket tidak dapat ditambahkan ke pemesanan yang dibatalkan",
        )

    jadwal = session.get(JadwalKunjungan, pemesanan.jadwal_id)
    if not jadwal:
        raise HTTPException(status_code=409, detail="Jadwal pemesanan tidak ditemukan")
    if jadwal.tanggal_kunjungan < date.today():
        raise HTTPException(status_code=409, detail="Jadwal kunjungan sudah lewat")
    if payload.jumlah_tiket > jadwal.kuota_tersedia:
        raise HTTPException(status_code=409, detail="Kuota tiket tidak mencukupi")

    tiket_baru = [
        Tiket(
            kode_tiket=f"TKT-{uuid4().hex[:16].upper()}",
            pemesanan_id=pemesanan_id,
        )
        for _ in range(payload.jumlah_tiket)
    ]
    jadwal.kuota_tersedia -= payload.jumlah_tiket
    pemesanan.jumlah_tiket += payload.jumlah_tiket
    pemesanan.total_harga += jadwal.harga_tiket * payload.jumlah_tiket
    session.add(jadwal)
    session.add(pemesanan)
    session.add_all(tiket_baru)
    session.flush()
    session.add(_buat_transaksi(pemesanan, "tiket_ditambahkan"))
    session.commit()
    return {
        "success": True,
        "message": "Tiket berhasil ditambahkan ke pemesanan",
        "data": tiket_baru,
    }


@app.get(
    "/tiket",
    response_model=ApiResponse[list[TiketRead]],
    tags=["Tiket"],
)
def get_all_tiket(
    pemesanan_id: int | None = Query(default=None),
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    statement = select(Tiket).order_by(Tiket.id)
    if pemesanan_id is not None:
        statement = statement.where(Tiket.pemesanan_id == pemesanan_id)
    if current_user.role != "admin":
        statement = statement.join(Pemesanan).where(
            Pemesanan.user_id == current_user.id
        )
    tiket = session.exec(statement).all()
    return {"success": True, "message": "Data tiket berhasil diambil", "data": tiket}


@app.get(
    "/tiket/kode/{kode_tiket}",
    response_model=ApiResponse[TiketRead],
    tags=["Tiket"],
)
def get_tiket_by_code(
    kode_tiket: str,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    tiket = session.exec(select(Tiket).where(Tiket.kode_tiket == kode_tiket)).first()
    if not tiket:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    pemesanan = session.get(Pemesanan, tiket.pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)
    return {"success": True, "message": "Data tiket berhasil diambil", "data": tiket}


@app.get(
    "/tiket/{tiket_id}",
    response_model=ApiResponse[TiketRead],
    tags=["Tiket"],
)
def get_tiket_by_id(
    tiket_id: int,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    tiket = session.get(Tiket, tiket_id)
    if not tiket:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    pemesanan = session.get(Pemesanan, tiket.pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)
    return {"success": True, "message": "Data tiket berhasil diambil", "data": tiket}


@app.put(
    "/tiket/{tiket_id}",
    response_model=ApiResponse[TiketRead],
    tags=["Tiket"],
)
def update_tiket(
    tiket_id: int,
    payload: TiketUpdate,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    tiket = session.get(Tiket, tiket_id)
    if not tiket:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    if tiket.status == payload.status:
        raise HTTPException(status_code=409, detail="Status tiket tidak berubah")

    pemesanan = session.get(Pemesanan, tiket.pemesanan_id)
    if not pemesanan or pemesanan.status == "dibatalkan":
        raise HTTPException(
            status_code=409,
            detail="Pemesanan tiket tidak aktif",
        )
    _assert_booking_access(pemesanan, current_user)
    jadwal = session.get(JadwalKunjungan, pemesanan.jadwal_id)
    if not jadwal:
        raise HTTPException(status_code=409, detail="Jadwal pemesanan tidak ditemukan")

    if payload.status == "dibatalkan":
        if pemesanan.jumlah_tiket <= 1:
            raise HTTPException(
                status_code=409,
                detail="Gunakan penghapusan pemesanan untuk membatalkan tiket terakhir",
            )
        pemesanan.jumlah_tiket -= 1
        pemesanan.total_harga -= jadwal.harga_tiket
        jadwal.kuota_tersedia = min(jadwal.kuota, jadwal.kuota_tersedia + 1)
        transaction_status = "tiket_dibatalkan"
    else:
        if jadwal.kuota_tersedia < 1:
            raise HTTPException(status_code=409, detail="Kuota tiket tidak mencukupi")
        pemesanan.jumlah_tiket += 1
        pemesanan.total_harga += jadwal.harga_tiket
        jadwal.kuota_tersedia -= 1
        transaction_status = "tiket_diaktifkan"

    tiket.status = payload.status
    session.add(tiket)
    session.add(pemesanan)
    session.add(jadwal)
    session.add(_buat_transaksi(pemesanan, transaction_status))
    session.commit()
    session.refresh(tiket)
    return {"success": True, "message": "Tiket berhasil diubah", "data": tiket}


@app.delete(
    "/tiket/{tiket_id}",
    response_model=ApiResponse[TiketRead],
    tags=["Tiket"],
)
def delete_tiket(
    tiket_id: int,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    tiket = session.get(Tiket, tiket_id)
    if not tiket:
        raise HTTPException(status_code=404, detail="Tiket tidak ditemukan")
    data = TiketRead.model_validate(tiket)
    pemesanan = session.get(Pemesanan, tiket.pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=409, detail="Pemesanan tiket tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)

    if tiket.status == "aktif" and pemesanan.status != "dibatalkan":
        if pemesanan.jumlah_tiket <= 1:
            raise HTTPException(
                status_code=409,
                detail="Gunakan penghapusan pemesanan untuk menghapus tiket terakhir",
            )
        jadwal = session.get(JadwalKunjungan, pemesanan.jadwal_id)
        if not jadwal:
            raise HTTPException(status_code=409, detail="Jadwal pemesanan tidak ditemukan")
        pemesanan.jumlah_tiket -= 1
        pemesanan.total_harga -= jadwal.harga_tiket
        jadwal.kuota_tersedia = min(jadwal.kuota, jadwal.kuota_tersedia + 1)
        session.add(jadwal)
        session.add(pemesanan)
        session.add(_buat_transaksi(pemesanan, "tiket_dihapus"))

    session.delete(tiket)
    session.commit()
    return {"success": True, "message": "Tiket berhasil dihapus", "data": data}


@app.get(
    "/transaksi",
    response_model=ApiResponse[list[TransaksiRead]],
    tags=["Transaksi"],
)
def get_transaksi(
    pemesanan_id: int | None = Query(default=None),
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    statement = select(Transaksi).order_by(Transaksi.dibuat_pada.desc())
    if pemesanan_id is not None:
        statement = statement.where(Transaksi.pemesanan_id == pemesanan_id)
    if current_user.role != "admin":
        statement = statement.join(Pemesanan).where(
            Pemesanan.user_id == current_user.id
        )
    transaksi = session.exec(statement).all()
    return {
        "success": True,
        "message": "Riwayat transaksi berhasil diambil",
        "data": transaksi,
    }


@app.post(
    "/transaksi",
    response_model=ApiResponse[TransaksiRead],
    status_code=201,
    tags=["Transaksi"],
    dependencies=[Depends(require_admin)],
)
def create_transaksi(
    payload: TransaksiCreate, session: Session = Depends(get_session)
) -> dict:
    if not session.get(Pemesanan, payload.pemesanan_id):
        raise HTTPException(status_code=404, detail="Pemesanan tidak ditemukan")
    transaksi = Transaksi(
        kode_transaksi=f"TRX-{uuid4().hex[:16].upper()}",
        pemesanan_id=payload.pemesanan_id,
        jumlah=payload.jumlah,
        status=payload.status,
    )
    session.add(transaksi)
    session.commit()
    session.refresh(transaksi)
    return {
        "success": True,
        "message": "Transaksi berhasil ditambahkan",
        "data": transaksi,
    }


@app.get(
    "/transaksi/{transaksi_id}",
    response_model=ApiResponse[TransaksiRead],
    tags=["Transaksi"],
)
def get_transaksi_by_id(
    transaksi_id: int,
    current_user: Pengguna = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> dict:
    transaksi = session.get(Transaksi, transaksi_id)
    if not transaksi:
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")
    pemesanan = session.get(Pemesanan, transaksi.pemesanan_id)
    if not pemesanan:
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")
    _assert_booking_access(pemesanan, current_user)
    return {
        "success": True,
        "message": "Data transaksi berhasil diambil",
        "data": transaksi,
    }


@app.put(
    "/transaksi/{transaksi_id}",
    response_model=ApiResponse[TransaksiRead],
    tags=["Transaksi"],
    dependencies=[Depends(require_admin)],
)
def update_transaksi(
    transaksi_id: int,
    payload: TransaksiUpdate,
    session: Session = Depends(get_session),
) -> dict:
    transaksi = session.get(Transaksi, transaksi_id)
    if not transaksi:
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")
    if not session.get(Pemesanan, payload.pemesanan_id):
        raise HTTPException(status_code=404, detail="Pemesanan tidak ditemukan")

    transaksi.pemesanan_id = payload.pemesanan_id
    transaksi.jumlah = payload.jumlah
    transaksi.status = payload.status
    session.add(transaksi)
    session.commit()
    session.refresh(transaksi)
    return {
        "success": True,
        "message": "Transaksi berhasil diubah",
        "data": transaksi,
    }


@app.delete(
    "/transaksi/{transaksi_id}",
    response_model=ApiResponse[TransaksiRead],
    tags=["Transaksi"],
    dependencies=[Depends(require_admin)],
)
def delete_transaksi(
    transaksi_id: int, session: Session = Depends(get_session)
) -> dict:
    transaksi = session.get(Transaksi, transaksi_id)
    if not transaksi:
        raise HTTPException(status_code=404, detail="Transaksi tidak ditemukan")

    data = TransaksiRead.model_validate(transaksi)
    session.delete(transaksi)
    session.commit()
    return {
        "success": True,
        "message": "Transaksi berhasil dihapus",
        "data": data,
    }

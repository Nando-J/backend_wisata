from datetime import date, datetime, timezone
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, field_validator
from sqlmodel import Field, SQLModel


T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    success: bool
    message: str
    data: T


class Pengguna(SQLModel, table=True):
    __tablename__ = "pengguna"

    id: int | None = Field(default=None, primary_key=True)
    nama: str = Field(min_length=2, max_length=150)
    email: str = Field(max_length=255, unique=True, index=True)
    password_hash: str = Field(max_length=255)
    role: str = Field(default="pengunjung", max_length=20)
    aktif: bool = True
    dibuat_pada: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RegisterRequest(SQLModel):
    nama: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or "." not in normalized.rsplit("@", 1)[-1]:
            raise ValueError("Format email tidak valid")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password maksimal 72 byte")
        return value


class LoginRequest(SQLModel):
    email: str
    password: str = Field(min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class ProfilUpdate(SQLModel):
    nama: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=255)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or "." not in normalized.rsplit("@", 1)[-1]:
            raise ValueError("Format email tidak valid")
        return normalized


class PasswordUpdate(SQLModel):
    password_lama: str = Field(min_length=1, max_length=72)
    password_baru: str = Field(min_length=8, max_length=72)

    @field_validator("password_baru")
    @classmethod
    def validate_password_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password maksimal 72 byte")
        return value


class PenggunaCreate(RegisterRequest):
    role: Literal["pengunjung", "admin"] = "pengunjung"
    aktif: bool = True


class PenggunaUpdate(SQLModel):
    nama: str = Field(min_length=2, max_length=150)
    email: str = Field(min_length=5, max_length=255)
    role: Literal["pengunjung", "admin"]
    aktif: bool

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or "." not in normalized.rsplit("@", 1)[-1]:
            raise ValueError("Format email tidak valid")
        return normalized


class PenggunaRead(SQLModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nama: str
    email: str
    role: Literal["pengunjung", "admin"]
    aktif: bool
    dibuat_pada: datetime


class LoginResponse(SQLModel):
    access_token: str
    token_type: str = "bearer"
    user: PenggunaRead


class KategoriBase(SQLModel):
    nama: str = Field(min_length=2, max_length=100)
    deskripsi: str | None = Field(default=None, max_length=500)


class Kategori(KategoriBase, table=True):
    __tablename__ = "kategori"

    id: int | None = Field(default=None, primary_key=True)


class KategoriRead(KategoriBase):
    model_config = ConfigDict(from_attributes=True)

    id: int


class DestinasiBase(SQLModel):
    kategori_id: int = Field(foreign_key="kategori.id")
    nama: str = Field(min_length=2, max_length=150)
    deskripsi: str = Field(min_length=5, max_length=2000)
    lokasi: str = Field(min_length=2, max_length=200)
    foto_url: str | None = Field(default=None, max_length=500)


class Destinasi(DestinasiBase, table=True):
    __tablename__ = "destinasi"

    id: int | None = Field(default=None, primary_key=True)
    aktif: bool = True


class DestinasiCreate(DestinasiBase):
    aktif: bool = True


class DestinasiUpdate(DestinasiBase):
    aktif: bool = True


class DestinasiRead(DestinasiBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    aktif: bool


class JadwalBase(SQLModel):
    destinasi_id: int = Field(foreign_key="destinasi.id")
    tanggal_kunjungan: date
    harga_tiket: int = Field(ge=0)
    kuota: int = Field(gt=0)


class JadwalKunjungan(JadwalBase, table=True):
    __tablename__ = "jadwal_kunjungan"

    id: int | None = Field(default=None, primary_key=True)
    kuota_tersedia: int = Field(ge=0)


class JadwalRead(JadwalBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kuota_tersedia: int


class Pemesanan(SQLModel, table=True):
    __tablename__ = "pemesanan"

    id: int | None = Field(default=None, primary_key=True)
    kode_pemesanan: str = Field(max_length=32, unique=True, index=True)
    nama_pemesan: str = Field(max_length=150)
    email: str = Field(max_length=255)
    user_id: int | None = Field(
        default=None,
        foreign_key="pengguna.id",
        index=True,
    )
    jadwal_id: int = Field(foreign_key="jadwal_kunjungan.id", index=True)
    jumlah_tiket: int = Field(gt=0)
    total_harga: int = Field(ge=0)
    status: str = Field(default="menunggu_pembayaran", max_length=32)
    dibuat_pada: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class PemesananCreate(SQLModel):
    jadwal_id: int
    jumlah_tiket: int = Field(gt=0)


class PemesananUpdate(SQLModel):
    jadwal_id: int
    jumlah_tiket: int = Field(gt=0)
    status: Literal["menunggu_pembayaran", "terkonfirmasi", "dibatalkan"]


class Tiket(SQLModel, table=True):
    __tablename__ = "tiket"

    id: int | None = Field(default=None, primary_key=True)
    kode_tiket: str = Field(max_length=32, unique=True, index=True)
    pemesanan_id: int = Field(foreign_key="pemesanan.id", index=True)
    status: str = Field(default="aktif", max_length=24)
    dibuat_pada: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TiketRead(SQLModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kode_tiket: str
    pemesanan_id: int
    status: str
    dibuat_pada: datetime


class TiketUpdate(SQLModel):
    status: Literal["aktif", "dibatalkan"]


class TiketTambah(SQLModel):
    jumlah_tiket: int = Field(gt=0)


class PemesananRead(SQLModel):
    id: int
    kode_pemesanan: str
    nama_pemesan: str
    email: str
    user_id: int | None
    jadwal_id: int
    jumlah_tiket: int
    total_harga: int
    status: str
    dibuat_pada: datetime
    tiket: list[TiketRead]


class Transaksi(SQLModel, table=True):
    __tablename__ = "transaksi"

    id: int | None = Field(default=None, primary_key=True)
    kode_transaksi: str = Field(max_length=32, unique=True, index=True)
    pemesanan_id: int = Field(foreign_key="pemesanan.id", index=True)
    jumlah: int = Field(ge=0)
    status: str = Field(max_length=32)
    dibuat_pada: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TransaksiRead(SQLModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    kode_transaksi: str
    pemesanan_id: int
    jumlah: int
    status: str
    dibuat_pada: datetime


class TransaksiCreate(SQLModel):
    pemesanan_id: int
    jumlah: int = Field(ge=0)
    status: str = Field(min_length=3, max_length=32)


class TransaksiUpdate(TransaksiCreate):
    pass

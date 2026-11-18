import os
from collections.abc import Iterator

from dotenv import load_dotenv
from sqlmodel import Session, create_engine


load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "mysql+pymysql://root:@localhost/reservasi_wisata?charset=utf8mb4",
)
engine = create_engine(
    DATABASE_URL,
    echo=os.getenv("SQL_ECHO", "false").lower() == "true",
)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session

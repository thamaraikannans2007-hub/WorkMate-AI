from functools import lru_cache
from typing import Generator

from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings


def create_database_engine(database_url: SecretStr | str) -> Engine:
    raw_url = (
        database_url.get_secret_value()
        if isinstance(database_url, SecretStr)
        else database_url
    )
    if not raw_url.strip():
        raise ValueError("DATABASE_URL must contain a Neon PostgreSQL connection URL.")

    try:
        url = make_url(raw_url)
    except ArgumentError as exc:
        raise ValueError(
            "DATABASE_URL is not a valid PostgreSQL connection URL."
        ) from exc

    if url.drivername in {"postgres", "postgresql"}:
        url = url.set(drivername="postgresql+psycopg")
    elif url.drivername != "postgresql+psycopg":
        raise ValueError("DATABASE_URL must use PostgreSQL with Psycopg 3.")

    return create_engine(url, pool_pre_ping=True, hide_parameters=True)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    if settings.database_url is None:
        raise RuntimeError("Set DATABASE_URL in the environment or backend/.env.")
    return create_database_engine(settings.database_url)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def get_database_session() -> Generator[Session, None, None]:
    with get_session_factory()() as session:
        yield session

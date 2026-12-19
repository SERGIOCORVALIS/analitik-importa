"""SQL persistence entrypoint.

``DATABASE_URL``:
- пусто / ``sqlite:///…`` → файл SQLite (dev/test);
- ``postgresql://…`` / ``postgres://…`` → PostgreSQL через пул psycopg.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlparse

from analitik_importa.config import ROOT_DIR, get_settings

SQL_ENTITIES = (
    "users",
    "sessions",
    "consent_records",
    "shops",
    "payments",
    "support_messages",
    "products",
    "stock_moves",
    "purchases",
    "expenses",
)


@dataclass(frozen=True, slots=True)
class DatabaseConfig:
    """Разобранный DATABASE_URL."""

    dialect: str  # sqlite | postgresql
    sqlite_path: Path | None
    url: str


def default_sqlite_path() -> Path:
    env = (os.environ.get("ANALITIK_DB") or "").strip()
    if env:
        return Path(env)
    return ROOT_DIR / "data" / "analitik.db"


def parse_database_url(url: str | None = None) -> DatabaseConfig:
    """Разобрать DATABASE_URL. Пустой URL → локальный SQLite."""
    raw = (url if url is not None else (get_settings().database_url or "")).strip()
    if not raw:
        path = default_sqlite_path()
        return DatabaseConfig(dialect="sqlite", sqlite_path=path, url=f"sqlite:///{path.as_posix()}")

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme in ("postgres", "postgresql"):
        dsn = raw
        if scheme == "postgres":
            dsn = "postgresql" + raw[len("postgres") :]
        return DatabaseConfig(dialect="postgresql", sqlite_path=None, url=dsn)
    if scheme in ("", "sqlite"):
        path_str = unquote(parsed.path or "")
        if parsed.netloc and not path_str.startswith("/"):
            path_str = f"/{parsed.netloc}{path_str}"
        if path_str.startswith("/") and len(path_str) > 2 and path_str[2] == ":":
            path_str = path_str.lstrip("/")
        if not path_str or path_str == "/":
            path = default_sqlite_path()
        else:
            path = Path(path_str)
            if not path.is_absolute():
                path = (ROOT_DIR / path).resolve()
        return DatabaseConfig(dialect="sqlite", sqlite_path=path, url=raw)

    raise RuntimeError(f"Неподдерживаемый DATABASE_URL scheme: {scheme!r}")


def resolve_sqlite_path(url: str | None = None) -> Path:
    cfg = parse_database_url(url)
    if cfg.sqlite_path is None:
        raise RuntimeError("SQLite path is required")
    return cfg.sqlite_path


def get_book():
    """Единая точка: Book по DATABASE_URL (SQLite или PostgreSQL)."""
    from analitik_importa.storage import Book

    return Book()

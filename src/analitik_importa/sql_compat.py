"""Совместимый SQL-слой: SQLite для dev/test, PostgreSQL как канон продакшена."""

from __future__ import annotations

import re
import threading
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

ID_TABLES = frozenset(
    {
        "stock_moves",
        "purchases",
        "expenses",
        "user_tasks",
        "site_orders",
        "reply_templates",
        "mp_messages",
        "mp_reviews",
        "shops",
        "support_messages",
        "sync_runs",
        "alerts_log",
        "niche_sku_links",
        "users",
        "sessions",
        "consent_records",
        "payments",
        "password_resets",
        "staff_audit_log",
        "landing_events",
    }
)

_INSERT_TABLE = re.compile(r"^\s*INSERT\s+(?:OR\s+IGNORE\s+)?INTO\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.I)
_MONEY_COLS = ("cost_rub", "amount_rub", "price_rub", "amount", "unit_cny", "cargo_rub", "other_rub")

_pool_lock = threading.Lock()
_pool: Any = None
_pool_dsn: str = ""


class CompatRow(Mapping[str, Any]):
    """Строка с доступом по имени и по индексу, как sqlite3.Row."""

    def __init__(self, columns: Sequence[str], values: Sequence[Any]) -> None:
        self._columns = tuple(columns)
        self._values = tuple(values)
        self._map = {columns[i]: values[i] for i in range(len(columns))}

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return self._map[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._columns)

    def __len__(self) -> int:
        return len(self._columns)

    def keys(self) -> tuple[str, ...]:  # type: ignore[override]
        return self._columns


class CompatCursor:
    def __init__(self, cursor: Any, *, lastrowid: int | None = None) -> None:
        self._cursor = cursor
        self.lastrowid = lastrowid if lastrowid is not None else getattr(cursor, "lastrowid", None)
        self.rowcount = int(getattr(cursor, "rowcount", 0) or 0)

    def fetchone(self) -> CompatRow | None:
        raw = self._cursor.fetchone()
        if raw is None:
            return None
        return _as_row(self._cursor, raw)

    def fetchall(self) -> list[CompatRow]:
        return [_as_row(self._cursor, raw) for raw in self._cursor.fetchall()]


def _as_row(cursor: Any, raw: Any) -> CompatRow:
    if isinstance(raw, CompatRow):
        return raw
    if isinstance(raw, Mapping):
        cols = list(raw.keys())
        return CompatRow(cols, [raw[c] for c in cols])
    description = getattr(cursor, "description", None) or ()
    cols = [d[0] for d in description]
    return CompatRow(cols, list(raw))


def sqlite_schema_to_postgres(schema: str) -> str:
    text = schema.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY")
    text = text.replace(" COLLATE NOCASE", "")
    text = text.replace(" REAL ", " DOUBLE PRECISION ")
    for col in _MONEY_COLS:
        text = text.replace(f"{col} DOUBLE PRECISION", f"{col} NUMERIC(14,2)")
    return text


def adapt_sql(sql: str, *, dialect: str, args: Any) -> str:
    if dialect != "postgresql":
        return sql
    out = sql.replace("INSERT OR IGNORE INTO", "INSERT INTO")
    if "INSERT OR IGNORE" in sql.upper() or (
        sql.lstrip().upper().startswith("INSERT INTO") and "OR IGNORE" in sql.upper()
    ):
        if "ON CONFLICT" not in out.upper():
            out = out.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    if isinstance(args, Mapping):
        out = re.sub(r":([a-zA-Z_][a-zA-Z0-9_]*)", r"%(\1)s", out)
    else:
        out = out.replace("?", "%s")
    return out


def maybe_returning_id(sql: str, *, dialect: str) -> str:
    if dialect != "postgresql":
        return sql
    if "RETURNING" in sql.upper():
        return sql
    match = _INSERT_TABLE.match(sql)
    if not match:
        return sql
    table = match.group(1).lower()
    if table not in ID_TABLES:
        return sql
    return sql.rstrip().rstrip(";") + " RETURNING id"


def split_script(script: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    for line in script.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        buf.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(buf).strip().rstrip(";").strip()
            if stmt:
                parts.append(stmt)
            buf = []
    tail = "\n".join(buf).strip().rstrip(";").strip()
    if tail:
        parts.append(tail)
    return parts


class PostgresConnection:
    """Обёртка psycopg с API, близким к sqlite3.Connection."""

    dialect = "postgresql"

    def __init__(self, raw: Any) -> None:
        self._raw = raw

    def execute(self, sql: str, args: Any = ()) -> CompatCursor:
        adapted = adapt_sql(sql, dialect="postgresql", args=args)
        adapted = maybe_returning_id(adapted, dialect="postgresql")
        cur = self._raw.execute(adapted, args if args is not None else ())
        lastrowid = None
        if "RETURNING ID" in adapted.upper():
            row = cur.fetchone()
            if row is not None:
                lastrowid = int(row["id"] if isinstance(row, Mapping) else row[0])
            return CompatCursor(cur, lastrowid=lastrowid)
        return CompatCursor(cur)

    def executemany(self, sql: str, seq: Sequence[Any]) -> CompatCursor:
        adapted = adapt_sql(sql, dialect="postgresql", args=seq[0] if seq else ())
        cur = self._raw.cursor()
        cur.executemany(adapted, seq)
        return CompatCursor(cur)

    def executescript(self, script: str) -> None:
        for stmt in split_script(script):
            self.execute(stmt)

    def commit(self) -> None:
        self._raw.commit()

    def close(self) -> None:
        self._raw.close()


def postgres_pool(dsn: str) -> Any:
    global _pool, _pool_dsn
    with _pool_lock:
        if _pool is not None and _pool_dsn == dsn:
            return _pool
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        if _pool is not None:
            _pool.close()
        _pool = ConnectionPool(
            conninfo=dsn,
            min_size=1,
            max_size=8,
            kwargs={"row_factory": dict_row, "autocommit": False},
            open=True,
        )
        _pool_dsn = dsn
        return _pool


def connect_postgres(dsn: str) -> PostgresConnection:
    pool = postgres_pool(dsn)
    raw = pool.getconn()
    wrapped = PostgresConnection(raw)
    wrapped._pool = pool  # type: ignore[attr-defined]
    return wrapped


def release_postgres(conn: PostgresConnection) -> None:
    pool = getattr(conn, "_pool", None)
    raw = conn._raw
    if pool is not None:
        pool.putconn(raw)
    else:
        raw.close()


def reset_postgres_pool_for_tests() -> None:
    global _pool, _pool_dsn
    with _pool_lock:
        if _pool is not None:
            _pool.close()
        _pool = None
        _pool_dsn = ""

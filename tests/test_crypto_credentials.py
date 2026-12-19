"""Шифрование ключей магазинов: в БД нет открытого секрета."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.crypto_credentials import (
    CredentialsCryptoError,
    decrypt_credentials,
    encrypt_credentials,
    mask_secret,
)
from analitik_importa.storage import Book


def test_encrypt_roundtrip() -> None:
    blob = encrypt_credentials({"ozon_api_key": "live-secret-key"})
    assert blob.startswith("enc:v1:")
    assert "live-secret-key" not in blob
    assert decrypt_credentials(blob)["ozon_api_key"] == "live-secret-key"


def test_legacy_plaintext_json_still_reads() -> None:
    assert decrypt_credentials('{"wb_api_token": "old"}')["wb_api_token"] == "old"


def test_shop_row_stores_ciphertext(tmp_path: Path) -> None:
    book = Book(tmp_path / "enc.db")
    sid = book.add_shop("Ozon", "ozon", credentials={"ozon_api_key": "plain-key-value"})
    shop = book.get_shop(sid)
    assert shop is not None
    assert shop["credentials"]["ozon_api_key"] == "plain-key-value"
    with book._conn() as c:
        raw = c.execute("SELECT credentials_json FROM shops WHERE id = ?", (sid,)).fetchone()[0]
    assert "plain-key-value" not in raw
    assert str(raw).startswith("enc:v1:")


def test_mask_secret() -> None:
    assert mask_secret("abcdefgh") == "••••efgh"
    assert mask_secret("") == ""


def test_missing_key_fails_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CREDENTIALS_ENCRYPTION_KEY", raising=False)
    monkeypatch.delenv("CREDENTIALS_ENCRYPTION_KEYS", raising=False)
    book = Book(tmp_path / "nokey.db")
    with pytest.raises(CredentialsCryptoError):
        book.add_shop("Ozon", "ozon", credentials={"ozon_api_key": "x"})

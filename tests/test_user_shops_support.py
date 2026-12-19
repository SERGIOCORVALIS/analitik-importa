"""Один аккаунт → много кабинетов МП; чат поддержки в БД."""

from __future__ import annotations

from pathlib import Path

from analitik_importa.accounts import register_user
from analitik_importa.billing_receipt import receipt_filename, receipt_text
from analitik_importa.privacy import DOCUMENT_VERSION, active_consents, document
from analitik_importa.storage import Book
from analitik_importa.support_mail import send_support_email, support_email


def _consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents()}


def test_one_user_many_shops(tmp_path: Path) -> None:
    book = Book(tmp_path / "u.sqlite3")
    u1 = register_user(book, email="a@ex.com", password="secret1234", accepted_consents=_consents())
    u2 = register_user(book, email="b@ex.com", password="secret1234", accepted_consents=_consents())
    s1 = book.add_shop("Ozon A", "ozon", credentials={"client_id": "1"}, user_id=int(u1["id"]))
    s2 = book.add_shop("WB A", "wb", credentials={"token": "t"}, user_id=int(u1["id"]))
    book.add_shop("Ozon B", "ozon", credentials={"client_id": "2"}, user_id=int(u2["id"]))
    mine = book.shops(user_id=int(u1["id"]), active_only=True)
    assert {int(r["id"]) for r in mine} == {s1, s2}
    assert all(int(r["user_id"]) == int(u1["id"]) for r in mine)
    assert book.count_shops_for_user(int(u1["id"])) == 2
    assert book.get_shop(s1, user_id=int(u2["id"])) is None
    assert book.get_shop(s1, user_id=int(u1["id"])) is not None


def test_support_messages_roundtrip(tmp_path: Path) -> None:
    book = Book(tmp_path / "s.sqlite3")
    u = register_user(book, email="c@ex.com", password="secret1234", accepted_consents=_consents())
    uid = int(u["id"])
    book.add_support_message(uid, direction="user", body="Как подключить Ozon?")
    book.add_support_message(uid, direction="staff", body="Откройте Регистрация магазинов.")
    rows = book.list_support_messages(uid)
    assert len(rows) == 2
    assert rows[0]["direction"] == "user" and rows[1]["direction"] == "staff"


def test_support_mail_queues_without_smtp() -> None:
    assert "@" in support_email()
    res = send_support_email(user_email="u@ex.com", user_id=1, body="ping")
    assert res["queued"] is True or res["ok"] is True


def test_receipt_and_legal_docs() -> None:
    pay = {
        "public_id": "ord_1",
        "plan_id": "starter",
        "amount_rub": 1990,
        "method": "sbp_qr",
        "status": "paid",
        "created_at": "2026-01-01T00:00:00",
        "paid_at": "2026-01-01T00:01:00",
    }
    text = receipt_text(pay, email="u@ex.com")
    assert "ord_1" in text and "1990" in text
    assert receipt_filename(pay).endswith(".txt")
    assert DOCUMENT_VERSION
    assert "152-ФЗ" in document("privacy_policy")["body"]
    assert "149-ФЗ" in document("privacy_policy")["body"]
    assert "кабинетов" in document("user_agreement")["body"].lower() or "кабинет" in document("user_agreement")["body"].lower()

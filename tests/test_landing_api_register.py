"""Регистрация с витрины: один путь через landing_api (реальный user + handoff)."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.landing_api import (
    build_accepted_consents,
    login_from_landing,
    register_from_landing,
    resolve_user_by_handoff,
)
from analitik_importa.privacy import consents_ok
from analitik_importa.storage import Book


def _book(tmp_path: Path) -> Book:
    return Book(tmp_path / "reg.sqlite3")


def test_build_consents_covers_required() -> None:
    accepted = build_accepted_consents(
        pd_processing=True,
        user_agreement=True,
        privacy_policy=True,
        cross_border=True,
        marketing=False,
    )
    assert consents_ok(accepted)
    assert accepted["pd_storage"] is True


def test_register_creates_user_and_handoff(tmp_path: Path) -> None:
    book = _book(tmp_path)
    result = register_from_landing(
        book,
        email="seller@example.com",
        password="secret1234",
        password2="secret1234",
        phone="79001234567",
        consents={
            "pd_processing": True,
            "user_agreement": True,
            "privacy_policy": True,
            "cross_border": True,
        },
    )
    assert result["ok"] is True
    assert result["email"] == "seller@example.com"
    assert result["handoff"]
    assert result["session_token"]
    user = book.get_user_by_email("seller@example.com")
    assert user is not None
    assert int(user["id"]) == result["user_id"]
    via_token = resolve_user_by_handoff(book, result["handoff"])
    assert via_token is not None
    assert int(via_token["id"]) == result["user_id"]


def test_register_rejects_mismatch_and_duplicate(tmp_path: Path) -> None:
    book = _book(tmp_path)
    with pytest.raises(ValueError, match="совпад"):
        register_from_landing(
            book,
            email="a@b.co",
            password="secret1234",
            password2="other",
            consents={
                "pd_processing": True,
                "user_agreement": True,
                "privacy_policy": True,
                "cross_border": True,
            },
        )
    register_from_landing(
        book,
        email="a@b.co",
        password="secret1234",
        password2="secret1234",
        consents={
            "pd_processing": True,
            "user_agreement": True,
            "privacy_policy": True,
            "cross_border": True,
        },
    )
    with pytest.raises(ValueError, match="уже"):
        register_from_landing(
            book,
            email="a@b.co",
            password="secret1234",
            password2="secret1234",
            consents={
                "pd_processing": True,
                "user_agreement": True,
                "privacy_policy": True,
                "cross_border": True,
            },
        )


def test_login_issues_handoff(tmp_path: Path) -> None:
    book = _book(tmp_path)
    register_from_landing(
        book,
        email="login@example.com",
        password="secret1234",
        password2="secret1234",
        consents={
            "pd_processing": True,
            "user_agreement": True,
            "privacy_policy": True,
            "cross_border": True,
        },
    )
    result = login_from_landing(book, email="login@example.com", password="secret1234")
    assert result["ok"] and result["handoff"]
    with pytest.raises(ValueError, match="Неверный"):
        login_from_landing(book, email="login@example.com", password="wrong!!")


def test_static_reg_form_has_email_password_and_api_path() -> None:
    root = Path(__file__).resolve().parents[1]
    html = (root / "landing" / "index.html").read_text(encoding="utf-8")
    js = (root / "landing" / "app.js").read_text(encoding="utf-8")
    assert 'id="regEmail"' in html
    assert 'id="regPassword"' in html
    assert 'id="regPassword2"' in html
    assert "Создать кабинет" in html
    assert "/api/register" in js
    assert "/api/password-reset/request" in js
    assert "goToCabinetUrl" in js
    assert 'id="resetModal"' in html
    assert "Забыли пароль?" in html
    # No silent redirect-without-API on reg submit
    assert "saveLead(payload);\n    goToCabinet" not in js
    assert "submitBusy" in js

"""152-ФЗ: обязательные согласия при регистрации + политика."""

from __future__ import annotations

from pathlib import Path

import pytest

from analitik_importa.accounts import register_user
from analitik_importa.privacy import (
    CROSS_BORDER_APPLICABLE_DEFAULT,
    DOCUMENT_VERSION,
    active_consents,
    consents_ok,
    document,
    missing_consents,
    registration_blocked_reason,
    required_consent_keys,
)
from analitik_importa.storage import Book


def _all_accepted(cross_border: bool = True) -> dict[str, bool]:
    return {c.key: True for c in active_consents(cross_border_applicable=cross_border)}


def test_privacy_policy_document_has_required_sections() -> None:
    doc = document("privacy_policy")
    assert "Политика" in doc["title"]
    body = doc["body"].lower()
    for needle in (
        "какие данные",
        "зачем",
        "кому",
        "храним",
        "права",
        "152-фз",
        "трансгранич",
    ):
        assert needle in body, f"missing section hint: {needle}"


def test_privacy_policy_link_target_exists() -> None:
    """Страница политики доступна как документ + ключ для UI-ссылки."""
    assert "privacy_policy" in {c.doc_key for c in active_consents()}
    assert document("privacy_policy")["title"]


def test_each_required_consent_blocks_registration() -> None:
    keys = required_consent_keys(cross_border_applicable=True)
    assert keys
    assert "pd_processing" in keys
    assert "pd_storage" in keys
    assert "cross_border" in keys
    assert "user_agreement" in keys
    assert "privacy_policy" in keys

    for skip in keys:
        accepted = _all_accepted()
        accepted[skip] = False
        miss = missing_consents(accepted, cross_border_applicable=True)
        assert skip in miss
        assert consents_ok(accepted, cross_border_applicable=True) is False
        reason = registration_blocked_reason(accepted, cross_border_applicable=True)
        assert reason is not None
        assert "соглас" in reason.lower()


def test_all_consents_ok_when_checked() -> None:
    accepted = _all_accepted()
    assert consents_ok(accepted, cross_border_applicable=True)
    assert registration_blocked_reason(accepted) is None


def test_demo_skips_consent_gate() -> None:
    assert registration_blocked_reason({}, demo=True) is None


def test_register_persists_consents_with_ip(tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    b = Book(path=db)
    accepted = _all_accepted()
    user = register_user(
        b,
        email="seller@example.com",
        password="secret1234",
        name="Тест",
        accepted_consents=accepted,
        ip_address="203.0.113.10",
        user_agent="pytest",
        cross_border_applicable=True,
    )
    rows = b.consents_for_user(int(user["id"]))
    types = {r["consent_type"] for r in rows}
    for key in required_consent_keys(cross_border_applicable=True):
        assert key in types
    assert all(r["document_version"] == DOCUMENT_VERSION for r in rows)
    assert all(r["ip_address"] == "203.0.113.10" for r in rows)
    assert all(r.get("accepted_at") for r in rows)


@pytest.mark.parametrize("skip", required_consent_keys(cross_border_applicable=True))
def test_register_rejects_without_each_consent(skip: str, tmp_path: Path) -> None:
    b = Book(path=tmp_path / f"{skip}.db")
    accepted = _all_accepted()
    accepted[skip] = False
    with pytest.raises(ValueError, match="(?i)соглас"):
        register_user(
            b,
            email=f"{skip}@example.com",
            password="secret1234",
            accepted_consents=accepted,
            ip_address="127.0.0.1",
        )


def test_register_forbidden_in_demo_flag(tmp_path: Path) -> None:
    b = Book(path=tmp_path / "demo.db")
    with pytest.raises(ValueError, match="(?i)демо"):
        register_user(
            b,
            email="x@example.com",
            password="secret1234",
            accepted_consents=_all_accepted(),
            demo=True,
        )


def test_delete_account_removes_consents(tmp_path: Path) -> None:
    b = Book(path=tmp_path / "del.db")
    user = register_user(
        b,
        email="gone@example.com",
        password="secret1234",
        accepted_consents=_all_accepted(),
        ip_address="10.0.0.1",
    )
    uid = int(user["id"])
    assert b.consents_for_user(uid)
    b.delete_user_and_data(uid)
    assert b.get_user(uid) is None
    assert b.consents_for_user(uid) == []

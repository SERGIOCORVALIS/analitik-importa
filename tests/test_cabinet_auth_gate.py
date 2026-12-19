"""Кабинет :8502 — только после handoff/логина; гости не обходят авторизацию."""

from __future__ import annotations

import inspect
import time

from analitik_importa.landing_api import register_from_landing, resolve_user_by_handoff
from analitik_importa.privacy import CROSS_BORDER_APPLICABLE_DEFAULT, active_consents
from analitik_importa.storage import Book
from analitik_importa.ui import account as acc
from analitik_importa.ui import home as home_mod
from analitik_importa.ui import landing as landing_mod


def _full_consents() -> dict[str, bool]:
    return {c.key: True for c in active_consents(cross_border_applicable=CROSS_BORDER_APPLICABLE_DEFAULT)}


def test_has_cabinet_access_requires_session_or_demo(monkeypatch) -> None:
    monkeypatch.setattr(acc, "current_user_id", lambda: None)
    monkeypatch.setattr(acc, "is_demo_mode", lambda: False)
    assert acc.has_cabinet_access() is False
    monkeypatch.setattr(acc, "is_demo_mode", lambda: True)
    assert acc.has_cabinet_access() is True
    monkeypatch.setattr(acc, "current_user_id", lambda: 7)
    monkeypatch.setattr(acc, "is_demo_mode", lambda: False)
    assert acc.has_cabinet_access() is True


def test_dashboard_gates_guests_before_page_run() -> None:
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "src" / "analitik_importa" / "dashboard.py").read_text(
        encoding="utf-8"
    )
    assert "_has_cabinet_access" in src
    assert "redirect_guest_to_vitrine" in src
    assert "privacy" in src and "agreement" in src


def test_home_requires_cabinet_access() -> None:
    src = inspect.getsource(home_mod.page_home)
    assert "require_cabinet_access" in src


def test_account_page_redirects_guest_not_forms() -> None:
    src = inspect.getsource(acc.page_account)
    assert "redirect_guest_to_vitrine" in src
    assert "_account_guest_forms" not in src


def test_landing_module_is_redirect_only() -> None:
    src = inspect.getsource(landing_mod)
    assert "LANDING_HOWTO" not in src
    assert "redirect_guest_to_vitrine" in src


def test_handoff_resolves_to_user_with_profile_fields(tmp_path) -> None:
    db = tmp_path / "auth_gate.db"
    book = Book(db)
    email = f"gate_{int(time.time())}@test.local"
    result = register_from_landing(
        book,
        email=email,
        password="secret1234",
        password2="secret1234",
        consents=_full_consents(),
        ip_address="203.0.113.9",
        user_agent="pytest",
    )
    assert result["ok"] is True
    user = resolve_user_by_handoff(book, result["handoff"])
    assert user is not None
    assert user["email"] == email
    assert user.get("created_at")
    cons = book.consents_for_user(int(user["id"]))
    assert cons
    assert any(c.get("ip_address") == "203.0.113.9" for c in cons)
    assert book.list_sessions_for_user(int(user["id"]))

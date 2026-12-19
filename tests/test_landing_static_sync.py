"""Static landing stays aligned with landing_content menu + key copy."""

from __future__ import annotations

from pathlib import Path

from analitik_importa.landing_content import (
    LANDING_HOWTO,
    LANDING_MENU,
    LANDING_PRICING_LEAD,
    LANDING_SERVICES_LEAD,
    LANDING_SUPPORT_EMAIL,
)
from analitik_importa.privacy import DOCUMENT_VERSION

ROOT = Path(__file__).resolve().parents[1]
LANDING_HTML = ROOT / "landing" / "index.html"
LEGAL_JS = ROOT / "landing" / "legal-content.js"
APP_JS = ROOT / "landing" / "app.js"


def test_static_landing_has_all_menu_sections() -> None:
    html = LANDING_HTML.read_text(encoding="utf-8")
    for key, _label in LANDING_MENU:
        assert f'id="{key}"' in html, f"missing section #{key}"
        assert f'href="#{key}"' in html, f"missing nav link #{key}"


def test_static_landing_howto_matches_content() -> None:
    html = LANDING_HTML.read_text(encoding="utf-8")
    assert 'id="howto"' in html
    assert "Ниша и маржа" in html
    for title, text in LANDING_HOWTO:
        needle = title.split(". ", 1)[-1]
        assert needle in html, f"howto missing title {needle!r}"
        # Distinctive fragment of body (first clause) must stay in sync
        fragment = text.split(".")[0].strip()
        assert fragment in html, f"howto missing body {fragment!r}"


def test_pricing_services_help_have_support_email() -> None:
    html = LANDING_HTML.read_text(encoding="utf-8")
    # Статика держит плейсхолдер; runtime подставляет SUPPORT_EMAIL из .env
    assert LANDING_SUPPORT_EMAIL in html or "mailto:" in html
    assert "эквайер" in html.lower() or "пробн" in html.lower()
    assert "{{SUPPORT_EMAIL}}" in LANDING_PRICING_LEAD or "@" in LANDING_PRICING_LEAD
    assert "{{SUPPORT_EMAIL}}" in LANDING_SERVICES_LEAD or "@" in LANDING_SERVICES_LEAD


def test_app_js_scrolls_nav_sections() -> None:
    js = APP_JS.read_text(encoding="utf-8")
    assert "goToSection" in js
    assert "scrollIntoView" in js
    assert "renderDocBody" in js
    assert "/api/register" in js
    assert "submitBusy" in js


def test_legal_js_document_version_matches_privacy() -> None:
    js = LEGAL_JS.read_text(encoding="utf-8")
    assert f'DOCUMENT_VERSION = "{DOCUMENT_VERSION}"' in js
    # Юр. ссылки не хардкодят кабинет — URL подставляет /api/config
    assert "http://127.0.0.1:8502/privacy" not in js
    assert "http://127.0.0.1:8502/agreement" not in js
    assert "applyConfig" in js


def test_reg_modal_has_credentials_not_hardcoded_cabinet() -> None:
    html = LANDING_HTML.read_text(encoding="utf-8")
    assert 'id="regEmail"' in html and 'id="regPassword"' in html
    assert 'href="http://127.0.0.1:8502/account"' not in html
    assert "Создать кабинет" in html


def test_footer_copyright_copy() -> None:
    html = LANDING_HTML.read_text(encoding="utf-8")
    assert "Панков Сергей Владимирович" in html
    assert "Все права защищены" in html
    assert "InSales" not in html
    assert "Аналитик Импорта" in html

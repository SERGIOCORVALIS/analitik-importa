"""Shops registry + channel landing assets."""

from __future__ import annotations

from pathlib import Path

from analitik_importa.config import ROOT_DIR
from analitik_importa.storage import Book, SHOP_CHANNELS
from analitik_importa.ui.channel_landings import CHANNEL_LANDINGS


def test_shop_crud(tmp_path: Path) -> None:
    b = Book(tmp_path / "shops.db")
    sid = b.add_shop("Тест Ozon", "ozon", credentials={"ozon_client_id": "1", "ozon_api_key": "2"})
    assert sid
    shops = b.shops()
    assert len(shops) == 1
    assert shops[0]["credentials"]["ozon_api_key"] == "2"
    b.update_shop(sid, status="connected", last_check_detail="ok")
    shop = b.get_shop(sid)
    assert shop and shop["status"] == "connected"
    b.delete_shop(sid)
    assert b.shops(active_only=True) == []


def test_channel_landings_have_images() -> None:
    from analitik_importa.ui.channel_landings import ADD_CHANNEL_KEYS

    assets = ROOT_DIR / "assets" / "channels"
    assert assets.is_dir()
    for key, meta in CHANNEL_LANDINGS.items():
        path = assets / meta["image"]
        assert path.is_file(), f"missing image for {key}: {path}"
        assert path.stat().st_size > 500
        assert meta.get("description") or meta.get("blurb")
        assert meta.get("need") and meta.get("steps")
    assert set(SHOP_CHANNELS) >= {
        "ozon",
        "wb",
        "ym",
        "mega",
        "avito",
        "aliexpress",
        "vk",
        "ebay",
        "amazon",
        "site",
    }
    assert list(ADD_CHANNEL_KEYS) == [
        "mega",
        "wb",
        "ozon",
        "ym",
        "aliexpress",
        "vk",
        "avito",
        "ebay",
        "amazon",
    ]
    for key in ADD_CHANNEL_KEYS:
        meta = CHANNEL_LANDINGS[key]
        assert key in CHANNEL_LANDINGS
        assert len(meta.get("description") or "") > 80
        assert meta.get("keys_help")
        assert meta.get("docs_url") or meta.get("keys_url") or meta.get("cabinet_url")


def test_channel_brand_logos() -> None:
    import pytest

    pytest.importorskip("streamlit")
    from analitik_importa.ui.channel_brands import (
        CHANNEL_LOGOS,
        MAIN_CHANNEL_LINK_LOGOS,
        MAIN_CHANNEL_SECTION_LOGOS,
        SIDEBAR_PATH_LOGOS,
        logo_data_uri,
        logo_path,
        sidebar_logo_css,
        sidebar_section_logo_js,
    )

    for key in ("ozon", "wb", "ym", "mega", "aliexpress", "vk", "avito", "ebay", "amazon", "site"):
        path = logo_path(key)
        assert path is not None and path.is_file(), f"missing logo {key}"
        assert path.stat().st_size > 400
        assert logo_data_uri(key)

    assert MAIN_CHANNEL_SECTION_LOGOS == {}
    assert set(SIDEBAR_PATH_LOGOS) >= {
        "channel_mega",
        "channel_wb",
        "channel_ozon",
        "channel_ym",
        "channel_aliexpress",
        "channel_vk",
        "channel_avito",
        "channel_ebay",
        "channel_amazon",
    }
    assert set(MAIN_CHANNEL_LINK_LOGOS) >= {
        "Мегамаркет",
        "Wildberries",
        "OZON",
        "Яндекс.Маркет",
        "AliExpress",
        "ВКонтакте",
        "Авито",
        "eBay",
        "Amazon",
    }
    assert "Сайт" not in MAIN_CHANNEL_LINK_LOGOS

    css = sidebar_logo_css()
    assert "stNavSectionHeader" in css
    assert "cursor: pointer" in css
    assert "/channel_wb" in css and "/channel_ozon" in css
    assert "data:image/png;base64," in css
    assert "position: relative" in css
    assert "100vh" in css
    assert "overflow-y: auto" in css
    js = sidebar_section_logo_js()
    assert js == ""

    from analitik_importa.ui.common import CSS, SIDEBAR_SCROLL_FIX_JS

    assert "position: relative" in CSS
    assert "overflow-y: auto" in CSS
    assert "overflow-y: visible" not in CSS
    assert "section.main" in CSS or 'stMain"]' in CSS
    assert "__aiMainScrollFix" in SIDEBAR_SCROLL_FIX_JS
    assert "fixMainScroll" in SIDEBAR_SCROLL_FIX_JS


def test_channel_keys_form_covers_nine_channels(tmp_path: Path) -> None:
    import pytest

    pytest.importorskip("streamlit")
    from analitik_importa.config import Settings
    from analitik_importa.ui.channel_keys_form import (
        CHANNEL_KEY_FIELDS,
        CHANNEL_KEY_GUIDES,
        upsert_channel_credentials,
    )
    from analitik_importa.ui.channel_page import render_channel_page

    nine = ("mega", "wb", "ozon", "ym", "aliexpress", "vk", "avito", "ebay", "amazon")
    for ch in nine:
        assert ch in CHANNEL_KEY_FIELDS and CHANNEL_KEY_FIELDS[ch], ch
        assert ch in CHANNEL_KEY_GUIDES
        guide = CHANNEL_KEY_GUIDES[ch]
        assert guide.get("steps") and guide.get("what")
        assert callable(render_channel_page)

    b = Book(tmp_path / "keys.db")
    base = Settings(use_api_stubs=True)
    sid, ok, detail = upsert_channel_credentials(
        b,
        "wb",
        {"wb_api_token": "test-token-wb"},
        base=base,
    )
    assert sid and ok
    assert "сохран" in detail.lower() or "ok" in detail.lower() or "stubs" in detail.lower()
    shop = b.get_shop(sid)
    assert shop and shop["credentials"]["wb_api_token"] == "test-token-wb"
    # Same registry row updated — no duplicate shop for channel
    sid2, ok2, _ = upsert_channel_credentials(
        b,
        "wb",
        {"wb_api_token": "test-token-wb-2"},
        base=base,
    )
    assert ok2 and sid2 == sid
    assert len(b.shops(channel="wb")) == 1

    sid_m, ok_m, _ = upsert_channel_credentials(
        b,
        "mega",
        {"megamarket_token": "mega-token"},
        base=base,
    )
    assert ok_m and b.get_shop(sid_m)["credentials"]["megamarket_token"] == "mega-token"

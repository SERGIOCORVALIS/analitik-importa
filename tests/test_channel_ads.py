"""Multi-channel ads hub — empty by default; demo only when asked."""

from __future__ import annotations

from analitik_importa.clients.channel_ads import DEMO_NOTE, collect_channel_ads, demo_campaign_rows
from analitik_importa.clients.wb_ads import WbAdsClient
from analitik_importa.config import Settings


def _empty_keys(**kwargs) -> Settings:
    base = dict(
        use_api_stubs=True,
        ozon_client_id="",
        ozon_api_key="",
        ozon_perf_client_id="",
        ozon_perf_client_secret="",
        wb_api_token="",
        ym_campaign_id="",
        ym_api_token="",
        avito_client_id="",
        avito_client_secret="",
        megamarket_token="",
        ebay_client_id="",
        ebay_client_secret="",
        amazon_credential_id="",
        amazon_credential_secret="",
        amazon_partner_tag="",
    )
    base.update(kwargs)
    return Settings(**base)


def test_default_no_keys_no_demo_rows() -> None:
    s = _empty_keys()
    statuses = collect_channel_ads(s, book=None, days=7)
    by = {x.channel: x for x in statuses}
    assert by["ozon"].is_demo is False
    assert by["wb"].rows == []
    assert by["ebay"].rows == []


def test_explicit_demo_fills_rows() -> None:
    s = _empty_keys()
    statuses = collect_channel_ads(s, book=None, days=7, demo_if_empty=True)
    by = {x.channel: x for x in statuses}
    assert by["wb"].is_demo is True
    assert by["wb"].rows
    assert all(r.get("is_demo") for r in by["amazon"].rows)
    assert DEMO_NOTE in (by["ozon"].rows[0].get("note") or "")


def test_demo_campaign_rows_marked() -> None:
    rows = demo_campaign_rows("wb", days=7)
    assert rows and all(r["is_demo"] for r in rows)


def test_stubs_with_keys_default_empty() -> None:
    s = Settings(
        use_api_stubs=True,
        ozon_perf_client_id="perf@advertising.performance.ozon.ru",
        ozon_perf_client_secret="secret",
        wb_api_token="wb-token",
        ym_campaign_id="123",
        ym_api_token="ym-token",
        avito_client_id="av-id",
        avito_client_secret="av-secret",
        megamarket_token="mega",
    )
    statuses = collect_channel_ads(s, book=None, days=7, demo_if_empty=False)
    by = {x.channel: x for x in statuses}
    for ch in ("ozon", "wb", "ym", "avito", "mega"):
        assert by[ch].connected is True
        assert by[ch].is_demo is False
        assert by[ch].rows == []


def test_wb_ads_client_requires_token() -> None:
    try:
        WbAdsClient(Settings(wb_api_token=""))
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert "WB_API_TOKEN" in str(exc) or "токен" in str(exc).lower()

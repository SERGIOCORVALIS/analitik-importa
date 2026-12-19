"""Seller API check() must return structured failures, not raise."""

from __future__ import annotations

from analitik_importa.clients.ozon_seller import OzonSellerClient
from analitik_importa.clients.wb_seller import WbSellerClient


def test_ozon_check_returns_ok_false_on_error() -> None:
    client = OzonSellerClient.__new__(OzonSellerClient)

    def boom() -> dict:
        raise RuntimeError("Ozon Seller: API-ключ деактивирован.")

    client.seller_info = boom  # type: ignore[method-assign]
    result = OzonSellerClient.check(client)
    assert result["ok"] is False
    assert "деактивирован" in str(result.get("error") or "")


def test_wb_check_returns_ok_false_on_error() -> None:
    client = WbSellerClient.__new__(WbSellerClient)

    def boom() -> dict:
        raise RuntimeError("WB: unauthorized")

    client.seller_info = boom  # type: ignore[method-assign]
    result = WbSellerClient.check(client)
    assert result["ok"] is False
    assert "unauthorized" in str(result.get("error") or "").lower()

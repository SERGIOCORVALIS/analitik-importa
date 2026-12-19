"""Yandex Market Partner API — seller campaign stocks and orders.

Auth: header ``Api-Key``. Never invents sales; empty lists when keys missing or API empty.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx

from analitik_importa.config import Settings, get_settings
from analitik_importa.http_util import as_runtime, client as http_client

BASE_URL = "https://api.partner.market.yandex.ru"


def _to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class YmSellerClient:
    """Campaign-scoped Partner API client (остатки + заказы)."""

    def __init__(self, settings: Settings | None = None, timeout: float = 30.0) -> None:
        self.settings = settings or get_settings()
        if not (self.settings.ym_campaign_id.strip() and self.settings.ym_api_token.strip()):
            raise RuntimeError(
                "Яндекс.Маркет: укажите YM_CAMPAIGN_ID и YM_API_TOKEN в .env или в карточке магазина."
            )
        self.campaign_id = self.settings.ym_campaign_id.strip()
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"Api-Key": self.settings.ym_api_token.strip(), "Content-Type": "application/json"}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            with http_client(timeout=self._timeout) as c:
                response = c.get(f"{BASE_URL}{path}", headers=self._headers(), params=params or {})
        except httpx.HTTPError as exc:
            raise as_runtime(exc, "Яндекс.Маркет") from exc
        if response.status_code == 429:
            raise RuntimeError("Яндекс.Маркет API rate limited (429).")
        if response.status_code >= 400:
            raise RuntimeError(f"Яндекс.Маркет HTTP {response.status_code}: {response.text[:500]}")
        return response.json() if response.content else {}

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            with http_client(timeout=self._timeout) as c:
                response = c.post(f"{BASE_URL}{path}", headers=self._headers(), json=body)
        except httpx.HTTPError as exc:
            raise as_runtime(exc, "Яндекс.Маркет") from exc
        if response.status_code == 429:
            raise RuntimeError("Яндекс.Маркет API rate limited (429).")
        if response.status_code >= 400:
            raise RuntimeError(f"Яндекс.Маркет HTTP {response.status_code}: {response.text[:500]}")
        return response.json() if response.content else {}

    def campaign(self) -> dict[str, Any]:
        data = self._get(f"/v2/campaigns/{self.campaign_id}")
        return data.get("campaign") or data

    def check(self) -> dict[str, Any]:
        camp = self.campaign()
        return {
            "ok": True,
            "campaign_id": self.campaign_id,
            "domain": camp.get("domain") or camp.get("name") or self.campaign_id,
            "placement": camp.get("placementType") or camp.get("type"),
        }

    def offer_ids(self, *, limit: int = 2000) -> list[str]:
        """Offer IDs via offer-prices pagination (used as stock keys / shop SKU)."""
        ids: list[str] = []
        page_token: str | None = None
        while len(ids) < limit:
            params: dict[str, Any] = {"limit": min(200, limit - len(ids))}
            if page_token:
                params["page_token"] = page_token
            data = self._get(f"/v2/campaigns/{self.campaign_id}/offer-prices", params=params)
            offers = data.get("offers") or (data.get("result") or {}).get("offers") or []
            for o in offers:
                oid = str(o.get("id") or o.get("offerId") or (o.get("price") or {}).get("id") or "")
                if not oid and isinstance(o.get("offer"), dict):
                    oid = str(o["offer"].get("shopSku") or o["offer"].get("offerId") or "")
                if oid:
                    ids.append(oid)
            paging = data.get("paging") or {}
            page_token = paging.get("nextPageToken") or data.get("nextPageToken")
            if not offers or not page_token:
                break
        # unique preserve order
        seen: set[str] = set()
        out: list[str] = []
        for i in ids:
            if i not in seen:
                seen.add(i)
                out.append(i)
        return out[:limit]

    def stocks_by_offer(self, offer_ids: list[str] | None = None) -> dict[str, dict[str, int]]:
        """shopSku/offerId → {qty} summed across warehouses."""
        ids = offer_ids if offer_ids is not None else self.offer_ids()
        out: dict[str, dict[str, int]] = {}
        for start in range(0, len(ids), 100):
            chunk = ids[start : start + 100]
            if not chunk:
                break
            data = self._get(
                f"/v2/campaigns/{self.campaign_id}/offers/stocks",
                params={"offerIds": ",".join(chunk)},
            )
            offers = data.get("offers") or (data.get("result") or {}).get("offers") or []
            for offer in offers:
                oid = str(offer.get("offerId") or offer.get("shopSku") or offer.get("id") or "")
                if not oid:
                    continue
                qty = 0
                for st in offer.get("stocks") or []:
                    qty += int(st.get("count") or st.get("quantity") or 0)
                row = out.setdefault(oid, {"qty": 0})
                row["qty"] += qty
        return out

    def offer_prices(self) -> dict[str, float]:
        """offerId → current price when available."""
        prices: dict[str, float] = {}
        page_token: str | None = None
        for _ in range(50):
            params: dict[str, Any] = {"limit": 200}
            if page_token:
                params["page_token"] = page_token
            data = self._get(f"/v2/campaigns/{self.campaign_id}/offer-prices", params=params)
            offers = data.get("offers") or (data.get("result") or {}).get("offers") or []
            for o in offers:
                oid = str(o.get("id") or o.get("offerId") or "")
                price_block = o.get("price") if isinstance(o.get("price"), dict) else o
                if not oid and isinstance(o.get("offer"), dict):
                    oid = str(o["offer"].get("shopSku") or "")
                value = _to_float((price_block or {}).get("value") if isinstance(price_block, dict) else None)
                if value is None and isinstance(price_block, dict):
                    value = _to_float(price_block.get("discountBase")) or _to_float(price_block.get("price"))
                if oid and value is not None:
                    prices[oid] = value
            paging = data.get("paging") or {}
            page_token = paging.get("nextPageToken") or data.get("nextPageToken")
            if not offers or not page_token:
                break
        return prices

    @staticmethod
    def flatten_order(order: dict[str, Any]) -> list[dict[str, Any]]:
        """Order → line items for the unified feed."""
        created = str(order.get("creationDate") or order.get("createdAt") or order.get("updatedAt") or "")
        # YM often uses DD-MM-YYYY HH:MM:SS
        if len(created) >= 10 and created[2] == "-":
            # DD-MM-YYYY…
            parts = created[:10].split("-")
            if len(parts) == 3:
                created_iso = f"{parts[2]}-{parts[1]}-{parts[0]}"
            else:
                created_iso = created[:10]
        else:
            created_iso = created[:10]
        status = str(order.get("status") or "")
        order_id = str(order.get("id") or order.get("orderId") or "")
        cancelled = status.upper() in {"CANCELLED", "CANCELED", "REJECTED"}
        rows: list[dict[str, Any]] = []
        items = order.get("items") or order.get("lines") or []
        if not items:
            total = _to_float(order.get("itemsTotal") or order.get("total")) or 0.0
            rows.append(
                {
                    "date": created_iso,
                    "sku": "",
                    "name": "",
                    "price": float(total),
                    "qty": 0,
                    "status": status,
                    "cancelled": cancelled,
                    "scheme": str(order.get("delivery") or {}).get("type")
                    if isinstance(order.get("delivery"), dict)
                    else "YM",
                    "order_id": order_id,
                    "posting_number": order_id,
                }
            )
            return rows
        for it in items:
            sku = str(it.get("shopSku") or it.get("offerId") or it.get("sku") or "")
            qty = int(it.get("count") or it.get("quantity") or 1)
            unit = (
                _to_float(it.get("buyerPrice"))
                or _to_float(it.get("price"))
                or _to_float((it.get("buyerPriceBeforeDiscount")))
                or 0.0
            )
            rows.append(
                {
                    "date": created_iso,
                    "sku": sku,
                    "name": it.get("offerName") or it.get("name") or "",
                    "price": round(float(unit) * qty, 2),
                    "unit_price": float(unit),
                    "qty": qty,
                    "status": status,
                    "cancelled": cancelled,
                    "scheme": "FBY/FBS",
                    "order_id": order_id,
                    "posting_number": order_id,
                }
            )
        return rows

    def orders(self, days: int = 30) -> list[dict[str, Any]]:
        """Orders for the last ``days`` (fromDate/toDate = DD-MM-YYYY)."""
        d2 = date.today()
        d1 = d2 - timedelta(days=max(1, int(days) - 1))
        # Partner API: omit status to get all; page via page_token if present
        params: dict[str, Any] = {
            "fromDate": d1.strftime("%d-%m-%Y"),
            "toDate": d2.strftime("%d-%m-%Y"),
        }
        out: list[dict[str, Any]] = []
        page_token: str | None = None
        for _ in range(50):
            p = dict(params)
            if page_token:
                p["page_token"] = page_token
            data = self._get(f"/v2/campaigns/{self.campaign_id}/orders", params=p)
            orders = data.get("orders") or (data.get("result") or {}).get("orders") or []
            for order in orders:
                out.extend(self.flatten_order(order))
            paging = data.get("paging") or {}
            page_token = paging.get("nextPageToken") or data.get("nextPageToken")
            if not orders or not page_token:
                break
        out.sort(key=lambda r: (r.get("date") or "", r.get("order_id") or ""), reverse=True)
        return out

    def sales_by_sku(self, days: int = 30) -> dict[str, dict[str, float]]:
        """Approximate units/revenue from orders in the window (non-cancelled lines)."""
        agg: dict[str, dict[str, float]] = {}
        for line in self.orders(days):
            if line.get("cancelled"):
                continue
            sku = str(line.get("sku") or "")
            if not sku:
                continue
            row = agg.setdefault(sku, {"units": 0.0, "revenue": 0.0})
            row["units"] += float(line.get("qty") or 0)
            row["revenue"] += float(line.get("price") or 0)
        return agg

    def finance_from_orders(self, d1: date, d2: date) -> tuple[dict[str, float], dict[str, float]]:
        """Rough P&L from order lines in [d1, d2] — revenue/returns only; no invented commissions."""
        days = (date.today() - d1).days + 1
        revenue = 0.0
        returns = 0.0
        units: dict[str, float] = {}
        for line in self.orders(max(days, 1)):
            created = (line.get("date") or "")[:10]
            try:
                if created and not (d1.isoformat() <= created <= d2.isoformat()):
                    continue
            except ValueError:
                continue
            amount = float(line.get("price") or 0)
            if line.get("cancelled"):
                returns += amount
            else:
                revenue += amount
                sku = str(line.get("sku") or "")
                if sku:
                    units[sku] = units.get(sku, 0.0) + float(line.get("qty") or 0)
        totals = {
            "revenue": round(revenue, 2),
            "returns": round(returns, 2),
            "commission": 0.0,
            "logistics": 0.0,
            "other": 0.0,
        }
        return totals, units

    def business_id(self) -> int:
        camp = self.campaign()
        biz = camp.get("business") if isinstance(camp.get("business"), dict) else {}
        bid = biz.get("id") or camp.get("businessId") or camp.get("business_id")
        if not bid:
            raise RuntimeError("Яндекс.Маркет: в кампании нет businessId — нужен доступ communication.")
        return int(bid)

    def goods_feedback(self, *, limit: int = 50, reaction_status: str | None = None) -> list[dict[str, Any]]:
        """Product reviews for the business cabinet."""
        bid = self.business_id()
        body: dict[str, Any] = {"pageSize": min(50, max(1, limit))}
        if reaction_status:
            body["reactionStatus"] = reaction_status
        data = self._post(f"/v2/businesses/{bid}/goods-feedback", body)
        feedbacks = (data.get("result") or {}).get("feedback") or data.get("feedback") or []
        return [f for f in feedbacks if isinstance(f, dict)]

    def chats(self, *, limit: int = 20, statuses: list[str] | None = None) -> list[dict[str, Any]]:
        """POST /v2/businesses/{businessId}/chats — needs communication scope."""
        bid = self.business_id()
        body: dict[str, Any] = {}
        if statuses:
            body["statuses"] = statuses
        data = self._post(f"/v2/businesses/{bid}/chats?limit={min(20, max(1, limit))}", body)
        chats = (data.get("result") or {}).get("chats") or data.get("chats") or []
        return [c for c in chats if isinstance(c, dict)]

    def chat_history(self, chat_id: int | str, *, limit: int = 50) -> list[dict[str, Any]]:
        bid = self.business_id()
        payload: dict[str, Any] = {"limit": limit}
        if str(chat_id).isdigit():
            payload["chatId"] = int(chat_id)
        else:
            payload["chatId"] = chat_id
        data = self._post(f"/v2/businesses/{bid}/chats/history", payload)
        messages = (data.get("result") or {}).get("messages") or data.get("messages") or []
        return [m for m in messages if isinstance(m, dict)]

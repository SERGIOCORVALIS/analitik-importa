from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import httpx

from analitik_importa.config import Settings, get_settings
from analitik_importa.http_util import as_runtime, client as http_client

BASE_URL = "https://api-seller.ozon.ru"


def _to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _first_url(value: Any) -> str | None:
    if isinstance(value, list):
        value = value[0] if value else None
    return value or None


class OzonSellerClient:
    """Ozon Seller API — data of the seller's own store only (not category-wide demand)."""

    def __init__(self, settings: Settings | None = None, timeout: float = 30.0) -> None:
        self.settings = settings or get_settings()
        self.settings.require_ozon_seller()
        self._timeout = timeout

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Client-Id": self.settings.ozon_client_id,
            "Api-Key": self.settings.ozon_api_key,
            "Content-Type": "application/json",
        }
        try:
            with http_client(timeout=self._timeout) as client:
                response = client.post(f"{BASE_URL}{path}", headers=headers, json=body)
        except httpx.HTTPError as exc:
            raise as_runtime(exc, "Ozon Seller") from exc
        if response.status_code == 429:
            raise RuntimeError("Ozon Seller API rate limited (429).")
        if response.status_code >= 400:
            detail = response.text[:500]
            if response.status_code == 403 and "deactivated" in detail.lower():
                raise RuntimeError(
                    "Ozon Seller: API-ключ деактивирован. Создайте новый в seller.ozon.ru → Настройки → Seller API "
                    "и вставьте в «Настройки» дашборда."
                )
            raise RuntimeError(f"Ozon Seller HTTP {response.status_code}: {detail}")
        return response.json()

    def seller_info(self) -> dict[str, Any]:
        return self._post("/v1/seller/info", {})

    def list_products(self, *, limit: int | None = None) -> list[dict[str, Any]]:
        """All products across pages (visibility=ALL). limit caps the total when set."""
        items: list[dict[str, Any]] = []
        last_id = ""
        page_size = 1000
        while True:
            data = self._post(
                "/v3/product/list",
                {"filter": {"visibility": "ALL"}, "last_id": last_id, "limit": page_size},
            )
            result = data.get("result") or {}
            page = result.get("items") or []
            items.extend(page)
            last_id = result.get("last_id") or ""
            if not page or not last_id:
                return items[:limit] if limit is not None else items
            if limit is not None and len(items) >= limit:
                return items[:limit]

    def product_details(self, offer_ids: list[str]) -> list[dict[str, Any]]:
        """Name, price, status and stock per product, flattened for tables."""
        rows: list[dict[str, Any]] = []
        for start in range(0, len(offer_ids), 1000):
            data = self._post("/v3/product/info/list", {"offer_id": offer_ids[start : start + 1000]})
            for item in data.get("items") or []:
                stocks = (item.get("stocks") or {}).get("stocks") or []
                statuses = item.get("statuses") or {}
                price = _to_float(item.get("price"))
                present = sum(int(s.get("present") or 0) for s in stocks)
                rows.append(
                    {
                        "image": _first_url(item.get("primary_image")) or _first_url(item.get("images")),
                        "name": item.get("name"),
                        "offer_id": item.get("offer_id"),
                        "sku": item.get("sku"),
                        "price": price,
                        "old_price": _to_float(item.get("old_price")),
                        "currency": item.get("currency_code"),
                        "status": statuses.get("status_name"),
                        "moderation": statuses.get("moderate_status"),
                        "stock_present": present,
                        "stock_reserved": sum(int(s.get("reserved") or 0) for s in stocks),
                        "stock_value": price * present if price is not None else None,
                        "stock_sources": ", ".join(sorted({str(s.get("source")).upper() for s in stocks})),
                        "archived": bool(item.get("is_archived") or item.get("is_autoarchived")),
                        "created_at": item.get("created_at"),
                    }
                )
        return rows

    def stocks_by_offer(self) -> dict[str, dict[str, int]]:
        """offer_id -> FBO (on Ozon warehouses) and FBS (declared from your warehouse) stock."""
        out: dict[str, dict[str, int]] = {}
        cursor = ""
        while True:
            data = self._post("/v4/product/info/stocks", {"filter": {"visibility": "ALL"}, "limit": 1000, "cursor": cursor})
            items = data.get("items") or []
            for item in items:
                row = out.setdefault(
                    item.get("offer_id") or "", {"fbo": 0, "fbo_reserved": 0, "fbs": 0, "fbs_reserved": 0}
                )
                for s in item.get("stocks") or []:
                    kind = "fbo" if str(s.get("type")).lower() == "fbo" else "fbs"
                    row[kind] += int(s.get("present") or 0)
                    row[f"{kind}_reserved"] += int(s.get("reserved") or 0)
            cursor = data.get("cursor") or ""
            if not items or not cursor:
                out.pop("", None)
                return out

    def sales_by_sku(self, d1: date, d2: date) -> dict[str, dict[str, float]]:
        """Ozon SKU -> ordered units and revenue for the period (Analytics API)."""
        out: dict[str, dict[str, float]] = {}
        offset = 0
        while True:
            data = self._post(
                "/v1/analytics/data",
                {
                    "date_from": d1.isoformat(),
                    "date_to": d2.isoformat(),
                    "metrics": ["ordered_units", "revenue"],
                    "dimension": ["sku"],
                    "limit": 1000,
                    "offset": offset,
                },
            )
            rows = (data.get("result") or {}).get("data") or []
            for r in rows:
                dims = r.get("dimensions") or [{}]
                metrics = r.get("metrics") or [0, 0]
                out[str(dims[0].get("id"))] = {"units": float(metrics[0] or 0), "revenue": float(metrics[1] or 0)}
            if len(rows) < 1000:
                return out
            offset += 1000

    def finance(self, d1: date, d2: date) -> dict[str, float]:
        """Cash-flow statement summed over the period (chunks of up to 30 days)."""
        totals = {"revenue": 0.0, "returns": 0.0, "commission": 0.0, "services": 0.0, "logistics": 0.0}
        start = d1
        while start <= d2:
            end = min(d2, start + timedelta(days=29))
            page = 1
            page_count = 1
            while page <= page_count:
                data = self._post(
                    "/v1/finance/cash-flow-statement/list",
                    {
                        # Moscow calendar day bounds (Ozon cash-flow is Moscow-based).
                        "date": {"from": f"{start}T00:00:00.000+03:00", "to": f"{end}T23:59:59.999+03:00"},
                        "with_details": False,
                        "page": page,
                        "page_size": 100,
                    },
                )
                result = data.get("result") or {}
                page_count = max(1, int(result.get("page_count") or 1))
                for cf in result.get("cash_flows") or []:
                    totals["revenue"] += float(cf.get("orders_amount") or 0)
                    totals["returns"] += abs(float(cf.get("returns_amount") or 0))
                    # Ozon signs: negative = charge to seller, positive = credit. Invert into cost fields.
                    totals["commission"] -= float(cf.get("commission_amount") or 0)
                    totals["services"] -= float(cf.get("services_amount") or 0)
                    totals["logistics"] -= float(cf.get("item_delivery_and_return_amount") or 0)
                page += 1
            start = end + timedelta(days=1)
        return {k: round(v, 2) for k, v in totals.items()}

    @staticmethod
    def _rfc3339_bounds(days: int) -> tuple[str, str]:
        """Inclusive Moscow-ish window for posting list filters (RFC3339)."""
        end = datetime.now()
        start = end - timedelta(days=max(1, int(days)))
        return (
            start.strftime("%Y-%m-%dT00:00:00.000Z"),
            end.strftime("%Y-%m-%dT23:59:59.999Z"),
        )

    @staticmethod
    def _flatten_posting(posting: dict[str, Any], *, scheme: str) -> list[dict[str, Any]]:
        """One order line per product in a posting (for the unified orders feed)."""
        created = str(posting.get("created_at") or posting.get("in_process_at") or "")[:10]
        status = str(posting.get("status") or posting.get("substatus") or "unknown")
        posting_number = str(posting.get("posting_number") or posting.get("order_number") or "")
        cancelled = status.lower() in {"cancelled", "canceled"}
        financial = posting.get("financial_data") or {}
        fin_products = {
            str(p.get("product_id") or p.get("offer_id") or ""): p
            for p in (financial.get("products") or [])
            if isinstance(p, dict)
        }
        rows: list[dict[str, Any]] = []
        products = posting.get("products") or []
        if not products:
            rows.append(
                {
                    "date": created,
                    "sku": "",
                    "name": "",
                    "price": 0.0,
                    "qty": 0,
                    "status": status,
                    "cancelled": cancelled,
                    "scheme": scheme,
                    "posting_number": posting_number,
                    "order_id": posting.get("order_id") or posting_number,
                }
            )
            return rows
        for p in products:
            offer = str(p.get("offer_id") or p.get("sku") or "")
            qty = int(p.get("quantity") or 1)
            price = _to_float(p.get("price"))
            if price is None:
                fp = fin_products.get(str(p.get("sku") or "")) or fin_products.get(offer) or {}
                price = _to_float(fp.get("price")) or _to_float(fp.get("customer_price")) or 0.0
            line_total = float(price or 0) * qty
            rows.append(
                {
                    "date": created,
                    "sku": offer,
                    "name": p.get("name") or "",
                    "price": round(line_total, 2),
                    "unit_price": float(price or 0),
                    "qty": qty,
                    "status": status,
                    "cancelled": cancelled,
                    "scheme": scheme,
                    "posting_number": posting_number,
                    "order_id": posting.get("order_id") or posting_number,
                }
            )
        return rows

    def fbs_postings(self, days: int = 30, *, limit: int = 100) -> list[dict[str, Any]]:
        """FBS shipments via /v3/posting/fbs/list (offset pagination)."""
        since, to = self._rfc3339_bounds(days)
        out: list[dict[str, Any]] = []
        offset = 0
        page_limit = min(100, max(1, int(limit)))
        for _ in range(50):  # hard cap
            data = self._post(
                "/v3/posting/fbs/list",
                {
                    "dir": "DESC",
                    "filter": {"since": since, "to": to},
                    "limit": page_limit,
                    "offset": offset,
                    "with": {"analytics_data": False, "financial_data": True, "barcodes": False, "translit": False},
                },
            )
            result = data.get("result") or data
            postings = result.get("postings") or []
            for posting in postings:
                out.extend(self._flatten_posting(posting, scheme="FBS"))
            if not postings or not result.get("has_next"):
                return out
            offset += page_limit
        return out

    def fbo_postings(self, days: int = 30, *, limit: int = 100) -> list[dict[str, Any]]:
        """FBO shipments via /v3/posting/fbo/list (cursor pagination)."""
        since, to = self._rfc3339_bounds(days)
        out: list[dict[str, Any]] = []
        cursor = ""
        page_limit = min(1000, max(1, int(limit)))
        for _ in range(50):
            body: dict[str, Any] = {
                "filter": {"since": since, "to": to},
                "limit": page_limit,
                "sort_dir": "DESC",
                "with": {"analytics_data": False, "financial_data": True},
            }
            if cursor:
                body["cursor"] = cursor
            data = self._post("/v3/posting/fbo/list", body)
            # v3 may return top-level or under result
            result = data.get("result") if isinstance(data.get("result"), dict) else data
            postings = result.get("postings") or data.get("postings") or []
            for posting in postings:
                out.extend(self._flatten_posting(posting, scheme="FBO"))
            cursor = str(result.get("cursor") or data.get("cursor") or "")
            has_next = bool(result.get("has_next") if "has_next" in result else data.get("has_next"))
            if not postings or not has_next or not cursor:
                return out
        return out

    def orders(self, days: int = 30) -> list[dict[str, Any]]:
        """Unified Ozon order lines from FBS + FBO postings (never invents sales)."""
        rows = self.fbs_postings(days) + self.fbo_postings(days)
        rows.sort(key=lambda r: (r.get("date") or "", r.get("posting_number") or ""), reverse=True)
        return rows

    def check(self) -> dict[str, Any]:
        """Smoke-check credentials; never raises — returns ``ok`` + ``error`` on failure."""
        try:
            info = self.seller_info()
            company = info.get("company") or {}
            subscription = info.get("subscription") or {}
            products = self.list_products(limit=1000)
            return {
                "ok": True,
                "company": company.get("name"),
                "subscription": subscription.get("type"),
                "products": len(products),
            }
        except Exception as exc:  # noqa: BLE001 — CLI/UI need structured failure, not a traceback
            return {"ok": False, "error": str(exc)}

    def chat_list(self, *, limit: int = 50) -> list[dict[str, Any]]:
        """Buyer chats (Premium Plus/Pro)."""
        data = self._post(
            "/v3/chat/list",
            {"filter": {"chat_types": ["Buyer_Seller"]}, "limit": min(100, max(1, limit))},
        )
        chats: Any = data.get("chats")
        if chats is None and isinstance(data.get("result"), dict):
            chats = data["result"].get("chats")
        if chats is None and isinstance(data.get("result"), list):
            chats = data["result"]
        return [c for c in (chats or []) if isinstance(c, dict)]

    def chat_history(self, chat_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        data = self._post(
            "/v3/chat/history",
            {"chat_id": chat_id, "limit": min(100, max(1, limit)), "direction": "Backward"},
        )
        messages: Any = data.get("messages")
        if messages is None and isinstance(data.get("result"), dict):
            messages = data["result"].get("messages")
        return [m for m in (messages or []) if isinstance(m, dict)]

    def review_list(self, *, limit: int = 100, status: str = "ALL") -> list[dict[str, Any]]:
        """Product reviews (Premium Plus)."""
        body: dict[str, Any] = {"limit": min(100, max(1, limit))}
        if status and status != "ALL":
            body["status"] = status
        data = self._post("/v1/review/list", body)
        reviews: Any = data.get("reviews")
        if reviews is None and isinstance(data.get("result"), dict):
            reviews = data["result"].get("reviews")
        return [r for r in (reviews or []) if isinstance(r, dict)]

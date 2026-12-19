"""Avito Business API — items listing + order-management (when scoped).

Auth: client_credentials → Bearer token. Never invents sales.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from analitik_importa.config import Settings, get_settings
from analitik_importa.http_util import as_runtime, client as http_client

BASE_URL = "https://api.avito.ru"


def _to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class AvitoSellerClient:
    def __init__(self, settings: Settings | None = None, timeout: float = 30.0) -> None:
        self.settings = settings or get_settings()
        if not (self.settings.avito_client_id.strip() and self.settings.avito_client_secret.strip()):
            raise RuntimeError("Авито: укажите AVITO_CLIENT_ID и AVITO_CLIENT_SECRET.")
        self._timeout = timeout
        self._token: str | None = None

    def access_token(self) -> str:
        if self._token:
            return self._token
        try:
            with http_client(timeout=self._timeout) as c:
                r = c.post(
                    f"{BASE_URL}/token",
                    data={
                        "grant_type": "client_credentials",
                        "client_id": self.settings.avito_client_id.strip(),
                        "client_secret": self.settings.avito_client_secret.strip(),
                    },
                    headers={"Content-Type": "application/x-www-form-urlencoded"},
                )
        except httpx.HTTPError as exc:
            raise as_runtime(exc, "Авито") from exc
        if r.status_code >= 400:
            raise RuntimeError(f"Авито token HTTP {r.status_code}: {r.text[:400]}")
        token = (r.json() or {}).get("access_token")
        if not token:
            raise RuntimeError("Авито: в ответе /token нет access_token")
        self._token = str(token)
        return self._token

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token()}", "Accept": "application/json"}

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
        try:
            with http_client(timeout=self._timeout) as c:
                r = c.get(f"{BASE_URL}{path}", headers=self._headers(), params=params or {})
        except httpx.HTTPError as exc:
            raise as_runtime(exc, "Авито") from exc
        if r.status_code == 429:
            raise RuntimeError("Авито API rate limited (429).")
        if r.status_code >= 400:
            raise RuntimeError(f"Авито HTTP {r.status_code}: {r.text[:500]}")
        if not r.content:
            return {}
        return r.json()

    def check(self) -> dict[str, Any]:
        token = self.access_token()
        items = self.items(per_page=5, page=1)
        return {
            "ok": True,
            "token_prefix": token[:8] + "…",
            "items_sample": len(items),
        }

    def items(self, *, page: int = 1, per_page: int = 50, status: str = "active,old") -> list[dict[str, Any]]:
        """List seller items (объявления) with status/price/title."""
        data = self._get(
            "/core/v1/items",
            params={"page": page, "per_page": min(100, max(1, per_page)), "status": status},
        )
        if isinstance(data, list):
            return [x for x in data if isinstance(x, dict)]
        resources = data.get("resources") if isinstance(data, dict) else None
        return [x for x in (resources or []) if isinstance(x, dict)]

    def all_items(self, *, max_pages: int = 20, status: str = "active,old") -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            chunk = self.items(page=page, per_page=50, status=status)
            out.extend(chunk)
            if len(chunk) < 50:
                break
        return out

    def stocks_by_sku(self) -> dict[str, dict[str, int]]:
        """Map item id / sku → qty=1 for active listings (Avito has no classic FBO stock)."""
        out: dict[str, dict[str, int]] = {}
        for it in self.all_items(status="active"):
            sku = str(it.get("id") or it.get("sku") or "")
            if not sku:
                continue
            # One active listing ≈ one offer unit for unified warehouse visibility.
            out[sku] = {"qty": 1}
        return out

    def item_prices(self) -> dict[str, float]:
        prices: dict[str, float] = {}
        names: dict[str, str] = {}
        for it in self.all_items():
            sku = str(it.get("id") or "")
            price = _to_float(it.get("price"))
            if sku and price is not None:
                prices[sku] = price
            if sku and it.get("title"):
                names[sku] = str(it["title"])
        return prices

    def item_names(self) -> dict[str, str]:
        return {
            str(it.get("id")): str(it.get("title") or "")
            for it in self.all_items()
            if it.get("id") and it.get("title")
        }

    @staticmethod
    def flatten_order(order: dict[str, Any]) -> list[dict[str, Any]]:
        order_id = str(order.get("id") or order.get("marketplaceId") or "")
        created_raw = order.get("createdAt") or order.get("created_at") or ""
        if isinstance(created_raw, (int, float)):
            created = datetime.fromtimestamp(int(created_raw), tz=timezone.utc).date().isoformat()
        else:
            created = str(created_raw)[:10]
        status = str(order.get("status") or "")
        cancelled = status.lower() in {"canceled", "cancelled", "closed"}
        prices = order.get("prices") if isinstance(order.get("prices"), dict) else {}
        total = _to_float(prices.get("total") or prices.get("price") or order.get("price")) or 0.0
        items = order.get("items") or order.get("products") or []
        rows: list[dict[str, Any]] = []
        if not items:
            rows.append(
                {
                    "date": created,
                    "sku": "",
                    "name": "",
                    "price": float(total),
                    "qty": 0,
                    "status": status,
                    "cancelled": cancelled,
                    "scheme": "Avito",
                    "order_id": order_id,
                    "posting_number": order_id,
                }
            )
            return rows
        for it in items:
            sku = str(it.get("id") or it.get("avitoId") or it.get("sku") or "")
            qty = int(it.get("count") or it.get("quantity") or 1)
            unit = _to_float(it.get("price")) or (total / max(len(items), 1))
            rows.append(
                {
                    "date": created,
                    "sku": sku,
                    "name": it.get("title") or it.get("name") or "",
                    "price": round(float(unit) * qty, 2),
                    "qty": qty,
                    "status": status,
                    "cancelled": cancelled,
                    "scheme": "Avito",
                    "order_id": order_id,
                    "posting_number": order_id,
                }
            )
        return rows

    def orders(self, days: int = 30) -> list[dict[str, Any]]:
        """B2C order-management list (may 403 if scope/product not enabled — caller handles)."""
        since = datetime.now(timezone.utc) - timedelta(days=max(1, int(days)))
        date_from = int(since.timestamp())
        out: list[dict[str, Any]] = []
        page = 1
        for _ in range(50):
            data = self._get(
                "/order-management/1/orders",
                params={"dateFrom": date_from, "page": page, "limit": 20},
            )
            if isinstance(data, list):
                batch = data
                has_more = False
            else:
                batch = data.get("orders") or data.get("resources") or []
                has_more = bool(data.get("hasMore") or data.get("has_more"))
            for order in batch:
                if isinstance(order, dict):
                    out.extend(self.flatten_order(order))
            if not batch or not has_more:
                break
            page += 1
        out.sort(key=lambda r: (r.get("date") or "", r.get("order_id") or ""), reverse=True)
        return out

    def sales_by_sku(self, days: int = 30) -> dict[str, dict[str, float]]:
        agg: dict[str, dict[str, float]] = {}
        try:
            lines = self.orders(days)
        except Exception:
            return agg
        for line in lines:
            if line.get("cancelled"):
                continue
            sku = str(line.get("sku") or "")
            if not sku:
                continue
            row = agg.setdefault(sku, {"units": 0.0, "revenue": 0.0})
            row["units"] += float(line.get("qty") or 0)
            row["revenue"] += float(line.get("price") or 0)
        return agg

    def account_id(self) -> int:
        data = self._get("/core/v1/accounts/self")
        if isinstance(data, dict):
            uid = data.get("id") or (data.get("result") or {}).get("id")
            if uid:
                return int(uid)
        raise RuntimeError("Авито: не удалось получить id аккаунта (/core/v1/accounts/self).")

    def messenger_chats(self, *, unread_only: bool = False, limit: int = 50) -> list[dict[str, Any]]:
        uid = self.account_id()
        params: dict[str, Any] = {"limit": min(100, max(1, limit))}
        if unread_only:
            params["unread_only"] = "true"
        data = self._get(f"/messenger/v2/accounts/{uid}/chats", params=params)
        chats = data.get("chats") if isinstance(data, dict) else data
        return [c for c in (chats or []) if isinstance(c, dict)]

    def messenger_messages(self, chat_id: str, *, limit: int = 50) -> list[dict[str, Any]]:
        uid = self.account_id()
        data = self._get(
            f"/messenger/v3/accounts/{uid}/chats/{chat_id}/messages/",
            params={"limit": min(100, max(1, limit))},
        )
        messages = data.get("messages") if isinstance(data, dict) else data
        return [m for m in (messages or []) if isinstance(m, dict)]

    def reviews(self, *, offset: int = 0, limit: int = 20) -> list[dict[str, Any]]:
        data = self._get(
            "/ratings/v1/reviews",
            params={"offset": max(0, offset), "limit": min(50, max(1, limit))},
        )
        reviews = data.get("reviews") if isinstance(data, dict) else []
        return [r for r in (reviews or []) if isinstance(r, dict)]

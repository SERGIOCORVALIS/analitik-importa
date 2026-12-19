"""Wildberries Promotion API — кампании и статистика (advert-api).

Нужен токен с категорией «Продвижение». Не выдумывает продажи.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import httpx

from analitik_importa.config import Settings, get_settings
from analitik_importa.http_util import as_runtime, client as http_client

ADVERT = "https://advert-api.wildberries.ru"

STATUS_RU = {
    4: "Готова к запуску",
    7: "Завершена",
    8: "Отказ",
    9: "Активна",
    11: "Пауза",
}


class WbAdsClient:
    def __init__(self, settings: Settings | None = None, timeout: float = 45.0) -> None:
        self.settings = settings or get_settings()
        if not self.settings.wb_api_token.strip():
            raise RuntimeError("WB Ads: укажите WB_API_TOKEN с категорией «Продвижение».")
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"Authorization": self.settings.wb_api_token.strip()}

    def _request(self, method: str, path: str, *, params: dict | None = None, json: Any = None) -> Any:
        try:
            with http_client(timeout=self._timeout) as c:
                r = c.request(method, f"{ADVERT}{path}", headers=self._headers(), params=params, json=json)
        except httpx.HTTPError as exc:
            raise as_runtime(exc, "WB Ads") from exc
        if r.status_code == 401:
            raise RuntimeError("WB Ads: токен не принят (401). Проверьте WB_API_TOKEN.")
        if r.status_code == 403:
            raise RuntimeError(
                "WB Ads: нет доступа к Продвижению (403). Добавьте категорию «Продвижение» в токен."
            )
        if r.status_code >= 400:
            raise RuntimeError(f"WB Ads HTTP {r.status_code}: {(r.text or '')[:400]}")
        if not r.content:
            return {}
        try:
            return r.json()
        except ValueError:
            return r.text

    def promotion_count(self) -> dict[str, Any]:
        data = self._request("GET", "/adv/v1/promotion/count")
        return data if isinstance(data, dict) else {}

    def campaigns(self, *, statuses: str = "4,7,9,11", limit: int = 50) -> list[dict[str, Any]]:
        """Список кампаний (api/advert/v2/adverts или v3)."""
        rows: list[dict[str, Any]] = []
        next_token = ""
        for _ in range(20):
            params: dict[str, Any] = {"statuses": statuses, "limit": min(50, limit)}
            if next_token:
                params["next"] = next_token
            data = self._request("GET", "/api/advert/v2/adverts", params=params)
            if not isinstance(data, dict):
                break
            batch = data.get("adverts") or data.get("list") or []
            if not batch and isinstance(data.get("adverts"), list):
                batch = data["adverts"]
            for c in batch:
                advert_id = c.get("advertId") or c.get("advert_id") or c.get("id")
                settings = c.get("settings") or {}
                name = settings.get("name") or c.get("name") or str(advert_id)
                status = int(c.get("status") or 0)
                payment = settings.get("paymentType") or c.get("paymentType") or ""
                # sample bid from first nm
                bid_val = None
                for nm in c.get("nms") or []:
                    for b in nm.get("bids") or []:
                        raw = b.get("value")
                        if raw is not None:
                            # WB often returns kopecks * 100 or micro — treat >= 1000 as копейки/100
                            num = float(raw)
                            bid_val = num / 100 if num >= 1000 else num
                            break
                    if bid_val is not None:
                        break
                rows.append(
                    {
                        "campaign_id": str(advert_id),
                        "name": str(name),
                        "status": STATUS_RU.get(status, str(status)),
                        "status_code": status,
                        "payment": payment,
                        "bid": bid_val,
                    }
                )
            next_token = data.get("next") or ""
            if not batch or not next_token or len(rows) >= limit:
                break
        return rows[:limit]

    def fullstats(self, advert_ids: list[str], d1: date, d2: date) -> list[dict[str, Any]]:
        if not advert_ids:
            return []
        ids = ",".join(advert_ids[:50])
        data = self._request(
            "GET",
            "/adv/v3/fullstats",
            params={"ids": ids, "beginDate": d1.isoformat(), "endDate": d2.isoformat()},
        )
        rows = data if isinstance(data, list) else (data.get("data") or data.get("rows") or [])
        out: list[dict[str, Any]] = []
        for r in rows or []:
            out.append(
                {
                    "campaign_id": str(r.get("advertId") or r.get("advert_id") or ""),
                    "views": float(r.get("views") or r.get("viewsCount") or 0),
                    "clicks": float(r.get("clicks") or r.get("clicksCount") or 0),
                    "spent": float(r.get("sum") or r.get("spent") or r.get("sum_price") or 0),
                    "orders": float(r.get("orders") or r.get("ordersCount") or 0),
                    "atbs": float(r.get("atbs") or 0),
                }
            )
        return out

    def snapshot(self, *, days: int = 7) -> list[dict[str, Any]]:
        """Нормализованные строки для хаба рекламы."""
        if self.settings.use_api_stubs:
            return []
        camps = self.campaigns()
        d2 = date.today()
        d1 = d2 - timedelta(days=max(1, days - 1))
        stats_by_id = {s["campaign_id"]: s for s in self.fullstats([c["campaign_id"] for c in camps], d1, d2)}
        out: list[dict[str, Any]] = []
        for c in camps:
            st = stats_by_id.get(c["campaign_id"]) or {}
            out.append(
                {
                    "channel": "wb",
                    "channel_label": "Wildberries",
                    "campaign_id": c["campaign_id"],
                    "campaign_name": c["name"],
                    "status": c["status"],
                    "views": st.get("views", 0),
                    "clicks": st.get("clicks", 0),
                    "spent": st.get("spent", 0),
                    "orders": st.get("orders", 0),
                    "bid": c.get("bid"),
                    "bid_unit": "₽",
                    "can_manage_bids": True,
                    "period": f"{d1} — {d2}",
                }
            )
        return out

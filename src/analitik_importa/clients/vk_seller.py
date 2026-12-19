"""VK community messages + market reviews (community token)."""

from __future__ import annotations

from typing import Any

import httpx

from analitik_importa.config import Settings, get_settings
from analitik_importa.http_util import as_runtime, client as http_client

API = "https://api.vk.com/method"
API_VERSION = "5.199"


class VkSellerClient:
    def __init__(self, settings: Settings | None = None, timeout: float = 30.0) -> None:
        self.settings = settings or get_settings()
        token = (self.settings.vk_community_token or "").strip()
        group = (self.settings.vk_group_id or "").strip()
        if not token or not group:
            raise RuntimeError("ВКонтакте: укажите VK_COMMUNITY_TOKEN и VK_GROUP_ID.")
        self._token = token
        self.group_id = abs(int(group))
        self._timeout = timeout

    def _call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        body = {"access_token": self._token, "v": API_VERSION, **(params or {})}
        try:
            with http_client(timeout=self._timeout) as c:
                r = c.post(f"{API}/{method}", data=body)
        except httpx.HTTPError as exc:
            raise as_runtime(exc, "ВКонтакте") from exc
        if r.status_code >= 400:
            raise RuntimeError(f"VK HTTP {r.status_code}: {r.text[:400]}")
        data = r.json() if r.content else {}
        if isinstance(data, dict) and data.get("error"):
            err = data["error"]
            raise RuntimeError(f"VK {method}: {err.get('error_msg') or err}")
        return data.get("response", data)

    def conversations(self, *, count: int = 40) -> list[dict[str, Any]]:
        data = self._call("messages.getConversations", {"count": min(200, max(1, count)), "extended": 0})
        items = data.get("items") if isinstance(data, dict) else []
        return [i for i in (items or []) if isinstance(i, dict)]

    def history(self, peer_id: int, *, count: int = 50) -> list[dict[str, Any]]:
        data = self._call("messages.getHistory", {"peer_id": peer_id, "count": min(200, max(1, count))})
        items = data.get("items") if isinstance(data, dict) else []
        return [i for i in (items or []) if isinstance(i, dict)]

    def community_reviews(self, *, limit: int = 50) -> list[dict[str, Any]]:
        data = self._call(
            "market.getCommunityReviews",
            {"community_id": self.group_id, "limit": min(100, max(1, limit)), "sort": "date"},
        )
        items = data.get("items") if isinstance(data, dict) else data
        if isinstance(items, dict):
            items = items.get("items") or items.get("reviews") or []
        return [i for i in (items or []) if isinstance(i, dict)]

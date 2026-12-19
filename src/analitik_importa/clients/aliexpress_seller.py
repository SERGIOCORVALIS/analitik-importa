"""AliExpress Open Platform (TOP gateway) — order evaluations + message relations.

Requires seller app credentials. Never invents data.
"""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

import httpx

from analitik_importa.config import Settings, get_settings
from analitik_importa.http_util import as_runtime, client as http_client

GATEWAY = "https://api-sg.aliexpress.com/sync"


class AliexpressSellerClient:
    def __init__(self, settings: Settings | None = None, timeout: float = 40.0) -> None:
        self.settings = settings or get_settings()
        app_key = (self.settings.aliexpress_app_key or "").strip()
        secret = (self.settings.aliexpress_app_secret or "").strip()
        token = (self.settings.aliexpress_access_token or "").strip()
        if not (app_key and secret and token):
            raise RuntimeError(
                "AliExpress: укажите ALIEXPRESS_APP_KEY, ALIEXPRESS_APP_SECRET и ALIEXPRESS_ACCESS_TOKEN."
            )
        self.app_key = app_key
        self._secret = secret
        self.access_token = token
        self._timeout = timeout

    def _sign(self, params: dict[str, str]) -> str:
        pieces = "".join(f"{k}{params[k]}" for k in sorted(params))
        raw = f"{self._secret}{pieces}{self._secret}"
        return hashlib.md5(raw.encode("utf-8")).hexdigest().upper()

    def _call(self, method: str, biz: dict[str, Any] | None = None) -> dict[str, Any]:
        params: dict[str, str] = {
            "method": method,
            "app_key": self.app_key,
            "session": self.access_token,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()),
            "format": "json",
            "v": "2.0",
            "sign_method": "md5",
        }
        if biz:
            for k, v in biz.items():
                params[k] = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, separators=(",", ":"))
        params["sign"] = self._sign(params)
        try:
            with http_client(timeout=self._timeout) as c:
                r = c.post(GATEWAY, data=params)
        except httpx.HTTPError as exc:
            raise as_runtime(exc, "AliExpress") from exc
        if r.status_code >= 400:
            raise RuntimeError(f"AliExpress HTTP {r.status_code}: {r.text[:400]}")
        data = r.json() if r.content else {}
        if isinstance(data, dict) and data.get("error_response"):
            err = data["error_response"]
            raise RuntimeError(f"AliExpress {method}: {err.get('msg') or err}")
        return data if isinstance(data, dict) else {}

    def list_order_evaluations(self, parent_order_ids: list[int | str]) -> list[dict[str, Any]]:
        """aliexpress.evaluation.listorderevaluation.get — buyer feedback by parent order ids."""
        ids = [int(x) for x in parent_order_ids[:50]]
        if not ids:
            return []
        data = self._call(
            "aliexpress.evaluation.listorderevaluation.get",
            {"trade_evaluation_request": {"parent_order_ids": ids}},
        )
        root = data.get("aliexpress_evaluation_listorderevaluation_get_response") or data
        rows = root.get("target_list") or root.get("target_list", {}).get("trade_evaluation_open_dto") or []
        if isinstance(rows, dict):
            rows = rows.get("trade_evaluation_open_dto") or []
        return [r for r in rows if isinstance(r, dict)]

    def message_relations(self, *, current_page: int = 1, page_size: int = 20) -> list[dict[str, Any]]:
        """Message center relation list (站内信). Method name may vary by app scope."""
        data = self._call(
            "aliexpress.message.redefining.versiontwo.querymsgrelationlist",
            {"current_page": current_page, "page_size": page_size},
        )
        # Response shape differs by API version — normalize loosely.
        root: dict[str, Any] = data
        for k, v in data.items():
            if isinstance(v, dict) and ("response" in k.lower() or "result" in k.lower()):
                root = v
                break
        for key in ("result", "result_list", "relation_list", "msg_relation_list"):
            val = root.get(key)
            if isinstance(val, list):
                return [x for x in val if isinstance(x, dict)]
            if isinstance(val, dict):
                for inner in ("relation_list", "list", "msg_relation_list"):
                    if isinstance(val.get(inner), list):
                        return [x for x in val[inner] if isinstance(x, dict)]
        return []

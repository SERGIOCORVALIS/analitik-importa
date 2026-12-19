#!/usr/bin/env python3
"""Static landing (8501) + registration/login API against the same SQLite as Streamlit.

Usage:
  python scripts/landing_server.py
  python scripts/landing_server.py --port 8501
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from analitik_importa.accounts import hash_session_token  # noqa: E402
from analitik_importa.billing_acquiring import (  # noqa: E402
    acquiring_configured,
    apply_verified_webhook,
    fetch_acquiring_payment,
)
from analitik_importa.config import ROOT_DIR, get_settings  # noqa: E402
from analitik_importa.csrf import (  # noqa: E402
    CSRF_COOKIE,
    CSRF_HEADER,
    csrf_cookie_header,
    csrf_tokens_match,
    new_csrf_token,
)
from analitik_importa.observability import (  # noqa: E402
    inc,
    new_request_id,
    observe_http,
    prometheus_text,
    setup_observability,
)
from analitik_importa.http_security import (  # noqa: E402
    apply_security_headers,
    cors_allowlist,
    is_production,
    resolve_cors_origin,
)
from analitik_importa.landing_api import (  # noqa: E402
    login_from_landing,
    record_landing_event,
    register_from_landing,
    sanitize_utm,
)
from analitik_importa.password_reset import (  # noqa: E402
    confirm_password_reset,
    request_password_reset,
    smtp_reset_configured,
)
from analitik_importa.session_cookie import (  # noqa: E402
    clear_session_cookie_header,
    session_cookie_header,
    token_from_cookie_header,
)
from analitik_importa.sber_auth import SberOAuthConfig  # noqa: E402
from analitik_importa.support_mail import support_email  # noqa: E402
from analitik_importa.storage import Book  # noqa: E402

LANDING_DIR = ROOT_DIR / "landing"
DEFAULT_PORT = 8501
MAX_JSON_BYTES = 32_768
AUTH_RATE_LIMIT = 20
AUTH_RATE_WINDOW_SEC = 60


def _dashboard_url() -> str:
    s = get_settings()
    url = (s.dashboard_url or "").strip().rstrip("/")
    if url:
        return url
    return "http://127.0.0.1:8502"


def _align_loopback_url(url: str, request_host_header: str) -> str:
    """Cookie host-only: localhost и 127.0.0.1 — разные хосты, кабинет должен совпасть с витриной."""
    parsed = urlparse(url)
    req_host = (request_host_header or "").split(":")[0].strip().lower()
    dash_host = (parsed.hostname or "").lower()
    loopback = {"127.0.0.1", "localhost"}
    if dash_host in loopback and req_host in loopback:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        scheme = parsed.scheme or "http"
        return f"{scheme}://{req_host}:{port}"
    return url.rstrip("/")


def _allowlist() -> frozenset[str]:
    s = get_settings()
    return cors_allowlist(
        public_landing_url=s.public_landing_url or "http://127.0.0.1:8501/",
        dashboard_url=_dashboard_url(),
        extra=s.landing_cors_origins,
    )


def _cors_for(handler: SimpleHTTPRequestHandler) -> str | None:
    return resolve_cors_origin(handler.headers.get("Origin"), _allowlist())


def _json_response(
    handler: SimpleHTTPRequestHandler,
    status: int,
    payload: dict[str, Any],
    *,
    extra_headers: list[tuple[str, str]] | None = None,
) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    request_id = getattr(handler, "_request_id", "") or new_request_id()
    handler.send_header("X-Request-Id", request_id)
    for key, value in extra_headers or ():
        handler.send_header(key, value)
    handler.end_headers()
    handler.wfile.write(body)
    started = float(getattr(handler, "_started_at", 0.0) or 0.0)
    latency = (time.time() - started) * 1000 if started else 0.0
    observe_http(
        route=urlparse(getattr(handler, "path", "") or "").path,
        status=status,
        latency_ms=latency,
        request_id=request_id,
    )


def _auth_success_response(handler: SimpleHTTPRequestHandler, result: dict[str, Any]) -> None:
    dash = _align_loopback_url(_dashboard_url(), handler.headers.get("Host") or "")
    token = str(result.pop("session_token", "") or "")
    result.pop("handoff", None)
    result["cabinet_url"] = f"{dash}/"
    result["account_url"] = f"{dash}/account"
    headers = [("Set-Cookie", session_cookie_header(token))] if token else []
    _json_response(handler, 200, result, extra_headers=headers)


def _read_json(handler: SimpleHTTPRequestHandler) -> dict[str, Any]:
    length = int(handler.headers.get("Content-Length") or 0)
    if length < 0 or length > MAX_JSON_BYTES:
        raise ValueError("Слишком большое тело запроса.")
    raw = handler.rfile.read(length) if length > 0 else b"{}"
    try:
        data = json.loads(raw.decode("utf-8") or "{}")
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError("Тело запроса должно быть JSON.") from exc
    if not isinstance(data, dict):
        raise ValueError("Ожидался JSON-объект.")
    return data


def _auth_rate_allowed(bucket: str) -> bool:
    """True — запрос в лимите. В prod при сбое Redis — отказ (fail closed)."""
    from analitik_importa.redis_store import get_redis

    store = get_redis()
    if is_production() and store.backend != "redis":
        return False
    try:
        return bool(store.allow_rate(bucket, limit=AUTH_RATE_LIMIT, window_sec=AUTH_RATE_WINDOW_SEC))
    except Exception:
        return not is_production()


class LandingHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, directory=str(LANDING_DIR), **kwargs)

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def list_directory(self, path: str) -> None:  # noqa: ARG002
        self.send_error(404, "Not Found")
        return None

    def end_headers(self) -> None:
        apply_security_headers(self, cors_origin=_cors_for(self))
        super().end_headers()

    def do_OPTIONS(self) -> None:  # noqa: N802
        origin = _cors_for(self)
        if self.headers.get("Origin") and origin is None:
            self.send_response(403)
            self.end_headers()
            return
        self.send_response(204)
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        self._request_id = new_request_id()
        self._started_at = time.time()
        if path == "/api/config":
            dash = _align_loopback_url(_dashboard_url(), self.headers.get("Host") or "")
            cfg = SberOAuthConfig.from_env()
            _json_response(
                self,
                200,
                {
                    "ok": True,
                    "dashboard_url": dash,
                    "account_url": f"{dash}/account",
                    "home_url": f"{dash}/",
                    "sber_id_ready": cfg.sber_id_ready(),
                    "sber_biz_ready": cfg.sber_biz_ready(),
                    "metrika_id": (os.environ.get("YANDEX_METRIKA_ID") or "").strip(),
                    "acquiring_ready": acquiring_configured(),
                    "smtp_ready": smtp_reset_configured(),
                    "support_email": support_email(),
                },
            )
            return
        if path == "/api/csrf":
            token = new_csrf_token()
            _json_response(
                self,
                200,
                {"ok": True, "token": token},
                extra_headers=[("Set-Cookie", csrf_cookie_header(token))],
            )
            return
        if path == "/metrics":
            body = prometheus_text().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path in ("/api/logout", "/logout"):
            self._handle_logout()
            return
        if path in ("/health/live", "/health/ready"):
            self._handle_health(path)
            return
        if path.startswith("/api/"):
            _json_response(self, 404, {"ok": False, "error": "Неизвестный API-метод."})
            return
        super().do_GET()
        latency = (time.time() - float(self._started_at)) * 1000
        observe_http(
            route=path,
            status=200,
            latency_ms=latency,
            request_id=str(self._request_id),
        )

    def _handle_health(self, path: str) -> None:
        if path == "/health/live":
            _json_response(self, 200, {"ok": True, "live": True})
            return
        from analitik_importa.runtime_guard import health_ready_payload

        status, payload = health_ready_payload()
        _json_response(self, status, payload)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        origin_header = self.headers.get("Origin")
        self._request_id = new_request_id()
        self._started_at = time.time()
        if origin_header and _cors_for(self) is None:
            _json_response(self, 403, {"ok": False, "error": "Источник запроса не разрешён."})
            return
        if path == "/api/billing/webhook":
            self._handle_billing_webhook()
            return
        if path in (
            "/api/register",
            "/api/login",
            "/api/password-reset/request",
            "/api/password-reset/confirm",
        ) and not self._csrf_ok():
            _json_response(self, 403, {"ok": False, "error": "CSRF-токен отсутствует или неверен."})
            return
        if path in (
            "/api/register",
            "/api/login",
            "/api/password-reset/request",
            "/api/password-reset/confirm",
        ):
            ip = self.client_address[0] if self.client_address else "unknown"
            if not _auth_rate_allowed(f"landing:{path}:{ip}"):
                _json_response(self, 429, {"ok": False, "error": "Слишком много запросов — подождите минуту."})
                return
        if path == "/api/register":
            self._handle_register()
            return
        if path == "/api/login":
            self._handle_login()
            return
        if path == "/api/password-reset/request":
            self._handle_reset_request()
            return
        if path == "/api/password-reset/confirm":
            self._handle_reset_confirm()
            return
        if path == "/api/event":
            self._handle_event()
            return
        _json_response(self, 404, {"ok": False, "error": "Неизвестный API-метод."})

    def _csrf_ok(self) -> bool:
        csrf_cookie = ""
        for part in (self.headers.get("Cookie") or "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == CSRF_COOKIE:
                csrf_cookie = value.strip()
        header = (self.headers.get(CSRF_HEADER) or "").strip()
        return csrf_tokens_match(header, csrf_cookie)

    def _handle_billing_webhook(self) -> None:
        if not acquiring_configured():
            _json_response(self, 503, {"ok": False, "error": "Эквайер не настроен."})
            return
        try:
            data = _read_json(self)
            obj = data.get("object") if isinstance(data.get("object"), dict) else data
            provider_id = str((obj or {}).get("id") or "")
            verified = fetch_acquiring_payment(provider_id)
            public_id = str((verified.get("metadata") or {}).get("public_id") or "")
            book = Book()
            pay = book.get_payment_by_public_id(public_id)
            if not pay:
                _json_response(self, 404, {"ok": False, "error": "Платёж не найден."})
                return
            result = apply_verified_webhook(pay, verified)
            book.update_payment_row(
                public_id,
                status=result.payment["status"],
                updated_at=result.payment.get("updated_at"),
                paid_at=result.payment.get("paid_at"),
                meta=result.payment.get("meta") or {},
            )
            if result.activated and pay.get("user_id"):
                book.update_user_plan(
                    int(pay["user_id"]),
                    result.activated["plan_id"],
                    result.activated["plan_expires_at"],
                    is_active=1,
                )
                inc("analitik_payments_activated_total")
            inc("analitik_payments_webhook_ok_total")
            _json_response(self, 200, {"ok": True})
        except ValueError as exc:
            _json_response(self, 400, {"ok": False, "error": str(exc)})
        except Exception:
            self.log_message("billing webhook failed")
            _json_response(self, 500, {"ok": False, "error": "Не удалось обработать webhook."})

    def _client_meta(self) -> tuple[str, str]:
        ip = self.client_address[0] if self.client_address else "127.0.0.1"
        ua = self.headers.get("User-Agent") or "landing"
        return str(ip)[:64], str(ua)[:256]

    def _email_bucket(self, path: str, email: str, ip: str) -> str:
        return f"landing:{path}:{ip}:{(email or '').strip().lower()[:120]}"

    def _handle_register(self) -> None:
        try:
            data = _read_json(self)
            ip, ua = self._client_meta()
            email = str(data.get("email") or "")
            if not _auth_rate_allowed(self._email_bucket("/api/register", email, ip)):
                _json_response(self, 429, {"ok": False, "error": "Слишком много запросов — подождите минуту."})
                return
            result = register_from_landing(
                Book(),
                email=email,
                password=str(data.get("password") or ""),
                password2=str(data.get("password2") or data.get("password") or ""),
                phone=str(data.get("phone") or ""),
                name=str(data.get("name") or ""),
                consents=data.get("consents") if isinstance(data.get("consents"), dict) else {},
                ip_address=ip,
                user_agent=ua,
                utm=sanitize_utm(data.get("utm") if isinstance(data.get("utm"), dict) else data),
                last_utm=sanitize_utm(data.get("last_utm") if isinstance(data.get("last_utm"), dict) else None),
            )
            inc("analitik_register_ok_total")
            _auth_success_response(self, result)
        except ValueError as exc:
            _json_response(self, 400, {"ok": False, "error": str(exc)})
        except Exception:
            self.log_message("register failed")
            _json_response(self, 500, {"ok": False, "error": "Ошибка регистрации. Попробуйте позже."})

    def _handle_login(self) -> None:
        try:
            data = _read_json(self)
            ip, _ua = self._client_meta()
            email = str(data.get("email") or "")
            if not _auth_rate_allowed(self._email_bucket("/api/login", email, ip)):
                _json_response(self, 429, {"ok": False, "error": "Слишком много запросов — подождите минуту."})
                return
            result = login_from_landing(
                Book(),
                email=email,
                password=str(data.get("password") or ""),
                last_utm=sanitize_utm(data.get("last_utm") if isinstance(data.get("last_utm"), dict) else None),
            )
            inc("analitik_login_ok_total")
            _auth_success_response(self, result)
        except ValueError as exc:
            inc("analitik_login_fail_total")
            _json_response(self, 400, {"ok": False, "error": str(exc)})
        except Exception:
            self.log_message("login failed")
            _json_response(self, 500, {"ok": False, "error": "Ошибка входа. Попробуйте позже."})

    def _handle_reset_request(self) -> None:
        try:
            data = _read_json(self)
            email = str(data.get("email") or "")
            ip, _ua = self._client_meta()
            if not _auth_rate_allowed(self._email_bucket("/api/password-reset/request", email, ip)):
                _json_response(self, 429, {"ok": False, "error": "Слишком много запросов — подождите минуту."})
                return
            result = request_password_reset(Book(), email)
            _json_response(self, 200, {"ok": True, "message": result["message"]})
        except Exception:
            self.log_message("password reset request failed")
            _json_response(self, 500, {"ok": False, "error": "Не удалось обработать запрос. Попробуйте позже."})

    def _handle_reset_confirm(self) -> None:
        try:
            data = _read_json(self)
            confirm_password_reset(
                Book(),
                token=str(data.get("token") or ""),
                password=str(data.get("password") or ""),
                password2=str(data.get("password2") or ""),
            )
            _json_response(self, 200, {"ok": True, "message": "Пароль обновлён. Войдите с новым паролем."})
        except ValueError as exc:
            _json_response(self, 400, {"ok": False, "error": str(exc)})
        except Exception:
            self.log_message("password reset confirm failed")
            _json_response(self, 500, {"ok": False, "error": "Не удалось обновить пароль. Попробуйте позже."})

    def _handle_event(self) -> None:
        ip = self.client_address[0] if self.client_address else "unknown"
        if not _auth_rate_allowed(f"landing:/api/event:{ip}"):
            _json_response(self, 429, {"ok": False, "error": "Слишком много запросов — подождите минуту."})
            return
        try:
            data = _read_json(self)
            record_landing_event(
                Book(),
                event=str(data.get("event") or ""),
                path=str(data.get("path") or ""),
                utm=data.get("utm") if isinstance(data.get("utm"), dict) else data,
            )
            _json_response(self, 200, {"ok": True})
        except ValueError as exc:
            _json_response(self, 400, {"ok": False, "error": str(exc)})
        except Exception:
            self.log_message("landing event failed")
            _json_response(self, 500, {"ok": False, "error": "Не удалось записать событие."})

    def _handle_logout(self) -> None:
        token = token_from_cookie_header(self.headers.get("Cookie") or "")
        if token:
            token_hash = hash_session_token(token)
            try:
                Book().delete_session_by_hash(token_hash)
            except Exception:
                self.log_message("logout sql failed")
            try:
                from analitik_importa.redis_store import get_redis

                get_redis().delete_session(token_hash)
            except Exception:
                pass
        self.send_response(302)
        self.send_header("Location", "/")
        self.send_header("Set-Cookie", clear_session_cookie_header())
        self.end_headers()


def main() -> None:
    parser = argparse.ArgumentParser(description="Analitik Importa static landing + auth API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    if not LANDING_DIR.is_dir():
        raise SystemExit(f"Landing dir missing: {LANDING_DIR}")
    from analitik_importa.runtime_guard import assert_runtime_ready

    setup_observability()
    assert_runtime_ready()
    httpd = ThreadingHTTPServer((args.host, args.port), LandingHandler)
    dash = _dashboard_url()
    print(f"Landing http://{args.host}:{args.port}/  → cabinet {dash}", flush=True)
    print(
        "API: POST /api/register  POST /api/login  "
        "POST /api/password-reset/request  POST /api/password-reset/confirm  "
        "POST /api/event  GET /api/logout  GET /api/config",
        flush=True,
    )
    print("Health: GET /health/live  GET /health/ready", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.", flush=True)


if __name__ == "__main__":
    main()

"""Shared httpx helpers: bypass broken system proxies, wrap network errors as RuntimeError."""

from __future__ import annotations

import httpx

# Marketplace APIs must not inherit a corporate HTTP(S)_PROXY that returns 407.
# Scrapers of public pages can still opt into trust_env=True if needed.
DEFAULT_TRUST_ENV = False


def client(**kwargs) -> httpx.Client:
    kwargs.setdefault("trust_env", DEFAULT_TRUST_ENV)
    return httpx.Client(**kwargs)


def as_runtime(exc: BaseException, prefix: str) -> RuntimeError:
    if isinstance(exc, httpx.ProxyError):
        return RuntimeError(
            f"{prefix}: системный прокси отклонил запрос ({exc}). "
            "В клиентах API прокси отключён (trust_env=False); если ошибка остаётся — проверьте сеть."
        )
    if isinstance(exc, httpx.TimeoutException):
        return RuntimeError(f"{prefix}: сервер не ответил вовремя ({exc})")
    if isinstance(exc, httpx.HTTPError):
        return RuntimeError(f"{prefix}: сетевая ошибка ({type(exc).__name__}: {exc})")
    return RuntimeError(f"{prefix}: {exc}")

"""Минимальная наблюдаемость: JSON-логи, Prometheus text, optional Sentry/OTEL."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from typing import Any

_lock = threading.Lock()
_counters: dict[str, float] = {}
_latency_buckets_ms = (50.0, 100.0, 250.0, 500.0, 1000.0, 2500.0)
_latency_bucket_counts: dict[float, float] = {bound: 0.0 for bound in _latency_buckets_ms}
_latency_inf = 0.0
_latency_sum = 0.0
_latency_count = 0.0
_configured = False
_STARTED_MONOTONIC = time.monotonic()
_METRIC_PREFIX = "ai:metric:"
_LATENCY_SUM_KEY = "ai:metric:analitik_http_latency_ms_sum"
_LATENCY_COUNT_KEY = "ai:metric:analitik_http_latency_ms_count"
_LATENCY_INF_KEY = "ai:metric:analitik_http_latency_ms_bucket_inf"


def _latency_bucket_key(bound: float) -> str:
    return f"ai:metric:analitik_http_latency_ms_bucket_{int(bound)}"


def setup_observability() -> None:
    global _configured
    if _configured:
        return
    _configured = True
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    dsn = (os.environ.get("SENTRY_DSN") or "").strip()
    if dsn:
        try:
            import sentry_sdk

            sentry_sdk.init(dsn=dsn, send_default_pii=False, traces_sample_rate=0.0)
        except ImportError:
            logging.getLogger("analitik").warning("SENTRY_DSN задан, пакет sentry-sdk не установлен.")
    endpoint = (os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") or "").strip()
    if endpoint:
        try:
            from opentelemetry import trace
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            provider = TracerProvider()
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
            trace.set_tracer_provider(provider)
        except ImportError:
            logging.getLogger("analitik").warning(
                "OTEL_EXPORTER_OTLP_ENDPOINT задан, пакеты OpenTelemetry не установлены."
            )


def new_request_id() -> str:
    return uuid.uuid4().hex


def log_event(**fields: Any) -> None:
    payload = {k: v for k, v in fields.items() if k not in {"email", "password", "token", "authorization"}}
    logging.getLogger("analitik").info(json.dumps(payload, ensure_ascii=False, default=str))


def _redis_add(name: str, value: float) -> None:
    try:
        from analitik_importa.redis_store import get_redis

        store = get_redis()
        if store.redis_available:
            store.add_metric(name, value)
    except Exception as exc:  # noqa: BLE001 — метрика не должна ронять запрос
        log_event(event="metric_redis_failed", metric=name, error=type(exc).__name__)


def inc(name: str, value: float = 1.0) -> None:
    with _lock:
        _counters[name] = float(_counters.get(name) or 0.0) + float(value)
    _redis_add(name, float(value))


def observe_http(*, route: str, status: int, latency_ms: float, request_id: str) -> None:
    global _latency_inf, _latency_sum, _latency_count
    inc("analitik_http_requests_total")
    if status >= 500:
        inc("analitik_http_5xx_total")
    elif status >= 400:
        inc("analitik_http_4xx_total")
    latency = max(0.0, float(latency_ms))
    with _lock:
        _latency_sum += latency
        _latency_count += 1.0
        _latency_inf += 1.0
        for bound in _latency_buckets_ms:
            if latency <= bound:
                _latency_bucket_counts[bound] += 1.0
    try:
        from analitik_importa.redis_store import get_redis

        store = get_redis()
        if store.redis_available:
            store.add_metric_raw(_LATENCY_SUM_KEY, latency)
            store.add_metric_raw(_LATENCY_COUNT_KEY, 1.0)
            store.add_metric_raw(_LATENCY_INF_KEY, 1.0)
            for bound in _latency_buckets_ms:
                if latency <= bound:
                    store.add_metric_raw(_latency_bucket_key(bound), 1.0)
    except Exception as exc:  # noqa: BLE001
        log_event(event="metric_redis_failed", metric="latency", error=type(exc).__name__)
    log_event(
        request_id=request_id,
        route=route,
        status=status,
        latency_ms=round(latency, 2),
    )


def _metric_items() -> dict[str, float]:
    with _lock:
        items = dict(_counters)
    try:
        from analitik_importa.redis_store import get_redis

        store = get_redis()
        if store.redis_available:
            remote = store.metric_values()
            if remote:
                items.update(remote)
    except Exception as exc:  # noqa: BLE001
        log_event(event="metric_redis_read_failed", error=type(exc).__name__)
    if "analitik_http_requests_total" not in items:
        items["analitik_http_requests_total"] = 0.0
    return items


def prometheus_text() -> str:
    lines = [
        "# HELP analitik_http_requests_total HTTP requests",
        "# TYPE analitik_http_requests_total counter",
    ]
    items = _metric_items()
    for key in sorted(items):
        if key.startswith("analitik_http_latency_ms_"):
            continue
        metric = key if key.replace("_", "").isalnum() else "analitik_metric"
        lines.append(f"{metric} {items[key]}")
    with _lock:
        local_sum = _latency_sum
        local_count = _latency_count
        local_inf = _latency_inf
        local_buckets = dict(_latency_bucket_counts)
    latency_sum = float(items.get("analitik_http_latency_ms_sum") or local_sum)
    latency_count = float(items.get("analitik_http_latency_ms_count") or local_count)
    lines.append("# HELP analitik_http_latency_ms HTTP latency in milliseconds")
    lines.append("# TYPE analitik_http_latency_ms histogram")
    for bound in _latency_buckets_ms:
        remote_bucket = items.get(f"analitik_http_latency_ms_bucket_{int(bound)}")
        bucket_value = float(remote_bucket) if remote_bucket is not None else local_buckets[bound]
        lines.append(f'analitik_http_latency_ms_bucket{{le="{int(bound)}"}} {bucket_value}')
    remote_inf = items.get("analitik_http_latency_ms_bucket_inf")
    inf_value = float(remote_inf) if remote_inf is not None else (local_inf if local_inf else latency_count)
    lines.append(f'analitik_http_latency_ms_bucket{{le="+Inf"}} {inf_value}')
    lines.append(f"analitik_http_latency_ms_sum {latency_sum}")
    lines.append(f"analitik_http_latency_ms_count {latency_count}")
    uptime = max(0.0, time.monotonic() - _STARTED_MONOTONIC)
    lines.append("# HELP analitik_process_uptime_seconds Process uptime")
    lines.append("# TYPE analitik_process_uptime_seconds gauge")
    lines.append(f"analitik_process_uptime_seconds {uptime}")
    return "\n".join(lines) + "\n"


def reset_metrics_for_tests() -> None:
    global _latency_inf, _latency_sum, _latency_count
    with _lock:
        _counters.clear()
        for bound in _latency_buckets_ms:
            _latency_bucket_counts[bound] = 0.0
        _latency_inf = 0.0
        _latency_sum = 0.0
        _latency_count = 0.0

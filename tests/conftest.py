"""Pytest environment notes for ANALITIK-IMPORTA.

Полный прогон UI-тестов: `.venv\\Scripts\\python.exe -m pytest`
(системный Python без Streamlit пропускает UI-тесты через importorskip).
"""

from __future__ import annotations

import os

import pytest

# Fernet test key (32 url-safe bytes). Не использовать в production.
_TEST_CREDENTIALS_KEY = "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="


@pytest.fixture(autouse=True)
def _phase_a_test_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CREDENTIALS_ENCRYPTION_KEY", _TEST_CREDENTIALS_KEY)
    monkeypatch.setenv("APP_ENV", "test")
    os.environ.setdefault("CREDENTIALS_ENCRYPTION_KEY", _TEST_CREDENTIALS_KEY)

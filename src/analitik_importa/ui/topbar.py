"""Верхний бар кабинета отключён — навигация только через левое меню Streamlit.

Файл оставлен, чтобы старые импорты не падали. ``render_app_topbar`` — no-op.
Выход: кнопка «Выйти» в сайдбаре (``dashboard.py``).
"""

from __future__ import annotations


def render_app_topbar(*, surface: str | None = None) -> None:
    """Раньше рисовал Домой/Витрина/Помощь/Оплата/Кабинет/Выйти — убрано."""
    _ = surface
    return

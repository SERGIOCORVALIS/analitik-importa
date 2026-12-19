"""Create a catalog SKU draft from a niche / autoscan verdict."""

from __future__ import annotations

import re
from typing import Any

from analitik_importa.storage import Book


def _slug_sku(name: str, prefix: str = "NICHE") -> str:
    ascii_part = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip())[:24].strip("-").upper()
    if not ascii_part:
        ascii_part = "ITEM"
    return f"{prefix}-{ascii_part}"


def create_sku_from_niche(
    book: Book,
    niche_name: str,
    *,
    verdict: str = "",
    source: str = "autoscan",
    supplier: str = "",
    lead_time_days: int | None = None,
    notes: str = "",
    sku: str | None = None,
) -> dict[str, Any]:
    """Upsert product draft + link niche→sku. Does not invent costs/sales."""
    code = (sku or _slug_sku(niche_name)).strip()
    existing = {p["sku"] for p in book.products()}
    base = code
    n = 2
    while code in existing:
        code = f"{base}-{n}"
        n += 1
    book.upsert_product(code, name=niche_name.strip())
    fields: dict[str, Any] = {
        "name": niche_name.strip(),
        "active": 1,
        "notes": notes or f"Черновик из ниши «{niche_name}» · вердикт {verdict or '—'}",
    }
    if supplier:
        fields["supplier"] = supplier
    if lead_time_days is not None:
        fields["lead_time_days"] = int(lead_time_days)
    book.update_product(code, **fields)
    link_id = book.link_niche_sku(niche_name, code, verdict=verdict, source=source, note=notes)
    return {"sku": code, "link_id": link_id, "name": niche_name.strip()}

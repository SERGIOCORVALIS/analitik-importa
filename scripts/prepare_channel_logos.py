"""Download / normalize channel brand logos into assets/channels/logos (128x128 PNG)."""

from __future__ import annotations

import io
import sys
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "channels" / "logos"
CARDS = ROOT / "assets" / "channels"
OUT.mkdir(parents=True, exist_ok=True)

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

# Prefer: Google favicon HD, then crop from InSales card art, then brand-colored glyph.
SOURCES: dict[str, list[str]] = {
    "wb": [
        "https://www.google.com/s2/favicons?domain=wildberries.ru&sz=128",
        "https://www.google.com/s2/favicons?domain=www.wildberries.ru&sz=128",
    ],
    "ozon": ["https://www.google.com/s2/favicons?domain=ozon.ru&sz=128"],
    "ym": ["https://www.google.com/s2/favicons?domain=market.yandex.ru&sz=128"],
    "mega": ["https://www.google.com/s2/favicons?domain=megamarket.ru&sz=128"],
    "aliexpress": ["https://www.google.com/s2/favicons?domain=aliexpress.com&sz=128"],
    "avito": ["https://www.google.com/s2/favicons?domain=avito.ru&sz=128"],
    "vk": ["https://www.google.com/s2/favicons?domain=vk.com&sz=128"],
    "ebay": [
        "https://www.google.com/s2/favicons?domain=ebay.com&sz=128",
        "https://upload.wikimedia.org/wikipedia/commons/thumb/1/1b/EBay_logo.svg/240px-EBay_logo.svg.png",
    ],
    "amazon": ["https://www.google.com/s2/favicons?domain=amazon.com&sz=128"],
}

CARD_CROP = {
    "wb": "wildberries.png",
    "ozon": "ozon.png",
    "ym": "ya_market.png",
    "mega": "megamarket.png",
    "aliexpress": "aliexpress.png",
    "avito": "avito.png",
    "vk": "vk.png",
    "ebay": "ebay.png",
    "amazon": "amazon.png",
    "site": "site.png",
}

BRAND = {
    "wb": ("#cb11ab", "#7b2ff7", "WB"),
    "ozon": ("#005bff", "#0039a6", "O"),
    "ym": ("#ffcc00", "#fc0", "Я"),
    "mega": ("#00a34d", "#008a41", "M"),
    "aliexpress": ("#ff4747", "#e62e2e", "Ali"),
    "avito": ("#00aaff", "#00c853", "Av"),
    "vk": ("#0077ff", "#0055cc", "VK"),
    "ebay": ("#e53238", "#0064d2", "eBay"),
    "amazon": ("#ff9900", "#232f3e", "a"),
    "site": ("#2968bd", "#1e4f8c", "Сайт"),
}


def fetch(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = resp.read()
        if len(data) < 200:
            return None
        # reject HTML error pages
        if data[:200].lstrip().lower().startswith((b"<!doctype", b"<html", b"<?xml")):
            # allow SVG xml for rasterization attempt? skip
            if b"<svg" not in data[:500].lower():
                return None
        return data
    except Exception as exc:  # noqa: BLE001
        print(f"  fetch fail {url}: {exc}")
        return None


def open_image(data: bytes) -> Image.Image | None:
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        return im.convert("RGBA")
    except Exception:
        return None


def crop_card_logo(card_name: str) -> Image.Image | None:
    path = CARDS / card_name
    if not path.is_file():
        return None
    im = Image.open(path).convert("RGBA")
    w, h = im.size
    # InSales cards: logo roughly centered square ~28% of width
    side = int(min(w, h) * 0.36)
    cx, cy = w // 2, h // 2
    box = (cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)
    return im.crop(box)


def brand_glyph(key: str, size: int = 128) -> Image.Image:
    c1, c2, text = BRAND[key]
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(im)
    # rounded square
    margin = 4
    draw.rounded_rectangle(
        (margin, margin, size - margin, size - margin),
        radius=28,
        fill=c1,
    )
    # subtle bottom accent
    draw.rounded_rectangle(
        (margin, size // 2, size - margin, size - margin),
        radius=28,
        fill=c2,
    )
    draw.rounded_rectangle(
        (margin, margin, size - margin, size // 2 + 8),
        radius=28,
        fill=c1,
    )
    try:
        font = ImageFont.truetype("arial.ttf", 36 if len(text) <= 2 else 26)
    except OSError:
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size - tw) / 2, (size - th) / 2 - 2), text, fill="white", font=font)
    return im


def fit_square(im: Image.Image, size: int = 128) -> Image.Image:
    im = im.convert("RGBA")
    # trim mostly-transparent margins
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    # pad to square on white-ish transparent
    w, h = im.size
    side = max(w, h)
    canvas = Image.new("RGBA", (side, side), (255, 255, 255, 0))
    canvas.paste(im, ((side - w) // 2, (side - h) // 2), im)
    return canvas.resize((size, size), Image.Resampling.LANCZOS)


def is_good(im: Image.Image | None) -> bool:
    if im is None:
        return False
    w, h = im.size
    if w < 16 or h < 16:
        return False
    # reject nearly-empty / solid white tiny icons
    extrema = im.getextrema()
    return True


def prepare_one(key: str) -> Path:
    chosen: Image.Image | None = None
    for url in SOURCES.get(key, []):
        data = fetch(url)
        if not data:
            continue
        im = open_image(data)
        if is_good(im) and im is not None and min(im.size) >= 32:
            chosen = im
            print(f"  {key}: URL {url} {im.size}")
            break
        if is_good(im) and chosen is None:
            chosen = im
            print(f"  {key}: small URL keep {im.size}")

    if chosen is None or min(chosen.size) < 48:
        crop = crop_card_logo(CARD_CROP.get(key, ""))
        if crop is not None:
            print(f"  {key}: crop from card")
            chosen = crop

    if chosen is None or min(chosen.size) < 24:
        print(f"  {key}: brand glyph fallback")
        chosen = brand_glyph(key)

    out = fit_square(chosen, 128)
    path = OUT / f"{key}.png"
    out.save(path, "PNG", optimize=True)
    print(f"  -> {path.name} {path.stat().st_size}b")
    return path


def main() -> int:
    keys = ["wb", "ozon", "ym", "mega", "aliexpress", "avito", "vk", "ebay", "amazon", "site"]
    for key in keys:
        prepare_one(key)
    return 0


if __name__ == "__main__":
    sys.exit(main())

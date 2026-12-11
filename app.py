import io
import random
import string
import re
import json
import time
import os
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas


# =========================================================
# การตั้งค่าหลัก
# =========================================================

PAGE_WIDTH = 1240
PAGE_HEIGHT = 1754

WHITE = (255, 255, 255)
BLACK = (20, 20, 20)
GRAY = (145, 145, 145)
LIGHT_GRAY = (210, 210, 210)

# =========================================================
# ระบบค้นภาพจาก Unsplash / Pexels / Pixabay
# =========================================================
WEB_ASSET_DIR = Path("assets/web_images")
WEB_ASSET_DIR.mkdir(parents=True, exist_ok=True)
WEB_USER_AGENT = "WorksheetGeneratorV2/2.1 (educational worksheet generator)"
UNSPLASH_API_BASE = "https://api.unsplash.com"
DEFAULT_UNSPLASH_KEY = os.getenv("UNSPLASH_ACCESS_KEY", "").strip()
SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}

CATEGORY_TERMS = {
    "Animals": [
        "ant", "bear", "cat", "dog", "elephant", "fish", "frog", "giraffe",
        "lion", "monkey", "mouse", "panda", "penguin", "rabbit", "tiger",
        "turtle", "zebra", "cow", "chicken", "duck",
    ],
    "Fruits": [
        "apple", "banana", "orange", "strawberry", "watermelon", "grape",
        "pear", "pineapple", "peach", "lemon", "lime", "mango", "kiwi",
        "cherry", "blueberry", "raspberry", "coconut", "avocado", "papaya", "melon",
    ],
    "Vehicles": [
        "car", "bus", "truck", "train", "airplane", "helicopter", "boat",
        "bicycle", "motorcycle", "fire truck", "ambulance", "tractor",
        "school bus", "taxi", "police car", "rocket", "submarine", "scooter",
        "van", "dump truck",
    ],
    "Objects": [
        "ball", "book", "pencil", "backpack", "chair", "table", "clock",
        "umbrella", "hat", "shoe", "cup", "spoon", "plate", "scissors",
        "crayon", "ruler", "toy", "kite", "camera", "key",
    ],
}


def _safe_filename(text):
    text = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(text)).strip("_")
    return text[:100] or "image"


def _metadata_path(provider, term):
    return WEB_ASSET_DIR / f"{_safe_filename(provider)}__{_safe_filename(term)}.json"


def _image_path(provider, term):
    return WEB_ASSET_DIR / f"{_safe_filename(provider)}__{_safe_filename(term)}.png"


def _http_json(url, headers=None):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": WEB_USER_AGENT, **(headers or {})},
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def _download_bytes(url, headers=None):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": WEB_USER_AGENT, **(headers or {})},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def _make_line_art(image, threshold=210):
    """แปลงภาพเว็บเป็นภาพลายเส้นขาวดำสำหรับใบงาน."""
    image = image.convert("RGB")
    gray = image.convert("L")
    gray = ImageOps.autocontrast(gray) if "ImageOps" in globals() else gray
    edges = gray.filter(ImageFilter.FIND_EDGES)
    edges = ImageOps.autocontrast(edges) if "ImageOps" in globals() else edges
    # ขยายเส้นเล็กน้อยและกลับด้านให้เส้นเป็นสีดำบนพื้นขาว
    edges = edges.point(lambda p: 0 if p < threshold else 255)
    rgba = Image.new("RGBA", edges.size, (255, 255, 255, 0))
    rgba.paste((20, 20, 20, 255), mask=edges.point(lambda p: 255 - p))
    return rgba


def _search_unsplash(term, api_key):
    if not api_key:
        return None
    query = urllib.parse.urlencode({"query": term, "per_page": 10, "orientation": "squarish"})
    data = _http_json(
        f"{UNSPLASH_API_BASE}/search/photos?{query}",
        {"Authorization": f"Client-ID {api_key}"},
    )
    results = data.get("results", [])
    if not results:
        return None
    item = results[0]
    return {
        "provider": "Unsplash",
        "title": item.get("alt_description") or item.get("description") or term,
        "creator": (item.get("user") or {}).get("name", "Unknown"),
        "creator_url": (item.get("user") or {}).get("links", {}).get("html", ""),
        "source_page": item.get("links", {}).get("html", ""),
        "image_url": (item.get("urls") or {}).get("small") or (item.get("urls") or {}).get("regular"),
        "download_location": (item.get("links") or {}).get("download_location"),
        "id": item.get("id", ""),
    }


def _search_pexels(term, api_key):
    if not api_key:
        return None
    query = urllib.parse.urlencode({"query": term, "per_page": 10, "orientation": "square"})
    data = _http_json(
        f"https://api.pexels.com/v1/search?{query}",
        {"Authorization": api_key},
    )
    photos = data.get("photos", [])
    if not photos:
        return None
    item = photos[0]
    src = item.get("src") or {}
    return {
        "provider": "Pexels",
        "title": term,
        "creator": (item.get("photographer") or "Unknown"),
        "creator_url": item.get("photographer_url", ""),
        "source_page": item.get("url", ""),
        "image_url": src.get("large") or src.get("medium") or src.get("original"),
        "download_location": None,
        "id": str(item.get("id", "")),
    }


def _search_pixabay(term, api_key):
    if not api_key:
        return None
    query = urllib.parse.urlencode({
        "key": api_key, "q": term, "image_type": "photo",
        "orientation": "horizontal", "per_page": 10, "safesearch": "true",
    })
    data = _http_json(f"https://pixabay.com/api/?{query}")
    hits = data.get("hits", [])
    if not hits:
        return None
    item = hits[0]
    return {
        "provider": "Pixabay",
        "title": term,
        "creator": item.get("user", "Unknown"),
        "creator_url": f"https://pixabay.com/users/{item.get('user', '')}-{item.get('user_id', '')}/" if item.get("user") else "",
        "source_page": item.get("pageURL", ""),
        "image_url": item.get("webformatURL") or item.get("largeImageURL"),
        "download_location": None,
        "id": str(item.get("id", "")),
    }


def _get_web_image(term, output_size=260):
    """ค้นและแคชภาพ โดยใช้ Unsplash เป็นแหล่งหลัก แล้ว fallback ไป Pexels/Pixabay."""
    providers = [
        ("Unsplash", st.session_state.get("unsplash_key", ""), _search_unsplash),
        ("Pexels", st.session_state.get("pexels_key", ""), _search_pexels),
        ("Pixabay", st.session_state.get("pixabay_key", ""), _search_pixabay),
    ]

    for provider, api_key, search_func in providers:
        if not api_key:
            continue

        image_path = _image_path(provider, term)
        metadata_path = _metadata_path(provider, term)
        if image_path.exists() and metadata_path.exists():
            try:
                with Image.open(image_path) as cached:
                    icon = cached.convert("RGBA")
                    icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
                    return icon.copy()
            except Exception:
                pass

        try:
            result = search_func(term, api_key)
            if not result or not result.get("image_url"):
                continue

            # Unsplash กำหนดให้เรียก download_location เมื่อมีการดาวน์โหลด
            if provider == "Unsplash" and result.get("download_location"):
                try:
                    _http_json(
                        result["download_location"],
                        {"Authorization": f"Client-ID {api_key}"},
                    )
                except Exception:
                    pass

            raw = _download_bytes(result["image_url"])
            with Image.open(io.BytesIO(raw)) as source:
                image = source.convert("RGBA")
                image.thumbnail((900, 900), Image.Resampling.LANCZOS)
                if st.session_state.get("web_line_art", True):
                    image = _make_line_art(image)
                image.save(image_path, format="PNG", optimize=True)

            result.update({
                "term": term,
                "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "license_note": "Use subject to the provider's current license/API terms; verify before commercial distribution.",
                "cached_file": str(image_path),
            })
            metadata_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

            with Image.open(image_path) as cached:
                icon = cached.convert("RGBA")
                icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
                return icon.copy()
        except Exception:
            continue

    return None


# =========================================================
# ระบบฟอนต์
# =========================================================

def find_font(bold=False):
    """เลือกฟอนต์ Comic Neue สำหรับใบงานเด็ก และมีฟอนต์สำรองสำหรับ Cloud."""
    preferred_names = (
        ["ComicNeue-Bold.otf", "ComicNeue-Bold.ttf", "Lato-Bold.ttf", "DejaVuSans-Bold.ttf"]
        if bold else
        ["ComicNeue-Regular.otf", "ComicNeue-Regular.ttf", "Lato-Regular.ttf", "DejaVuSans.ttf"]
    )
    roots = [
        Path("assets/fonts"),
        Path("/usr/share/fonts/opentype/comic-neue"),
        Path("/usr/share/fonts/truetype/lato"),
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts"),
        Path("/usr/local/share/fonts"),
    ]
    for name in preferred_names:
        for root in roots:
            candidate = root / name
            if candidate.is_file():
                return str(candidate)
    # รองรับเครื่อง Windows กรณีรันในเครื่อง
    windows_candidates = (
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\tahomabd.ttf"]
        if bold else
        [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\tahoma.ttf"]
    )
    for candidate in windows_candidates:
        if Path(candidate).is_file():
            return candidate
    raise FileNotFoundError(
        "ไม่พบฟอนต์ กรุณาตรวจสอบโฟลเดอร์ assets/fonts หรือ packages.txt"
    )


REGULAR_FONT = find_font(False)
BOLD_FONT = find_font(True)


def get_font(size, bold=False):
    path = BOLD_FONT if bold else REGULAR_FONT
    return ImageFont.truetype(path, size=size)


# =========================================================
# เครื่องมือจัดหน้า
# =========================================================

def draw_centered_text(draw, box, text, text_font, fill=BLACK):
    x1, y1, x2, y2 = box
    text = str(text)
    # ลดขนาดอัตโนมัติเมื่อข้อความยาว ป้องกันล้นกรอบ/ชนภาพ
    size = getattr(text_font, "size", 30)
    min_size = max(14, int(size * 0.68))
    font = text_font
    while size > min_size:
        bounds = draw.textbbox((0, 0), text, font=font)
        if (bounds[2] - bounds[0] <= x2 - x1 - 12 and
                bounds[3] - bounds[1] <= y2 - y1 - 8):
            break
        size -= 1
        font = ImageFont.truetype(font.path, size=size)
    bounds = draw.textbbox((0, 0), text, font=font)
    text_width = bounds[2] - bounds[0]
    text_height = bounds[3] - bounds[1]
    x = x1 + ((x2 - x1) - text_width) / 2
    y = y1 + ((y2 - y1) - text_height) / 2 - bounds[1]
    draw.text((x, y), text, font=font, fill=fill)


def rounded_panel(draw, box, radius=24, width=4):
    draw.rounded_rectangle(
        box,
        radius=radius,
        fill=WHITE,
        outline=BLACK,
        width=width,
    )


def activity_badge(draw, x, y, number):
    draw.ellipse(
        (x, y, x + 48, y + 48),
        fill=BLACK,
    )

    draw_centered_text(
        draw,
        (x, y, x + 48, y + 48),
        str(number),
        get_font(29, True),
        WHITE,
    )


def draw_dashed_line(
    draw,
    start,
    end,
    dash_length=10,
    gap=8,
    fill=GRAY,
    width=2,
):
    x1, y1 = start
    x2, y2 = end

    if abs(x2 - x1) >= abs(y2 - y1):
        current = x1

        while current < x2:
            draw.line(
                (
                    current,
                    y1,
                    min(current + dash_length, x2),
                    y2,
                ),
                fill=fill,
                width=width,
            )
            current += dash_length + gap

    else:
        current = y1

        while current < y2:
            draw.line(
                (
                    x1,
                    current,
                    x2,
                    min(current + dash_length, y2),
                ),
                fill=fill,
                width=width,
            )
            current += dash_length + gap


def draw_tracing_text(
    image,
    position,
    text,
    size,
    spacing=6,
):
    x, y = position
    tracing_font = get_font(size, True)

    mask = Image.new("L", image.size, 0)
    mask_draw = ImageDraw.Draw(mask)

    mask_draw.text(
        (x, y),
        str(text),
        font=tracing_font,
        fill=255,
        stroke_width=1,
        stroke_fill=255,
    )

    outline = mask.filter(ImageFilter.FIND_EDGES)
    output_draw = ImageDraw.Draw(image)

    bounds = mask_draw.textbbox(
        (x, y),
        str(text),
        font=tracing_font,
    )

    left = max(0, bounds[0] - 5)
    top = max(0, bounds[1] - 5)
    right = min(image.width, bounds[2] + 5)
    bottom = min(image.height, bounds[3] + 5)

    outline_pixels = outline.load()

    for py in range(top, bottom, spacing):
        for px in range(left, right, spacing):
            found = False

            for check_y in range(
                py,
                min(py + spacing, bottom),
            ):
                for check_x in range(
                    px,
                    min(px + spacing, right),
                ):
                    if outline_pixels[check_x, check_y] > 25:
                        found = True
                        break

                if found:
                    break

            if found:
                radius = 2

                output_draw.ellipse(
                    (
                        px - radius,
                        py - radius,
                        px + radius,
                        py + radius,
                    ),
                    fill=BLACK,
                )


def paste_icon(page, icon, box, padding=10):
    """วางภาพให้อยู่ในกรอบอย่างพอดี ไม่ยืด ไม่ครอป และไม่ชนขอบ."""
    x1, y1, x2, y2 = [int(v) for v in box]
    available_width = max(1, x2 - x1 - padding * 2)
    available_height = max(1, y2 - y1 - padding * 2)
    fitted = icon.convert("RGBA").copy()
    fitted.thumbnail((available_width, available_height), Image.Resampling.LANCZOS)
    x = x1 + (x2 - x1 - fitted.width) // 2
    y = y1 + (y2 - y1 - fitted.height) // 2
    page.paste(fitted, (x, y), fitted)


# =========================================================
# เครื่องมือวาดภาพความละเอียดสูง
# =========================================================

ICON_SIZE = 600
ICON_LINE = 12


def new_icon_canvas():
    return Image.new(
        "RGBA",
        (ICON_SIZE, ICON_SIZE),
        (255, 255, 255, 0),
    )


def eye(draw, x, y, radius=10):
    draw.ellipse(
        (
            x - radius,
            y - radius,
            x + radius,
            y + radius,
        ),
        fill=BLACK,
    )


def smile(draw, box):
    draw.arc(
        box,
        start=10,
        end=170,
        fill=BLACK,
        width=8,
    )


def draw_cat_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.arc(
        (390, 295, 565, 535),
        start=255,
        end=95,
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (185, 300, 425, 540),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.polygon(
        [(170, 160), (155, 35), (260, 115)],
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        [(170, 160), (155, 35), (260, 115)],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    draw.polygon(
        [(340, 110), (460, 40), (430, 175)],
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        [(340, 110), (460, 40), (430, 175)],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    draw.ellipse(
        (125, 90, 475, 390),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    eye(draw, 235, 225, 13)
    eye(draw, 365, 225, 13)
    draw.polygon(
        [(300, 260), (282, 280), (318, 280)],
        fill=BLACK,
    )
    draw.arc(
        (260, 265, 302, 320),
        0,
        100,
        fill=BLACK,
        width=7,
    )
    draw.arc(
        (298, 265, 340, 320),
        80,
        180,
        fill=BLACK,
        width=7,
    )
    for offset in [-28, 0, 28]:
        draw.line(
            (195, 280 + offset, 95, 260 + offset),
            fill=BLACK,
            width=6,
        )
        draw.line(
            (405, 280 + offset, 505, 260 + offset),
            fill=BLACK,
            width=6,
        )
    draw.arc(
        (190, 455, 300, 560),
        180,
        360,
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.arc(
        (310, 455, 420, 560),
        180,
        360,
        fill=BLACK,
        width=ICON_LINE,
    )
    return image


def draw_dog_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.ellipse(
        (80, 100, 225, 335),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (375, 100, 520, 335),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (185, 305, 415, 540),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (125, 85, 475, 390),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (300, 155, 405, 270),
        fill=WHITE,
        outline=BLACK,
        width=8,
    )
    eye(draw, 220, 225, 13)
    eye(draw, 350, 225, 13)
    draw.ellipse(
        (270, 270, 330, 315),
        fill=BLACK,
    )
    smile(draw, (245, 295, 300, 350))
    smile(draw, (300, 295, 355, 350))
    draw.line(
        (190, 365, 410, 365),
        fill=BLACK,
        width=14,
    )
    draw.ellipse(
        (275, 355, 325, 405),
        fill=WHITE,
        outline=BLACK,
        width=7,
    )
    draw.arc(
        (195, 455, 295, 555),
        180,
        360,
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.arc(
        (305, 455, 405, 555),
        180,
        360,
        fill=BLACK,
        width=ICON_LINE,
    )
    return image


def draw_rabbit_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.ellipse(
        (170, 20, 275, 260),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (325, 20, 430, 260),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (185, 330, 415, 555),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (130, 180, 470, 455),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    eye(draw, 235, 305, 12)
    eye(draw, 365, 305, 12)
    draw.polygon(
        [(300, 335), (280, 355), (320, 355)],
        fill=BLACK,
    )
    smile(draw, (255, 345, 303, 390))
    smile(draw, (298, 345, 346, 390))
    return image


def draw_fish_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.polygon(
        [(430, 300), (560, 190), (540, 300), (560, 410)],
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        [(430, 300), (560, 190), (540, 300), (560, 410)],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    draw.ellipse(
        (65, 145, 470, 455),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.polygon(
        [(280, 325), (360, 430), (220, 395)],
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        [(280, 325), (360, 430), (220, 395)],
        fill=BLACK,
        width=9,
        joint="curve",
    )
    eye(draw, 165, 255, 14)
    return image


def draw_apple_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.line(
        (305, 145, 320, 55),
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (305, 55, 470, 145),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (95, 140, 340, 520),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (260, 140, 505, 520),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (150, 145, 450, 505),
        fill=WHITE,
    )
    draw.arc(
        (95, 140, 340, 520),
        80,
        280,
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.arc(
        (260, 140, 505, 520),
        260,
        100,
        fill=BLACK,
        width=ICON_LINE,
    )
    eye(draw, 235, 320, 12)
    eye(draw, 365, 320, 12)
    smile(draw, (255, 320, 345, 400))
    return image


def draw_orange_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.ellipse(
        (105, 130, 495, 530),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.line(
        (300, 140, 320, 65),
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (315, 50, 475, 135),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    eye(draw, 235, 320, 12)
    eye(draw, 365, 320, 12)
    smile(draw, (255, 320, 345, 400))
    return image


def draw_strawberry_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.polygon(
        [
            (145, 155),
            (455, 155),
            (410, 350),
            (300, 545),
            (190, 350),
        ],
        fill=WHITE,
    )
    draw.line(
        [
            (145, 155),
            (455, 155),
            (410, 350),
            (300, 545),
            (190, 350),
            (145, 155),
        ],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    return image


def draw_pear_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.line(
        (305, 140, 325, 55),
        fill=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (320, 55, 470, 135),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (205, 115, 395, 340),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (110, 265, 490, 535),
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.ellipse(
        (180, 220, 420, 410),
        fill=WHITE,
    )
    eye(draw, 240, 350, 11)
    eye(draw, 360, 350, 11)
    smile(draw, (260, 350, 340, 420))
    return image


def draw_pencil_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    body = [
        (100, 420),
        (370, 150),
        (465, 245),
        (195, 515),
    ]
    draw.polygon(
        body,
        fill=WHITE,
        outline=BLACK,
    )
    draw.line(
        body + [body[0]],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    return image


def draw_book_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.polygon(
        [
            (70, 130),
            (290, 175),
            (290, 510),
            (70, 465),
        ],
        fill=WHITE,
    )
    draw.line(
        [
            (70, 130),
            (290, 175),
            (290, 510),
            (70, 465),
            (70, 130),
        ],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    draw.polygon(
        [
            (290, 175),
            (530, 130),
            (530, 465),
            (290, 510),
        ],
        fill=WHITE,
    )
    draw.line(
        [
            (290, 175),
            (530, 130),
            (530, 465),
            (290, 510),
            (290, 175),
        ],
        fill=BLACK,
        width=ICON_LINE,
        joint="curve",
    )
    return image


def draw_backpack_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle(
        (120, 120, 480, 540),
        radius=100,
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    return image


def draw_ball_icon():
    image = new_icon_canvas()
    draw = ImageDraw.Draw(image)

    circle = (85, 85, 515, 515)
    draw.ellipse(
        circle,
        fill=WHITE,
        outline=BLACK,
        width=ICON_LINE,
    )
    draw.arc(
        circle,
        35,
        145,
        fill=BLACK,
        width=10,
    )
    draw.arc(
        circle,
        215,
        325,
        fill=BLACK,
        width=10,
    )
    return image



def _clean_item_name(path):
    """ใช้ชื่อไฟล์เป็นชื่อภาพ/คำศัพท์ โดยตัดนามสกุลออกและแทน _ - ด้วยช่องว่าง."""
    return re.sub(r"\s+", " ", path.stem.replace("_", " ").replace("-", " ")).strip()


def _uploaded_asset_store():
    """คลังภาพที่อัปโหลดในเซสชันปัจจุบัน (ไม่หายเมื่อเปลี่ยนแท็บ แต่ไม่ใช่คลังถาวร)."""
    if "uploaded_assets" not in st.session_state:
        st.session_state["uploaded_assets"] = {"Animals": {}, "Fruits": {}, "Vehicles": {}, "Objects": {}, "General": {}}
    return st.session_state["uploaded_assets"]


def _normalise_asset_key(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).lower())


def _uploaded_asset_names(category):
    store = _uploaded_asset_store()
    names = []
    for group in (category, "General"):
        names.extend(store.get(group, {}).keys())
    return names


def _find_uploaded_image(name):
    target = _normalise_asset_key(name)
    store = _uploaded_asset_store()
    for group in ("Animals", "Fruits", "Vehicles", "Objects", "General"):
        for label, raw in store.get(group, {}).items():
            if _normalise_asset_key(label) == target:
                try:
                    with Image.open(io.BytesIO(raw)) as source:
                        return source.convert("RGBA").copy()
                except Exception:
                    continue
    return None


def get_local_items(category):
    """อ่านชื่อและไฟล์ภาพจาก assets/<category>; หากไม่มีให้ใช้คำศัพท์สำรอง."""
    folder_map = {
        "Animals": ("animals", "Animals"),
        "Fruits": ("fruits", "Fruits"),
        "Vehicles": ("vehicles", "Vehicles"),
        "Objects": ("objects", "Objects"),
    }
    items = []
    for folder_name in folder_map.get(category, ()):
        folder = Path("assets") / folder_name
        if folder.is_dir():
            for file_path in folder.iterdir():
                if file_path.is_file() and file_path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS:
                    items.append(_clean_item_name(file_path))
    items.extend(_uploaded_asset_names(category))
    # ใช้ภาพที่ผู้ใช้อัปโหลดร่วมกับคลังคำศัพท์เริ่มต้น เพื่อให้เลือกธีมได้หลากหลาย
    return sorted(set(items)) if items else list(CATEGORY_TERMS.get(category, []))


def get_web_items(category):
    if category == "Mixed":
        return (CATEGORY_TERMS["Animals"] + CATEGORY_TERMS["Fruits"] +
                CATEGORY_TERMS["Vehicles"] + CATEGORY_TERMS["Objects"])
    return list(CATEGORY_TERMS.get(category, []))


def draw_car_icon():
    im, d = new_icon_canvas()
    d.rounded_rectangle((35,115,225,190), radius=24, outline=BLACK, width=8)
    d.polygon([(65,115),(95,65),(170,65),(205,115)], outline=BLACK, fill=(255,255,255,255))
    d.line((95,68,95,115), fill=BLACK, width=6); d.line((170,68,170,115), fill=BLACK, width=6)
    d.ellipse((65,170,112,217), outline=BLACK, width=8); d.ellipse((158,170,205,217), outline=BLACK, width=8)
    return im

def draw_bus_icon():
    im, d = new_icon_canvas()
    d.rounded_rectangle((28,48,232,195), radius=20, outline=BLACK, width=8)
    for x in (48,100,152): d.rectangle((x,68,x+42,112), outline=BLACK, width=5)
    d.rectangle((204,68,220,150), outline=BLACK, width=4)
    d.ellipse((55,174,105,224), outline=BLACK, width=8); d.ellipse((160,174,210,224), outline=BLACK, width=8)
    return im

def draw_train_icon():
    im, d = new_icon_canvas()
    d.rounded_rectangle((32,45,228,190), radius=25, outline=BLACK, width=8)
    for x in (55,112,169): d.rectangle((x,70,x+42,115), outline=BLACK, width=5)
    d.line((55,145,205,145), fill=BLACK, width=6)
    d.ellipse((65,175,112,222), outline=BLACK, width=8); d.ellipse((155,175,202,222), outline=BLACK, width=8)
    return im

# Built-in illustration map. Categories without uploaded images use matching vector drawings.
ICON_FUNCTIONS = {
    "cat": draw_cat_icon, "dog": draw_dog_icon, "rabbit": draw_rabbit_icon,
    "fish": draw_fish_icon, "apple": draw_apple_icon, "orange": draw_orange_icon,
    "strawberry": draw_strawberry_icon, "pear": draw_pear_icon,
    "pencil": draw_pencil_icon, "book": draw_book_icon,
    "backpack": draw_backpack_icon, "ball": draw_ball_icon,
    "car": draw_car_icon, "bus": draw_bus_icon, "train": draw_train_icon,
}

def _find_local_image(name):
    target = re.sub(r"[^a-z0-9]+", "", str(name).lower())
    for folder in (Path("assets/animals"), Path("assets/fruits"),
                   Path("assets/vehicles"), Path("assets/objects"), Path("assets/images")):
        if folder.is_dir():
            for path in folder.iterdir():
                if path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS:
                    stem = re.sub(r"[^a-z0-9]+", "", _clean_item_name(path).lower())
                    if stem == target:
                        return path
    return None

def create_icon(name, output_size=260):
    # 1) ใช้ภาพที่อัปโหลดผ่านหน้าแอปก่อน
    uploaded_icon = _find_uploaded_image(name)
    if uploaded_icon is not None:
        uploaded_icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
        return uploaded_icon

    # 2) ใช้ภาพในโฟลเดอร์ assets ของ GitHub
    local_path = _find_local_image(name)
    if local_path is not None:
        try:
            with Image.open(local_path) as source:
                icon = source.convert("RGBA")
                icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
                return icon.copy()
        except Exception:
            pass

    # 3) ค้นภาพจากผู้ให้บริการเว็บและ cache
    icon = _get_web_image(str(name), output_size)
    if icon is not None:
        return icon

    # 4) ใช้ภาพวาดสำรองในตัวโปรแกรม
    function = ICON_FUNCTIONS.get(str(name).lower(), draw_ball_icon)
    icon = function()
    icon.thumbnail((output_size, output_size), Image.Resampling.LANCZOS)
    return icon


VOCABULARY = {
    "Animals": get_web_items("Animals"),
    "Fruits": get_web_items("Fruits"),
    "Vehicles": get_web_items("Vehicles"),
    "Objects": get_web_items("Objects"),
}
VOCABULARY["Mixed"] = get_web_items("Mixed")


# =========================================================
# ส่วนหัวและส่วนท้าย
# =========================================================

def draw_header(page, draw, brand_name, title, subtitle):
    # Three non-overlapping horizontal zones: brand/name, title, subtitle.
    draw.text((52, 35), (brand_name or "Happy Paws Learning")[:25], font=get_font(38, True), fill=BLACK)
    draw.text((52, 82), "KINDERGARTEN WORKSHEETS", font=get_font(20, True), fill=GRAY)
    rounded_panel(draw, (790, 28, 1188, 125), radius=20, width=3)
    draw.text((815, 43), "Name:", font=get_font(22, True), fill=BLACK)
    draw.line((890, 70, 1160, 70), fill=BLACK, width=2)
    draw.text((815, 83), "Date:", font=get_font(22, True), fill=BLACK)
    draw.line((890, 110, 1160, 110), fill=BLACK, width=2)
    draw_centered_text(draw, (65, 140, 1175, 235), title or "Kindergarten Math", get_font(62, True))
    draw_centered_text(draw, (80, 235, 1160, 300), subtitle or "Let's learn and have fun!", get_font(30, True))
    draw.line((55, 318, 1185, 318), fill=BLACK, width=3)


def draw_footer(page, draw, page_number, total_pages):
    mascot = create_icon("rabbit", 155)
    paste_icon(page, mascot, (1015, 1510, 1195, 1670))

    footer = (
        f"Small Steps • Big Dreams   |   "
        f"Page {page_number} of {total_pages}"
    )
    draw_centered_text(
        draw,
        (190, 1670, 1050, 1730),
        footer,
        get_font(23, True),
    )


# =========================================================
# กิจกรรมภาษาอังกฤษ
# =========================================================

def create_english_page(
    brand_name,
    custom_title,
    pool,
    selected_letter,
    page_number,
    total_pages,
    rotate_letters,
):
    page = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), WHITE)
    draw = ImageDraw.Draw(page)

    available_letters = sorted(
        set(word[0].upper() for word in pool)
    )
    if rotate_letters:
        letter = available_letters[
            (page_number - 1) % len(available_letters)
        ]
    else:
        letter = selected_letter.upper()

    rng = random.Random(page_number * 101)
    matching = [i for i in pool if i[0].upper() == letter]
    if not matching:
        matching = [
            i for i in VOCABULARY["Mixed"] if i[0].upper() == letter
        ]
    focus_word = rng.choice(matching) if matching else rng.choice(pool)

    distractors = [
        i for i in VOCABULARY["Mixed"] if i[0].upper() != letter
    ]
    rng.shuffle(distractors)
    picture_items = [focus_word] + distractors[:5]
    rng.shuffle(picture_items)

    title = custom_title.strip() or "Alphabet Adventure"
    subtitle = f"Let's learn the letter {letter}!"
    draw_header(page, draw, brand_name, title, subtitle)

    rounded_panel(draw, (48, 195, 270, 340), radius=55, width=4)
    draw_centered_text(
        draw,
        (48, 195, 270, 340),
        f"{letter} is for...",
        get_font(29, True),
    )
    draw_tracing_text(page, (1020, 190), letter, 125, spacing=6)

    # กิจกรรม 1
    rounded_panel(draw, (40, 365, 610, 845), radius=24, width=4)
    activity_badge(draw, 55, 380, 1)
    draw.text(
        (115, 385),
        f"Trace the letter {letter}.",
        font=get_font(28, True),
        fill=BLACK,
    )
    for line_y in [455, 610, 630, 785]:
        draw_dashed_line(draw, (65, line_y), (585, line_y))

    for x, y in [
        (85, 465),
        (225, 465),
        (365, 465),
        (495, 465),
        (85, 640),
        (225, 640),
        (365, 640),
        (495, 640),
    ]:
        draw_tracing_text(page, (x, y), letter, 100, spacing=5)

    # กิจกรรม 2
    rounded_panel(draw, (630, 365, 1200, 845), radius=24, width=4)
    activity_badge(draw, 645, 380, 2)
    draw.text(
        (705, 385),
        f"Color picture(s) that start with {letter}.",
        font=get_font(22, True),
        fill=BLACK,
    )

    for word, box in zip(
        picture_items,
        [
            (650, 455, 825, 635),
            (835, 455, 1010, 635),
            (1020, 455, 1190, 635),
            (650, 640, 825, 820),
            (835, 640, 1010, 820),
            (1020, 640, 1190, 820),
        ],
    ):
        icon = create_icon(word, 125)
        paste_icon(page, icon, (box[0] + 15, box[1], box[2] - 15, box[3] - 38))
        draw_centered_text(
            draw,
            (box[0], box[3] - 42, box[2], box[3]),
            word,
            get_font(20, True),
        )

    # กิจกรรม 3
    rounded_panel(draw, (40, 865, 610, 1335), radius=24, width=4)
    activity_badge(draw, 55, 880, 3)
    draw.text(
        (115, 885),
        "Match the pictures to the words.",
        font=get_font(24, True),
        fill=BLACK,
    )

    matching_items = rng.sample(VOCABULARY["Mixed"], 4)
    matching_words = list(matching_items)
    rng.shuffle(matching_words)

    for index, item in enumerate(matching_items):
        row_y = 955 + index * 88
        icon = create_icon(item, 88)
        paste_icon(page, icon, (65, row_y, 205, row_y + 78))
        draw.ellipse((250, row_y + 34, 262, row_y + 46), fill=BLACK)
        draw.ellipse((390, row_y + 34, 402, row_y + 46), fill=BLACK)
        rounded_panel(draw, (425, row_y + 5, 585, row_y + 75), radius=14, width=3)
        draw_centered_text(
            draw,
            (425, row_y + 5, 585, row_y + 75),
            matching_words[index],
            get_font(20, True),
        )

    # กิจกรรม 4
    rounded_panel(draw, (630, 865, 1200, 1335), radius=24, width=4)
    activity_badge(draw, 645, 880, 4)
    draw.text(
        (705, 885),
        f"Circle the {letter} and {letter.lower()}.",
        font=get_font(27, True),
        fill=BLACK,
    )

    distractor_letters = [
        c
        for c in string.ascii_letters
        if c.lower() != letter.lower()
    ]
    choices = [letter] * 4 + [letter.lower()] * 4 + rng.sample(distractor_letters, 12)
    rng.shuffle(choices)

    for index, character in enumerate(choices):
        row, column = index // 5, index % 5
        x, y = 675 + column * 105, 975 + row * 78
        draw_centered_text(
            draw,
            (x, y, x + 75, y + 65),
            character,
            get_font(43, True),
        )

    # กิจกรรม 5
    rounded_panel(draw, (40, 1355, 990, 1658), radius=24, width=4)
    activity_badge(draw, 55, 1370, 5)
    draw.text((115, 1375), "Write the word.", font=get_font(28, True), fill=BLACK)
    focus_icon = create_icon(focus_word, 180)
    paste_icon(page, focus_icon, (65, 1450, 230, 1625))
    draw.line((250, 1465, 950, 1465), fill=GRAY, width=2)
    draw_dashed_line(draw, (250, 1530), (950, 1530))
    draw.line((250, 1600, 950, 1600), fill=GRAY, width=2)
    draw.text((285, 1480), focus_word, font=get_font(56, True), fill=(185, 185, 185))

    draw_footer(page, draw, page_number, total_pages)
    return page


# =========================================================
# กิจกรรมคณิตศาสตร์
# =========================================================

def create_math_page(
    brand_name,
    custom_title,
    pool,
    start_number,
    page_number,
    total_pages,
    rotate_numbers,
):
    page = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), WHITE)
    draw = ImageDraw.Draw(page)

    if rotate_numbers:
        target_number = ((start_number + page_number - 2) % 10) + 1
    else:
        target_number = start_number

    rng = random.Random(page_number * 503)
    focus_word = rng.choice(pool)

    title = custom_title.strip() or "Number Adventure"
    subtitle = f"Let's learn the number {target_number}!"
    draw_header(page, draw, brand_name, title, subtitle)

    rounded_panel(draw, (48, 195, 270, 340), radius=55, width=4)
    draw_centered_text(
        draw,
        (48, 195, 270, 340),
        f"Count to {target_number}",
        get_font(29, True),
    )
    draw_tracing_text(page, (1020, 190), str(target_number), 125, spacing=6)

    # กิจกรรม 1
    rounded_panel(draw, (40, 365, 610, 845), radius=24, width=4)
    activity_badge(draw, 55, 380, 1)
    draw.text(
        (115, 385),
        f"Trace the number {target_number}.",
        font=get_font(28, True),
        fill=BLACK,
    )
    for line_y in [455, 610, 630, 785]:
        draw_dashed_line(draw, (65, line_y), (585, line_y))

    for position in [
        (100, 465),
        (260, 465),
        (420, 465),
        (100, 640),
        (260, 640),
        (420, 640),
    ]:
        draw_tracing_text(page, position, str(target_number), 105, spacing=5)

    # กิจกรรม 2
    rounded_panel(draw, (630, 365, 1200, 845), radius=24, width=4)
    activity_badge(draw, 645, 380, 2)
    draw.text(
        (705, 385),
        "Count the pictures and write the number.",
        font=get_font(21, True),
        fill=BLACK,
    )

    count_values = rng.sample(range(1, 7), 3)
    for row_index, count in enumerate(count_values):
        y = 465 + row_index * 118
        item = rng.choice(pool)
        for icon_index in range(count):
            icon = create_icon(item, 60)
            x = 660 + icon_index * 65
            paste_icon(page, icon, (x, y, x + 58, y + 65))
        draw.text((1080, y + 10), "=", font=get_font(34, True), fill=BLACK)
        draw.rounded_rectangle((1130, y, 1180, y + 55), radius=8, outline=BLACK, width=3)

    # กิจกรรม 3
    rounded_panel(draw, (40, 865, 610, 1335), radius=24, width=4)
    activity_badge(draw, 55, 880, 3)
    draw.text(
        (115, 885),
        "Match each group to the number.",
        font=get_font(24, True),
        fill=BLACK,
    )

    quantities = rng.sample(range(1, 6), 4)
    number_choices = list(quantities)
    rng.shuffle(number_choices)

    for index, quantity in enumerate(quantities):
        row_y = 960 + index * 88
        item = rng.choice(pool)
        for icon_index in range(quantity):
            icon = create_icon(item, 44)
            x = 65 + icon_index * 40
            paste_icon(page, icon, (x, row_y, x + 40, row_y + 55))
        draw.ellipse((280, row_y + 25, 292, row_y + 37), fill=BLACK)
        draw.ellipse((390, row_y + 25, 402, row_y + 37), fill=BLACK)
        rounded_panel(draw, (445, row_y, 565, row_y + 65), radius=14, width=3)
        draw_centered_text(
            draw,
            (445, row_y, 565, row_y + 65),
            number_choices[index],
            get_font(31, True),
        )

    # กิจกรรม 4
    rounded_panel(draw, (630, 865, 1200, 1335), radius=24, width=4)
    activity_badge(draw, 645, 880, 4)
    draw.text(
        (705, 885),
        f"Circle every number {target_number}.",
        font=get_font(27, True),
        fill=BLACK,
    )

    choices = [target_number] * 8
    while len(choices) < 20:
        val = rng.randint(1, 10)
        if val != target_number:
            choices.append(val)
    rng.shuffle(choices)

    for index, value in enumerate(choices):
        row, column = index // 5, index % 5
        x, y = 675 + column * 105, 975 + row * 78
        draw_centered_text(
            draw,
            (x, y, x + 75, y + 65),
            value,
            get_font(43, True),
        )

    # กิจกรรม 5
    rounded_panel(draw, (40, 1355, 990, 1658), radius=24, width=4)
    activity_badge(draw, 55, 1370, 5)
    draw.text((115, 1375), "Write the number.", font=get_font(28, True), fill=BLACK)
    focus_icon = create_icon(focus_word, 150)
    for index in range(min(target_number, 5)):
        x = 65 + index * 70
        paste_icon(page, focus_icon.copy(), (x, 1465, x + 65, 1540))

    draw.line((430, 1465, 950, 1465), fill=GRAY, width=2)
    draw_dashed_line(draw, (430, 1530), (950, 1530))
    draw.line((430, 1600, 950, 1600), fill=GRAY, width=2)
    draw.text((480, 1480), str(target_number), font=get_font(70, True), fill=(185, 185, 185))

    draw_footer(page, draw, page_number, total_pages)
    return page


# =========================================================
# ควบคุมการสร้างหน้า
# =========================================================

def build_page(
    subject,
    brand_name,
    custom_title,
    category,
    selected_letter,
    start_number,
    page_number,
    total_pages,
    rotate_content,
):
    # อ่านภาพจากโฟลเดอร์ใหม่ทุกครั้ง เพื่อให้เพิ่มภาพแล้วใช้งานได้ทันที
    VOCABULARY["Animals"] = get_local_items("Animals")
    VOCABULARY["Fruits"] = get_local_items("Fruits")
    VOCABULARY["Vehicles"] = get_local_items("Vehicles")
    VOCABULARY["Objects"] = get_local_items("Objects")
    VOCABULARY["Mixed"] = (VOCABULARY["Animals"] + VOCABULARY["Fruits"] + VOCABULARY["Vehicles"] + VOCABULARY["Objects"])
    pool = VOCABULARY.get(category, [])
    if not pool:
        pool = VOCABULARY["Mixed"]
    if subject == "English - Alphabet":
        return create_english_page(
            brand_name,
            custom_title,
            pool,
            selected_letter,
            page_number,
            total_pages,
            rotate_content,
        )
    return create_math_page(
        brand_name,
        custom_title,
        pool,
        start_number,
        page_number,
        total_pages,
        rotate_content,
    )


def create_pdf(
    subject,
    brand_name,
    custom_title,
    category,
    selected_letter,
    start_number,
    total_pages,
    rotate_content,
    paper_size,
    artwork_mode="Black & White",
    progress_bar=None,
    status_box=None,
):
    pdf_buffer = io.BytesIO()
    pdf_page_size = A4 if paper_size == "A4" else letter
    pdf = canvas.Canvas(pdf_buffer, pagesize=pdf_page_size, pageCompression=1)
    pdf_width, pdf_height = pdf_page_size

    for page_number in range(1, total_pages + 1):
        if status_box is not None:
            status_box.info(f"กำลังสร้างหน้า {page_number} จาก {total_pages}")

        worksheet = build_page(
            subject,
            brand_name,
            custom_title,
            category,
            selected_letter,
            start_number,
            page_number,
            total_pages,
            rotate_content,
        )

        rendered_page = worksheet.convert("L") if artwork_mode == "Black & White" else worksheet.convert("RGB")
        page_buffer = io.BytesIO()
        rendered_page.save(
            page_buffer,
            format="JPEG",
            quality=93,
            optimize=True,
            progressive=True,
            dpi=(150, 150),
        )
        page_buffer.seek(0)

        pdf.drawImage(
            ImageReader(page_buffer),
            0,
            0,
            width=pdf_width,
            height=pdf_height,
            preserveAspectRatio=True,
            mask="auto",
        )
        pdf.showPage()

        worksheet.close()
        rendered_page.close()
        page_buffer.close()

        if progress_bar is not None:
            progress_bar.progress(page_number / total_pages)

    pdf.save()
    pdf_buffer.seek(0)
    return pdf_buffer.getvalue()



# =========================================================
# Happy Paws Factory ULTIMATE — worksheet engines & product packaging
# =========================================================

def create_ultimate_math_page(brand, title, category, page_no, total, mode, max_number, artwork_mode):
    """Ten genuinely different page compositions; every page also gets fresh problems."""
    page = Image.new("RGB", (PAGE_WIDTH, PAGE_HEIGHT), WHITE)
    d = ImageDraw.Draw(page)
    rng = random.Random(20261211 + page_no * 7919)
    pools = {
        "Animals": ["cat", "dog", "rabbit", "fish"],
        "Fruits": ["apple", "orange", "strawberry", "pear"],
        "Vehicles": ["car", "bus", "train", "car"],
        "Objects": ["pencil", "book", "backpack", "ball"],
        "Mixed": ["cat", "apple", "bus", "pencil", "rabbit", "orange", "book", "ball"],
    }
    pool = pools.get(category, pools["Mixed"])
    # Keep illustrations mapped to real built-in drawings; never silently turn every unknown word into a ball.
    layout_id = (page_no - 1) % 10
    layout_names = ["Picture Cards", "Big Challenge", "Number Train", "Ten-Frame", "Two-Column", "Find & Circle", "Number Path", "Mini Quiz", "Picture Groups", "Mixed Review"]
    draw_header(page, d, brand, title, f"{mode}  •  {layout_names[layout_id]}  •  Page {page_no}")
    answers = []

    # Ten visibly different compositions. The task engine is shared, but the layout and interaction change.
    if layout_id == 0:  # six picture cards, 2 x 3
        boxes = [(55,350,585,745),(655,350,1185,745),(55,770,585,1165),(655,770,1185,1165),(55,1190,585,1585),(655,1190,1185,1585)]
    elif layout_id == 1:  # one large challenge + four small panels
        boxes = [(55,350,1185,850),(55,890,585,1205),(655,890,1185,1205),(55,1240,585,1585),(655,1240,1185,1585)]
    elif layout_id == 2:  # horizontal number train
        boxes = [(55,390,1185,650),(55,690,1185,950),(55,990,1185,1250),(55,1290,1185,1550)]
    elif layout_id == 3:  # ten-frame / large visual
        boxes = [(55,355,585,930),(655,355,1185,930),(55,970,585,1585),(655,970,1185,1585)]
    elif layout_id == 4:  # two-column workmat
        boxes = [(55,355,585,930),(655,355,1185,930),(55,970,585,1585),(655,970,1185,1585)]
    elif layout_id == 5:  # find and circle: large grid of targets
        boxes = [(55,355,1185,635),(55,665,1185,945),(55,975,1185,1255),(55,1285,1185,1565)]
    elif layout_id == 6:  # number path sequence
        boxes = [(55,365,1185,635),(55,675,1185,945),(55,985,1185,1255),(55,1295,1185,1565)]
    elif layout_id == 7:  # 3 x 2 mini quiz
        boxes = [(55,355,420,930),(438,355,802,930),(820,355,1185,930),(55,970,420,1585),(438,970,802,1585),(820,970,1185,1585)]
    elif layout_id == 8:  # picture groups, varied sizes
        boxes = [(55,355,720,930),(750,355,1185,930),(55,970,585,1585),(615,970,1185,1585)]
    else:  # mixed review with broad worksheet zones
        boxes = [(55,355,585,745),(655,355,1185,745),(55,770,1185,1120),(55,1145,585,1585),(655,1145,1185,1585)]

    for idx, box in enumerate(boxes):
        x1,y1,x2,y2 = box
        rounded_panel(d, box, radius=22, width=3)
        item = pool[(page_no * 3 + idx * 2 + layout_id) % len(pool)]
        icon = create_icon(item, 190 if (x2-x1)>600 else 145)
        activity_badge(d, x1+14, y1+12, idx+1)
        a = rng.randint(1, max_number)
        b = rng.randint(1, max_number)
        if mode == "Addition":
            b = rng.randint(1, max(1, max_number-a)); result=a+b; symbol="+"
        elif mode == "Subtraction":
            a=max(a,b); result=a-b; symbol="−"
        elif mode == "Compare":
            result = ">" if a>b else "<" if a<b else "="; symbol="compare"
        elif mode == "Missing Numbers":
            seq_start=rng.randint(1,max(1,max_number-4)); seq=list(range(seq_start,seq_start+5)); gap=(idx+page_no)%5; result=seq[gap]; seq[gap]="___"; symbol="sequence"
        elif mode == "Number Bonds":
            total_n=max(2,a); a=rng.randint(1,total_n-1); b=total_n-a; result=f"{a} and {b}"; symbol="bond"
        else:
            result=a; symbol="count"

        # Layout-specific prompt and answer area
        if layout_id == 0:
            d.text((x1+78,y1+24), f"{mode}: Look and solve", font=get_font(24,True), fill=BLACK)
            paste_icon(page,icon,(x1+80,y1+100,x1+220,y1+240))
            _draw_task_text(d, x1+245, y1+110, x2-25, y2-25, mode, a, b, symbol, result, seq if mode=="Missing Numbers" else None)
        elif layout_id == 1 and idx == 0:
            d.text((x1+85,y1+35),"SUPER CHALLENGE!",font=get_font(36,True),fill=BLACK)
            paste_icon(page,icon,(x1+110,y1+125,x1+380,y1+395))
            _draw_task_text(d,x1+430,y1+140,x2-40,y2-30,mode,a,b,symbol,result,seq if mode=="Missing Numbers" else None,large=True)
        elif layout_id == 2:
            d.text((x1+85,y1+30),f"STOP {idx+1}  •  {mode}",font=get_font(26,True),fill=BLACK)
            for j in range(3): paste_icon(page,icon.copy(),(x1+90+j*105,y1+90,x1+175+j*105,y1+175))
            _draw_task_text(d,x1+500,y1+70,x2-25,y2-20,mode,a,b,symbol,result,seq if mode=="Missing Numbers" else None)
        elif layout_id == 3:
            d.text((x1+70,y1+30),"LOOK • COUNT • WRITE",font=get_font(25,True),fill=BLACK)
            # visual ten-frame style area
            for j in range(10):
                cx=x1+65+(j%5)*88; cy=y1+110+(j//5)*95
                d.rounded_rectangle((cx,cy,cx+72,cy+72),radius=10,outline=BLACK,width=2)
                if j < min(a,10): paste_icon(page,icon.copy(),(cx+8,cy+8,cx+64,cy+64))
            _draw_task_text(d,x1+45,y1+330,x2-30,y2-20,mode,a,b,symbol,result,seq if mode=="Missing Numbers" else None)
        elif layout_id == 4:
            d.text((x1+70,y1+35),"PART A" if idx%2==0 else "PART B",font=get_font(30,True),fill=BLACK)
            paste_icon(page,icon,(x1+100,y1+115,x1+290,y1+305))
            d.text((x1+75,y1+340),f"{a}   {symbol if symbol in ['+','−'] else 'and'}   {b}",font=get_font(44,True),fill=BLACK)
            d.text((x1+75,y1+430),"My answer: __________",font=get_font(30,True),fill=BLACK)
        elif layout_id == 5:
            d.text((x1+85,y1+35),"FIND THE ANSWER AND CIRCLE IT",font=get_font(29,True),fill=BLACK)
            opts=list(dict.fromkeys([max(0,a-1),a,min(max_number,a+1),rng.randint(1,max_number)])); rng.shuffle(opts)
            for j,val in enumerate(opts[:4]):
                cx=x1+90+j*250
                d.ellipse((cx,y1+115,cx+145,y1+245),outline=BLACK,width=4)
                draw_centered_text(d,(cx,y1+115,cx+145,y1+245),str(val),get_font(48,True))
            paste_icon(page,icon,(x2-200,y1+20,x2-90,y1+130))
            _draw_task_text(d,x1+85,y1+205,x2-35,y2-15,mode,a,b,symbol,result,seq if mode=="Missing Numbers" else None)
        elif layout_id == 6:
            d.text((x1+85,y1+30),"FOLLOW THE NUMBER PATH",font=get_font(28,True),fill=BLACK)
            for j in range(5):
                cx=x1+90+j*205
                d.ellipse((cx,y1+100,cx+120,y1+220),outline=BLACK,width=4)
                val=(a+j-1)%max_number+1
                draw_centered_text(d,(cx,y1+100,cx+120,y1+220),str(val) if j!=2 else "?",get_font(43,True))
                if j<4: d.line((cx+125,y1+160,cx+195,y1+160),fill=BLACK,width=3)
            d.text((x1+90,y1+235),f"Start at {a}. What number belongs in the middle?",font=get_font(27,True),fill=BLACK)
        elif layout_id == 7:
            d.text((x1+65,y1+35),f"QUESTION {idx+1}",font=get_font(25,True),fill=BLACK)
            paste_icon(page,icon,(x1+90,y1+100,x1+270,y1+280))
            _draw_task_text(d,x1+35,y1+300,x2-20,y2-20,mode,a,b,symbol,result,seq if mode=="Missing Numbers" else None)
        elif layout_id == 8:
            d.text((x1+75,y1+35),"PICTURE GROUPS",font=get_font(28,True),fill=BLACK)
            for j in range(min(6,a)):
                cx=x1+70+(j%3)*150; cy=y1+115+(j//3)*145
                paste_icon(page,icon.copy(),(cx,cy,cx+105,cy+105))
            d.text((x1+75,y2-100),"Count the pictures: ______",font=get_font(28,True),fill=BLACK)
        else:
            d.text((x1+80,y1+28),f"CHALLENGE {idx+1}",font=get_font(26,True),fill=BLACK)
            paste_icon(page,icon,(x1+85,y1+95,x1+220,y1+230))
            _draw_task_text(d,x1+245,y1+100,x2-20,y2-20,mode,a,b,symbol,result,seq if mode=="Missing Numbers" else None)

        # Add meaningful picture groups to every question, not a lone decorative icon.
        # This makes the visual itself part of the task and gives counting/addition/subtraction context.
        if mode in ("Counting", "Addition", "Subtraction"):
            group_y = y2 - 115
            if layout_id in (0, 7, 9):
                group_x = x1 + 42
                per_group = min(a, 5)
                for j in range(per_group):
                    px = group_x + j * 76
                    paste_icon(page, icon.copy(), (px, group_y, px+58, group_y+58))
                if mode in ("Addition", "Subtraction"):
                    d.text((x1+group_x-x1+per_group*76+4, group_y+12), f"{symbol} {b}", font=get_font(25,True), fill=BLACK)
            elif layout_id in (2, 5, 6):
                group_x = x1 + 70
                for j in range(min(a, 6)):
                    px = group_x + (j%6)*72
                    paste_icon(page, icon.copy(), (px, group_y, px+54, group_y+54))
            else:
                group_x = x1 + 55
                for j in range(min(a, 4)):
                    px = group_x + (j%4)*68
                    paste_icon(page, icon.copy(), (px, group_y, px+50, group_y+50))
        answers.append(f"{idx+1}. {result}")
        icon.close()
    draw_footer(page,d,page_no,total)
    return page, answers


def _draw_task_text(draw, x1, y1, x2, y2, mode, a, b, symbol, result, seq=None, large=False):
    fs = 48 if large else 35
    if mode in ("Addition", "Subtraction"):
        text=f"{a}  {symbol}  {b}  =  ______"
    elif mode == "Compare": text=f"{a}     _____     {b}"
    elif mode == "Missing Numbers": text="   •   ".join(map(str,seq or []))
    elif mode == "Number Bonds": text=f"Total: {a+b}   Parts: ____ + ____"
    else: text=f"How many?  ______"
    draw_centered_text(draw,(x1,y1,x2,y2),text,get_font(fs,True))


def make_pdf(pages, paper_size):
    buf=io.BytesIO(); size=A4 if paper_size=='A4' else letter
    c=canvas.Canvas(buf,pagesize=size,pageCompression=1); w,h=size
    for img in pages:
        b=io.BytesIO(); img.save(b,format='PNG',optimize=True); b.seek(0)
        c.drawImage(ImageReader(b),0,0,width=w,height=h,mask='auto'); c.showPage(); b.close()
    c.save(); return buf.getvalue()


def make_answer_pdf(answer_rows, brand, title, paper_size):
    size=A4 if paper_size=='A4' else letter; buf=io.BytesIO(); c=canvas.Canvas(buf,pagesize=size)
    w,h=size; c.setFont('Helvetica-Bold',18); c.drawString(42,h-48,(brand or 'Happy Paws Learning')[:55])
    c.setFont('Helvetica-Bold',15); c.drawString(42,h-76,'Answer Key — '+(title or 'Kindergarten Worksheets')[:45])
    y=h-112; c.setFont('Helvetica',11)
    for page_no, rows in enumerate(answer_rows,1):
        if y<65: c.showPage(); y=h-50; c.setFont('Helvetica',11)
        c.setFont('Helvetica-Bold',12); c.drawString(42,y,f'Worksheet Page {page_no}'); y-=20; c.setFont('Helvetica',10)
        for row in rows:
            if y<55: c.showPage(); y=h-50; c.setFont('Helvetica',10)
            c.drawString(52,y,row[:100]); y-=16
        y-=12
    c.save(); return buf.getvalue()


def make_cover_png(brand, title, subtitle, pages, theme):
    im=Image.new('RGB',(1500,1500),(250,248,242)); d=ImageDraw.Draw(im)
    d.rounded_rectangle((55,55,1445,1445),radius=65,fill='white',outline=(35,35,35),width=10)
    d.rounded_rectangle((100,100,1400,390),radius=45,fill=(255,239,205),outline=(35,35,35),width=5)
    draw_centered_text(d,(130,130,1370,220),brand or 'Happy Paws Learning',get_font(48,True))
    draw_centered_text(d,(130,220,1370,355),title or 'Kindergarten Math Worksheets',get_font(66,True))
    draw_centered_text(d,(130,420,1370,510),subtitle or 'Count • Compare • Add • Subtract',get_font(34,True))
    # six illustrative tiles
    names={'Animals':['cat','dog','rabbit'],'Fruits':['apple','orange','strawberry'],'Vehicles':['car','bus','train'],'Objects':['book','pencil','ball'],'Mixed':['cat','apple','bus']}.get(theme,['cat','apple','bus'])
    for i,name in enumerate(names):
        icon=create_icon(name,260); x=180+i*390
        paste_icon(im,icon,(x,590,x+260,900)); icon.close()
    d.rounded_rectangle((250,1030,1250,1220),radius=35,fill=(255,247,225),outline=(35,35,35),width=5)
    draw_centered_text(d,(280,1050,1220,1130),f'{pages} PRINTABLE PAGES',get_font(54,True))
    draw_centered_text(d,(280,1130,1220,1200),'NO PREP  •  PRINT & GO',get_font(36,True))
    draw_centered_text(d,(150,1300,1350,1380),'US Letter / A4 • Preschool & Kindergarten',get_font(27,True))
    return im


# ----------------------------- STREAMLIT UI -----------------------------
st.set_page_config(page_title='Happy Paws Factory Ultimate',page_icon='🐾',layout='wide')
st.title('🐾 Happy Paws Factory ULTIMATE')
st.caption('Happy Paws Learning • Printable worksheet & TPT product studio')

with st.sidebar:
    st.header('ตั้งค่าชุดใบงาน')
    brand=st.text_input('ชื่อร้าน / Brand',value='Happy Paws Learning')
    title=st.text_input('ชื่อชุดใบงาน',value='Kindergarten Math Worksheets')
    subject=st.selectbox('วิชา', ['Mathematics','English - Alphabet'])
    if subject=='Mathematics':
        mode=st.selectbox('รูปแบบกิจกรรม',['Counting','Addition','Subtraction','Compare','Missing Numbers','Number Bonds'],format_func=lambda x:{'Counting':'นับจำนวน','Addition':'การบวก','Subtraction':'การลบ','Compare':'เปรียบเทียบจำนวน','Missing Numbers':'เติมจำนวนที่หายไป','Number Bonds':'Number Bonds'}[x])
    else:
        mode='Alphabet'
    theme=st.selectbox('ธีมภาพ',['Animals','Fruits','Vehicles','Objects','Mixed'])
    artwork=st.selectbox('รูปแบบภาพ',['Black & White','Mixed Color'])
    pages=st.number_input('จำนวนหน้า',min_value=1,max_value=200,value=20,step=1)
    max_number=st.slider('ขอบเขตตัวเลข',min_value=5,max_value=20,value=10)
    paper=st.selectbox('ขนาดกระดาษ',['US Letter','A4'])
    subtitle=st.text_input('ข้อความรองบนหน้าปก',value='Count • Compare • Add • Subtract')

# Upload images, stored in current session for this app run
st.subheader('คลังภาพประกอบ')
upload_cat=st.selectbox('หมวดภาพที่ต้องการเพิ่ม',['Animals','Fruits','Vehicles','Objects','General'],key='ult_upload_cat')
uploads=st.file_uploader('อัปโหลดภาพ PNG / JPG / WEBP (เลือกได้หลายภาพ)',type=['png','jpg','jpeg','webp'],accept_multiple_files=True)
if 'ultimate_uploads' not in st.session_state: st.session_state['ultimate_uploads']={k:{} for k in ['Animals','Fruits','Vehicles','Objects','General']}
if uploads:
    for f in uploads:
        try:
            raw=f.getvalue()
            with Image.open(io.BytesIO(raw)) as test: test.verify()
            st.session_state['ultimate_uploads'][upload_cat][Path(f.name).stem.replace('_',' ').replace('-',' ')]=raw
        except Exception: st.warning(f'ข้ามไฟล์ {f.name}: อ่านภาพไม่ได้')
    st.success(f'รับภาพ {len(uploads)} ไฟล์แล้ว (เก็บในเซสชันปัจจุบัน)')
# override uploaded lookup used by the legacy renderer
_original_find_uploaded_image=_find_uploaded_image
def _find_uploaded_image(name):
    target=_normalise_asset_key(name)
    for group in st.session_state.get('ultimate_uploads',{}).values():
        for label,raw in group.items():
            if _normalise_asset_key(label)==target:
                try:
                    with Image.open(io.BytesIO(raw)) as src: return src.convert('RGBA').copy()
                except Exception: pass
    return _original_find_uploaded_image(name)

st.divider()
st.markdown('### ตัวอย่างและการสร้างสินค้า')
left,right=st.columns([1,1])
with left:
    st.metric('จำนวนหน้าสูงสุด','200')
    st.metric('ไฟล์ส่งออก','PDF + Answer Key + Cover + ZIP')
    st.caption('ภาพสำรองในตัวโปรแกรมใช้ได้โดยไม่ต้องใส่ API Key')
with right:
    if st.button('สร้างตัวอย่างหน้าแรก',use_container_width=True):
        with st.spinner('กำลังสร้างตัวอย่าง...'):
            if subject=='English - Alphabet':
                letters=sorted(set(x[0].upper() for x in get_local_items(theme) if x)) or list(string.ascii_uppercase)
                preview=create_english_page(brand,title,get_local_items(theme) or VOCABULARY['Mixed'],letters[0],1,int(pages),True)
            else:
                preview,_=create_ultimate_math_page(brand,title,theme,1,int(pages),mode,int(max_number),artwork)
            if artwork=='Black & White': preview=preview.convert('L')
            st.session_state['ultimate_preview']=preview
    if 'ultimate_preview' in st.session_state:
        st.image(st.session_state['ultimate_preview'],caption='ตัวอย่างหน้าแรก',use_container_width=True)
        b=io.BytesIO(); st.session_state['ultimate_preview'].save(b,format='PNG')
        st.download_button('ดาวน์โหลดภาพตัวอย่าง',b.getvalue(),'Happy_Paws_Preview.png','image/png',use_container_width=True)

if st.button('🚀 สร้างชุดใบงานฉบับสมบูรณ์',type='primary',use_container_width=True):
    bar=st.progress(0); status=st.empty(); rendered=[]; all_answers=[]
    try:
        for i in range(1,int(pages)+1):
            status.info(f'กำลังสร้างหน้า {i}/{int(pages)}')
            if subject=='English - Alphabet':
                words=get_local_items(theme) or VOCABULARY['Mixed']; letters=sorted(set(x[0].upper() for x in words if x)) or list(string.ascii_uppercase)
                img=create_english_page(brand,title,words,letters[(i-1)%len(letters)],i,int(pages),True); answers=[]
            else:
                img,answers=create_ultimate_math_page(brand,title,theme,i,int(pages),mode,int(max_number),artwork)
            if artwork=='Black & White':
                converted=img.convert('L'); img.close(); img=converted
            rendered.append(img); all_answers.append(answers); bar.progress(i/int(pages))
        worksheet_pdf=make_pdf(rendered,paper)
        answer_pdf=make_answer_pdf(all_answers,brand,title,paper)
        cover=make_cover_png(brand,title,subtitle,int(pages),theme)
        cover_buf=io.BytesIO(); cover.save(cover_buf,format='PNG',optimize=True)
        preview_buf=io.BytesIO(); rendered[0].save(preview_buf,format='PNG',optimize=True)
        package=io.BytesIO()
        with zipfile.ZipFile(package,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('01_Worksheets.pdf',worksheet_pdf)
            z.writestr('02_Answer_Key.pdf',answer_pdf)
            z.writestr('03_TPT_Cover.png',cover_buf.getvalue())
            z.writestr('04_Preview_Page_1.png',preview_buf.getvalue())
            z.writestr('README_TH.txt',f'Happy Paws Learning\nชุด: {title}\nจำนวนหน้า: {pages}\nรูปแบบ: {mode}\nกระดาษ: {paper}\nหมายเหตุ: ตรวจทานเฉลยและลิขสิทธิ์ภาพก่อนเผยแพร่ขาย')
        st.session_state['ultimate_package']=package.getvalue()
        st.session_state['ultimate_pdf']=worksheet_pdf
        st.session_state['ultimate_cover']=cover_buf.getvalue()
        status.success('สร้างชุดใบงานและแพ็กเกจ ZIP เรียบร้อยแล้ว')
        st.success(f'สร้างใบงาน {pages} หน้า พร้อมเฉลย หน้าปก และภาพตัวอย่างแล้ว')
        cover.close()
        for img in rendered: img.close()
    except Exception as e:
        status.error(f'เกิดข้อผิดพลาด: {e}')
        st.exception(e)

if 'ultimate_package' in st.session_state:
    st.markdown('### ดาวน์โหลดไฟล์พร้อมใช้งาน')
    st.download_button('📦 ดาวน์โหลดชุดสินค้า TPT (ZIP)',st.session_state['ultimate_package'],'Happy_Paws_Factory_Ultimate_Product.zip','application/zip',type='primary',use_container_width=True)
    st.download_button('ดาวน์โหลดเฉพาะใบงาน PDF',st.session_state['ultimate_pdf'],'Happy_Paws_Worksheets.pdf','application/pdf',use_container_width=True)
    st.download_button('ดาวน์โหลดหน้าปก PNG',st.session_state['ultimate_cover'],'Happy_Paws_TPT_Cover.png','image/png',use_container_width=True)

with st.expander('ข้อควรรู้และสถานะของรุ่น Ultimate'):
    st.markdown('''
- สร้างใบงานคณิตศาสตร์ 6 รูปแบบ: นับจำนวน, บวก, ลบ, เปรียบเทียบ, เติมจำนวนที่หายไป และ Number Bonds
- สร้างใบงาน Alphabet จากคลังคำศัพท์เดิม
- สร้าง PDF, เฉลย, หน้าปก PNG, ภาพ Preview และ ZIP ในครั้งเดียว
- รองรับ 1–200 หน้า, US Letter และ A4
- ภาพที่อัปโหลดผ่านเว็บอยู่ในเซสชันปัจจุบัน ไม่ใช่คลังถาวร
- ภาพในตัวโปรแกรมและภาพที่ผู้ใช้อัปโหลดควรตรวจสอบสิทธิ์ก่อนนำไปขาย
- เฉลยคณิตศาสตร์สร้างตามโจทย์แต่ละหน้า; ควรสุ่มตรวจคุณภาพก่อนเผยแพร่
''')

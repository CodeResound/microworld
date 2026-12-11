"""Shared helpers for the per-app ``seed_demo_*`` management commands.

A §2 shared utility: used by the authenticate, company, content, inventory,
customers, and orders seed commands, orchestrated by ``core.seed_demo_data``. It holds no
business rules — only the development guard, the demo-identity markers every
command uses to find (and later remove) its own rows, and a dependency-free
image renderer (Pillow is already a runtime dependency) so seeded products,
brands, and the store profile get real-looking imagery without network access.
"""

from __future__ import annotations

import io
from datetime import datetime, timedelta

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import CommandError
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Demo customers live on a reserved test domain (RFC 2606 `.test`) so removal can
# find every one of them — including orders placed while testing by hand — without
# touching a real account. The legacy shopper predates the domain and is kept so
# the documented demo login keeps working.
DEMO_EMAIL_DOMAIN = "demo.microworld.test"
LEGACY_DEMO_EMAIL = "demo.shopper@example.com"

# Every file the seed writes carries this basename prefix, so removal deletes only
# seeded files from shared upload folders (e.g. ``company/``).
DEMO_FILE_PREFIX = "demo-seed-"

RGB = tuple[int, int, int]


def require_development(command_name: str) -> None:
    """Refuse outside DEBUG settings (development/testing) — the seed creates
    accounts with published, well-known passwords and its removal deletes rows."""
    if not settings.DEBUG:
        raise CommandError(f"Refusing to run {command_name}: it is development-only and settings.DEBUG is False.")


def is_demo_email(email: str) -> bool:
    email = email.lower()
    return email == LEGACY_DEMO_EMAIL or email.endswith(f"@{DEMO_EMAIL_DOMAIN}")


def days_ago(days: float, *, hour: int = 11) -> datetime:
    """A timezone-aware instant ``days`` before now, pinned to a plausible shop hour."""
    moment = timezone.now() - timedelta(days=days)
    return moment.replace(hour=hour, minute=(int(days * 37) % 60), second=0, microsecond=0)


# ---------------------------------------------------------------------------
# Image rendering
# ---------------------------------------------------------------------------

_SUPERSAMPLE = 2  # draw at 2x and downscale — cheap anti-aliasing


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return ImageFont.load_default(size=size)


def hex_rgb(value: str) -> RGB:
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _mix(a: RGB, b: RGB, t: float) -> RGB:
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t))


def _shade(color: RGB, amount: float) -> RGB:
    """amount > 0 lightens toward white, < 0 darkens toward black."""
    return _mix(color, (255, 255, 255), amount) if amount >= 0 else _mix(color, (0, 0, 0), -amount)


def _gradient(size: tuple[int, int], top: RGB, bottom: RGB, *, horizontal: bool = False) -> Image.Image:
    steps = size[0] if horizontal else size[1]
    strip = Image.new("RGB", (steps, 1) if horizontal else (1, steps))
    strip.putdata([_mix(top, bottom, i / max(steps - 1, 1)) for i in range(steps)])
    return strip.resize(size)


def _to_file(image: Image.Image, name: str, *, fmt: str = "JPEG") -> ContentFile:
    buffer = io.BytesIO()
    if fmt == "JPEG":
        image.convert("RGB").save(buffer, format="JPEG", quality=86, optimize=True, progressive=True)
    else:
        image.save(buffer, format=fmt, optimize=True)
    return ContentFile(buffer.getvalue(), name=f"{DEMO_FILE_PREFIX}{name}")


def _screen(draw_canvas: Image.Image, box: tuple[int, int, int, int], accent: RGB, radius: int) -> None:
    """A lit display: diagonal accent gradient plus two soft wallpaper blobs."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    panel = _gradient((w, h), _shade(accent, 0.35), _shade(accent, -0.45)).convert("RGBA")
    blobs = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blobs)
    bd.ellipse((int(w * 0.45), int(-h * 0.2), int(w * 1.3), int(h * 0.6)), fill=(*_shade(accent, 0.6), 110))
    bd.ellipse((int(-w * 0.3), int(h * 0.5), int(w * 0.5), int(h * 1.3)), fill=(*_shade(accent, -0.2), 140))
    blobs = blobs.filter(ImageFilter.GaussianBlur(max(w, h) // 12))
    panel.alpha_composite(blobs)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    draw_canvas.paste(panel, (x0, y0), mask)


def _device(kind: str, body: RGB, accent: RGB, view: int) -> Image.Image:
    """Render one device silhouette on a transparent 1000x1000 (supersampled) canvas."""
    s = _SUPERSAMPLE
    canvas = Image.new("RGBA", (1000 * s, 1000 * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)

    def box(x0: float, y0: float, x1: float, y1: float) -> tuple[int, int, int, int]:
        return (int(x0 * s), int(y0 * s), int(x1 * s), int(y1 * s))

    edge = _shade(body, 0.25)
    dark = _shade(body, -0.35)

    if kind == "laptop":
        d.rounded_rectangle(box(250, 215, 750, 565), radius=22 * s, fill=dark)
        _screen(canvas, box(268, 233, 732, 545), accent, 10 * s)
        d.polygon([(190 * s, 565 * s), (810 * s, 565 * s), (860 * s, 612 * s), (140 * s, 612 * s)], fill=body)
        d.rectangle(box(190, 565, 810, 571), fill=edge)
        d.rounded_rectangle(box(440, 574, 560, 590), radius=6 * s, fill=_shade(body, -0.12))
        d.rounded_rectangle(box(140, 608, 860, 624), radius=8 * s, fill=_shade(body, -0.2))
    elif kind in ("phone", "tablet"):
        x0, y0, x1, y1, r = (385, 170, 615, 720, 48) if kind == "phone" else (265, 215, 735, 700, 38)
        if view == 1:  # back of the device: camera module
            d.rounded_rectangle(box(x0, y0, x1, y1), radius=r * s, fill=body)
            d.rounded_rectangle(box(x0 + 3, y0 + 3, x1 - 3, y1 - 3), radius=r * s, outline=edge, width=4 * s)
            cam = 150 if kind == "phone" else 120
            d.rounded_rectangle(box(x0 + 22, y0 + 22, x0 + 22 + cam, y0 + 22 + cam), radius=36 * s, fill=dark)
            for cx, cy in ((0.3, 0.3), (0.7, 0.3), (0.3, 0.7)):
                ox, oy = x0 + 22 + cam * cx, y0 + 22 + cam * cy
                d.ellipse(box(ox - 26, oy - 26, ox + 26, oy + 26), fill=(20, 20, 24), outline=edge, width=3 * s)
                d.ellipse(box(ox - 9, oy - 9, ox + 9, oy + 9), fill=_shade(accent, -0.3))
        else:
            d.rounded_rectangle(box(x0, y0, x1, y1), radius=r * s, fill=body)
            bezel = 12 if kind == "phone" else 18
            _screen(canvas, box(x0 + bezel, y0 + bezel, x1 - bezel, y1 - bezel), accent, (r - 8) * s)
            if kind == "phone":
                d.rounded_rectangle(box(465, 195, 535, 217), radius=11 * s, fill=(10, 10, 12))
    elif kind == "headphones":
        d.arc(box(290, 190, 710, 660), start=185, end=355, fill=body, width=44 * s)
        d.arc(box(305, 205, 695, 645), start=190, end=350, fill=edge, width=6 * s)
        for x in (262, 628):
            d.rounded_rectangle(box(x, 395, x + 110, 610), radius=50 * s, fill=body)
            d.rounded_rectangle(box(x + 14, 412, x + 96, 594), radius=40 * s, fill=dark)
        d.ellipse(box(652, 470, 686, 504), fill=accent)
    elif kind == "earbuds":
        d.rounded_rectangle(box(370, 470, 630, 660), radius=80 * s, fill=body)
        d.line([(372 * s, 540 * s), (628 * s, 540 * s)], fill=dark, width=4 * s)
        d.ellipse(box(488, 585, 512, 609), fill=accent)
        for cx in (430, 570):
            d.rounded_rectangle(box(cx - 18, 330, cx + 18, 450), radius=18 * s, fill=body)
            d.ellipse(box(cx - 58, 270, cx + 58, 380), fill=body)
            d.ellipse(box(cx - 30, 300, cx + 30, 350), fill=dark)
    elif kind == "monitor":
        d.rounded_rectangle(box(165, 195, 835, 590), radius=14 * s, fill=dark)
        _screen(canvas, box(177, 207, 823, 578), accent, 6 * s)
        d.polygon([(470 * s, 590 * s), (530 * s, 590 * s), (548 * s, 700 * s), (452 * s, 700 * s)], fill=body)
        d.rounded_rectangle(box(345, 695, 655, 722), radius=12 * s, fill=body)
    elif kind == "keyboard":
        d.rounded_rectangle(box(130, 395, 870, 640), radius=28 * s, fill=body)
        key = _shade(body, -0.28)
        for row in range(5):
            cols = 14 if row < 4 else 9
            width = (700 - (cols - 1) * 8) / cols
            for col in range(cols):
                if row == 4 and col == 4:
                    continue
                x = 150 + col * (width + 8)
                span = width * 6 + 40 if row == 4 and col == 3 else width
                fill = accent if (row, col) in ((0, 0), (3, 13)) else key
                d.rounded_rectangle(box(x, 415 + row * 43, x + span, 450 + row * 43), radius=6 * s, fill=fill)
    elif kind == "mouse":
        d.rounded_rectangle(box(395, 250, 605, 700), radius=105 * s, fill=body)
        d.line([(500 * s, 262 * s), (500 * s, 430 * s)], fill=dark, width=5 * s)
        d.rounded_rectangle(box(488, 305, 512, 365), radius=12 * s, fill=accent)
        d.arc(box(395, 250, 605, 700), start=150, end=210, fill=edge, width=6 * s)
    else:  # generic box
        d.rounded_rectangle(box(300, 300, 700, 700), radius=30 * s, fill=body)

    if view == 1 and kind not in ("phone", "tablet"):
        canvas = canvas.rotate(-8, resample=Image.BICUBIC, center=(500 * s, 500 * s))
    return canvas


def _fit_text(draw: ImageDraw.ImageDraw, text: str, max_width: int, start: int) -> ImageFont.ImageFont:
    size = start
    while size > 14:
        font = _font(size)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 2
    return _font(size)


def render_product_image(
    *,
    kind: str,
    title: str,
    brand: str,
    caption: str,
    body: str,
    accent: str,
    backdrop: tuple[str, str],
    view: int = 0,
    name: str,
) -> ContentFile:
    """A 1000x1000 JPEG product shot: gradient studio backdrop, glow, shadow, device, labels.

    ``view`` 0 is the front hero shot; 1 is the alternate angle (back of a phone /
    tablet, a tilted device elsewhere) on a deepened backdrop.
    """
    top, bottom = hex_rgb(backdrop[0]), hex_rgb(backdrop[1])
    if view == 1:
        top, bottom = _shade(bottom, -0.15), _shade(top, -0.35)
    size = 1000 * _SUPERSAMPLE
    image = _gradient((size, size), top, bottom).convert("RGBA")

    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((size * 0.18, size * 0.12, size * 0.82, size * 0.76), fill=(255, 255, 255, 70))
    image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(size // 14)))

    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse((size * 0.17, size * 0.7, size * 0.83, size * 0.78), fill=(0, 0, 0, 95))
    image.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(size // 45)))

    image.alpha_composite(_device(kind, hex_rgb(body), hex_rgb(accent), view))
    image = image.resize((1000, 1000), Image.LANCZOS)

    draw = ImageDraw.Draw(image)
    ink = (255, 255, 255) if sum(bottom) < 380 else (28, 30, 36)
    muted = _mix(ink, bottom, 0.35)
    draw.text((56, 50), brand.upper(), font=_font(30), fill=muted)
    draw.text((500, 842), title, font=_fit_text(draw, title, 880, 54), fill=ink, anchor="mm")
    draw.text((500, 902), caption, font=_fit_text(draw, caption, 880, 28), fill=muted, anchor="mm")
    return _to_file(image, f"{name}.jpg")


def render_logo(*, text: str, background: str, name: str, foreground: str = "#FFFFFF") -> ContentFile:
    """A 512x512 PNG brand badge: rounded tile in the brand colour with a wordmark."""
    s = _SUPERSAMPLE
    image = Image.new("RGBA", (512 * s, 512 * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    bg = hex_rgb(background)
    tile = _gradient((512 * s, 512 * s), _shade(bg, 0.12), _shade(bg, -0.18)).convert("RGBA")
    mask = Image.new("L", tile.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 512 * s - 1, 512 * s - 1), radius=96 * s, fill=255)
    image.paste(tile, (0, 0), mask)
    font = _fit_text(draw, text, 400 * s, 120 * s)
    draw.text((256 * s, 256 * s), text, font=font, fill=hex_rgb(foreground), anchor="mm")
    return _to_file(image.resize((512, 512), Image.LANCZOS), f"{name}.png", fmt="PNG")


def render_wordmark(*, dark_background: bool, name: str) -> ContentFile:
    """The store wordmark as an 880x240 transparent PNG (light- and dark-theme variants)."""
    s = _SUPERSAMPLE
    image = Image.new("RGBA", (880 * s, 240 * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    ink = (245, 247, 250) if dark_background else (22, 27, 38)
    brand = hex_rgb("#2F6BFF")
    # Globe glyph: a filled circle with meridian and parallel strokes.
    draw.ellipse((24 * s, 30 * s, 204 * s, 210 * s), fill=brand)
    stroke = (255, 255, 255)
    draw.ellipse((74 * s, 34 * s, 154 * s, 206 * s), outline=stroke, width=7 * s)
    draw.line([(24 * s, 120 * s), (204 * s, 120 * s)], fill=stroke, width=7 * s)
    draw.arc((34 * s, 58 * s, 194 * s, 118 * s), start=200, end=340, fill=stroke, width=6 * s)
    draw.arc((34 * s, 122 * s, 194 * s, 182 * s), start=20, end=160, fill=stroke, width=6 * s)
    font = _font(118 * s)
    draw.text((236 * s, 120 * s), "micro", font=font, fill=ink, anchor="lm")
    micro_width = draw.textlength("micro", font=font)
    draw.text((236 * s + micro_width, 120 * s), "world", font=font, fill=brand, anchor="lm")
    return _to_file(image.resize((880, 240), Image.LANCZOS), f"{name}.png", fmt="PNG")


def render_banner(
    *,
    headline: str,
    subline: str,
    devices: list[tuple[str, str, str]],
    name: str,
    button: str | None = "Shop now",
) -> ContentFile:
    """A 1920x800 JPEG storefront hero: deep gradient, headline left, device cluster right.

    ``devices`` is a list of ``(kind, body_hex, accent_hex)`` drawn left to right.
    ``button=None`` leaves out the call-to-action pill (a blog cover has none).
    """
    width, height = 1920, 800
    image = _gradient((width, height), hex_rgb("#0B1426"), hex_rgb("#1D3A7A"), horizontal=True).convert("RGBA")
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((1050, 60, 1850, 760), fill=(90, 140, 255, 90))
    image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(120)))
    slots = [(860, 170, 620), (1480, 140, 440), (1400, 420, 360)]
    for (kind, body, accent), (x, y, size) in zip(devices, slots, strict=False):
        tile = _device(kind, hex_rgb(body), hex_rgb(accent), 0).resize((size, size), Image.LANCZOS)
        image.alpha_composite(tile, (x, y))
    draw = ImageDraw.Draw(image)
    draw.text((140, 300), headline, font=_font(92), fill=(255, 255, 255), anchor="ls")
    draw.text((140, 380), subline, font=_font(40), fill=(176, 196, 235), anchor="ls")
    if button:
        draw.rounded_rectangle((140, 450, 420, 530), radius=40, fill=(47, 107, 255))
        draw.text((280, 490), button, font=_font(34), fill=(255, 255, 255), anchor="mm")
    return _to_file(image, f"{name}.jpg")

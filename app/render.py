"""Turn label parameters into the exact raster the printer gets, plus a preview of the physical tape.

Geometry (continuous tape, text reads along the tape):
  physical length = feed margin + image + feed margin
The printer always feeds `feed_margin` dots before and after the image (35 dots, about 3 mm,
for brother_ql's continuous labels), so the image is the max length minus both margins.
"""
from __future__ import annotations

import io
import os
import re
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont

from . import config

DPI = 300
MM = DPI / 25.4

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Narrow Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
_font_path: str | None = None
_font_cache: dict[int, ImageFont.FreeTypeFont] = {}


def font_path() -> str | None:
    global _font_path
    if _font_path is None:
        for p in ([config.FONT_PATH] if config.FONT_PATH else []) + _FONT_CANDIDATES:
            if p and os.path.exists(p):
                _font_path = p
                break
    return _font_path


def font(size: int) -> ImageFont.FreeTypeFont:
    size = max(6, int(size))
    if size not in _font_cache:
        p = font_path()
        _font_cache[size] = ImageFont.truetype(p, size) if p else ImageFont.load_default(size)
    return _font_cache[size]


def get_label(identifier: str):
    from brother_ql.labels import ALL_LABELS
    for lab in ALL_LABELS:
        if lab.identifier == identifier:
            return lab
    raise ValueError(f"unknown label id {identifier!r}")


@dataclass
class Params:
    size: str = "M3"
    type: str = "SHCS"
    length: str = ""
    extra: str = ""
    custom: str = ""
    layout: str = "auto"         # auto | one | two
    length_mode: str = "fixed"   # fixed (always max length) | trim (shrink to text)
    max_length_mm: float = field(default_factory=lambda: config.MAX_LENGTH_MM)
    max_text_mm: float | None = None
    separator: str = "x"


def clean_length(v: str) -> str:
    v = (v or "").strip().replace(",", ".")
    if not v:
        return ""
    try:
        f = float(v)
    except ValueError:
        return re.sub(r"[^0-9A-Za-z.\-/]", "", v)[:8]
    return str(int(f)) if f == int(f) else f"{f:g}"


def label_lines(p: Params) -> list[str]:
    if p.custom.strip():
        return [ln.strip() for ln in p.custom.strip().splitlines() if ln.strip()][:3]
    head = p.size.strip()
    ln = clean_length(p.length)
    if ln:
        head = f"{head}{p.separator}{ln}" if head else ln
    tail = " ".join(x for x in (p.type.strip(), p.extra.strip()) if x)
    if p.layout in ("two", "auto") and head and tail:
        return [head, tail]
    return [" ".join(x for x in (head, tail) if x)]


def _ink(f, text):
    """Ink box of `text` drawn with its baseline at y=0 (top is negative)."""
    return f.getbbox(text, anchor="ls")


def _fit(lines, box_w, box_h, max_px):
    """Largest font size where every line fits box_w and the stack fits box_h."""
    def measure(size):
        f = font(size)
        boxes = [_ink(f, ln) for ln in lines]
        widths = [b[2] - b[0] for b in boxes]
        heights = [b[3] - b[1] for b in boxes]
        gap = int(size * 0.14)
        total_h = sum(heights) + gap * (len(lines) - 1)
        return f, boxes, widths, total_h, gap

    lo, hi, best = 8, max(8, int(max_px)), None
    while lo <= hi:
        mid = (lo + hi) // 2
        m = measure(mid)
        if max(m[2]) <= box_w and m[3] <= box_h:
            best, lo = (mid, m), mid + 1
        else:
            hi = mid - 1
    if best is None:
        return 8, measure(8), False
    return best[0], best[1], True


def render(p: Params, label_id: str | None = None):
    """Returns (print_image, preview_png_bytes, info)."""
    from brother_ql.labels import FormFactor
    lab = get_label(label_id or config.LABEL_ID)
    if lab.form_factor != FormFactor.ENDLESS:
        raise ValueError(f"hardware labels need continuous tape; {lab.name} is a die-cut label")
    across = lab.dots_printable[0]  # 106 dots for 12 mm tape
    feed = lab.feed_margin          # dots fed before and after the image
    tape_dots = lab.dots_total[0]

    max_len = max(10.0, min(300.0, float(p.max_length_mm or config.MAX_LENGTH_MM)))
    total_max = int(round((max_len - config.LENGTH_TRIM_MM) * MM))
    along_max = total_max - 2 * feed
    if along_max < int(4 * MM):
        raise ValueError(f"max length {max_len:g} mm is too short for this tape")

    pad_x, pad_y = int(0.6 * MM), 3
    box_h = across - 2 * pad_y
    max_px = 400
    if p.max_text_mm:
        # cap the height of capital letters (cap height is ~0.73 of the font size)
        max_px = max(8, int(float(p.max_text_mm) * MM / 0.73))

    lines = label_lines(p) or [" "]
    size, (f, boxes, widths, total_h, gap), fits = _fit(lines, along_max - 2 * pad_x, box_h, max_px)
    if p.layout == "auto" and len(lines) == 2:
        # auto: two lines only when that makes the text clearly bigger than one line
        one = [" ".join(lines)]
        s1, m1, fits1 = _fit(one, along_max - 2 * pad_x, box_h, max_px)
        if fits1 and s1 * 1.15 >= size:
            lines, size, (f, boxes, widths, total_h, gap), fits = one, s1, m1, fits1

    along = along_max
    if p.length_mode == "trim":
        min_along = int(config.MIN_LENGTH_MM * MM) - 2 * feed
        along = max(min_along, min(along_max, max(widths) + 2 * pad_x + int(1.5 * MM)))

    canvas = Image.new("L", (along, across), 255)
    d = ImageDraw.Draw(canvas)
    y = (across - total_h) / 2
    for ln, b, w in zip(lines, boxes, widths):
        x = (along - w) / 2 - b[0]
        d.text((x, y - b[1]), ln, font=f, fill=0, anchor="ls")
        y += (b[3] - b[1]) + gap
    canvas = canvas.point(lambda v: 0 if v < 128 else 255).convert("1")

    # brother_ql wants the image exactly `across` dots wide, rows along the feed
    print_img = canvas.rotate(90, expand=True)

    cap_h = max(b[3] - b[1] for b in boxes)
    info = {
        "lines": lines,
        "text": " / ".join(lines),
        "label": lab.identifier,
        "label_name": lab.name,
        "length_mm": round((along + 2 * feed) / MM + config.LENGTH_TRIM_MM, 1),
        "max_length_mm": max_len,
        "text_height_mm": round(cap_h / MM, 1),
        "font_px": size,
        "fits": fits,
    }
    return print_img, preview_png(canvas, feed, tape_dots, across), info


def preview_png(canvas: Image.Image, feed: int, tape_dots: int, across: int) -> bytes:
    """The whole physical label (feed margins included) on a 12 mm white tape, at 2x."""
    s = 2
    along = canvas.size[0] + 2 * feed
    tape = Image.new("RGBA", (along, tape_dots), (255, 255, 255, 255))
    top = (tape_dots - across) // 2
    ink = canvas.convert("L")
    mask = ink.point(lambda v: 255 if v < 128 else 0)
    tape.paste((20, 20, 24, 255), (feed, top), mask)
    tape = tape.resize((along * s, tape_dots * s), Image.NEAREST)
    d = ImageDraw.Draw(tape)
    # faint guides: printable band and the feed margins
    guide = (120, 160, 230, 255)
    for x in range(0, along * s, 10):
        d.line([(x, top * s), (x + 4, top * s)], fill=guide)
        d.line([(x, (top + across) * s - 1), (x + 4, (top + across) * s - 1)], fill=guide)
    for xm in (feed * s, (along - feed) * s - 1):
        for yy in range(0, tape_dots * s, 10):
            d.line([(xm, yy), (xm, yy + 4)], fill=guide)
    d.rectangle([0, 0, along * s - 1, tape_dots * s - 1], outline=(170, 170, 178, 255), width=2)
    buf = io.BytesIO()
    tape.save(buf, "PNG", optimize=True)
    return buf.getvalue()

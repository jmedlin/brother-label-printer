"""Freeform labels: styled lines of text laid out on any QL roll (die-cut or continuous)."""
from __future__ import annotations

import io
import os

from PIL import Image, ImageDraw, ImageFont

from . import config
from .render import DPI, MM, get_label

STYLES = {"title": ("bold", 1.45), "bold": ("bold", 1.0), "text": ("regular", 1.0), "small": ("regular", 0.62)}

_FONTS = {
    "bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf"],
    "regular": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
                "/System/Library/Fonts/Supplemental/Arial.ttf"],
}
_cache: dict = {}


def font(style: str, size: float):
    size = max(6, int(size))
    key = (style, size)
    if key not in _cache:
        path = next((p for p in _FONTS[style] if os.path.exists(p)), None)
        _cache[key] = ImageFont.truetype(path, size) if path else ImageFont.load_default(size)
    return _cache[key]


def _w(f, s):
    l, _, r, _ = f.getbbox(s)
    return r - l


def _wrap(f, text, width):
    if _w(f, text) <= width:
        return [text]
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if _w(f, t) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    return lines


def _layout(items, box_w, box_h, wrap):
    """Largest base size where every line fits box_w and the stack fits box_h."""
    def attempt(base):
        out, total = [], 0.0
        for style_key, text in items:
            style, k = STYLES[style_key]
            size = base * k
            f = font(style, size)
            for ln in (_wrap(f, text, box_w) if wrap else [text]):
                if _w(f, ln) > box_w:
                    return None
                lh = size * 1.18
                out.append((style, size, ln, lh))
                total += lh
        if not out:
            return None
        total -= out[-1][3] - out[-1][1]
        return (out, total) if total <= box_h else None

    lo, hi, best = 6, 700, None
    while lo <= hi:
        mid = (lo + hi) // 2
        r = attempt(mid)
        if r:
            best, lo = r, mid + 1
        else:
            hi = mid - 1
    return best


def _compose(W, H, items, align, border, wrap):
    img = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(img)
    m = int(1.0 * MM)
    x0, y0, x1, y1 = m, m, W - m, H - m
    if border:
        d.rounded_rectangle((2, 2, W - 3, H - 3), radius=int(1.5 * MM), outline=0, width=4)
        x0, y0, x1, y1 = x0 + 8, y0 + 8, x1 - 8, y1 - 8
    fits = True
    if items:
        res = None
        if wrap:
            res = _layout(items, x1 - x0, y1 - y0, True)
            flat = _layout(items, x1 - x0, y1 - y0, False)
            # only wrap when it makes the text clearly bigger
            if flat and (not res or flat[0][0][1] * 1.3 >= res[0][0][1]):
                res = flat
        else:
            res = _layout(items, x1 - x0, y1 - y0, False)
        if not res:
            fits = False
            res = ([(STYLES[s][0], 6, t, 7) for s, t in items], 7 * len(items))
        lines, total = res
        y = y0 + ((y1 - y0) - total) / 2
        for style, size, ln, lh in lines:
            f = font(style, size)
            if align == "left":
                x = x0 - f.getbbox(ln)[0]
            elif align == "right":
                x = x1 - _w(f, ln) - f.getbbox(ln)[0]
            else:
                x = x0 + ((x1 - x0) - _w(f, ln)) / 2 - f.getbbox(ln)[0]
            d.text((x, y + size * 0.82), ln, font=f, fill=0, anchor="ls")
            y += lh
    return img, fits


def _auto_length(items, across):
    """Continuous narrow tape: label length (dots) that lets the text fill the tape height."""
    res = _layout(items, 20000, across - int(2 * MM), False)
    w = max((_w(font(s, z), ln) for s, z, ln, _ in res[0]), default=0) if res else 0
    return w + int(5 * MM)


def render(label_id: str, items, align="center", border=False, wrap=True, length_mm=None):
    """Returns (print_image, preview_png, info). items = [(style, text), ...]."""
    from brother_ql.labels import FormFactor
    lab = get_label(label_id)
    items = [(s if s in STYLES else "text", t.strip()) for s, t in items if t and t.strip()]
    pw, ph = lab.dots_printable
    feed = 0
    if lab.form_factor == FormFactor.ENDLESS:
        feed = lab.feed_margin
        if lab.tape_size[0] >= 50:  # wide tape: reads across the tape, like a die-cut label
            along = int(((length_mm or 29) * MM)) - 2 * feed
            canvas, fits = _compose(pw, max(along, int(5 * MM)), items, align, border, wrap)
            upright = canvas
            print_img = canvas
        else:  # narrow tape: reads along the tape
            if length_mm:
                along = int(length_mm * MM) - 2 * feed
            else:
                along = max(int(20 * MM) - 2 * feed, min(int(200 * MM), _auto_length(items, pw)))
            canvas, fits = _compose(along, pw, items, align, border, wrap)
            upright = canvas
            print_img = canvas.rotate(90, expand=True)
        length_out = round((print_img.size[1] + 2 * feed) / MM, 1)
    else:
        W, H = max(pw, ph), min(pw, ph)
        canvas, fits = _compose(W, H, items, align, border, wrap)
        upright = canvas
        print_img = canvas.rotate(90, expand=True) if pw < ph else canvas
        length_out = lab.tape_size[1]
    print_img = print_img.point(lambda v: 0 if v < 128 else 255).convert("1")
    info = {"label": lab.identifier, "length_mm": length_out, "fits": fits,
            "text": " / ".join(t for _, t in items)}
    return print_img, _preview(upright, lab, feed), info


def _preview(upright: Image.Image, lab, feed: int) -> bytes:
    """Label (white) on a transparent background, upright for reading, at true proportions."""
    from brother_ql.labels import FormFactor
    ink = upright.convert("L").point(lambda v: 0 if v < 128 else 255)
    W, H = ink.size
    if lab.form_factor == FormFactor.ENDLESS:
        wide = lab.tape_size[0] >= 50
        tape_across = lab.dots_total[0]
        if wide:
            size = (tape_across, H + 2 * feed)
            pos = ((tape_across - W) // 2, feed)
        else:
            size = (W + 2 * feed, tape_across)
            pos = (feed, (tape_across - H) // 2)
        radius = 0
    else:
        tw, th = lab.dots_total
        size = (max(tw, th), min(tw, th))
        pos = ((size[0] - W) // 2, (size[1] - H) // 2)
        radius = int(2.0 * MM) if lab.form_factor == FormFactor.DIE_CUT else None
    s = 1 if max(size) > 900 else 2
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    mask = Image.new("L", size, 0)
    md = ImageDraw.Draw(mask)
    if radius is None:
        md.ellipse((0, 0, size[0] - 1, size[1] - 1), fill=255)
    else:
        md.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=radius, fill=255)
    out.paste((255, 255, 255, 255), (0, 0), mask)
    out.paste((20, 20, 24, 255), pos, ink.point(lambda v: 255 if v < 128 else 0))
    out = out.resize((size[0] * s, size[1] * s), Image.NEAREST)
    buf = io.BytesIO()
    out.save(buf, "PNG", optimize=True)
    return buf.getvalue()

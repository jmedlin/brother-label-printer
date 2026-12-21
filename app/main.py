"""Hardware bin label web app: a quick hardware-bin mode and a freeform mode."""
from __future__ import annotations

import base64
from pathlib import Path
from typing import List, Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, freeform, printer
from .hardware import TYPES
from .render import Params, get_label, render

STATIC = Path(__file__).parent / "static"

app = FastAPI(title="Bin Labels")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


def _label(label_id: Optional[str]):
    try:
        return get_label(label_id or config.LABEL_ID)
    except ValueError as e:
        raise HTTPException(400, str(e))


def _b64(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode()


def _print(img, lab, copies, info):
    if config.CHECK_MEDIA:
        warn = printer.check_media(lab)
        if warn:
            raise HTTPException(409, warn)
    try:
        printer.send(img, lab, copies)
    except printer.PrinterError as e:
        raise HTTPException(502, str(e))
    return {"ok": True, "info": info, "copies": copies}


# ---------------------------------------------------------------- hardware mode
class HardwareIn(BaseModel):
    label_id: Optional[str] = Field(None, max_length=12)
    size: str = Field("M3", max_length=12)
    type: str = Field("SHCS", max_length=16)
    length: str = Field("", max_length=10)
    extra: str = Field("", max_length=24)
    custom: str = Field("", max_length=80)
    layout: Literal["auto", "one", "two"] = "auto"
    length_mode: Literal["fixed", "trim"] = "fixed"
    max_length_mm: float = Field(config.MAX_LENGTH_MM, ge=10, le=300)
    max_text_mm: Optional[float] = Field(None, ge=1, le=40)
    separator: Literal["x", "×", " x ", "-", " "] = "x"
    copies: int = Field(1, ge=1, le=20)


def _render_hw(body: HardwareIn):
    lab = _label(body.label_id)
    try:
        img, png, info = render(Params(**body.model_dump(exclude={"copies", "label_id"})), lab.identifier)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return lab, img, png, info


@app.post("/api/preview")
def preview(body: HardwareIn):
    _, _, png, info = _render_hw(body)
    return {"image": _b64(png), "info": info}


@app.post("/api/print")
def do_print(body: HardwareIn):
    lab, img, _, info = _render_hw(body)
    return _print(img, lab, body.copies, info)


# ---------------------------------------------------------------- freeform mode
class Line(BaseModel):
    text: str = Field("", max_length=120)
    style: Literal["title", "bold", "text", "small"] = "text"


class FreeIn(BaseModel):
    label_id: Optional[str] = Field(None, max_length=12)
    lines: List[Line] = Field(default_factory=list, max_length=12)
    align: Literal["left", "center", "right"] = "center"
    border: bool = False
    wrap: bool = True
    length_mm: Optional[float] = Field(None, ge=10, le=300)
    copies: int = Field(1, ge=1, le=20)


def _render_free(body: FreeIn):
    lab = _label(body.label_id)
    img, png, info = freeform.render(lab.identifier, [(ln.style, ln.text) for ln in body.lines],
                                     body.align, body.border, body.wrap, body.length_mm)
    return lab, img, png, info


@app.post("/api/freeform/preview")
def free_preview(body: FreeIn):
    _, _, png, info = _render_free(body)
    return {"image": _b64(png), "info": info}


@app.post("/api/freeform/print")
def free_print(body: FreeIn):
    if not any(ln.text.strip() for ln in body.lines):
        raise HTTPException(400, "nothing to print")
    lab, img, _, info = _render_free(body)
    return _print(img, lab, body.copies, info)


# ---------------------------------------------------------------- misc
@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/config")
def get_config():
    return {
        "sizes": config.SIZES,
        "types": TYPES,
        "max_length_mm": config.MAX_LENGTH_MM,
        "default_label": printer.label_info(get_label(config.LABEL_ID)),
        "labels": [printer.label_info(l) for l in printer.selectable_labels()],
        "printer_configured": bool(config.PRINTER_HOST),
    }


@app.get("/api/printer")
def printer_status(fresh: bool = False):
    if not config.PRINTER_HOST:
        return {"configured": False, "online": False, "media": None}
    online = printer.reachable()
    return {"configured": True, "online": online, "media": printer.media(fresh) if online else None}

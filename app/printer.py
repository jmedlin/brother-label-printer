"""Talk to the Brother QL printer: roll detection over SNMP, reachability, and printing over TCP 9100."""
from __future__ import annotations

import re
import shutil
import socket
import subprocess
import threading
import time

from PIL import Image

from . import config

_print_lock = threading.Lock()
_media_cache: dict = {"at": 0.0, "value": None}
MEDIA_TTL = 8.0  # seconds; keeps status polling from hammering the printer


class PrinterError(Exception):
    pass


def reachable(timeout: float = 2.0) -> bool:
    if not config.PRINTER_HOST:
        return False
    try:
        with socket.create_connection((config.PRINTER_HOST, config.PRINTER_PORT), timeout=timeout):
            return True
    except OSError:
        return False


# ---------------------------------------------------------------- label catalog
def selectable_labels() -> list:
    """brother_ql labels this printer model can use (no P-touch tapes)."""
    from brother_ql.labels import ALL_LABELS, FormFactor
    out = []
    for lab in ALL_LABELS:
        if lab.restricted_to_models and config.PRINTER_MODEL not in lab.restricted_to_models:
            continue
        if lab.form_factor == FormFactor.PTOUCH_ENDLESS:
            continue
        if lab.identifier.endswith("red"):
            continue
        out.append(lab)
    return out


def label_info(lab) -> dict:
    from brother_ql.labels import FormFactor
    form = {FormFactor.DIE_CUT: "die-cut", FormFactor.ENDLESS: "continuous",
            FormFactor.ROUND_DIE_CUT: "round"}.get(lab.form_factor, "other")
    w, l = lab.tape_size
    pretty = f"{w} mm continuous" if form == "continuous" else (
        f"{w} mm round" if form == "round" else f"{w} × {l} mm")
    return {"id": lab.identifier, "name": pretty, "form": form, "width_mm": w, "length_mm": l,
            "continuous": form == "continuous"}


def match_label(width_mm: int, length_mm: int, die_cut: bool):
    labs = selectable_labels()
    for lab in labs:
        w, l = lab.tape_size
        if not die_cut and l == 0 and w == width_mm and "+" not in lab.identifier:
            return lab
        if die_cut and l and w == width_mm and l == length_mm:
            return lab
    for lab in labs:  # tolerate 1 mm reporting differences (e.g. 38 vs 39)
        w, l = lab.tape_size
        if die_cut and l and abs(w - width_mm) <= 1 and abs(l - length_mm) <= 1:
            return lab
    return None


# ---------------------------------------------------------------- media query
def _snmp_media_name() -> str | None:
    exe = shutil.which("snmpget")
    if not exe or not config.PRINTER_HOST:
        return None
    try:
        r = subprocess.run(
            [exe, "-v1", "-c", config.SNMP_COMMUNITY, "-t", "2", "-r", "1", "-Oqv",
             config.PRINTER_HOST, "1.3.6.1.2.1.43.8.2.1.12.1.1"],
            capture_output=True, text=True, timeout=10,
        )
    except Exception:
        return None
    name = r.stdout.strip().strip('"').replace('\\"', '"')
    return name if r.returncode == 0 and name else None


def media(fresh: bool = False) -> dict | None:
    """The loaded roll, e.g. {"id": "62x29", "name": "62 × 29 mm", ...}. None if it can't be read."""
    now = time.time()
    if not fresh and now - _media_cache["at"] < MEDIA_TTL:
        return _media_cache["value"]
    name = _snmp_media_name()
    value = None
    if name:
        m = re.search(r"(\d+)\s*mm\s*x\s*(\d+)\s*mm", name)
        if m:
            w, l, die = int(m.group(1)), int(m.group(2)), True
        else:
            m = re.search(r"(\d+)\s*mm", name)
            w, l, die = (int(m.group(1)), 0, False) if m else (None, None, None)
        lab = match_label(w, l, die) if w else None
        value = label_info(lab) if lab else {"id": None, "name": name, "form": None}
        value["reported"] = name
    _media_cache.update(at=now, value=value)
    return value


def check_media(lab) -> str | None:
    """A message if the loaded roll is known and isn't `lab`."""
    m = media(fresh=True)
    if not m or not m.get("id"):
        return None
    if m["id"] != lab.identifier:
        return f"Printer has {m['name']} loaded, but this label was made for {label_info(lab)['name']}."
    return None


# ---------------------------------------------------------------- print
def send(img: Image.Image, lab, copies: int = 1) -> None:
    if not config.PRINTER_HOST:
        raise PrinterError("PRINTER_HOST is not set (see .env)")
    from brother_ql.backends.helpers import send as ql_send
    from brother_ql.conversion import convert
    from brother_ql.raster import BrotherQLRaster

    from brother_ql.devicedependent import label_type_specs

    qlr = BrotherQLRaster(config.PRINTER_MODEL)
    qlr.exception_on_warning = True
    with _print_lock:
        # brother_ql places the image a fixed distance from the print head's edge; some
        # printer/tape combinations land off-center, so allow a calibrated shift across the tape
        spec = label_type_specs[lab.identifier]
        base_margin = spec["right_margin_dots"]
        spec["right_margin_dots"] = max(0, base_margin + int(round(config.ACROSS_OFFSET_MM * 300 / 25.4)))
        try:
            data = convert(
                qlr=qlr, images=[img.convert("RGB")] * max(1, copies), label=lab.identifier, rotate="0",
                threshold=50.0, dither=False, compress=True, red=False, dpi_600=False, hq=True, cut=True,
            )
        finally:
            spec["right_margin_dots"] = base_margin
        res, last = None, None
        for attempt in range(2):  # the printer can refuse the first connection while it wakes up
            try:
                res = ql_send(instructions=data,
                              printer_identifier=f"tcp://{config.PRINTER_HOST}:{config.PRINTER_PORT}",
                              backend_identifier="network", blocking=True)
                last = None
                break
            except Exception as e:  # network errors, printer asleep, etc.
                last = e
                time.sleep(2)
        if last is not None:
            raise PrinterError(f"could not reach the printer at {config.PRINTER_HOST}: {last}") from last
    _media_cache["at"] = 0.0
    state = (res or {}).get("printer_state") or {}
    if state.get("errors"):
        raise PrinterError(f"printer reported: {', '.join(state['errors'])}")

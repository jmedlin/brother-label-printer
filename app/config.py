"""Runtime settings, all read from environment variables (see .env.example)."""
from __future__ import annotations

import os


def _bool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None or v.strip() == "":
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _float(name: str, default: float) -> float:
    v = os.getenv(name)
    try:
        return float(v) if v not in (None, "") else default
    except ValueError:
        return default


def _list(name: str, default: list[str]) -> list[str]:
    v = os.getenv(name)
    if not v:
        return default
    return [x.strip() for x in v.split(",") if x.strip()]


# Printer
PRINTER_HOST = os.getenv("PRINTER_HOST", "").strip()
PRINTER_PORT = int(os.getenv("PRINTER_PORT", "9100"))
PRINTER_MODEL = os.getenv("PRINTER_MODEL", "QL-820NWB")
LABEL_ID = os.getenv("LABEL_ID", "12")  # brother_ql id: 12 = 12 mm continuous (DK-22214)
CHECK_MEDIA = _bool("CHECK_MEDIA", True)  # ask the printer over SNMP what roll is loaded before printing
SNMP_COMMUNITY = os.getenv("SNMP_COMMUNITY", "public")

# Label geometry
MAX_LENGTH_MM = _float("MAX_LENGTH_MM", 31.0)   # default max physical label length, feed margins included
MIN_LENGTH_MM = _float("MIN_LENGTH_MM", 15.0)   # shortest label when "trim to text" is used
LENGTH_TRIM_MM = _float("LENGTH_TRIM_MM", 0.0)  # calibration: + if labels come out longer than set, - if shorter
# calibration: shift the print across the tape. + moves it toward the top of the text, - toward the bottom
ACROSS_OFFSET_MM = _float("ACROSS_OFFSET_MM", 0.0)

# Hardware choices
DEFAULT_SIZES = ["M1.6", "M2", "M2.5", "M3", "M4", "M5", "M6", "M8", "M10", "M12"]
SIZES = _list("SIZES", DEFAULT_SIZES)

FONT_PATH = os.getenv("FONT_PATH", "").strip()

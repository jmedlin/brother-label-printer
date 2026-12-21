"""Fastener types shown in the UI. `length` = whether the type normally has a length."""

TYPES = [
    {"code": "SHCS", "name": "Socket head cap screw", "length": True},
    {"code": "BHCS", "name": "Button head cap screw", "length": True},
    {"code": "FHCS", "name": "Flat head cap screw", "length": True},
    {"code": "INSERT", "name": "Heat-set insert", "length": True},
    {"code": "NUT", "name": "Hex nut", "length": False},
    {"code": "NYLOC", "name": "Nylon lock nut", "length": False},
    {"code": "SQ NUT", "name": "Square nut", "length": False},
    {"code": "T-NUT", "name": "T-slot nut", "length": False},
    {"code": "WASHER", "name": "Flat washer", "length": False},
]

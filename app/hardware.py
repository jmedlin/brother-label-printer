"""Fastener types shown in the UI. `length` = whether the type normally has a length."""

TYPES = [
    {"code": "SHCS", "name": "Socket head cap screw", "length": True},
    {"code": "BHCS", "name": "Button head cap screw", "length": True},
    {"code": "FHCS", "name": "Flat head cap screw", "length": True},
    {"code": "LHCS", "name": "Low head cap screw", "length": True},
    {"code": "SSS", "name": "Socket set screw", "length": True},
    {"code": "HHCS", "name": "Hex head cap screw", "length": True},
    {"code": "PHMS", "name": "Pan head machine screw", "length": True},
    {"code": "SHSS", "name": "Shoulder screw", "length": True},
    {"code": "STANDOFF", "name": "Standoff", "length": True},
    {"code": "INSERT", "name": "Heat-set insert", "length": True},
    {"code": "NUT", "name": "Hex nut", "length": False},
    {"code": "NYLOC", "name": "Nylon lock nut", "length": False},
    {"code": "FLG NUT", "name": "Flange nut", "length": False},
    {"code": "SQ NUT", "name": "Square nut", "length": False},
    {"code": "T-NUT", "name": "T-slot nut", "length": False},
    {"code": "WASHER", "name": "Flat washer", "length": False},
    {"code": "LK WASHER", "name": "Split lock washer", "length": False},
]

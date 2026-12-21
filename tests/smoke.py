"""Renders a few labels through the real API (no printer needed). Run: python -m tests.smoke"""
from fastapi.testclient import TestClient

from app.main import app

c = TestClient(app)

cfg = c.get("/api/config").json()
assert cfg["sizes"] and cfg["types"], cfg

for body in [
    {"size": "M3", "type": "SHCS", "length": "20"},
    {"size": "M10", "type": "BHCS", "length": "100", "extra": "SS"},
    {"size": "M4", "type": "NYLOC", "layout": "two"},
    {"size": "M5", "type": "BHCS", "length": "12", "length_mode": "trim"},
]:
    r = c.post("/api/preview", json=body)
    assert r.status_code == 200, r.text
    info = r.json()["info"]
    assert info["length_mm"] <= body.get("max_length_mm", cfg["max_length_mm"]) + 0.2, info
    print("hardware ok:", info["text"], info["length_mm"], "mm")

r = c.post("/api/preview", json={"label_id": "62x29", "size": "M3"})
assert r.status_code == 400  # hardware mode needs continuous tape

for lab in ("62x29", "12", "62", "29x90", "d24"):
    r = c.post("/api/freeform/preview", json={"label_id": lab, "lines": [
        {"text": "Christmas Lights", "style": "title"}, {"text": "Front porch", "style": "text"}]})
    assert r.status_code == 200, (lab, r.text)
    print("freeform ok:", lab, r.json()["info"]["length_mm"])

print("smoke test passed")

"""Construction de la partie « Environnement » du modèle de contexte (zone, règle locale, bacs, hotspot)."""
from sqlalchemy.orm import Session

from ..models import Bin, LocalRule, Zone
from .geo import haversine_m
from .hotspots import point_hotspot


def locate_zone(db: Session, lat: float, lng: float) -> dict:
    zones = db.query(Zone).all()
    best = min(zones, key=lambda z: haversine_m(lat, lng, z.center_lat, z.center_lng))
    d = haversine_m(lat, lng, best.center_lat, best.center_lng)
    return {"zone": best, "distance_to_center_m": round(d), "inside": d <= best.radius_m}


def rule_for(db: Session, zone_id: int, category: str) -> LocalRule | None:
    r = db.query(LocalRule).filter_by(zone_id=zone_id, category=category).first()
    return r or db.query(LocalRule).filter_by(zone_id=zone_id, category="tout_venant").first()


def bins_nearby(db: Session, lat: float, lng: float, category: str | None, radius_m: float = 50) -> dict:
    out = []
    for b in db.query(Bin).all():
        d = haversine_m(lat, lng, b.lat, b.lng)
        compat = category is None or category in (b.accepted_categories or [])
        out.append({"id": b.id, "name": b.name, "lat": b.lat, "lng": b.lng, "status": b.status,
                    "fill_level": b.fill_level, "accepted_categories": b.accepted_categories,
                    "distance_m": round(d), "compatible": compat})
    out.sort(key=lambda x: x["distance_m"])
    near = [b for b in out if b["distance_m"] <= max(radius_m, 300)]
    in_radius = [b for b in out if b["compatible"] and b["distance_m"] <= radius_m]
    usable = [b for b in in_radius if b["status"] == "disponible"]
    if usable:
        availability = "disponible"
    elif any(b["status"] == "plein" for b in in_radius):
        availability = "plein"
    else:
        availability = "absent"
    nearest_ok = next((b for b in out if b["compatible"] and b["status"] == "disponible"), None)
    return {"bins": near, "availability": availability, "radius_m": radius_m,
            "nearest_compatible_available": nearest_ok}


def environment(db: Session, lat: float, lng: float, category: str | None, radius_m: float = 50,
                clusters: list | None = None) -> dict:
    loc = locate_zone(db, lat, lng)
    zone: Zone = loc["zone"]
    hs = point_hotspot(db, lat, lng, zone, clusters)
    rule = rule_for(db, zone.id, category) if category else None
    return {
        "zone": {"id": zone.id, "code": zone.code, "name": zone.name, "inside": loc["inside"],
                 "status": "hotspot" if hs["is_hotspot"] else "normal"},
        "hotspot": hs,
        "rule": None if not rule else {
            "category": rule.category, "bin_label": rule.bin_label, "pictogram": rule.pictogram,
            "instruction_short": rule.instruction_short, "steps": rule.steps,
            "reinforced_note": rule.reinforced_note if hs["is_hotspot"] else None},
        "bins": bins_nearby(db, lat, lng, category, radius_m),
    }

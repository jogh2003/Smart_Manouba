"""Détection de hotspots : clustering glouton des tickets ouverts récents (rayon + effectif minimal)."""
from datetime import timedelta
from sqlalchemy.orm import Session

from ..database import now
from ..models import Ticket, Zone
from .geo import haversine_m


def compute_clusters(db: Session, radius_m: float = 150, min_tickets: int = 3, days: int = 30) -> list:
    since = now() - timedelta(days=days)
    tickets = db.query(Ticket).filter(Ticket.status != "resolu", Ticket.created_at >= since).all()
    neigh = {t.id: [o for o in tickets if haversine_m(t.lat, t.lng, o.lat, o.lng) <= radius_m] for t in tickets}
    used, clusters = set(), []
    for t in sorted(tickets, key=lambda x: len(neigh[x.id]), reverse=True):
        if t.id in used:
            continue
        members = [o for o in neigh[t.id] if o.id not in used]
        if len(members) < min_tickets:
            continue
        used.update(o.id for o in members)
        lat = sum(o.lat for o in members) / len(members)
        lng = sum(o.lng for o in members) / len(members)
        zone = db.get(Zone, members[0].zone_id) if members[0].zone_id else None
        clusters.append({
            "center": {"lat": round(lat, 6), "lng": round(lng, 6)},
            "radius_m": radius_m,
            "count": len(members),
            "avg_priority": round(sum(o.priority_score for o in members) / len(members), 1),
            "zone": zone.name if zone else None,
            "ticket_ids": [o.id for o in members],
        })
    return sorted(clusters, key=lambda c: c["count"], reverse=True)


def point_hotspot(db: Session, lat: float, lng: float, zone: Zone | None, clusters: list | None = None) -> dict:
    """Le point est en hotspot si sa zone est marquée hotspot OU s'il est dans un cluster calculé."""
    clusters = compute_clusters(db) if clusters is None else clusters
    for c in clusters:
        if haversine_m(lat, lng, c["center"]["lat"], c["center"]["lng"]) <= c["radius_m"]:
            return {"is_hotspot": True, "source": "cluster", "reason": f"{c['count']} signalements ouverts à proximité"}
    if zone and zone.is_hotspot:
        return {"is_hotspot": True, "source": "zone", "reason": zone.hotspot_reason or "Hotspot récurrent identifié"}
    return {"is_hotspot": False, "source": None, "reason": None}

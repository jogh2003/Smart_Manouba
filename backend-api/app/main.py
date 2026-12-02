"""
API Smart Manouba – Tri des déchets (FastAPI + SQLite).
Doc interactive : http://localhost:8000/docs
Auth de démo : en-têtes X-User-Id / X-Role (suffisant pour la soutenance, à remplacer par JWT en production).
"""
import base64
from hashlib import sha256
from contextlib import asynccontextmanager
from io import BytesIO
import json
import re
import sys
from threading import Lock
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-service"))
from ai_service import CATEGORIES, classify_waste  # noqa: E402

from . import seed as seed_module
from .database import Base, engine, get_db, now
from .models import Bin, Ticket, TicketEvent, User, Zone
from .schemas import STATUS_LABELS, STATUSES, StatusUpdate, SyncRequest, TicketCreate
from .services.context import bins_nearby, environment, locate_zone
from .services.hotspots import compute_clusters, point_hotspot
from .services.priority import compute_priority

UPLOADS = Path(__file__).resolve().parents[1] / "uploads"
UPLOADS.mkdir(exist_ok=True)
DATASET_ROOT = ROOT / "ai-service" / "training-data"
DATASET_MANIFEST = "manifest.jsonl"
MAX_DATASET_UPLOAD_BYTES = 8 * 1024 * 1024
MAX_DATASET_IMAGE_PIXELS = 25_000_000
dataset_lock = Lock()

@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    seed_module.seed()          # ne fait rien si la base est déjà remplie
    yield


app = FastAPI(title="Smart Manouba – Tri des déchets", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/uploads", StaticFiles(directory=UPLOADS), name="uploads")

DASH = ROOT / "dashboard-web"
if DASH.exists():
    app.mount("/dashboard", StaticFiles(directory=DASH, html=True), name="dashboard")




# ---------------------------------------------------------------- sérialisation
def ticket_json(t: Ticket, db: Session, with_events: bool = False) -> dict:
    z = db.get(Zone, t.zone_id) if t.zone_id else None
    d = {
        "id": t.id, "client_uuid": t.client_uuid, "user_id": t.user_id,
        "zone": z.name if z else None, "zone_id": t.zone_id,
        "category": t.category, "category_label": CATEGORIES.get(t.category, (t.category,))[0],
        "second_category": t.second_category, "confidence": t.category_confidence, "user_validated": t.user_validated,
        "severity": {"score": t.severity_score, "level": t.severity_level},
        "lat": t.lat, "lng": t.lng, "description": t.description,
        "image_url": f"/uploads/{t.image_path}" if t.image_path else None,
        "status": t.status, "status_label": STATUS_LABELS[t.status],
        "no_bin": t.no_bin, "in_hotspot": t.in_hotspot,
        "priority": {"score": t.priority_score, "label": t.priority_label, "breakdown": t.priority_breakdown,
                     "hotspot_boost": t.in_hotspot},
        "created_offline": t.created_offline, "source": t.source,
        "created_at": t.created_at.isoformat(), "updated_at": t.updated_at.isoformat(),
        "treatment_started_at": t.treatment_started_at.isoformat() if t.treatment_started_at else None,
        "resolved_at": t.resolved_at.isoformat() if t.resolved_at else None,
    }
    if with_events:
        d["events"] = [{"from": e.from_status, "to": e.to_status, "actor": e.actor, "note": e.note,
                        "at": e.at.isoformat()} for e in t.events]
    return d


def require_staff(x_role: str = Header("citoyen")):
    if x_role not in ("agent_collecte", "admin_municipal"):
        raise HTTPException(403, "Rôle agent_collecte ou admin_municipal requis (en-tête X-Role).")
    return x_role


# ---------------------------------------------------------------- référentiels
@app.get("/health")
def health():
    return {"status": "ok", "time": now().isoformat()}


@app.get("/zones")
def zones(db: Session = Depends(get_db)):
    clusters = compute_clusters(db)
    out = []
    for z in db.query(Zone).all():
        out.append({"id": z.id, "code": z.code, "name": z.name, "center": {"lat": z.center_lat, "lng": z.center_lng},
                    "radius_m": z.radius_m, "is_hotspot": z.is_hotspot, "hotspot_reason": z.hotspot_reason,
                    "open_clusters": sum(1 for c in clusters if c["zone"] == z.name)})
    return out


@app.get("/users")
def users(db: Session = Depends(get_db)):
    return [{"id": u.id, "name": u.display_name, "role": u.role, "expertise": u.expertise,
             "sorts_count": u.sorts_count, "reports_count": u.reports_count}
            for u in db.query(User).all()]


@app.get("/users/{user_id}")
def get_user_profile(user_id: str, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Utilisateur introuvable")
    tickets = db.query(Ticket).filter_by(user_id=user_id).all()
    resolved = sum(1 for t in tickets if t.status == "resolu")
    return {"id": u.id, "name": u.display_name, "role": u.role, "expertise": u.expertise,
            "sorts_count": u.sorts_count, "reports_count": u.reports_count,
            "resolved_reports": resolved, "tickets": len(tickets)}


@app.post("/users/{user_id}/sort")
def register_sort(user_id: str, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Utilisateur introuvable")
    u.sorts_count += 1
    u.expertise = "expert" if u.sorts_count >= 30 else "intermediaire" if u.sorts_count >= 10 else "debutant"
    db.commit()
    db.refresh(u)
    return {"id": u.id, "name": u.display_name, "expertise": u.expertise,
            "sorts_count": u.sorts_count, "reports_count": u.reports_count}


@app.get("/rules")
def rules(zone_id: int, db: Session = Depends(get_db)):
    z = db.get(Zone, zone_id)
    if not z:
        raise HTTPException(404, "Zone inconnue")
    return [{"category": r.category, "bin_label": r.bin_label, "pictogram": r.pictogram,
             "instruction_short": r.instruction_short, "steps": r.steps, "reinforced_note": r.reinforced_note}
            for r in z.rules]


@app.get("/bins")
def bins(db: Session = Depends(get_db)):
    return [{"id": b.id, "zone_id": b.zone_id, "name": b.name, "lat": b.lat, "lng": b.lng, "status": b.status,
             "fill_level": b.fill_level, "accepted_categories": b.accepted_categories} for b in db.query(Bin).all()]


def _dataset_records() -> list[dict]:
    manifest = DATASET_ROOT / DATASET_MANIFEST
    if not manifest.exists():
        return []
    records = []
    with manifest.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise HTTPException(500, f"Manifeste de collecte invalide à la ligne {line_number}") from exc
            if (
                not isinstance(record, dict)
                or record.get("category") not in CATEGORIES
                or not isinstance(record.get("image_id"), str)
                or not re.fullmatch(r"[0-9a-f]{32}", record["image_id"])
                or not isinstance(record.get("sha256"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["sha256"])
            ):
                raise HTTPException(500, f"Enregistrement de collecte invalide à la ligne {line_number}")
            records.append(record)
    return records


def _dataset_counts(records: list[dict]) -> dict[str, int]:
    counts = {code: 0 for code in CATEGORIES}
    for record in records:
        image_path = DATASET_ROOT / record["category"] / f'{record["image_id"]}.jpg'
        if image_path.is_file():
            counts[record["category"]] += 1
    return counts


@app.get("/dataset/stats")
def dataset_stats():
    with dataset_lock:
        records = _dataset_records()
        counts = _dataset_counts(records)
    return {
        "total": sum(counts.values()),
        "categories": [
            {"code": code, "label": label, "count": counts[code]}
            for code, (label, _) in CATEGORIES.items()
        ],
    }


@app.post("/dataset/images", status_code=201)
async def collect_dataset_image(
    category: str = Form(...),
    usage_confirmed: bool = Form(False),
    privacy_confirmed: bool = Form(False),
    image: UploadFile = File(...),
):
    if category not in CATEGORIES:
        raise HTTPException(422, "Catégorie de collecte inconnue")
    if not usage_confirmed or not privacy_confirmed:
        raise HTTPException(400, "Confirmez les droits d'utilisation et l'absence de données personnelles")

    content = await image.read(MAX_DATASET_UPLOAD_BYTES + 1)
    if not content:
        raise HTTPException(400, "Image vide")
    if len(content) > MAX_DATASET_UPLOAD_BYTES:
        raise HTTPException(413, "Image trop volumineuse (maximum 8 Mo)")

    try:
        with Image.open(BytesIO(content)) as source:
            if source.format not in ("JPEG", "PNG", "WEBP"):
                raise HTTPException(415, "Formats acceptés : JPEG, PNG ou WEBP")
            if source.width * source.height > MAX_DATASET_IMAGE_PIXELS:
                raise HTTPException(413, "Dimensions d'image trop grandes")
            source.load()
            clean_image = ImageOps.exif_transpose(source).convert("RGB")
            clean_image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            clean_image.info.clear()
            output = BytesIO()
            clean_image.save(output, format="JPEG", quality=90, optimize=True)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Fichier image illisible") from exc

    sanitized_image = output.getvalue()
    digest = sha256(sanitized_image).hexdigest()
    with dataset_lock:
        records = _dataset_records()
        existing = next((record for record in records if record["sha256"] == digest), None)
        if existing:
            if existing["category"] != category:
                raise HTTPException(409, "Cette image existe déjà avec une autre catégorie")
            return {
                "duplicate": True,
                "image_id": existing["image_id"],
                "category": category,
                "total": sum(_dataset_counts(records).values()),
            }

        image_id = uuid.uuid4().hex
        image_dir = DATASET_ROOT / category
        image_dir.mkdir(parents=True, exist_ok=True)
        image_path = image_dir / f"{image_id}.jpg"
        image_path.write_bytes(sanitized_image)
        record = {
            "image_id": image_id,
            "category": category,
            "sha256": digest,
            "collected_at": now().isoformat(),
            "usage_confirmed": True,
            "privacy_confirmed": True,
        }
        try:
            with (DATASET_ROOT / DATASET_MANIFEST).open("a", encoding="utf-8") as manifest:
                manifest.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            image_path.unlink(missing_ok=True)
            raise

        counts = _dataset_counts([*records, record])
    return {
        "duplicate": False,
        "image_id": image_id,
        "category": category,
        "total": sum(counts.values()),
    }


@app.patch("/bins/{bin_id}")
def update_bin(bin_id: int, status: str, fill_level: Optional[int] = None, db: Session = Depends(get_db),
               _: str = Depends(require_staff)):
    b = db.get(Bin, bin_id)
    if not b:
        raise HTTPException(404, "Bac inconnu")
    if status not in ("disponible", "plein", "hors_service"):
        raise HTTPException(422, "status invalide")
    b.status, b.updated_at = status, now()
    if fill_level is not None:
        b.fill_level = fill_level
    db.commit()
    return {"id": b.id, "status": b.status, "fill_level": b.fill_level}


# ---------------------------------------------------------------- contexte & IA
@app.get("/context/environment")
def context_environment(lat: float, lng: float, category: Optional[str] = None,
                        radius_m: float = 50, db: Session = Depends(get_db)):
    """Partie « Environnement » du modèle de contexte pour une position GPS."""
    return environment(db, lat, lng, category, radius_m)


@app.post("/classify")
async def classify(image: Optional[UploadFile] = File(None), text: str = Form(""),
                   force_confidence: Optional[float] = Form(None), volume_hint: Optional[str] = Form(None)):
    """Classification IA (TFLite si dispo, sinon heuristique). `force_confidence` = simulateur."""
    data = await image.read() if image else None
    return classify_waste(data, text, image.filename if image else "", force_confidence, volume_hint)


# ---------------------------------------------------------------- tickets
def create_ticket(db: Session, p: TicketCreate) -> tuple[Ticket, bool]:
    """Crée un ticket (idempotent sur client_uuid). Retourne (ticket, doublon?)."""
    if p.client_uuid:
        existing = db.query(Ticket).filter_by(client_uuid=p.client_uuid).first()
        if existing:
            return existing, True

    img_bytes, img_name = None, None
    if p.image_b64:
        try:
            img_bytes = base64.b64decode(p.image_b64)
            img_name = f"{uuid.uuid4().hex}.jpg"
            (UPLOADS / img_name).write_bytes(img_bytes)
        except Exception:
            raise HTTPException(422, "image_b64 invalide")

    # 1) IA si l'app n'a pas déjà fourni (et fait valider) la catégorie
    ai = None
    if not p.category:
        ai = classify_waste(img_bytes, p.description, volume_hint=p.volume_hint)
    category = p.category or ai["category"]
    if category not in CATEGORIES:
        raise HTTPException(422, f"catégorie inconnue : {category}")
    confidence = p.confidence if p.confidence is not None else (ai["confidence"] if ai else 1.0)
    second = p.second_category or (ai["top2"][1]["category"] if ai else None)
    sev_score = p.severity_score if p.severity_score is not None else (ai["severity"]["score"] if ai else 0.4)
    sev_level = p.severity_level or (ai["severity"]["level"] if ai else "moyenne")

    # 2) contexte environnemental
    loc = locate_zone(db, p.lat, p.lng)
    zone: Zone = loc["zone"]
    clusters = compute_clusters(db)
    hs = point_hotspot(db, p.lat, p.lng, zone, clusters)
    in_hotspot = hs["is_hotspot"] if p.force_hotspot is None else p.force_hotspot
    bn = bins_nearby(db, p.lat, p.lng, category, 50)
    no_bin = bn["availability"] == "absent"
    bin_full = bn["availability"] == "plein"
    nearby_open = db.query(Ticket).filter(Ticket.status != "resolu").all()
    from .services.geo import haversine_m
    nearby_open = sum(1 for o in nearby_open if haversine_m(p.lat, p.lng, o.lat, o.lng) <= 150)

    # 3) priorité (boostée automatiquement en hotspot)
    pr = compute_priority(sev_score, category, no_bin, bin_full, in_hotspot, nearby_open)

    created = p.created_at_client or now()
    t = Ticket(client_uuid=p.client_uuid, user_id=p.user_id, zone_id=zone.id, category=category, second_category=second,
               category_confidence=confidence, user_validated=p.user_validated, severity_score=sev_score,
               severity_level=sev_level, lat=p.lat, lng=p.lng, description=p.description, image_path=img_name,
               status="signale", no_bin=no_bin, in_hotspot=in_hotspot, priority_score=pr["score"],
               priority_label=pr["label"], priority_breakdown=pr["breakdown"], created_offline=p.created_offline,
               source=p.source, created_at=created, updated_at=now())
    db.add(t)
    db.flush()
    db.add(TicketEvent(ticket_id=t.id, from_status=None, to_status="signale", actor=p.user_id or "anonyme",
                       note="Synchronisé depuis la file hors ligne" if p.created_offline else "Création"))
    u = db.get(User, p.user_id) if p.user_id else None
    if u:
        u.reports_count += 1
    db.commit()
    db.refresh(t)
    return t, False


@app.post("/tickets", status_code=201)
def post_ticket(p: TicketCreate, db: Session = Depends(get_db)):
    t, dup = create_ticket(db, p)
    return {"duplicate": dup, **ticket_json(t, db)}


@app.post("/tickets/sync")
def sync_tickets(req: SyncRequest, db: Session = Depends(get_db)):
    """Synchronisation de la file hors ligne : idempotente grâce à client_uuid."""
    results = []
    for item in req.items:
        item.created_offline = True
        try:
            t, dup = create_ticket(db, item)
            results.append({"client_uuid": item.client_uuid, "ok": True, "duplicate": dup, "ticket_id": t.id,
                            "priority": t.priority_score})
        except HTTPException as e:
            results.append({"client_uuid": item.client_uuid, "ok": False, "error": e.detail})
    return {"synced": sum(1 for r in results if r["ok"]), "results": results}


@app.get("/tickets")
def list_tickets(status: Optional[str] = None, category: Optional[str] = None, zone_id: Optional[int] = None,
                 priority: Optional[str] = None, hotspot_only: bool = False, days: Optional[int] = None,
                 user_id: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Ticket)
    if status:
        q = q.filter(Ticket.status == status)
    if category:
        q = q.filter(Ticket.category == category)
    if zone_id:
        q = q.filter(Ticket.zone_id == zone_id)
    if priority:
        q = q.filter(Ticket.priority_label == priority)
    if hotspot_only:
        q = q.filter(Ticket.in_hotspot.is_(True))
    if days:
        q = q.filter(Ticket.created_at >= now() - timedelta(days=days))
    if user_id:
        q = q.filter(Ticket.user_id == user_id)
    return [ticket_json(t, db) for t in q.order_by(Ticket.priority_score.desc()).all()]


@app.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Ticket introuvable")
    return ticket_json(t, db, with_events=True)


@app.patch("/tickets/{ticket_id}/status")
def update_status(ticket_id: int, body: StatusUpdate, db: Session = Depends(get_db),
                  role: str = Depends(require_staff), x_user_id: str = Header("u-agent-1")):
    """Workflow strictement séquentiel : signale -> en_traitement -> resolu."""
    t = db.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Ticket introuvable")
    if body.status not in STATUSES:
        raise HTTPException(422, f"status ∈ {STATUSES}")
    if STATUSES.index(body.status) != STATUSES.index(t.status) + 1:
        raise HTTPException(409, f"Transition invalide : {t.status} -> {body.status}")
    old, t.status, t.updated_at = t.status, body.status, now()
    if body.status == "en_traitement":
        t.treatment_started_at = now()
    if body.status == "resolu":
        t.resolved_at = now()
        t.treatment_started_at = t.treatment_started_at or now()
    db.add(TicketEvent(ticket_id=t.id, from_status=old, to_status=body.status, actor=x_user_id, note=body.note))
    db.commit()
    return ticket_json(t, db, with_events=True)


# ---------------------------------------------------------------- stats / hotspots
@app.get("/stats/hotspots")
def hotspots(db: Session = Depends(get_db), radius_m: float = 150, min_tickets: int = 3, days: int = 30):
    return {"clusters": compute_clusters(db, radius_m, min_tickets, days),
            "hotspot_zones": [{"id": z.id, "name": z.name, "reason": z.hotspot_reason}
                              for z in db.query(Zone).filter_by(is_hotspot=True).all()]}


@app.get("/stats/kpis")
def kpis(db: Session = Depends(get_db), days: int = 14):
    ts = db.query(Ticket).all()
    total = len(ts)
    by_status = {s: sum(1 for t in ts if t.status == s) for s in STATUSES}
    resolved = [t for t in ts if t.resolved_at]
    avg_h = round(sum((t.resolved_at - t.created_at).total_seconds() for t in resolved) / len(resolved) / 3600, 1) if resolved else None
    evolution = []
    for i in range(days - 1, -1, -1):
        d = (now() - timedelta(days=i)).date()
        evolution.append({"date": d.isoformat(),
                          "created": sum(1 for t in ts if t.created_at.date() == d),
                          "resolved": sum(1 for t in ts if t.resolved_at and t.resolved_at.date() == d)})
    by_cat, by_zone = {}, {}
    for t in ts:
        by_cat[t.category] = by_cat.get(t.category, 0) + 1
        z = db.get(Zone, t.zone_id).name if t.zone_id else "?"
        by_zone[z] = by_zone.get(z, 0) + 1
    return {"total": total, "by_status": by_status,
            "resolution_rate_pct": round(100 * len(resolved) / total, 1) if total else 0,
            "avg_resolution_hours": avg_h,
            "critical_open": sum(1 for t in ts if t.priority_label == "critique" and t.status != "resolu"),
            "hotspot_clusters": len(compute_clusters(db)),
            "evolution": evolution, "by_category": by_cat, "by_zone": by_zone}

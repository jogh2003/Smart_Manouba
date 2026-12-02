"""
Données de démonstration pour Manouba (coordonnées approximatives, à vérifier sur le terrain).
Les règles sont illustratives et à valider avec la commune / l'éco-organisme.
Lancer : python -m app.seed
"""
import random
import sys
from datetime import timedelta

from .database import Base, SessionLocal, engine, now
from .models import Bin, LocalRule, Ticket, TicketEvent, User, Zone
from .services.priority import compute_priority

ZONES = [
    # code, nom, lat, lng, rayon, hotspot, raison
    ("manouba-centre", "Manouba Centre", 36.8089, 10.0972, 1300, False, None),
    ("denden", "Den Den", 36.8160, 10.1080, 1200, False, None),
    ("campus", "Campus universitaire de la Manouba", 36.8190, 10.0620, 1000, False, None),
    ("douar-hicher", "Douar Hicher", 36.8180, 10.0850, 1300, True, "Dépôts sauvages récurrents (zone sensible)"),
    ("oued-ellil", "Oued Ellil", 36.8270, 10.0440, 1500, True, "Décharge anarchique près de l'oued"),
    ("mornaguia", "Mornaguia", 36.7830, 10.0100, 1800, False, None),
]
ALL = ["plastique", "papier_carton", "verre", "metal", "organique", "textile", "dangereux",
       "electronique", "encombrants", "gravats", "tout_venant"]

# catégorie -> (bac, pictogramme, consigne courte, étapes détaillées)
RULES = {
    "plastique": ("Bac recyclables (plastique)", "🧴", "Vider, aplatir, bac recyclables.",
                  ["Vider le contenu", "Écraser la bouteille et revisser le bouchon", "Déposer au bac recyclables"]),
    "papier_carton": ("Bac recyclables (papier/carton)", "📦", "Carton plié et sec, bac recyclables.",
                      ["Retirer scotch et films", "Plier le carton", "Déposer au bac recyclables, au sec"]),
    "verre": ("Conteneur verre", "🍾", "Verre sans bouchon, conteneur verre.",
              ["Retirer bouchon/couvercle", "Ne pas casser", "Déposer au conteneur verre"]),
    "metal": ("Bac recyclables (métal)", "🥫", "Canettes et conserves rincées, recyclables.",
              ["Vider et rincer", "Ne pas écraser les boîtes de conserve coupantes", "Déposer au bac recyclables"]),
    "organique": ("Bac organique / compost", "🍎", "Restes alimentaires, bac organique.",
                  ["Retirer les emballages", "Mettre dans un sac biodégradable", "Déposer au bac organique"]),
    "textile": ("Collecte textile", "👕", "Vêtements propres, point de collecte textile.",
                ["Laver si possible", "Mettre en sac fermé", "Déposer au point textile ou donner"]),
    "dangereux": ("Point de collecte spécial", "☣️", "Ne JAMAIS jeter au bac : point spécial.",
                  ["Ne pas mélanger les produits", "Garder dans son contenant d'origine", "Apporter à un point de collecte spécial"]),
    "electronique": ("Collecte DEEE", "🔌", "Apporter au point DEEE, pas au bac.",
                     ["Débrancher et retirer les piles", "Ne pas démonter", "Apporter à la collecte DEEE"]),
    "encombrants": ("Collecte encombrants (sur rendez-vous)", "🛋️", "Sortir uniquement les jours de collecte.",
                    ["Contacter le service municipal", "Sortir le jour convenu", "Ne pas déposer sur le trottoir avant"]),
    "gravats": ("Dépôt gravats autorisé", "🧱", "Gravats : site autorisé uniquement.",
                ["Séparer des autres déchets", "Prévoir un transport adapté", "Déposer au site autorisé"]),
    "tout_venant": ("Bac tout-venant", "🗑️", "Sac fermé, bac tout-venant.",
                    ["Fermer le sac", "Ne pas surcharger", "Déposer au bac tout-venant"]),
}

# (zone, nom, dlat, dlng, catégories, statut, remplissage) décalages en degrés (~1e-4 ≈ 11 m)
BINS = [
    ("manouba-centre", "Bac Place de la Mairie", 0.0001, 0.0002, ["tout_venant", "organique"], "disponible", 35),
    ("manouba-centre", "Bac recyclables Avenue Bourguiba", 0.0003, -0.0002, ["plastique", "papier_carton", "metal"], "plein", 96),
    ("manouba-centre", "Conteneur verre Marché", -0.0008, 0.0006, ["verre"], "disponible", 20),
    ("denden", "Bac tout-venant Den Den", 0.0002, 0.0001, ["tout_venant", "organique"], "disponible", 55),
    ("denden", "Bac recyclables Gare", 0.0012, 0.0010, ["plastique", "papier_carton", "metal", "verre"], "disponible", 40),
    ("campus", "Bac recyclables Campus (entrée)", 0.0001, 0.0001, ["plastique", "papier_carton", "metal"], "disponible", 30),
    ("campus", "Bac tout-venant Campus", -0.0002, 0.0003, ["tout_venant", "organique"], "plein", 92),
    ("douar-hicher", "Bac tout-venant Douar Hicher", 0.0030, 0.0020, ["tout_venant"], "plein", 100),
    ("douar-hicher", "Bac recyclables Douar Hicher", -0.0035, -0.0010, ["plastique", "papier_carton"], "disponible", 45),
    ("oued-ellil", "Bac tout-venant Oued Ellil", 0.0040, 0.0030, ["tout_venant", "organique"], "hors_service", 0),
    ("mornaguia", "Bac Mornaguia centre", 0.0002, 0.0002, ["tout_venant", "organique", "plastique"], "disponible", 60),
    ("manouba-centre", "Point DEEE & piles (mairie)", 0.0005, 0.0004, ["electronique", "dangereux"], "disponible", 10),
]

USERS = [
    ("u-citoyen-1", "Citoyen Débutant", "citoyen", "debutant", 2),
    ("u-citoyen-2", "Citoyen Expert", "citoyen", "expert", 40),
    ("u-agent-1", "Agent de collecte", "agent_collecte", "intermediaire", 0),
    ("u-admin-1", "Admin municipal", "admin_municipal", "expert", 0),
]

# (zone, dlat, dlng, catégorie, description, gravité)
DEMO_TICKETS = [
    ("douar-hicher", 0.0, 0.0, "tout_venant", "Dépôt anarchique, tas énorme et odeur", 0.85),
    ("douar-hicher", 0.0003, 0.0002, "encombrants", "Matelas et meubles abandonnés sur la route", 0.7),
    ("douar-hicher", -0.0002, 0.0004, "gravats", "Gravats de chantier, dépôt sauvage", 0.75),
    ("douar-hicher", 0.0004, -0.0003, "tout_venant", "Bac plein débordement, rats", 0.6),
    ("douar-hicher", 0.0001, 0.0005, "plastique", "Bouteilles et sachets accumulation", 0.45),
    ("oued-ellil", 0.0, 0.0, "tout_venant", "Décharge anarchique près de l'oued, feu", 0.95),
    ("oued-ellil", 0.0004, 0.0002, "dangereux", "Bidons d'huile et peinture, toxique", 0.9),
    ("oued-ellil", -0.0003, 0.0003, "gravats", "Dépôt de gravats dans l'oued", 0.7),
    ("manouba-centre", 0.0003, -0.0002, "plastique", "Bac recyclables plein", 0.4),
    ("manouba-centre", 0.0020, 0.0015, "organique", "Déchets de marché au sol", 0.5),
    ("denden", 0.0010, -0.0010, "papier_carton", "Cartons empilés devant commerce", 0.3),
    ("campus", 0.0002, -0.0002, "tout_venant", "Bac du campus plein", 0.4),
    ("mornaguia", 0.0050, 0.0040, "electronique", "Ancien frigo et télé abandonnés", 0.55),
    ("mornaguia", -0.0030, 0.0020, "textile", "Sacs de vêtements déposés au sol", 0.2),
]

DEMO_USERS = [
    ("u-demo-01", "Profil démo 01", "debutant", 3),
    ("u-demo-02", "Profil démo 02", "intermediaire", 14),
    ("u-demo-03", "Profil démo 03", "expert", 36),
    ("u-demo-04", "Profil démo 04", "debutant", 7),
]

DEMO_BINS = [
    ("manouba-centre", "Démo · Recyclables mairie", 0.0007, 0.0005,
     ["plastique", "papier_carton", "metal"], "disponible", 28),
    ("manouba-centre", "Démo · Bac organique marché", -0.0005, 0.0008,
     ["organique"], "plein", 91),
    ("denden", "Démo · Verre avenue principale", -0.0004, 0.0005,
     ["verre"], "disponible", 22),
    ("denden", "Démo · Point textile Den Den", 0.0005, -0.0006,
     ["textile"], "disponible", 40),
    ("campus", "Démo · Recyclables campus nord", 0.0006, -0.0003,
     ["plastique", "papier_carton", "metal"], "disponible", 35),
    ("campus", "Démo · Point DEEE campus", -0.0006, 0.0005,
     ["electronique", "dangereux"], "hors_service", 0),
    ("douar-hicher", "Démo · Bac tout-venant secteur est", 0.0005, -0.0004,
     ["tout_venant"], "plein", 98),
    ("douar-hicher", "Démo · Recyclables secteur ouest", -0.0005, 0.0006,
     ["plastique", "papier_carton", "metal"], "disponible", 48),
    ("oued-ellil", "Démo · Point gravats autorisé", 0.0007, 0.0003,
     ["gravats"], "disponible", 32),
    ("oued-ellil", "Démo · Bac organique oued", -0.0006, -0.0004,
     ["organique"], "hors_service", 0),
    ("mornaguia", "Démo · Collecte encombrants", 0.0005, 0.0004,
     ["encombrants", "tout_venant"], "disponible", 15),
    ("mornaguia", "Démo · Recyclables centre", -0.0004, -0.0005,
     ["plastique", "papier_carton", "verre", "metal"], "plein", 87),
]

DEMO_DESCRIPTIONS = {
    "plastique": "Bouteilles et emballages déposés près du point de collecte",
    "papier_carton": "Cartons de démonstration à plier avant le recyclage",
    "verre": "Quelques bouteilles en verre à apporter au conteneur",
    "metal": "Canettes et boîtes métalliques à trier",
    "organique": "Restes alimentaires signalés près du marché",
    "textile": "Sac de vêtements à orienter vers la collecte textile",
    "dangereux": "Petit contenant de peinture à déposer au point spécial",
    "electronique": "Appareil électronique hors d'usage à collecter séparément",
    "encombrants": "Meuble volumineux à programmer pour la collecte",
    "gravats": "Petit dépôt de gravats à orienter vers un site autorisé",
    "tout_venant": "Sac de déchets ménagers à déposer dans un bac adapté",
}

DEMO_STATUSES = ("signale", "en_traitement", "resolu", "signale", "resolu", "en_traitement")


def _seed_demo_data(db):
    zones = {z.code: z for z in db.query(Zone).all()}
    if not zones:
        return

    users = [
        User(id=user_id, display_name=name, role="citoyen", expertise=expertise, sorts_count=sorts)
        for user_id, name, expertise, sorts in DEMO_USERS
    ]
    existing_users = {row[0] for row in db.query(User.id).all()}
    db.add_all([user for user in users if user.id not in existing_users])
    db.flush()

    existing_bins = {row[0] for row in db.query(Bin.name).all()}
    for code, name, dlat, dlng, categories, status, fill in DEMO_BINS:
        if name in existing_bins or code not in zones:
            continue
        zone = zones[code]
        db.add(Bin(zone_id=zone.id, name=name, lat=zone.center_lat + dlat, lng=zone.center_lng + dlng,
                   accepted_categories=categories, status=status, fill_level=fill))

    db.flush()
    existing_tickets = {
        row[0] for row in db.query(Ticket.client_uuid)
        .filter(Ticket.client_uuid.like("seed-demo-%")).all()
    }
    citizen_ids = ["u-citoyen-1", "u-citoyen-2", *(user[0] for user in DEMO_USERS)]
    created_now = now()

    for i in range(36):
        client_uuid = f"seed-demo-{i + 1:03d}"
        if client_uuid in existing_tickets:
            continue

        zone = zones[ZONES[i % len(ZONES)][0]]
        category = ALL[(i * 3) % len(ALL)]
        lat_offset = ((i % 5) - 2) * 0.00018
        lng_offset = (((i // 5) % 5) - 2) * 0.00017
        severity = round(0.2 + ((i * 17) % 76) / 100, 2)
        created = created_now - timedelta(days=(i % 14) + 1, hours=(i * 7) % 24)
        status = DEMO_STATUSES[i % len(DEMO_STATUSES)]
        no_bin = i % 5 == 0
        bin_full = i % 4 == 0
        priority = compute_priority(severity, category, no_bin, bin_full, zone.is_hotspot, i % 5)

        ticket = Ticket(
            client_uuid=client_uuid,
            user_id=citizen_ids[i % len(citizen_ids)],
            zone_id=zone.id,
            category=category,
            category_confidence=round(0.66 + (i % 30) / 100, 2),
            user_validated=i % 3 != 0,
            severity_score=severity,
            severity_level="elevee" if severity >= 0.65 else "moyenne" if severity >= 0.35 else "faible",
            lat=zone.center_lat + lat_offset,
            lng=zone.center_lng + lng_offset,
            description=f"[Démo] {DEMO_DESCRIPTIONS[category]} — {zone.name}",
            status=status,
            no_bin=no_bin,
            in_hotspot=zone.is_hotspot,
            priority_score=priority["score"],
            priority_label=priority["label"],
            priority_breakdown=priority["breakdown"],
            created_offline=i % 7 == 0,
            source="seed-demo",
            created_at=created,
            updated_at=created,
        )

        db.add(ticket)
        db.flush()
        db.add(TicketEvent(ticket_id=ticket.id, from_status=None, to_status="signale",
                           actor="seed-demo", note="Signalement fictif de démonstration", at=created))

        if status in ("en_traitement", "resolu"):
            started = created + timedelta(hours=2 + i % 5)
            ticket.treatment_started_at = started
            db.add(TicketEvent(ticket_id=ticket.id, from_status="signale", to_status="en_traitement",
                               actor="u-agent-1", note="Prise en charge de démonstration", at=started))

        if status == "resolu":
            resolved = ticket.treatment_started_at + timedelta(hours=6 + i % 9)
            ticket.resolved_at = resolved
            ticket.updated_at = resolved
            db.add(TicketEvent(ticket_id=ticket.id, from_status="en_traitement", to_status="resolu",
                               actor="u-agent-1", note="Résolution fictive de démonstration", at=resolved))
        elif status == "en_traitement":
            ticket.updated_at = ticket.treatment_started_at

    for user_id in citizen_ids:
        user = db.get(User, user_id)
        if user:
            reports = db.query(Ticket).filter_by(user_id=user_id).count()
            user.reports_count = max(user.reports_count, reports)


def seed(reset: bool = False):
    if reset:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        if db.query(Zone).count():
            _seed_demo_data(db)
            db.commit()
            return
        zmap = {}
        for code, name, lat, lng, rad, hot, why in ZONES:
            z = Zone(code=code, name=name, center_lat=lat, center_lng=lng, radius_m=rad, is_hotspot=hot, hotspot_reason=why)
            db.add(z)
            db.flush()
            zmap[code] = z
            for cat in ALL:
                bin_label, pic, short, steps = RULES[cat]
                note = ("Zone sensible : ne rien laisser au sol, signalez tout dépôt." if hot else None)
                if zmap[code].code == "oued-ellil":
                    note = "Zone sensible (oued) : aucun dépôt toléré, signalez immédiatement."
                db.add(LocalRule(zone_id=z.id, category=cat, bin_label=bin_label, pictogram=pic,
                                 instruction_short=short, steps=steps, reinforced_note=note))
        for code, name, dlat, dlng, cats, status, fill in BINS:
            z = zmap[code]
            db.add(Bin(zone_id=z.id, name=name, lat=z.center_lat + dlat, lng=z.center_lng + dlng,
                       accepted_categories=cats, status=status, fill_level=fill))
        for uid, nm, role, exp, sc in USERS:
            db.add(User(id=uid, display_name=nm, role=role, expertise=exp, sorts_count=sc))
        db.flush()

        rnd = random.Random(42)
        statuses = ["signale", "signale", "en_traitement", "resolu", "signale"]
        for i, (zc, dlat, dlng, cat, desc, sev) in enumerate(DEMO_TICKETS):
            z = zmap[zc]
            lat, lng = z.center_lat + dlat, z.center_lng + dlng
            pr = compute_priority(sev, cat, no_bin=sev > 0.6, bin_full=sev > 0.35, in_hotspot=z.is_hotspot, nearby_open=2)
            created = now() - timedelta(days=rnd.randint(1, 20), hours=rnd.randint(0, 23))
            st = statuses[i % len(statuses)]
            t = Ticket(client_uuid=f"seed-{i}", user_id="u-citoyen-1", zone_id=z.id, category=cat, category_confidence=0.88,
                       severity_score=sev, severity_level="elevee" if sev >= 0.65 else "moyenne" if sev >= 0.35 else "faible",
                       lat=lat, lng=lng, description=desc, status=st, no_bin=sev > 0.6, in_hotspot=z.is_hotspot,
                       priority_score=pr["score"], priority_label=pr["label"], priority_breakdown=pr["breakdown"],
                       created_at=created, updated_at=created, source="seed")
            if st in ("en_traitement", "resolu"):
                t.treatment_started_at = created + timedelta(hours=rnd.randint(2, 20))
                t.updated_at = t.treatment_started_at
            if st == "resolu":
                t.resolved_at = t.treatment_started_at + timedelta(hours=rnd.randint(4, 48))
                t.updated_at = t.resolved_at
            db.add(t)
            db.flush()
            db.add(TicketEvent(ticket_id=t.id, from_status=None, to_status="signale", actor="seed", at=created))
        _seed_demo_data(db)
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    seed(reset="--reset" in sys.argv)
    print("Base enrichie sans suppression (données de démonstration marquées Démo).")

"""Modèle de données : zones, règles locales, bacs, utilisateurs, tickets, historique."""
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base, now


class Zone(Base):
    """Quartier / zone de Manouba. `is_hotspot` = hotspot récurrent identifié (historique municipal)."""
    __tablename__ = "zones"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    center_lat: Mapped[float]
    center_lng: Mapped[float]
    radius_m: Mapped[int] = mapped_column(default=1200)
    is_hotspot: Mapped[bool] = mapped_column(default=False)
    hotspot_reason: Mapped[Optional[str]] = mapped_column(String(200))
    rules: Mapped[list["LocalRule"]] = relationship(back_populates="zone")


class LocalRule(Base):
    """Règle de tri locale : catégorie de déchet -> bac + consigne (par zone)."""
    __tablename__ = "local_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"))
    category: Mapped[str] = mapped_column(String(30))
    bin_label: Mapped[str] = mapped_column(String(80))
    pictogram: Mapped[str] = mapped_column(String(10), default="♻️")
    instruction_short: Mapped[str] = mapped_column(String(160))       # vue expert / mode synthétique
    steps: Mapped[list] = mapped_column(JSON, default=list)           # vue débutant (étapes)
    reinforced_note: Mapped[Optional[str]] = mapped_column(String(240))  # consigne renforcée (hotspot)
    zone: Mapped[Zone] = relationship(back_populates="rules")


class Bin(Base):
    """Équipement : bac / point de collecte. status: disponible | plein | hors_service."""
    __tablename__ = "bins"
    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"))
    name: Mapped[str] = mapped_column(String(100))
    lat: Mapped[float]
    lng: Mapped[float]
    accepted_categories: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="disponible")
    fill_level: Mapped[int] = mapped_column(default=0)   # 0..100
    updated_at: Mapped[datetime] = mapped_column(default=now)


class User(Base):
    """Profil de démo. role: citoyen | agent_collecte | admin_municipal."""
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(30), default="citoyen")
    expertise: Mapped[str] = mapped_column(String(20), default="debutant")  # debutant|intermediaire|expert
    sorts_count: Mapped[int] = mapped_column(default=0)                     # historique (sert à la promotion d'expertise)
    reports_count: Mapped[int] = mapped_column(default=0)


class Ticket(Base):
    """Signalement citoyen. status: signale -> en_traitement -> resolu."""
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(primary_key=True)
    client_uuid: Mapped[Optional[str]] = mapped_column(String(64), unique=True)  # idempotence (sync hors ligne)
    user_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    zone_id: Mapped[Optional[int]] = mapped_column(ForeignKey("zones.id"))
    category: Mapped[str] = mapped_column(String(30))
    second_category: Mapped[Optional[str]] = mapped_column(String(30))
    category_confidence: Mapped[float] = mapped_column(default=1.0)
    user_validated: Mapped[bool] = mapped_column(default=False)
    severity_score: Mapped[float] = mapped_column(default=0.3)
    severity_level: Mapped[str] = mapped_column(String(10), default="moyenne")
    lat: Mapped[float]
    lng: Mapped[float]
    description: Mapped[str] = mapped_column(Text, default="")
    image_path: Mapped[Optional[str]] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="signale")
    no_bin: Mapped[bool] = mapped_column(default=False)
    in_hotspot: Mapped[bool] = mapped_column(default=False)
    priority_score: Mapped[float] = mapped_column(default=0.0)
    priority_label: Mapped[str] = mapped_column(String(10), default="faible")
    priority_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    created_offline: Mapped[bool] = mapped_column(default=False)
    source: Mapped[str] = mapped_column(String(20), default="mobile")
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now)
    treatment_started_at: Mapped[Optional[datetime]]
    resolved_at: Mapped[Optional[datetime]]
    events: Mapped[list["TicketEvent"]] = relationship(back_populates="ticket", order_by="TicketEvent.id")


class TicketEvent(Base):
    """Historique de statut (traçabilité du cycle de vie)."""
    __tablename__ = "ticket_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"))
    from_status: Mapped[Optional[str]] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    actor: Mapped[str] = mapped_column(String(60), default="system")
    note: Mapped[Optional[str]] = mapped_column(String(300))
    at: Mapped[datetime] = mapped_column(default=now)
    ticket: Mapped[Ticket] = relationship(back_populates="events")

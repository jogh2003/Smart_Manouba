"""Schémas Pydantic (entrées API)."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

STATUSES = ["signale", "en_traitement", "resolu"]
STATUS_LABELS = {"signale": "signalé", "en_traitement": "en traitement", "resolu": "résolu"}


class TicketCreate(BaseModel):
    client_uuid: Optional[str] = Field(None, description="UUID généré par le mobile (idempotence / file hors ligne)")
    user_id: Optional[str] = "u-citoyen-1"
    lat: float
    lng: float
    description: str = ""
    image_b64: Optional[str] = Field(None, description="Photo JPEG/PNG encodée en base64 (sans préfixe data:)")
    # Si fournis par l'app (après validation utilisateur, règle ECA 4), l'IA n'est pas rappelée :
    category: Optional[str] = None
    second_category: Optional[str] = None
    confidence: Optional[float] = None
    user_validated: bool = False
    severity_level: Optional[str] = None
    severity_score: Optional[float] = None
    volume_hint: Optional[str] = None
    force_hotspot: Optional[bool] = Field(None, description="Simulation : force le contexte hotspot")
    created_at_client: Optional[datetime] = Field(None, description="Date de création côté mobile (si hors ligne)")
    created_offline: bool = False
    source: str = "mobile"


class SyncRequest(BaseModel):
    items: List[TicketCreate]


class StatusUpdate(BaseModel):
    status: str
    note: Optional[str] = None

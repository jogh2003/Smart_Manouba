"""
Score de priorité (0..100), transparent et explicable :
  40 % gravité (IA) + 20 % danger de la catégorie + 15 % absence/saturation de bac
  + 15 % zone hotspot + 10 % récurrence (tickets ouverts voisins).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "ai-service"))
from ai_service.labels import CATEGORIES  # noqa: E402


def compute_priority(severity: float, category: str, no_bin: bool, bin_full: bool,
                     in_hotspot: bool, nearby_open: int) -> dict:
    hazard = CATEGORIES.get(category, ("", 0.3))[1]
    bin_factor = 1.0 if no_bin else (0.6 if bin_full else 0.0)
    parts = {
        "gravite": 0.40 * severity,
        "danger_categorie": 0.20 * hazard,
        "bac": 0.15 * bin_factor,
        "hotspot": 0.15 if in_hotspot else 0.0,
        "recurrence": 0.10 * min(nearby_open / 5, 1.0),
    }
    score = round(100 * sum(parts.values()), 1)
    label = "critique" if score >= 70 else "haute" if score >= 50 else "moyenne" if score >= 30 else "faible"
    return {"score": score, "label": label, "breakdown": {k: round(v * 100, 1) for k, v in parts.items()},
            "hotspot_boost": in_hotspot}

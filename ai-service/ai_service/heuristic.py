"""
Moteur heuristique / mock intelligent : 100 % hors ligne, déterministe.
Combine (1) mots-clés du texte/nom de fichier et (2) statistiques de couleur de l'image (Pillow, optionnel).
Même interface que le backend TFLite -> remplaçable sans toucher au reste du système.
"""
import hashlib
import io
import math
from typing import Optional

from .labels import CATEGORIES, CATEGORY_CODES, KEYWORDS, DUMPING_WORDS, SEVERITY_WORDS

try:
    from PIL import Image, ImageStat
except ImportError:  # Pillow facultatif
    Image = None


def _text_scores(text: str) -> dict:
    t = text.lower()
    scores = {c: 0.0 for c in CATEGORY_CODES}
    for cat, words in KEYWORDS.items():
        for w in words:
            if w in t:
                scores[cat] += 1.0
    return scores


def _image_prior(image_bytes: bytes) -> dict:
    """Prior faible issu de la couleur dominante (démo). Un vrai modèle CNN remplace cette fonction."""
    prior = {c: 0.0 for c in CATEGORY_CODES}
    if not image_bytes or Image is None:
        return prior
    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB").resize((64, 64))
    except Exception:
        return prior
    r, g, b = ImageStat.Stat(img).mean
    mx, mn = max(r, g, b), min(r, g, b)
    sat = 0 if mx == 0 else (mx - mn) / mx
    bright = (r + g + b) / 3 / 255
    if g > r and g > b:
        prior["organique"] += 0.6
    if b > r and sat > 0.2:
        prior["plastique"] += 0.6
        prior["verre"] += 0.3
    if bright > 0.7 and sat < 0.2:
        prior["papier_carton"] += 0.5
        prior["plastique"] += 0.2
    if r > b and r > g and sat > 0.25:
        prior["gravats"] += 0.4
        prior["encombrants"] += 0.3
    if bright < 0.3:
        prior["dangereux"] += 0.2
        prior["electronique"] += 0.3
        prior["tout_venant"] += 0.3
    if sat < 0.12 and 0.3 <= bright <= 0.7:
        prior["metal"] += 0.4
    return prior


def _softmax(d: dict, temp: float = 1.0) -> dict:
    m = max(d.values())
    ex = {k: math.exp((v - m) / temp) for k, v in d.items()}
    s = sum(ex.values())
    return {k: v / s for k, v in ex.items()}


def _severity(text: str, category: str, hazard: float, volume_hint: Optional[str]):
    t = text.lower()
    is_dumping = any(w in t for w in DUMPING_WORDS)
    sev_hits = sum(1 for w in SEVERITY_WORDS if w in t)
    score = 0.35 * hazard + (0.30 if is_dumping else 0.0) + min(sev_hits, 3) * 0.10
    if category in ("encombrants", "gravats"):
        score += 0.10
    score += {"petit": 0.0, "moyen": 0.10, "gros": 0.25}.get((volume_hint or "").lower(), 0.0)
    score = round(max(0.05, min(score, 1.0)), 2)
    level = "elevee" if score >= 0.65 else "moyenne" if score >= 0.35 else "faible"
    return score, level, is_dumping


def classify(image_bytes: Optional[bytes] = None, text: str = "", filename: str = "",
             force_confidence: Optional[float] = None, volume_hint: Optional[str] = None) -> dict:
    """Retourne catégorie, top-2, confiance, gravité. `force_confidence` sert au panneau de simulation."""
    full_text = f"{text} {filename}"
    ts = _text_scores(full_text)
    ip = _image_prior(image_bytes or b"")
    seed = hashlib.sha256((image_bytes or b"") + full_text.encode()).digest()
    logits = {}
    for i, c in enumerate(CATEGORY_CODES):
        noise = (seed[i] / 255.0) * 0.25          # bruit déterministe
        logits[c] = 2.5 * ts[c] + 1.0 * ip[c] + noise
    has_signal = any(v > 0 for v in ts.values()) or any(v > 0 for v in ip.values())
    probs = _softmax(logits, temp=0.55 if has_signal else 2.0)
    ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)

    if force_confidence is not None:  # démonstration contrôlée de la règle ECA 4
        fc = max(0.2, min(float(force_confidence), 0.99))
        rest = 1 - fc
        top, second = ranked[0][0], ranked[1][0]
        others = [c for c in CATEGORY_CODES if c not in (top, second)]
        probs = {top: fc, second: rest * 0.7}
        for c in others:
            probs[c] = rest * 0.3 / len(others)
        ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)

    top_cat, top_p = ranked[0]
    sev_score, sev_level, is_dumping = _severity(full_text, top_cat, CATEGORIES[top_cat][1], volume_hint)
    return {
        "engine": "heuristic",
        "category": top_cat,
        "label_fr": CATEGORIES[top_cat][0],
        "confidence": round(top_p, 3),
        "top2": [{"category": c, "label_fr": CATEGORIES[c][0], "prob": round(p, 3)} for c, p in ranked[:2]],
        "needs_user_validation": top_p < 0.70,
        "severity": {"score": sev_score, "level": sev_level},
        "is_dumping": is_dumping,
    }

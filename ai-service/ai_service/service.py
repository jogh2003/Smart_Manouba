"""Façade : choisit TFLite si dispo (AI_BACKEND=auto|tflite|heuristic), sinon heuristique."""
import os
import time
from typing import Optional

from . import heuristic, tflite_backend


def classify_waste(image_bytes: Optional[bytes] = None, text: str = "", filename: str = "",
                   force_confidence: Optional[float] = None, volume_hint: Optional[str] = None) -> dict:
    mode = os.getenv("AI_BACKEND", "auto")
    t0 = time.perf_counter()
    use_tflite = (mode in ("auto", "tflite") and image_bytes and force_confidence is None and tflite_backend.available())
    try:
        res = (tflite_backend.classify(image_bytes, text=text, volume_hint=volume_hint) if use_tflite
               else heuristic.classify(image_bytes, text, filename, force_confidence, volume_hint))
    except Exception:  # repli robuste : la démo ne doit jamais tomber
        res = heuristic.classify(image_bytes, text, filename, force_confidence, volume_hint)
    res["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    return res

"""
Backend TensorFlow Lite (MobileNet) : actif seulement si le modèle existe.
Placez `models/waste_mobilenet.tflite` (entrée 224x224x3, sortie = 11 classes dans l'ordre de CATEGORY_CODES).
"""
import io
import os
from pathlib import Path
from typing import Optional

from .labels import CATEGORIES, CATEGORY_CODES
from .heuristic import _severity

MODEL_PATH = Path(os.getenv("TFLITE_MODEL", Path(__file__).resolve().parents[1] / "models" / "waste_mobilenet.tflite"))
_interp = None


def available() -> bool:
    if not MODEL_PATH.exists():
        return False
    try:
        import numpy  # noqa: F401
        try:
            from tflite_runtime.interpreter import Interpreter  # noqa: F401
        except ImportError:
            from tensorflow.lite.python.interpreter import Interpreter  # noqa: F401
        return True
    except ImportError:
        return False


def _get():
    global _interp
    if _interp is None:
        try:
            from tflite_runtime.interpreter import Interpreter
        except ImportError:
            from tensorflow.lite.python.interpreter import Interpreter
        _interp = Interpreter(model_path=str(MODEL_PATH))
        _interp.allocate_tensors()
    return _interp


def classify(image_bytes: Optional[bytes], text: str = "", volume_hint: Optional[str] = None, **_) -> dict:
    import numpy as np
    from PIL import Image
    it = _get()
    inp, out = it.get_input_details()[0], it.get_output_details()[0]
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB").resize(
        (224, 224), Image.Resampling.BILINEAR
    )
    x = np.asarray(img, dtype=np.float32)[None] / 127.5 - 1.0   # normalisation MobileNet
    it.set_tensor(inp["index"], x)
    it.invoke()
    probs = it.get_tensor(out["index"])[0]
    ranked = sorted(zip(CATEGORY_CODES, map(float, probs)), key=lambda kv: kv[1], reverse=True)
    top, p = ranked[0]
    sc, lvl, dump = _severity(text, top, CATEGORIES[top][1], volume_hint)
    return {"engine": "tflite", "category": top, "label_fr": CATEGORIES[top][0], "confidence": round(p, 3),
            "top2": [{"category": c, "label_fr": CATEGORIES[c][0], "prob": round(q, 3)} for c, q in ranked[:2]],
            "needs_user_validation": p < 0.70, "severity": {"score": sc, "level": lvl}, "is_dumping": dump}

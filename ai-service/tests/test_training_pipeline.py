import sys
import hashlib
from io import BytesIO
import json
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

AI_SERVICE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_SERVICE_DIR))

from ai_service.labels import CATEGORY_CODES  # noqa: E402
from ai_service import tflite_backend  # noqa: E402
from train_model import load_records, split_dataset  # noqa: E402


def _records(source, count_per_category):
    offset = 1_000 if source == "synthetic" else 0
    return [
        {
            "image_id": f"{index + offset:032x}",
            "category": category,
            "source_type": source,
            "path": f"{source}/{category}/{index + offset}.jpg",
        }
        for category_index, category in enumerate(CATEGORY_CODES)
        for index in range(category_index * 100, category_index * 100 + count_per_category)
    ]


def test_synthetic_images_only_augment_training_not_validation_or_test():
    real_records = _records("real", 5)
    synthetic_records = _records("synthetic", 10)

    splits = split_dataset(real_records, synthetic_records, seed=7)

    assert all(record["source_type"] == "real" for record in splits["validation"])
    assert all(record["source_type"] == "real" for record in splits["test"])
    assert all(record["source_type"] in ("real", "synthetic") for record in splits["train"])
    assert sum(record["source_type"] == "synthetic" for record in splits["train"]) == len(CATEGORY_CODES) * 3
    assert {record["image_id"] for record in splits["train"]}.isdisjoint(
        record["image_id"] for record in splits["test"]
    )


def test_training_requires_real_examples_for_every_category():
    real_records = _records("real", 3)
    real_records = [record for record in real_records if record["category"] != CATEGORY_CODES[-1]]

    with pytest.raises(ValueError, match=CATEGORY_CODES[-1]):
        split_dataset(real_records, [], seed=42)


def test_real_manifest_requires_confirmations_and_valid_image_hash(tmp_path):
    image_path = tmp_path / "plastique" / "0123456789abcdef0123456789abcdef.jpg"
    image_path.parent.mkdir()
    Image.new("RGB", (8, 8), color="blue").save(image_path, format="JPEG")
    digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
    manifest_path = tmp_path / "manifest.jsonl"
    record = {
        "image_id": image_path.stem,
        "category": "plastique",
        "sha256": digest,
        "usage_confirmed": True,
        "privacy_confirmed": True,
    }
    manifest_path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    loaded = load_records(tmp_path, "real")

    assert len(loaded) == 1
    assert loaded[0]["source_type"] == "real"
    record["privacy_confirmed"] = False
    manifest_path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="privacy confirmations"):
        load_records(tmp_path, "real")


def test_identical_real_and_synthetic_images_are_rejected():
    real_records = _records("real", 3)
    synthetic_records = _records("synthetic", 1)
    synthetic_records[0]["category"] = real_records[0]["category"]
    real_records[0]["sha256"] = "same-image"
    synthetic_records[0]["sha256"] = "same-image"

    with pytest.raises(ValueError, match="duplicates a real image"):
        split_dataset(real_records, synthetic_records, seed=3)


def test_tflite_inference_uses_rgb_bilinear_and_expected_normalization(monkeypatch):
    class FakeInterpreter:
        input_tensor = None

        def get_input_details(self):
            return [{"index": 1}]

        def get_output_details(self):
            return [{"index": 2}]

        def set_tensor(self, index, tensor):
            assert index == 1
            self.input_tensor = tensor

        def invoke(self):
            pass

        def get_tensor(self, index):
            assert index == 2
            return np.array([[1.0] + [0.0] * (len(CATEGORY_CODES) - 1)], dtype=np.float32)

    image = Image.new("RGB", (18, 12), color=(200, 80, 10))
    encoded = BytesIO()
    image.save(encoded, format="JPEG")
    interpreter = FakeInterpreter()
    monkeypatch.setattr(tflite_backend, "_get", lambda: interpreter)

    result = tflite_backend.classify(encoded.getvalue())

    with Image.open(BytesIO(encoded.getvalue())) as stored:
        expected_image = stored.convert("RGB").resize((224, 224), Image.Resampling.BILINEAR)
    expected_tensor = np.asarray(expected_image, dtype=np.float32)[None] / 127.5 - 1.0
    np.testing.assert_allclose(interpreter.input_tensor, expected_tensor)
    assert result["category"] == CATEGORY_CODES[0]

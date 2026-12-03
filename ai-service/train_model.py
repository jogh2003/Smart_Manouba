"""Train and export the 11-class TensorFlow Lite waste classifier."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import random
import re
from pathlib import Path
from typing import Any

from PIL import Image

from ai_service.labels import CATEGORY_CODES, CATEGORIES


AI_SERVICE_DIR = Path(__file__).resolve().parent
REAL_DATA_DIR = AI_SERVICE_DIR / "training-data"
SYNTHETIC_DATA_DIR = AI_SERVICE_DIR / "training-data-synthetic"
MODEL_PATH = AI_SERVICE_DIR / "models" / "waste_mobilenet.tflite"
IMAGE_ID_PATTERN = re.compile(r"[0-9a-f]{32}")
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
IMAGE_SIZE = (224, 224)
MIN_REAL_IMAGES_PER_CLASS = 3


def load_records(root: Path, source: str) -> list[dict[str, Any]]:
    manifest_path = root / "manifest.jsonl"
    if not manifest_path.exists():
        return []

    records: list[dict[str, Any]] = []
    seen_hashes: dict[str, str] = {}
    with manifest_path.open(encoding="utf-8") as manifest:
        for line_number, line in enumerate(manifest, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON in {manifest_path}, line {line_number}") from exc
            if (
                not isinstance(record, dict)
                or not isinstance(record.get("category"), str)
                or record["category"] not in CATEGORIES
                or not isinstance(record.get("image_id"), str)
                or IMAGE_ID_PATTERN.fullmatch(record["image_id"]) is None
                or not isinstance(record.get("sha256"), str)
                or SHA256_PATTERN.fullmatch(record["sha256"]) is None
            ):
                raise ValueError(f"Invalid dataset record in {manifest_path}, line {line_number}")

            if source == "real":
                if record.get("usage_confirmed") is not True or record.get("privacy_confirmed") is not True:
                    raise ValueError(
                        f"Real image in {manifest_path}, line {line_number} is missing "
                        "rights/privacy confirmations."
                    )
            elif record.get("source") != "synthetic":
                raise ValueError(
                    f"Synthetic image in {manifest_path}, line {line_number} has no synthetic source marker."
                )

            image_path = root / record["category"] / f'{record["image_id"]}.jpg'
            if not image_path.is_file():
                raise ValueError(f"Dataset image is missing: {image_path}")
            actual_hash = sha256(image_path.read_bytes()).hexdigest()
            if actual_hash != record["sha256"]:
                raise ValueError(f"Dataset hash mismatch: {image_path}")
            previous_category = seen_hashes.get(actual_hash)
            if previous_category is not None:
                if previous_category != record["category"]:
                    raise ValueError(f"Duplicate image has conflicting categories: {image_path}")
                continue
            seen_hashes[actual_hash] = record["category"]
            records.append({**record, "path": str(image_path), "source_type": source})
    return records


def split_dataset(
    real_records: list[dict[str, Any]],
    synthetic_records: list[dict[str, Any]],
    seed: int,
    minimum_real_per_class: int = MIN_REAL_IMAGES_PER_CLASS,
) -> dict[str, list[dict[str, Any]]]:
    """Split real images per class; synthetic images can only augment the training split."""
    grouped_real: dict[str, list[dict[str, Any]]] = defaultdict(list)
    grouped_synthetic: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in real_records:
        grouped_real[record["category"]].append(record)
    for record in synthetic_records:
        grouped_synthetic[record["category"]].append(record)

    real_hashes = {record.get("sha256") for record in real_records if record.get("sha256")}
    if any(record.get("sha256") in real_hashes for record in synthetic_records):
        raise ValueError("A synthetic image duplicates a real image; remove the duplicate before training.")

    rng = random.Random(seed)
    train: list[dict[str, Any]] = []
    validation: list[dict[str, Any]] = []
    test: list[dict[str, Any]] = []
    for category in CATEGORY_CODES:
        real = grouped_real[category]
        if len(real) < minimum_real_per_class:
            raise ValueError(
                f"Category '{category}' has {len(real)} real image(s); "
                f"at least {minimum_real_per_class} are required to create train/validation/test splits."
            )
        rng.shuffle(real)
        test_count = max(1, round(len(real) * 0.2))
        validation_count = max(1, round(len(real) * 0.2))
        if test_count + validation_count >= len(real):
            raise ValueError(f"Not enough real images to split category '{category}'.")

        test.extend(real[:test_count])
        validation.extend(real[test_count : test_count + validation_count])
        real_train = real[test_count + validation_count :]
        train.extend(real_train)

        synthetic = grouped_synthetic[category]
        rng.shuffle(synthetic)
        train.extend(synthetic[: len(real_train)])

    rng.shuffle(train)
    rng.shuffle(validation)
    rng.shuffle(test)
    return {"train": train, "validation": validation, "test": test}


def _make_tf_dataset(tf, records: list[dict[str, Any]], batch_size: int, shuffle: bool, seed: int):
    paths = [record["path"] for record in records]
    labels = [CATEGORY_CODES.index(record["category"]) for record in records]
    dataset = tf.data.Dataset.from_tensor_slices((paths, labels))
    if shuffle:
        dataset = dataset.shuffle(len(records), seed=seed, reshuffle_each_iteration=True)

    def load_image(path, label):
        image_bytes = tf.io.read_file(path)
        image = tf.io.decode_image(image_bytes, channels=3, expand_animations=False)
        image.set_shape([None, None, 3])
        image = tf.image.resize(image, IMAGE_SIZE, antialias=True)
        image = tf.cast(image, tf.float32) / 127.5 - 1.0
        return image, label

    return (
        dataset.map(load_image, num_parallel_calls=tf.data.AUTOTUNE)
        .batch(batch_size)
        .prefetch(tf.data.AUTOTUNE)
    )


def _evaluate_tflite(tf, model_bytes: bytes, records: list[dict[str, Any]]) -> dict[str, Any]:
    import numpy as np

    interpreter = tf.lite.Interpreter(model_content=model_bytes)
    interpreter.allocate_tensors()
    input_detail = interpreter.get_input_details()[0]
    output_detail = interpreter.get_output_details()[0]
    input_shape = tuple(int(dimension) for dimension in input_detail["shape"])
    output_shape = tuple(int(dimension) for dimension in output_detail["shape"])
    if input_shape != (1, 224, 224, 3) or input_detail["dtype"] != np.float32:
        raise ValueError(f"Unexpected TFLite input contract: shape={input_shape}, dtype={input_detail['dtype']}")
    if output_shape not in ((1, len(CATEGORY_CODES)), (-1, len(CATEGORY_CODES))):
        raise ValueError(f"Unexpected TFLite output contract: shape={output_shape}")

    true_labels: list[int] = []
    predicted_labels: list[int] = []
    for record in records:
        with Image.open(record["path"]) as source:
            image = source.convert("RGB").resize(IMAGE_SIZE, Image.Resampling.BILINEAR)
        tensor = np.asarray(image, dtype=np.float32)[None] / 127.5 - 1.0
        interpreter.set_tensor(input_detail["index"], tensor)
        interpreter.invoke()
        probabilities = interpreter.get_tensor(output_detail["index"])[0]
        true_labels.append(CATEGORY_CODES.index(record["category"]))
        predicted_labels.append(int(np.argmax(probabilities)))

    per_class: dict[str, dict[str, float | int]] = {}
    for label, category in enumerate(CATEGORY_CODES):
        true_positive = sum(actual == label and predicted == label for actual, predicted in zip(true_labels, predicted_labels))
        false_positive = sum(actual != label and predicted == label for actual, predicted in zip(true_labels, predicted_labels))
        false_negative = sum(actual == label and predicted != label for actual, predicted in zip(true_labels, predicted_labels))
        precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
        recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[category] = {
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "support": sum(actual == label for actual in true_labels),
        }

    accuracy = (
        sum(actual == predicted for actual, predicted in zip(true_labels, predicted_labels)) / len(true_labels)
        if true_labels
        else 0.0
    )
    return {
        "accuracy": round(accuracy, 4),
        "test_images": len(records),
        "test_source": "real_images_only",
        "per_class": per_class,
    }


def train(args: argparse.Namespace) -> Path:
    real_records = load_records(Path(args.real_dir).expanduser().resolve(), "real")
    synthetic_records = load_records(Path(args.synthetic_dir).expanduser().resolve(), "synthetic")
    splits = split_dataset(
        real_records,
        synthetic_records,
        seed=args.seed,
        minimum_real_per_class=args.min_real_per_class,
    )

    try:
        import tensorflow as tf
    except ImportError as exc:
        raise SystemExit(
            "TensorFlow is missing. Install `ai-service/requirements-training.txt` first."
        ) from exc

    tf.keras.utils.set_random_seed(args.seed)
    train_ds = _make_tf_dataset(tf, splits["train"], args.batch_size, shuffle=True, seed=args.seed)
    validation_ds = _make_tf_dataset(
        tf, splits["validation"], args.batch_size, shuffle=False, seed=args.seed
    )
    base = tf.keras.applications.MobileNetV2(
        include_top=False,
        input_shape=(224, 224, 3),
        weights=args.weights,
    )
    base.trainable = False
    inputs = tf.keras.Input(shape=(224, 224, 3), name="image")
    augmented = tf.keras.layers.RandomFlip("horizontal")(inputs)
    augmented = tf.keras.layers.RandomRotation(0.05)(augmented)
    features = base(augmented, training=False)
    features = tf.keras.layers.GlobalAveragePooling2D()(features)
    features = tf.keras.layers.Dropout(0.2)(features)
    outputs = tf.keras.layers.Dense(len(CATEGORY_CODES), activation="softmax", name="probabilities")(features)
    model = tf.keras.Model(inputs, outputs)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(learning_rate=args.learning_rate),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )

    train_counts = Counter(record["category"] for record in splits["train"])
    total_train = sum(train_counts.values())
    class_weight = {
        index: total_train / (len(CATEGORY_CODES) * train_counts[category])
        for index, category in enumerate(CATEGORY_CODES)
    }
    model.fit(
        train_ds,
        validation_data=validation_ds,
        epochs=args.epochs,
        class_weight=class_weight,
        callbacks=[
            tf.keras.callbacks.EarlyStopping(
                monitor="val_loss",
                patience=3,
                restore_best_weights=True,
            )
        ],
        verbose=2,
    )

    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    model_bytes = converter.convert()
    evaluation = _evaluate_tflite(tf, model_bytes, splits["test"])

    model_path = Path(args.model_path).expanduser().resolve()
    model_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_model_path = model_path.with_suffix(model_path.suffix + ".tmp")
    temporary_model_path.write_bytes(model_bytes)
    temporary_model_path.replace(model_path)
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": str(model_path),
        "input": {"shape": [1, 224, 224, 3], "dtype": "float32", "normalization": "RGB / 127.5 - 1"},
        "output": {"classes": CATEGORY_CODES, "activation": "softmax"},
        "real_images": len(real_records),
        "synthetic_images_used_for_training": sum(
            record["source_type"] == "synthetic" for record in splits["train"]
        ),
        "split_counts": {name: len(records) for name, records in splits.items()},
        "real_test_images_per_class": {
            category: sum(record["category"] == category for record in splits["test"])
            for category in CATEGORY_CODES
        },
        "evaluation": evaluation,
        "warning": (
            "Synthetic images are used only for training. Test metrics use held-out real images, "
            "but a small dataset is not evidence of real-world readiness; aim for at least 30 "
            "independent real test images per category."
        ),
    }
    report_path = model_path.with_name(f"{model_path.stem}_evaluation.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Exported TFLite model: {model_path}")
    print(f"Real-only evaluation report: {report_path}")
    print(f"Real-only test accuracy: {evaluation['accuracy']:.1%}")
    return model_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real-dir", default=str(REAL_DATA_DIR))
    parser.add_argument("--synthetic-dir", default=str(SYNTHETIC_DATA_DIR))
    parser.add_argument("--model-path", default=str(MODEL_PATH))
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--min-real-per-class", type=int, default=MIN_REAL_IMAGES_PER_CLASS)
    parser.add_argument("--weights", choices=("imagenet", "none"), default="imagenet")
    args = parser.parse_args()
    if args.epochs < 1 or args.batch_size < 1 or args.min_real_per_class < 3:
        parser.error("--epochs and --batch-size must be positive; --min-real-per-class must be at least 3")
    if args.weights == "none":
        args.weights = None
    try:
        train(args)
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

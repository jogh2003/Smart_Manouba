"""Generate clearly marked synthetic waste images with a local Diffusers pipeline."""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import uuid

from PIL import Image, ImageOps

from ai_service.labels import CATEGORY_CODES, CATEGORIES


DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "training-data-synthetic"
OBJECTS = {
    "plastique": "a discarded transparent plastic bottle and food packaging",
    "papier_carton": "discarded paper sheets, a newspaper and a cardboard box",
    "verre": "a discarded clear glass jar and a broken green glass bottle",
    "metal": "discarded aluminium drink cans and a steel food tin",
    "organique": "discarded fruit peels, vegetable scraps and food waste",
    "textile": "discarded worn clothes, fabric scraps and an old shoe",
    "dangereux": "a discarded household battery, a sealed paint tin and a used oil container",
    "electronique": "discarded electronic waste including a phone, cables and a circuit board",
    "encombrants": "discarded bulky household items including a chair and a small mattress",
    "gravats": "a pile of discarded concrete rubble, bricks and ceramic tiles",
    "tout_venant": "a tied mixed household rubbish bag with non-recyclable waste",
}
SCENES = (
    "on a neutral surface in natural daylight",
    "at a tidy municipal waste-sorting area in daylight",
    "on a plain outdoor surface with a softly blurred background",
    "in a documentary close-up with realistic material textures",
)


def build_prompt(category: str, index: int) -> str:
    if category not in CATEGORIES:
        raise ValueError(f"Unknown waste category: {category}")
    scene = SCENES[index % len(SCENES)]
    return (
        f"Documentary waste-classification photograph of {OBJECTS[category]}, "
        f"{scene}. The waste items are clearly visible and fill most of the square frame. "
        "Realistic photography, natural colors, no people, no text, no labels, no logos."
    )


def generate(args: argparse.Namespace) -> int:
    try:
        import torch
        from diffusers import AutoPipelineForText2Image
    except ImportError as exc:
        raise SystemExit(
            "Generation dependencies are missing. Install "
            "`ai-service/requirements-generation.txt` first."
        ) from exc

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.jsonl"

    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.float16 if device == "cuda" else torch.float32
    print(f"Loading {args.model_id!r} on {device}. The first run may download model weights.")
    pipeline = AutoPipelineForText2Image.from_pretrained(
        args.model_id,
        torch_dtype=dtype,
        local_files_only=args.local_files_only,
    )
    pipeline.to(device)
    if hasattr(pipeline, "enable_attention_slicing"):
        pipeline.enable_attention_slicing()

    categories = args.categories or CATEGORY_CODES
    generated = 0
    for category_index, category in enumerate(categories):
        category_dir = output_dir / category
        category_dir.mkdir(parents=True, exist_ok=True)
        for image_index in range(args.images_per_class):
            seed = args.seed + category_index * 100_000 + image_index
            prompt = build_prompt(category, image_index)
            result = pipeline(
                prompt=prompt,
                num_inference_steps=args.steps,
                guidance_scale=args.guidance_scale,
                generator=torch.Generator(device=device).manual_seed(seed),
            )
            image = ImageOps.exif_transpose(result.images[0]).convert("RGB")
            image_id = uuid.uuid4().hex
            image_path = category_dir / f"{image_id}.jpg"
            image.save(image_path, format="JPEG", quality=92, optimize=True)
            digest = sha256(image_path.read_bytes()).hexdigest()
            record = {
                "image_id": image_id,
                "category": category,
                "sha256": digest,
                "source": "synthetic",
                "model_id": args.model_id,
                "prompt": prompt,
                "seed": seed,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            }
            with manifest_path.open("a", encoding="utf-8") as manifest:
                manifest.write(json.dumps(record, ensure_ascii=False) + "\n")
            generated += 1
            print(f"[{generated}] {category}: {image_path}")

    print(
        f"Generated {generated} synthetic image(s) in {output_dir}. "
        "They are separate from real photos and are never used for evaluation."
    )
    return generated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--model-id",
        required=True,
        help="Diffusers-compatible model ID or local model directory; review its license.",
    )
    parser.add_argument("--images-per-class", type=int, default=1)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--guidance-scale", type=float, default=7.5)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--categories", nargs="+", choices=CATEGORY_CODES)
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument(
        "--local-files-only",
        action="store_true",
        help="Do not access Hugging Face; use only model files already cached locally.",
    )
    args = parser.parse_args()
    if args.images_per_class < 1:
        parser.error("--images-per-class must be at least 1")
    if args.steps < 1:
        parser.error("--steps must be at least 1")
    if args.guidance_scale < 0:
        parser.error("--guidance-scale cannot be negative")
    generate(args)


if __name__ == "__main__":
    main()

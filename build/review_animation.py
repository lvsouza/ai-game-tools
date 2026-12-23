#!/usr/bin/env python3
"""Build a source-vs-retargeted contact sheet and silhouette IoU from renders.

    python3 build/review_animation.py \
        --source .build-aigametools/cow-validation/previews/anim_source_cow \
        --target .build-aigametools/cow-validation/previews/anim_new_bones \
        --iou-target .build-aigametools/cow-validation/previews/anim_new \
        --out .build-aigametools/cow-validation/review
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

TILE = 320
THRESHOLD = 60


def load(path: Path) -> Image.Image:
    return Image.open(path).convert("L")


def mask(image: Image.Image) -> Image.Image:
    return image.point(lambda value: 255 if value > THRESHOLD else 0).convert("1")


def _iou(ma: Image.Image, mb: Image.Image) -> float:
    inter = ImageChops.logical_and(ma, mb)
    union = ImageChops.logical_or(ma, mb)
    union_px = ImageStat.Stat(union).sum[0]
    if not union_px:
        return 0.0
    return ImageStat.Stat(inter).sum[0] / union_px


def _normalized(image: Image.Image, size: int = 256) -> Image.Image:
    """Crop to the silhouette bbox and rescale, so IoU ignores registration."""
    box = image.getbbox()
    if not box:
        return Image.new("1", (size, size))
    return image.crop(box).resize((size, size), Image.Resampling.NEAREST)


def iou(a: Image.Image, b: Image.Image) -> dict:
    ma, mb = mask(a), mask(b)
    return {
        "raw": round(_iou(ma, mb), 3),
        "aligned": round(_iou(_normalized(ma), _normalized(mb)), 3),
    }


def label(image: Image.Image, text: str) -> Image.Image:
    canvas = Image.new("RGB", (image.width, image.height + 18), (20, 20, 24))
    canvas.paste(image.convert("RGB"), (0, 18))
    ImageDraw.Draw(canvas).text((4, 3), text, fill=(230, 230, 230), font=ImageFont.load_default())
    return canvas


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--target", required=True)
    ap.add_argument("--iou-target")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    source_dir, target_dir = Path(args.source), Path(args.target)
    iou_dir = Path(args.iou_target) if args.iou_target else target_dir
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    names = sorted(path.name for path in source_dir.glob("*.png"))
    metrics: dict[str, dict] = {}
    for name in names:
        target_path = iou_dir / name
        if target_path.is_file():
            metrics[name] = iou(load(source_dir / name), load(target_path))
    (out / "silhouette.json").write_text(json.dumps(metrics, indent=1))

    views = sorted({name.split("_", 2)[-1].removesuffix(".png") for name in names})
    frames = sorted({name.split("_")[1] for name in names})
    sheets = []
    for view in views:
        rows = []
        for frame in frames:
            name = f"frame_{frame}_{view}.png"
            if not (source_dir / name).is_file() or not (target_dir / name).is_file():
                continue
            src = load(source_dir / name).resize((TILE, TILE))
            tgt = load(target_dir / name).resize((TILE, TILE))
            value = metrics.get(name)
            rows.append(
                Image.new("RGB", (TILE * 2 + 8, TILE + 18), (20, 20, 24))
            )
            row = rows[-1]
            row.paste(label(src, f"source f{frame} {view}"), (0, 0))
            suffix = f"  IoU {value['aligned']:.2f}" if value else ""
            row.paste(label(tgt, f"retarget f{frame} {view}{suffix}"), (TILE + 8, 0))
        if rows:
            sheet = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)), (20, 20, 24))
            y = 0
            for row in rows:
                sheet.paste(row, (0, y))
                y += row.height
            sheets.append(sheet)
    if sheets:
        combined = Image.new(
            "RGB", (max(s.width for s in sheets), sum(s.height for s in sheets)), (20, 20, 24)
        )
        y = 0
        for sheet in sheets:
            combined.paste(sheet, (0, y))
            y += sheet.height
        combined.save(out / "anim_contact.png")
    print(str(out / "anim_contact.png"))
    if metrics:
        aligned = [item["aligned"] for item in metrics.values()]
        raw = [item["raw"] for item in metrics.values()]
        print(
            f"silhouette IoU aligned mean {sum(aligned) / len(aligned):.3f} "
            f"min {min(aligned):.3f} | raw mean {sum(raw) / len(raw):.3f}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

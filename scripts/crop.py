#!/usr/bin/env python3
"""Crop a page image for a figure or for a closer look.

Usage:
    python crop.py --work <project> --page 3 --bbox 300,700,2100,1500 \
        --out draft/figures/page-003-figure-1.png
    python crop.py --work <project> --page 3 --bbox-norm 120,340,260,380 \
        --out checks/zoom-page-003.png --scale 2 --max-side 2200

Coordinates are image pixels with the origin at the top-left.  --bbox-norm uses
0-1000 normalized coordinates. --out is relative to work/.cache/.
Figures go under draft/figures, review crops under checks. Always PNG.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib  # noqa: E402

MAX_PIXELS = 80_000_000


def parse_bbox(value: str) -> tuple[int, int, int, int]:
    try:
        parts = [int(float(part)) for part in value.replace(" ", "").split(",")]
    except ValueError:
        hwlib.fail("--bbox must be x0,y0,x1,y1 (pixels)")
    if len(parts) != 4:
        hwlib.fail("--bbox must have exactly four values")
    x0, y0, x1, y1 = parts
    if x1 <= x0 or y1 <= y0:
        hwlib.fail("--bbox must satisfy x1>x0 and y1>y0")
    return x0, y0, x1, y1


def parse_bbox_norm(value: str) -> tuple[float, float, float, float]:
    try:
        parts = [float(part) for part in value.replace(" ", "").split(",")]
    except ValueError:
        hwlib.fail("--bbox-norm must be x0,y0,x1,y1 (0-1000)")
    if len(parts) != 4:
        hwlib.fail("--bbox-norm must have exactly four values")
    if any(not math.isfinite(part) or part < 0 or part > 1000 for part in parts):
        hwlib.fail("--bbox-norm values must be between 0 and 1000")
    x0, y0, x1, y1 = parts
    if x1 <= x0 or y1 <= y0:
        hwlib.fail("--bbox-norm must satisfy x1>x0 and y1>y0")
    return x0, y0, x1, y1


def page_path(work: Path, page: str) -> Path:
    match = re.search(r"\d+", page)
    if not match:
        hwlib.fail(f"invalid page: {page!r}")
    path = work / hwlib.DIRS["pages"] / f"page-{int(match.group(0)):03d}.png"
    if not path.is_file():
        hwlib.fail(f"page image not found: {path}")
    return path


def output_path(work: Path, value: str) -> Path:
    raw = Path(value)
    if raw.is_absolute():
        hwlib.fail("--out must be relative to the project")
    cache = work / "work/.cache"
    out = (cache / raw).resolve()
    if not out.is_relative_to(cache) or ".." in raw.parts:
        hwlib.fail("--out must stay inside the project")
    relative = out.relative_to(cache)
    parts = relative.parts
    if len(parts) < 2 or parts[0] not in {"draft", "checks"}:
        hwlib.fail("--out must be under draft/figures/ or checks/")
    if parts[0] == "draft" and (len(parts) < 3 or parts[1] != "figures"):
        hwlib.fail("figure crops must be under draft/figures/")
    if out.suffix.lower() != ".png":
        hwlib.fail("--out must end with .png")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--page", required=True)
    ap.add_argument("--bbox", default=None)
    ap.add_argument("--bbox-norm", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pad", type=int, default=0)
    ap.add_argument("--max-side", type=int, default=2000, help="0 disables the cap")
    ap.add_argument("--scale", type=float, default=1.0)
    args = ap.parse_args()

    if bool(args.bbox) == bool(args.bbox_norm):
        hwlib.fail("give exactly one of --bbox or --bbox-norm")
    if args.pad < 0:
        hwlib.fail("--pad must be >= 0")
    if args.max_side < 0:
        hwlib.fail("--max-side must be >= 0 (0 disables)")
    if not math.isfinite(args.scale) or args.scale <= 0:
        hwlib.fail("--scale must be > 0")

    work = hwlib.workdir(args.work, required=True)
    hwlib.require_project(work)
    page = page_path(work, args.page)
    out = output_path(work, args.out)

    from PIL import Image

    with Image.open(page) as raw:
        image = raw.convert("RGB")

    if args.bbox_norm:
        nx0, ny0, nx1, ny1 = parse_bbox_norm(args.bbox_norm)
        x0, y0 = int(nx0 / 1000 * image.width), int(ny0 / 1000 * image.height)
        x1, y1 = int(nx1 / 1000 * image.width), int(ny1 / 1000 * image.height)
    else:
        x0, y0, x1, y1 = parse_bbox(args.bbox or "")

    if x1 <= 0 or y1 <= 0 or x0 >= image.width or y0 >= image.height:
        hwlib.fail("bbox does not overlap the page image")
    box = (
        max(0, x0 - args.pad),
        max(0, y0 - args.pad),
        min(image.width, x1 + args.pad),
        min(image.height, y1 + args.pad),
    )
    if box[2] <= box[0] or box[3] <= box[1]:
        hwlib.fail("bbox is empty after clamping to the page")
    out_img = image.crop(box)
    if args.scale != 1.0:
        width, height = out_img.size
        out_img = out_img.resize(
            (max(1, int(width * args.scale)), max(1, int(height * args.scale))),
            Image.Resampling.LANCZOS,
        )
    if args.max_side and max(out_img.size) > args.max_side:
        scale = args.max_side / max(out_img.size)
        out_img = out_img.resize(
            (max(1, int(out_img.width * scale)), max(1, int(out_img.height * scale))),
            Image.Resampling.LANCZOS,
        )
    if out_img.width * out_img.height > MAX_PIXELS:
        hwlib.fail(f"crop is too large ({out_img.width}x{out_img.height}); reduce --scale or --max-side")

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.tmp")
    try:
        out_img.save(tmp, "PNG", optimize=True)
        tmp.replace(out)
    except OSError as exc:
        tmp.unlink(missing_ok=True)
        hwlib.fail(f"cannot write {out}: {exc}")
    print(json.dumps({"out": str(out), "size": list(out_img.size), "box": list(box)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

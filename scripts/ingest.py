#!/usr/bin/env python3
"""Create a transcription project and turn scans into page images.

Usage:
    python ingest.py --input <file-or-dir> [--work <project>] [--name <name>] [--root <dir>] [--dpi 300]

Without --work a new project is created next to the current directory, named
after the input.  If that name already exists, "(1)", "(2)" ... is appended.
With --work the given project directory is used; it must be new or empty.

The project layout is:

    <project>/
      project.json
      input/          copied scans
      pages/          page-001.png ... and pages.json
      transcripts/
      draft/figures/
      checks/
      final/
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib  # noqa: E402

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
MAX_SIDE = 4200
MIN_LONG_SIDE = 1500


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def ink_ratio(image) -> float:
    hist = image.convert("L").resize((200, 260)).histogram()
    return round(sum(hist[:200]) / (200 * 260), 4)


def to_rgb(image):
    if image.mode in {"RGBA", "LA"} or "transparency" in image.info:
        from PIL import Image

        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return image.convert("RGB")


def collect_inputs(source: Path) -> tuple[list[Path], int]:
    """Return supported top-level files and the number of ignored entries."""
    if source.is_file():
        if source.suffix.lower() in IMAGE_EXTS or source.suffix.lower() == ".pdf":
            return [source], 0
        hwlib.fail(f"unsupported input: {source.name}")
    if not source.is_dir():
        hwlib.fail(f"input not found: {source}")
    files: list[Path] = []
    ignored = 0
    for item in source.iterdir():
        if not item.is_file():
            ignored += 1
            continue
        if item.suffix.lower() in IMAGE_EXTS or item.suffix.lower() == ".pdf":
            files.append(item)
        else:
            ignored += 1
    files.sort(key=hwlib.natural_sort_key)
    return files, ignored


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="scan file or directory")
    ap.add_argument("--work", default=None, help="exact project directory (must be new or empty)")
    ap.add_argument("--name", default=None, help="project name when creating automatically")
    ap.add_argument("--root", default=None, help="parent directory for automatic projects (default: cwd)")
    ap.add_argument("--dpi", type=int, default=300)
    args = ap.parse_args()

    if not 72 <= args.dpi <= 600:
        hwlib.fail("--dpi must be between 72 and 600")
    if args.work and (args.name or args.root):
        hwlib.fail("--name/--root can only be used when --work is omitted")

    source = Path(args.input).expanduser().resolve()
    files, ignored = collect_inputs(source)
    if not files:
        hwlib.fail(f"no supported scans in {source}")

    if args.work:
        work = Path(args.work).expanduser().resolve()
        if work.exists():
            if not work.is_dir():
                hwlib.fail(f"--work is not a directory: {work}")
            if any(work.iterdir()):
                hwlib.fail(f"--work must be new or empty: {work}")
        try:
            work.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            hwlib.fail(f"cannot create project {work}: {exc}")
        hwlib.ensure_project_dirs(work)
        hwlib.write_json(
            work / hwlib.PROJECT_MARKER,
            {
                "name": work.name,
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "source": str(source),
            },
        )
    else:
        root = Path(args.root).expanduser() if args.root else Path.cwd()
        base = hwlib.project_base_name(source, args.name)
        work = hwlib.create_project(root, base, source)

    inbox = work / hwlib.DIRS["input"]
    pages_dir = work / hwlib.DIRS["pages"]
    copied: list[Path] = []
    for item in files:
        destination = inbox / item.name
        if item.resolve() != destination.resolve():
            try:
                shutil.copy2(item, destination)
            except OSError as exc:
                hwlib.fail(f"cannot copy {item} to {destination}: {exc}")
        copied.append(destination)

    from PIL import Image, ImageOps

    meta: list[dict] = []
    warnings: list[dict] = []
    input_records: list[dict] = []
    low_resolution_pages: list[int] = []

    def record(image, source_name: str) -> None:
        page = len(meta) + 1
        width, height = image.size
        if max(width, height) < MIN_LONG_SIDE:
            low_resolution_pages.append(page)
        if max(width, height) > MAX_SIDE:
            scale = MAX_SIDE / max(width, height)
            image = image.resize((int(width * scale), int(height * scale)), Image.LANCZOS)
        out = pages_dir / f"page-{page:03d}.png"
        image.save(out, "PNG", optimize=True)
        meta.append(
            {
                "page": page,
                "source": source_name,
                "width": image.width,
                "height": image.height,
                "ink": ink_ratio(image),
            }
        )

    for src in copied:
        input_records.append(
            {
                "file": src.name,
                "size": src.stat().st_size,
                "sha256": sha256_file(src),
                "pages": 0,
            }
        )
        first_page = len(meta) + 1
        if src.suffix.lower() == ".pdf":
            try:
                import pypdfium2 as pdfium
            except ImportError:
                hwlib.fail("pypdfium2 not installed; PDF input needs it: pip install -r requirements.txt")
            try:
                document = pdfium.PdfDocument(src)
            except Exception as exc:
                hwlib.fail(f"cannot open PDF {src.name} (encrypted or damaged?): {exc}")
            if len(document) == 0:
                document.close()
                hwlib.fail(f"PDF has no pages: {src.name}")
            try:
                for page_index in range(len(document)):
                    page = document[page_index]
                    try:
                        image = page.render(scale=args.dpi / 72).to_pil()
                    finally:
                        if hasattr(page, "close"):
                            page.close()
                    record(to_rgb(image), src.name)
            except SystemExit:
                raise
            except Exception as exc:
                hwlib.fail(f"cannot render PDF {src.name}: {exc}")
            finally:
                document.close()
        else:
            try:
                with Image.open(src) as raw:
                    frame_count = getattr(raw, "n_frames", 1)
                    for frame_index in range(frame_count):
                        raw.seek(frame_index)
                        frame = ImageOps.exif_transpose(raw.copy())
                        record(to_rgb(frame), src.name)
            except SystemExit:
                raise
            except Exception as exc:
                hwlib.fail(f"cannot read image {src.name}: {exc}")
        input_records[-1]["pages"] = len(meta) - first_page + 1

    near_blank = [item["page"] for item in meta if item["ink"] < 0.01]
    if ignored:
        warnings.append(
            {
                "kind": "ignored-files",
                "count": ignored,
                "message": "目录中的子目录或非图片文件已忽略；只处理顶层图片/PDF",
            }
        )
    if low_resolution_pages:
        warnings.append(
            {
                "kind": "low-resolution",
                "pages": low_resolution_pages,
                "message": f"长边小于 {MIN_LONG_SIDE}px，手写小字可能无法辨认",
            }
        )
    if near_blank:
        warnings.append(
            {
                "kind": "near-blank",
                "pages": near_blank,
                "message": "墨迹很少，请人工确认是空白页还是稀疏内容",
            }
        )

    pages_json = pages_dir / "pages.json"
    hwlib.write_json(
        pages_json,
        {
            "dpi": args.dpi,
            "inputs": input_records,
            "pages": meta,
            "warnings": warnings,
        },
    )
    print(
        json.dumps(
            {
                "project": str(work),
                "pages": len(meta),
                "near_blank_pages": near_blank,
                "low_resolution_pages": low_resolution_pages,
                "warnings": warnings,
                "pages_json": str(pages_json),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

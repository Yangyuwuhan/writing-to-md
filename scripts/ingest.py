#!/usr/bin/env python3
"""Create a transcription project and turn scans into page images.

Usage:
    python ingest.py --input <file-or-dir> [--pages 2-5,8] [--work <project>] [--name <name>] [--root <dir>] [--dpi 300]

Without --work a new project is created next to the current directory, named
after the input.  If that name already exists, "(1)", "(2)" ... is appended.
With --work the given project directory is used; it must be new or empty.

The project layout is:

    <project>/
      work/project.json   project settings and page index
      work/input/         copied scans unless --reference is used
      work/pages/         page-001.png ... and context/ for previous images
      work/transcripts/   accepted transcripts
      final/              published by finish
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib  # noqa: E402
from bundle import sha256_file  # noqa: E402

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}
MAX_SIDE = 4200
MIN_LONG_SIDE = 1500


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


@contextmanager
def open_source(src: Path, dpi: int):
    """Provide a page count and a lazy, one-based reader for a single file."""
    if src.suffix.lower() == ".pdf":
        try:
            import pypdfium2 as pdfium
        except ImportError:
            hwlib.fail("pypdfium2 not installed; PDF input needs it: pip install -r requirements.txt")
        try:
            document = pdfium.PdfDocument(src)
        except Exception as exc:
            hwlib.fail(f"cannot open PDF {src.name} (encrypted or damaged?): {exc}")

        def read_pdf(number):
            page = document[number - 1]
            try:
                return to_rgb(page.render(scale=dpi / 72).to_pil())
            finally:
                page.close()

        try:
            if not len(document):
                hwlib.fail(f"PDF has no pages: {src.name}")
            yield len(document), read_pdf
        except Exception as exc:
            hwlib.fail(f"cannot render PDF {src.name}: {exc}")
        finally:
            document.close()
    else:
        from PIL import Image, ImageOps

        try:
            with Image.open(src) as raw:
                def read_frame(number):
                    raw.seek(number - 1)
                    return to_rgb(ImageOps.exif_transpose(raw.copy()))

                yield getattr(raw, "n_frames", 1), read_frame
        except Exception as exc:
            hwlib.fail(f"cannot read image {src.name}: {exc}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="scan file or directory")
    ap.add_argument("--pages", help="global source pages in natural order, e.g. 2-5,8")
    ap.add_argument("--work", default=None, help="exact project directory (must be new or empty)")
    ap.add_argument("--name", default=None, help="project name when creating automatically")
    ap.add_argument("--root", default=None, help="parent directory for automatic projects (default: cwd)")
    ap.add_argument("--dpi", type=int, default=300)
    ap.add_argument("--reference", action="store_true", help="keep normalized pages without copying source files")
    args = ap.parse_args()

    if not 72 <= args.dpi <= 600:
        hwlib.fail("--dpi must be between 72 and 600")
    if args.work and (args.name or args.root):
        hwlib.fail("--name/--root can only be used when --work is omitted")

    source = Path(args.input).expanduser().resolve()
    files, ignored = collect_inputs(source)
    if not files:
        hwlib.fail(f"no supported scans in {source}")

    # Validate ranges before creating a project. Counting never rasterizes a PDF.
    counts = {}
    selected = None
    if args.pages is not None:
        for item in files:
            with open_source(item, args.dpi) as (count, _):
                counts[item] = count
        try:
            selected = set(hwlib.selected(args.pages, sum(counts.values())))
        except ValueError as exc:
            hwlib.fail(f"--pages: {exc}")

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
    from PIL import Image

    meta: list[dict] = []
    warnings: list[dict] = []
    input_records: list[dict] = []
    low_resolution_pages: list[int] = []

    previous = (None, None, None)
    source_total = 0

    def record(image, source_name, number, index, include):
        nonlocal previous
        width, height = image.size
        if max(width, height) > MAX_SIDE:
            scale = MAX_SIDE / max(width, height)
            image = image.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.LANCZOS)
        page = len(meta) + 1
        if include:
            out = pages_dir / f"page-{page:03d}.png"
        else:
            out = pages_dir / "context" / f"source-{index:06d}.png"
            out.parent.mkdir(exist_ok=True)
        image.save(out, "PNG", optimize=True)
        if include:
            if max(width, height) < MIN_LONG_SIDE:
                low_resolution_pages.append(page)
            meta.append(dict(page=page, source=source_name, source_page=number, source_index=index,
                             previous_image=previous[0], previous_source=previous[1], previous_source_page=previous[2],
                             width=image.width, height=image.height, ink=ink_ratio(image)))
        previous = (out.relative_to(work).as_posix(), source_name, number)

    for item in files:
        numbers = None
        if selected is not None:
            numbers = [n for n in range(1, counts[item] + 1) if source_total + n in selected]
            # A file without selected pages can still supply the next file's context.
            if not numbers and source_total + counts[item] + 1 not in selected:
                source_total += counts[item]
                continue
        selected_file = numbers is None or bool(numbers)
        src = item
        if selected_file and not args.reference:
            inbox.mkdir(exist_ok=True)
            src = inbox / item.name
            try:
                shutil.copy2(item, src)
            except OSError as exc:
                hwlib.fail(f"cannot copy {item} to {src}: {exc}")
        with open_source(src, args.dpi) as (count, read):
            if selected is not None and count != counts[item]:
                hwlib.fail(f"source page count changed during ingest: {item.name}")
            if selected_file:
                entry = dict(file=src.name, size=src.stat().st_size, sha256=sha256_file(src), pages=count)
                if numbers is not None:
                    entry.update(pages=len(numbers), source_pages=numbers)
                input_records.append(entry)
            for number in range(1, count + 1):
                index = source_total + number
                include = selected is None or index in selected
                if selected is not None and not include and index + 1 not in selected:
                    continue
                record(read(number), src.name, number, index, include)
            source_total += count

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

    marker = work / hwlib.PROJECT_MARKER
    hwlib.write_json(
        marker,
        {
            **hwlib.read_json(marker),
            "reference": args.reference,
            "dpi": args.dpi,
            "source_total": source_total,
            "inputs": input_records,
            "pages": meta,
            "warnings": warnings,
        },
    )
    print(
        json.dumps(
            {
                "project": str(work),
                "source_total": source_total,
                "pages": len(meta),
                "near_blank_pages": near_blank,
                "low_resolution_pages": low_resolution_pages,
                "warnings": warnings,
                "project_file": str(marker),
                "reference": args.reference,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

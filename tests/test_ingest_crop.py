"""Scan ingest and cropping"""
from __future__ import annotations

import json

from PIL import Image

from smoke_support import check, fixture, scan_import as ingest, run


def check_ingest() -> None:
    with fixture() as (root, scans):
        project = ingest(root, scans, "课堂笔记")
        again = ingest(root, scans, "课堂笔记")
        check(again.name == "课堂笔记 (1)", f"collision suffix missing: {again}")
        check(
            (project / "work/pages" / "page-001.png").is_file()
            and (project / "work/project.json").is_file(),
            "page images or pages.json missing",
        )
        check(not (project / "work/pages" / "page-003.png").exists(), "unexpected extra page")


def check_transparent_png() -> None:
    with fixture() as (root, _):
        source = root / "transparent"
        source.mkdir()
        rgba = Image.new("RGBA", (3, 1))
        rgba.putdata([(0, 0, 0, 0), (0, 0, 0, 128), (80, 30, 10, 255)])
        rgba.save(source / "1.png")
        gray = Image.new("LA", (3, 1))
        gray.putdata([(0, 0), (0, 128), (80, 255)])
        gray.save(source / "2.png")
        palette = Image.new("P", (3, 1))
        palette.putpalette([0, 0, 0, 0, 0, 0, 80, 30, 10])
        palette.putdata([0, 1, 2])
        palette.save(source / "3.png", transparency=bytes([0, 128, 255]))

        project = ingest(root, source, "white background")
        for i, ink in enumerate([(80, 30, 10), (80, 80, 80), (80, 30, 10)], 1):
            with Image.open(project / "work/pages" / f"page-{i:03d}.png") as page:
                check(page.mode == "RGB", f"page {i} still has transparency")
                check([page.getpixel((x, 0)) for x in range(3)] == [(255, 255, 255), (127, 127, 127), ink],
                      f"page {i} did not composite transparency on white")


def check_pdf_ingest() -> None:
    with fixture() as (root, scans):
        source = root / "two pages.pdf"
        with Image.open(scans / "scan-1.png") as first, Image.open(scans / "scan-2.png") as second:
            first.save(source, save_all=True, append_images=[second], resolution=144)

        project = root / "pdf project"
        run("ingest.py", "--input", source, "--work", project, "--dpi", "72")
        metadata = json.loads((project / "work/project.json").read_text(encoding="utf-8"))
        check(metadata["dpi"] == 72, "PDF ingest did not save the requested DPI")
        check([page["page"] for page in metadata["pages"]] == [1, 2], "PDF page ordering changed")
        check(len(metadata["inputs"]) == 1 and metadata["inputs"][0]["pages"] == 2,
              "PDF input did not record both rendered pages")
        check((project / "work/input" / source.name).read_bytes() == source.read_bytes(),
              "ingest changed the source PDF")
        with Image.open(project / "work/pages" / "page-002.png") as page:
            check(page.size == (450, 600), f"unexpected rendered PDF page size: {page.size}")


def check_crop() -> None:
    with fixture() as (root, scans):
        project = ingest(root, scans, "crop")
        result = run(
            "crop.py", "--work", project, "--page", "1", "--bbox=-10,190,180,215",
            "--pad", "5", "--out", "draft/figures/pixel.png",
        )
        metadata = json.loads(result.stdout)
        check(metadata["box"] == [0, 185, 185, 220], f"unexpected pixel crop box: {metadata['box']}")
        with Image.open(project / "work/.cache/draft/figures/pixel.png") as crop:
            check(crop.size == (185, 35), f"unexpected pixel crop size: {crop.size}")
            check(crop.getpixel((100, 15)) == (0, 0, 0), "crop lost the source page's horizontal line")

        result = run(
            "crop.py", "--work", project, "--page", "2", "--bbox-norm", "0,0,500,500",
            "--out", "checks/zoom.png", "--scale", "2", "--max-side", "300",
        )
        metadata = json.loads(result.stdout)
        check(metadata["box"] == [0, 0, 450, 600], "normalized coordinates resolved incorrectly")
        with Image.open(project / "work/.cache/checks/zoom.png") as crop:
            check(crop.size == (225, 300), f"max-side did not preserve the crop aspect ratio: {crop.size}")

        result = run(
            "crop.py", "--work", project, "--page", "1", "--bbox", "0,0,20,20",
            "--out", "../outside.png", expect=2,
        )
        check("stay inside the project" in result.stderr, "crop did not diagnose an escaping output path")
        check(not (root / "outside.png").exists(), "crop wrote an output outside the project")


def main() -> None:
    check_ingest()
    check_transparent_png()
    check_pdf_ingest()
    check_crop()
    print("ok: Scan ingest and cropping")


if __name__ == "__main__":
    main()

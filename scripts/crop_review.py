"""Compare crop boundaries with saved figures or an in-memory live crop."""
from __future__ import annotations

from pathlib import Path
from tempfile import NamedTemporaryFile

from PIL import Image, ImageDraw

import hwlib
from crop import MAX_PIXELS

WIDTH = 1440
BORDER = "#ed4735"


def _checked(root: Path, *parts: str) -> Path:
    path = root.joinpath(*parts)
    if path.resolve() != path:
        raise ValueError(f"Unexpected path or link: {path}")
    return path


def _size(image):
    if image.width * image.height > MAX_PIXELS:
        raise ValueError(f"Image exceeds {MAX_PIXELS} pixels: {image.filename}")


def _paste(sheet, image, x, y, height):
    # Reserve margins for coordinates only on the original side.
    margins = (86, 54) if x == 0 else (24, 20)
    image.thumbnail((WIDTH // 2 - margins[0], height - margins[1]), Image.Resampling.LANCZOS)
    origin = x + (WIDTH // 2 - image.width) // 2, y + (height - image.height) // 2
    rgba = image.convert("RGBA")
    sheet.paste(rgba, origin, rgba)
    return origin


def _scales(draw, origin, region, offset, source_size, zoom):
    """Mark actual page coordinates on the margins, leaving all handwriting visible."""
    color = "#1a5268"
    x, y = origin
    for axis in (0, 1):
        px = source_size[axis] * zoom[axis] / 1000
        step = next((n for n in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500) if n * px >= 37), 1000)
        for number in range(0, 1001, step):
            pos = round(px * number - offset[axis] * zoom[axis])
            if not 0 <= pos <= region.size[axis]:
                continue
            if axis == 0:
                bottom = y + region.height
                draw.line((x + pos, bottom + 4, x + pos, bottom + 9), fill=color)
                draw.text((x + pos - 9, bottom + 10), str(number), fill=color)
            else:
                draw.line((x - 10, y + pos, x - 4, y + pos), fill=color)
                draw.text((x - 37, y + pos - 6), str(number), fill=color)


def build(work: Path, page: int, boxes: dict[str, list[int]], *, offset=0, live=False) -> Path | None:
    """Return an atomic PNG preview. Rows follow unique Page.boxes insertion order."""
    root = work.resolve()
    filename = f"page-{page:03d}.png"
    sheet_name = f"page-{page:03d}-from-{offset+1:03d}.png" if offset else filename
    target = _checked(root, hwlib.DIRS["checks"], "crops", sheet_name)
    if not boxes:
        if not live:
            target.unlink(missing_ok=True)
        return None
    # Bound sheet memory and preserve a readable minimum row height.
    row = min(560, 9600 // len(boxes))
    if row < 160:
        raise ValueError("Too many crops for a single review image (maximum 60)")
    sheet = Image.new("RGB", (WIDTH, row * len(boxes)), "white")
    draw = ImageDraw.Draw(sheet)
    with Image.open(_checked(root, hwlib.DIRS["pages"], filename)) as source:
        _size(source)
        for index, (name, box) in enumerate(boxes.items()):
            if (Path(name).name != name or ":" in name or "\\" in name
                    or not name.endswith(".png")):
                raise ValueError(f"Invalid figure name: {name}")
            if not (len(box) == 4 and all(type(v) is int for v in box)
                    and 0 <= box[0] < box[2] <= 1000 and 0 <= box[1] < box[3] <= 1000):
                raise ValueError(f"Invalid box: {box}")
            left, top, right, bottom = [
                v * source.size[i % 2] // 1000 for i, v in enumerate(box)]
            w, h = right - left, bottom - top
            if not w or not h:
                raise ValueError(f"Empty crop: {name}")
            dx, dy = max(8, w // 5), max(8, h // 5)
            x0, y0 = max(0, left - dx), max(0, top - dy)
            region = source.crop((x0, y0, min(source.width, right + dx),
                                  min(source.height, bottom + dy)))
            y = index * row
            header = Image.new("RGB", (WIDTH // 2, 20), "#19354a")
            label = ImageDraw.Draw(header)
            label.text((6, 3), f"p{page} #{offset+index+1}  SOURCE /1000  {box}", fill="white")
            label.text((366, 3), f"{'CROP' if live else 'SAVED'}  {name}", fill="white")
            sheet.paste(header.resize((WIDTH, 40)), (0, y))
            draw.line((720, y + 40, 720, y + row - 1), fill="#cbd5df")
            rw, rh = region.size
            x, t = _paste(sheet, region, 0, y + 40, row - 40)
            sx, sy = region.width / rw, region.height / rh
            _scales(draw, (x, t), region, (x0, y0), source.size, (sx, sy))
            # Draw just outside the selected pixels to keep labels visible.
            draw.rectangle((x + round((left-x0)*sx) - 3, t + round((top-y0)*sy) - 3,
                            x + round((right-x0)*sx) + 2, t + round((bottom-y0)*sy) + 2),
                           outline=BORDER, width=3)
            crop = (source.crop((left, top, right, bottom)) if live else
                    Image.open(_checked(root, hwlib.DIRS["draft"], "figures", name)))
            with crop:
                _size(crop)
                _paste(sheet, crop, WIDTH // 2, y + 40, row - 40)
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, delete=False) as file:
        temp = Path(file.name)
    try:
        sheet.save(temp, "PNG")
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    return target


def sheets(work: Path, page: int, boxes: dict[str, list[int]], *, live=False) -> list[Path]:
    """Keep dense pages legible and use the same numbers across all sheets."""
    if not boxes:
        build(work, page, {}, live=live)
        return []
    items = list(boxes.items())
    return [build(work, page, dict(items[i:i+16]), offset=i, live=live) for i in range(0, len(items), 16)]

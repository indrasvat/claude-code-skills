# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow"]
# ///
"""Evidence images: zoomed crops, before/after pairs, and marks.

  uv run evidence_img.py zoom IN.png -o OUT.png --box X,Y,W,H [--scale 2]
  uv run evidence_img.py pair BEFORE.png AFTER.png -o OUT.png
        --labels "before · v1.2.0" "after · this PR" [--side-by-side]
  uv run evidence_img.py mark IN.png -o OUT.png [--scale 2] [--cell 9x19]
        [--crop X,Y,W,H] --box X,Y,W,H,COLOR,LABEL [--box ...]
        [--title "legend title"]
  uv run evidence_img.py check OUT.png

Boxes are pixels in the input image, or with --cell WxH terminal cells
(COL,ROW,NCOLS,NROWS, 0-based, read off `shux pane capture`; shux's raster cell
is 9x19). Prefer cells: a guessed pixel box lands on the wrong row.
--crop uses the same units as --box and boxes keep their source coordinates.
mark writes OUT.png.marks.json for the comment gate. COLOR is a name (bad, good, same) or
#RRGGBB; pick the colours the screen already uses. Badges go only on blank
space; labels go in a legend bar above the image.
"""

import argparse
import hashlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
from collections import Counter

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageStat

NAMED = {"bad": "#E2564B", "good": "#4FD37A", "same": "#E0A33E"}
BAR_BG, BAR_FG = (24, 24, 30), (225, 225, 232)
MAX_STILL_HEIGHT = 1200
MIN_CONTENT_FRACTION = 0.4
# Font files by name, best first. Found via $EVIDENCE_FONT, then the OS's own
# font folders, then fontconfig; no path is assumed to exist.
FONT_NAMES = [
    "JetBrainsMonoNerdFont-Regular.ttf",
    "JetBrainsMono-Regular.ttf",
    "Menlo.ttc",
    "DejaVuSansMono.ttf",
]
FONT_DIRS = {"darwin": ["~/Library/Fonts", "/Library/Fonts", "/System/Library/Fonts"]}


def font_path() -> str:
    if os.environ.get("EVIDENCE_FONT"):
        return os.environ["EVIDENCE_FONT"]
    for d in FONT_DIRS.get(sys.platform, []):
        for name in FONT_NAMES:
            hits = sorted(pathlib.Path(d).expanduser().rglob(name))
            if hits:
                return str(hits[0])
    if shutil.which("fc-match"):  # Linux, and macOS with fontconfig installed
        # fc-match always answers with its closest font, so check the family.
        for query, family in (
            ("JetBrains Mono", "JetBrains"),
            ("DejaVu Sans Mono", "DejaVu"),
            ("monospace", ""),
        ):
            out = subprocess.run(
                ["fc-match", "-f", "%{family}|%{file}", query], capture_output=True, text=True
            ).stdout.strip()
            fam, _, found = out.partition("|")
            if found and family in fam and pathlib.Path(found).exists():
                return found
    sys.exit(
        "evidence_img: no monospace font found; set EVIDENCE_FONT=<a .ttf> or install "
        "one (macOS: brew install --cask font-jetbrains-mono; "
        "Linux: apt-get install fontconfig fonts-dejavu-core)"
    )


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(font_path(), size)


def cells(spec: str) -> tuple[int, int]:
    """--cell WxH, e.g. 9x19 (shux's raster cell)."""
    w, h = (int(n) for n in spec.lower().split("x"))
    return w, h


LABELS_HELP = "name both builds, e.g. 'before · v1.2.0' 'after · this PR'"


def above(top: Image.Image, body: Image.Image) -> Image.Image:
    """TOP (a label or legend bar) stacked over BODY."""
    out = Image.new("RGB", (max(top.width, body.width), top.height + body.height), BAR_BG)
    out.paste(top, (0, 0))
    out.paste(body, (0, top.height))
    return out


def colour(spec: str) -> tuple[int, int, int]:
    h = NAMED.get(spec, spec).lstrip("#")
    if len(h) != 6:
        sys.exit(f"evidence_img: bad colour {spec!r}")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def bar(width: int, items: list[tuple[str, tuple[int, int, int] | None]], size: int) -> Image.Image:
    """A legend bar: (text, colour) pairs; a colour draws a dot before the text."""
    f = font(size)
    h = int(size * 2.2)
    img = Image.new("RGB", (width, h), BAR_BG)
    d = ImageDraw.Draw(img)
    x = size
    for text, c in items:
        if c is not None:
            r = size // 2
            d.ellipse((x, h // 2 - r, x + 2 * r, h // 2 + r), fill=c)
            x += 2 * r + size // 2
        d.text((x, h // 2), text, font=f, fill=c or BAR_FG, anchor="lm")
        x += int(d.textlength(text, font=f)) + size * 2
    return img


def cmd_zoom(a: argparse.Namespace) -> None:
    img = Image.open(a.input).convert("RGB")
    x, y, w, h = (int(v) for v in a.box.split(","))
    if x < 0 or y < 0 or x + w > img.width or y + h > img.height:
        sys.exit(f"evidence_img: box {a.box} is outside {img.width}x{img.height}")
    crop = img.crop((x, y, x + w, y + h))
    crop.resize((w * a.scale, h * a.scale), Image.NEAREST).save(a.output)


def cmd_pair(a: argparse.Namespace) -> None:
    before = Image.open(a.before).convert("RGB")
    after = Image.open(a.after).convert("RGB")
    labels = a.labels
    size = max(14, before.width // 60)
    tops = [
        bar(before.width, [(labels[0], colour("bad"))], size),
        bar(after.width, [(labels[1], colour("good"))], size),
    ]
    halves = [above(top, body) for top, body in zip(tops, (before, after))]
    gap = size
    if a.side_by_side:
        out = Image.new(
            "RGB", (sum(h.width for h in halves) + gap, max(h.height for h in halves)), BAR_BG
        )
        out.paste(halves[0], (0, 0))
        out.paste(halves[1], (halves[0].width + gap, 0))
    else:
        out = Image.new(
            "RGB", (max(h.width for h in halves), sum(h.height for h in halves) + gap), BAR_BG
        )
        out.paste(halves[0], (0, 0))
        out.paste(halves[1], (0, halves[0].height + gap))
    out.save(a.output)


def blank(img: Image.Image, box: tuple[int, int, int, int]) -> bool:
    """Whether a region holds no content: inside the image and near-uniform."""
    x0, y0, x1, y1 = box
    if x0 < 0 or y0 < 0 or x1 > img.width or y1 > img.height:
        return False
    return max(ImageStat.Stat(img.crop(box)).stddev) < 6


def draw_marks(
    img: Image.Image,
    boxes: list[str],
    cell: tuple[int, int],
    scale: int,
    origin: tuple[int, int],
    title: str | None,
) -> tuple[Image.Image, Image.Image]:
    """Marks for IMG (already cropped and scaled): (RGBA overlay, legend bar).

    Boxes are X,Y,W,H,COLOR,LABEL in pixels, or in cells when CELL is given;
    ORIGIN is the crop's top-left cell. Badges go only where IMG is blank.
    """
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    # Marks scale with the text they sit on: the cell height, else the width.
    size = mark_size(img.width, cell, scale)
    f = font(int(size * 0.6))
    legend: list[tuple[str, tuple[int, int, int] | None]] = []
    if title:
        legend.append((title, None))
    for n, spec in enumerate(boxes, start=1):
        parts = spec.split(",", 5)
        if len(parts) != 6:
            sys.exit(f"evidence_img: --box wants X,Y,W,H,COLOR,LABEL, got {spec!r}")
        cw, ch = cell
        col, row, ncols, nrows = (int(v) for v in parts[:4])
        col, row = col - origin[0], row - origin[1]
        x, y, w, h = (v * k * scale for v, k in zip((col, row, ncols, nrows), (cw, ch, cw, ch)))
        c = colour(parts[4])
        pad = mark_padding(size)
        rect = (x - pad, y - pad, x + w + pad, y + h + pad)
        d.rounded_rectangle(
            rect, radius=size // 2, fill=(*c, 34), outline=(*c, 255), width=max(2, size // 8)
        )
        r = int(size * 0.42)
        mid = (rect[1] + rect[3]) // 2
        spots = [
            (rect[2] + pad + r, mid),
            (rect[0] - pad - r, mid),
            (rect[0] + r, rect[1] - pad - r),
        ]
        spot = next(
            (
                (sx, sy)
                for sx, sy in spots
                if blank(img, (sx - r - 1, sy - r - 1, sx + r + 1, sy + r + 1))
            ),
            None,
        )
        if spot is None:
            # Never cover content: the box's colour still ties it to the legend.
            print(f"evidence_img: no blank spot for badge {n}; drawn without it", file=sys.stderr)
        else:
            cx, cy = spot
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(*c, 255))
            d.text((cx, cy), str(n), font=f, fill=BAR_BG, anchor="mm")
        legend.append((f"{n} {parts[5]}", c))
    return overlay, bar(img.width, legend, size)


def cmd_mark(a: argparse.Namespace) -> None:
    source_bytes = pathlib.Path(a.input).read_bytes()
    img = open_still(source_bytes)
    source_width, source_height = img.size
    cw, ch = a.cell
    if min(cw, ch, a.scale) < 1:
        raise ValueError("--cell dimensions and --scale must be positive")
    crop = (0, 0, img.width, img.height)
    origin = (0, 0)
    if a.crop:
        x, y, w, h = pixel_rect(a.crop.split(","), a.cell)
        crop = (x, y, x + w, y + h)
        if not inside(crop, (0, 0, img.width, img.height)):
            raise ValueError("crop must have positive area and fit inside the source")
        origin = (x // cw, y // ch)
    marks = []
    for spec in a.box:
        x, y, w, h, tone, label = spec.split(",", 5)
        x, y, w, h = pixel_rect((x, y, w, h), a.cell)
        rect = (x, y, x + w, y + h)
        if not mark_fits(rect, crop, a.cell, a.scale) or not visible_label(label):
            raise ValueError("each mark needs a label and room for its outline inside the crop")
        marks.append({"box": rect, "color": tone, "label": label})
    img = img.crop(crop)
    bounds = content_bounds(img)
    if a.scale > 1:
        img = img.resize((img.width * a.scale, img.height * a.scale), Image.NEAREST)
    overlay, top = draw_marks(img, a.box, a.cell, a.scale, origin, a.title)
    marked = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    output = pathlib.Path(a.output)
    format_name = Image.registered_extensions().get(output.suffix.lower())
    if format_name is None:
        raise ValueError("give the output a recognised image extension, such as .png")
    encoded = io.BytesIO()
    above(top, marked).save(encoded, format=format_name)
    output_bytes = encoded.getvalue()
    output.write_bytes(output_bytes)
    marks_path(output).write_text(json.dumps({
        "version": 1,
        "image_sha256": digest(output_bytes),
        "source_sha256": digest(source_bytes),
        "source_size": [source_width, source_height],
        "crop": crop,
        "content_bounds": bounds,
        "marks": marks,
        "cell": a.cell,
        "scale": a.scale,
    }, indent=2) + "\n", encoding="utf-8")


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def marks_path(img: pathlib.Path) -> pathlib.Path:
    return img.with_name(img.name + ".marks.json")


def open_still(data: bytes) -> Image.Image:
    with Image.open(io.BytesIO(data)) as img:
        if getattr(img, "n_frames", 1) != 1:
            raise ValueError("expected one still frame; use a phone-safe video for motion")
        return img.convert("RGB")


def pixel_rect(values, cell: tuple[int, int]) -> tuple[int, int, int, int]:
    x, y, w, h = map(int, values)
    cw, ch = cell
    return x * cw, y * ch, w * cw, h * ch


def inside(rect, outer) -> bool:
    if not isinstance(rect, (tuple, list)) or len(rect) != 4 or any(type(v) is not int for v in rect):
        return False
    x, y, right, bottom = rect
    left, top, limit_x, limit_y = outer
    return left <= x < right <= limit_x and top <= y < bottom <= limit_y


def mark_size(width: int, cell: tuple[int, int], scale: int) -> int:
    return cell[1] * scale if cell != (1, 1) else max(14, width // 60)


def mark_padding(size: int) -> int:
    return max(3, size // 4)


def mark_fits(box, crop, cell: tuple[int, int], scale: int) -> bool:
    if not inside(box, crop):
        return False
    l, t, r, b = crop
    x, y, right, bottom = box
    pad = mark_padding(mark_size((r - l) * scale, cell, scale))
    return min(x - l, y - t) * scale >= pad and min(r - right, b - bottom) * scale > pad


def visible_label(label) -> bool:
    return isinstance(label, str) and any(c.isprintable() and not c.isspace() for c in label)


def content_bounds(img: Image.Image) -> tuple[int, int, int, int] | None:
    """Bounding box of pixels differing from the dominant corner colour.

    Measure the crop before drawing marks or adding the legend. The tolerance
    discounts small differences from compression or antialiasing.
    """
    corners = [img.getpixel((x, y)) for x in (0, img.width - 1) for y in (0, img.height - 1)]
    background = Counter(corners).most_common(1)[0][0]
    r, g, b = ImageChops.difference(img, Image.new("RGB", img.size, background)).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b).point(
        [0] * 17 + [255] * 239
    ).getbbox()


def cmd_check(a: argparse.Namespace) -> None:
    path = pathlib.Path(a.input)
    sidecar = marks_path(path)
    if not sidecar.is_file():
        raise ValueError("unmarked: run evidence_img.py mark to create the still and its .marks.json")
    data = path.read_bytes()
    record = json.loads(sidecar.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or type(record.get("version")) is not int or record["version"] != 1:
        raise ValueError("invalid .marks.json; rerun evidence_img.py mark")
    if record.get("image_sha256") != digest(data):
        raise ValueError("image hash does not match .marks.json; rerun evidence_img.py mark")
    try:
        source_hash = record["source_sha256"]
        if not isinstance(source_hash, str) or len(source_hash) != 64 or any(
            c not in "0123456789abcdef" for c in source_hash
        ):
            raise ValueError
        width, height = record["source_size"]
        crop = record["crop"]
        if any(type(v) is not int for v in (width, height)) or not inside(crop, (0, 0, width, height)):
            raise ValueError
        x, y, right, bottom = crop
        crop_width, crop_height = right - x, bottom - y
        scale = record["scale"]
        if type(scale) is not int or scale < 1:
            raise ValueError
        cell = tuple(record["cell"])
        if len(cell) != 2 or any(type(v) is not int or v < 1 for v in cell):
            raise ValueError
        marks = record["marks"]
        if not isinstance(marks, list) or not marks:
            raise ValueError
        for mark in marks:
            if not mark_fits(mark["box"], crop, cell, scale) or not visible_label(mark["label"]):
                raise ValueError
            colour(mark["color"])
        bounds = record["content_bounds"]
        if bounds is not None and not inside(bounds, (0, 0, crop_width, crop_height)):
            raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError):
        raise ValueError("invalid composition in .marks.json; rerun evidence_img.py mark") from None
    img = open_still(data)
    if img.height > MAX_STILL_HEIGHT:
        raise ValueError(f"uncropped or over-scaled: {img.height}px tall (maximum {MAX_STILL_HEIGHT}px)")
    if img.width != crop_width * scale or img.height <= crop_height * scale:
        raise ValueError("image dimensions do not match .marks.json; rerun evidence_img.py mark")
    fraction = 0.0
    if bounds is not None:
        x, y, right, bottom = bounds
        fraction = (right - x) * (bottom - y) / (crop_width * crop_height)
    if fraction < MIN_CONTENT_FRACTION:
        raise ValueError(f"uncropped: content bounds cover {fraction:.1%} of the crop (minimum 40%)")
    print(f"evidence_img: PASS {path.name}")


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    z = sub.add_parser("zoom")
    z.add_argument("input")
    z.add_argument("-o", "--output", required=True)
    z.add_argument("--box", required=True)
    z.add_argument("--scale", type=int, default=2)
    pr = sub.add_parser("pair")
    pr.add_argument("before")
    pr.add_argument("after")
    pr.add_argument("-o", "--output", required=True)
    pr.add_argument("--labels", nargs=2, required=True, help=LABELS_HELP)
    pr.add_argument("--side-by-side", action="store_true")
    m = sub.add_parser("mark")
    m.add_argument("input")
    m.add_argument("-o", "--output", required=True)
    m.add_argument("--box", action="append", required=True)
    m.add_argument("--title")
    m.add_argument("--scale", type=int, default=1)
    m.add_argument("--crop", help="X,Y,W,H, in pixels or in cells with --cell")
    m.add_argument("--cell", default="1x1", type=cells)
    c = sub.add_parser("check")
    c.add_argument("input")
    a = p.parse_args()
    try:
        {"zoom": cmd_zoom, "pair": cmd_pair, "mark": cmd_mark, "check": cmd_check}[a.cmd](a)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        sys.exit(f"evidence_img: {exc}")
    if a.cmd != "check":
        print(f"evidence_img: wrote {a.output}")


if __name__ == "__main__":
    main()

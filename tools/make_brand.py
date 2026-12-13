#!/usr/bin/env python3
"""Generate the Werdens Kantoor app icon, tray mark and wordmark.

The mark is traced from Tom's own Werdens Media logo (a JPEG), so the fork
carries his brand and none of the upstream Werdens Media artwork. Everything is
written into the fork's asset directories, ready for the build to embed (the
tray and the About dialog read `docs/brand/` by path).

Every PNG gets a `Software: Werdens Media` text chunk, which is also the marker
`tools/rebrand.py` uses to recognise our own artwork and never delete it.

Run in the brand venv (system python3 has no PIL):
    /home/hermes/.venv-brand/bin/python tools/make_brand.py
"""

from __future__ import annotations

import io
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from PIL.PngImagePlugin import PngInfo

ROOT = Path(__file__).resolve().parent.parent
LOGO = Path("/home/hermes/werdens-media-encoder/ui/images/werdens-media-logo.jpg")
FONT = Path("/home/hermes/werdens-media-encoder/ui/fonts/ibm-plex-sans-bold.ttf")
ICON_DIR = ROOT / "assets" / "app-icon"
BRAND_DIR = ROOT / "assets" / "brand"
BRAND_DOCS = ROOT / "docs" / "brand"
APP_ID = "nl.werdensmedia.werdenskantoor"
STEM = "werdenskantoor"
APP_NAME = "Werdens Kantoor"
GRADIENT = ("#41DBE9", "#2E6BFF", "#3B3BF5")
TRAY_BLUE = "#2E6BFF"
TILE = 512
RADIUS = 112

# Only this script ever writes this string. `tools/rebrand.py` looks for it to tell
# Werdens Media's own artwork from the upstream files it must delete — a plain
# "Werdens Media" would also match upstream files the rebrand has just rewritten.
SENTINEL = "werdens-media-artwork"


def save_png(image: Image.Image, path: Path) -> None:
    """Write a PNG carrying the Werdens Media text chunk (see the module docstring)."""
    info = PngInfo()
    info.add_text("Software", SENTINEL)
    image.save(path, pnginfo=info)


def load_mask() -> np.ndarray:
    image = Image.open(LOGO).convert("RGB")
    gray = np.asarray(image.convert("L")).astype(np.int16)
    return gray < 235


def label_components(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    """Anti-aliased edges break a stroke into slivers, so dilate before labelling."""
    grown = mask.copy()
    for _ in range(2):
        padded = np.pad(grown, 1, constant_values=False)
        grown = (
            padded[:-2, 1:-1] | padded[2:, 1:-1] | padded[1:-1, :-2] | padded[1:-1, 2:]
            | padded[:-2, :-2] | padded[:-2, 2:] | padded[2:, :-2] | padded[2:, 2:] | padded[1:-1, 1:-1]
        )
    height, width = grown.shape
    seen = np.zeros_like(grown, dtype=bool)
    components: list[list[tuple[int, int]]] = []
    for y in range(height):
        for x in range(width):
            if not grown[y, x] or seen[y, x]:
                continue
            stack = [(y, x)]
            seen[y, x] = True
            pixels: list[tuple[int, int]] = []
            while stack:
                cy, cx = stack.pop()
                pixels.append((cy, cx))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < height and 0 <= nx < width and grown[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            if len(pixels) > 400:
                components.append(pixels)
    return components


def convex_hull(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    pts = sorted(set(points))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[int, int]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[tuple[int, int]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def rdp(points, epsilon: float):
    if len(points) < 3:
        return points
    start, end = np.array(points[0]), np.array(points[-1])
    line = end - start
    norm = np.hypot(*line)
    if norm == 0:
        distances = [np.hypot(*(np.array(p) - start)) for p in points]
    else:
        distances = [
            abs(float(line[0]) * (p[1] - start[1]) - float(line[1]) * (p[0] - start[0])) / norm
            for p in points
        ]
    index = int(np.argmax(distances))
    if distances[index] > epsilon:
        left = rdp(points[: index + 1], epsilon)
        right = rdp(points[index:], epsilon)
        return left[:-1] + right
    return [points[0], points[-1]]


def mark_polygons() -> list[list[tuple[float, float]]]:
    mask = load_mask()
    polys = []
    for pixels in label_components(mask):
        hull = convex_hull(pixels)
        if len(hull) < 3:
            continue
        hull.append(hull[0])
        simplified = rdp(hull, 1.5)[:-1]
        polys.append([(float(x), float(y)) for y, x in simplified])
    return polys


def normalise(polys, tile: int, coverage: float):
    xs = [x for poly in polys for x, _ in poly]
    ys = [y for poly in polys for _, y in poly]
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    scale = (tile * coverage) / max(width, height)
    offset_x = (tile - width * scale) / 2 - min(xs) * scale
    offset_y = (tile - height * scale) / 2 - min(ys) * scale
    return [[(x * scale + offset_x, y * scale + offset_y) for x, y in poly] for poly in polys]


def svg_document(polys, size: int = TILE) -> str:
    paths = "\n".join(
        "  <polygon points=\"" + " ".join(f"{x:.1f},{y:.1f}" for x, y in poly) + "\"/>"
        for poly in polys
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">
  <!-- {SENTINEL}: traced from the Werdens Media logo -->
  <defs>
    <linearGradient id="tile" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{GRADIENT[0]}"/>
      <stop offset="0.55" stop-color="{GRADIENT[1]}"/>
      <stop offset="1" stop-color="{GRADIENT[2]}"/>
    </linearGradient>
    <clipPath id="body">
      <rect x="0" y="0" width="{size}" height="{size}" rx="{RADIUS * size / TILE:.1f}"/>
    </clipPath>
  </defs>
  <g clip-path="url(#body)">
    <rect x="0" y="0" width="{size}" height="{size}" fill="url(#tile)"/>
    <g fill="#ffffff">
{paths}
    </g>
  </g>
</svg>
"""


def mark_svg_document(polys, ink: str, size: int = TILE) -> str:
    """Just the mark, no tile: what the tray and the mono wordmark use."""
    paths = "\n".join(
        "  <polygon points=\"" + " ".join(f"{x:.1f},{y:.1f}" for x, y in poly) + "\"/>"
        for poly in polys
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" width="{size}" height="{size}">
  <!-- {SENTINEL}: traced from the Werdens Media logo -->
  <g fill="{ink}">
{paths}
  </g>
</svg>
"""


def diagonal_gradient(canvas: int) -> Image.Image:
    stops = np.array([0.0, 0.55, 1.0])
    colours = np.array([[int(colour[i:i + 2], 16) for i in (1, 3, 5)] for colour in GRADIENT], dtype=float)
    axis = np.linspace(0.0, 1.0, canvas)
    t = (axis[:, None] + axis[None, :]) / 2.0
    pixels = np.stack([np.interp(t, stops, colours[:, channel]) for channel in range(3)], axis=-1)
    alpha = np.full((canvas, canvas, 1), 255.0)
    return Image.fromarray(np.concatenate([pixels, alpha], axis=-1).astype(np.uint8), mode="RGBA")


def render_icon(polys, size: int, margin_ratio: float = 0.0) -> Image.Image:
    scale_up = 4
    canvas = size * scale_up
    body = canvas * (1.0 - 2 * margin_ratio)
    offset = (canvas - body) / 2
    radius = RADIUS * body / TILE
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    gradient = diagonal_gradient(canvas)
    mask = Image.new("L", (canvas, canvas), 0)
    ImageDraw.Draw(mask).rounded_rectangle([offset, offset, offset + body - 1, offset + body - 1], radius=radius, fill=255)
    image.paste(gradient, (0, 0), mask)
    mark = Image.new("L", (canvas, canvas), 0)
    mark_draw = ImageDraw.Draw(mark)
    for poly in polys:
        scaled = [(offset + x * body / TILE, offset + y * body / TILE) for x, y in poly]
        mark_draw.polygon(scaled, fill=255)
    image.paste(Image.new("RGBA", (canvas, canvas), (255, 255, 255, 255)), (0, 0), mark)
    return image.resize((size, size), Image.LANCZOS)


def render_mark(polys, size: int, ink: str) -> Image.Image:
    """The mark alone on transparency, in one flat colour."""
    scale_up = 4
    canvas = size * scale_up
    rgb = tuple(int(ink[i:i + 2], 16) for i in (1, 3, 5))
    image = Image.new("RGBA", (canvas, canvas), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for poly in polys:
        draw.polygon([(x * canvas / TILE, y * canvas / TILE) for x, y in poly], fill=(*rgb, 255))
    return image.resize((size, size), Image.LANCZOS)


def write_ico(path: Path, images: list[Image.Image]) -> None:
    entries, blobs = [], []
    for image in images:
        buffer = io.BytesIO()
        info = PngInfo()
        info.add_text("Software", SENTINEL)
        image.save(buffer, format="PNG", pnginfo=info)
        blobs.append(buffer.getvalue())
        entries.append(image.width)
    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    directory = b""
    for size, blob in zip(entries, blobs):
        dim = 0 if size >= 256 else size
        directory += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
    path.write_bytes(header + directory + b"".join(blobs))


def wordmark(text: str, ink: str, height: int = 220) -> Image.Image:
    font = ImageFont.truetype(str(FONT), height)
    pad = height // 8
    left, top, right, bottom = font.getbbox(text)
    image = Image.new("RGBA", (right - left + 2 * pad, bottom - top + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(image).text((pad - left, pad - top), text, font=font, fill=ink)
    return image


def main() -> None:
    polys = normalise(mark_polygons(), TILE, coverage=0.58)
    print(f"traced {len(polys)} polygons from the Werdens Media logo")
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    BRAND_DOCS.mkdir(parents=True, exist_ok=True)
    full = svg_document(polys)

    # `packaging/icons.sh` renders from this master vector.
    (ICON_DIR / f"{STEM}.svg").write_text(full, encoding="utf-8")
    save_png(render_icon(polys, 1024), ICON_DIR / f"{STEM}-1024.png")
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        target = ICON_DIR / "hicolor" / f"{size}x{size}" / "apps"
        target.mkdir(parents=True, exist_ok=True)
        save_png(render_icon(polys, size), target / f"{APP_ID}.png")
    scalable = ICON_DIR / "hicolor" / "scalable" / "apps"
    scalable.mkdir(parents=True, exist_ok=True)
    (scalable / f"{APP_ID}.svg").write_text(full, encoding="utf-8")

    # The Windows icon, embedded in the exe by `apps/werdenskantoor/build.rs`.
    write_ico(ICON_DIR / f"{STEM}.ico", [render_icon(polys, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])

    # The tray (`apps/werdenskantoor/src/tray.rs`) and the About dialog read these by path.
    (BRAND_DOCS / "werdensmedia-mark.svg").write_text(mark_svg_document(polys, TRAY_BLUE), encoding="utf-8")
    (BRAND_DOCS / "werdensmedia-logo.svg").write_text(full, encoding="utf-8")
    (BRAND_DOCS / "werdensmedia-logo-white.svg").write_text(full, encoding="utf-8")
    save_png(render_mark(polys, 64, TRAY_BLUE), BRAND_DOCS / "werdensmedia-mark-64.png")
    save_png(render_mark(polys, 44, "#000000"), BRAND_DOCS / "werdensmedia-mark-black-44.png")

    for name, ink in ((f"{STEM}-logo.png", "#0d1117"), (f"{STEM}-logo-white.png", "#ffffff")):
        save_png(wordmark(APP_NAME, ink), BRAND_DIR / name)

    (ICON_DIR / "README.md").write_text(
        f"# {APP_NAME} app icon\n\n"
        "Every file here is rendered from `docs/brand/werdensmedia-mark.svg` by `tools/make_brand.py`:\n"
        "the mark is traced from the Werdens Media logo, so it is Werdens Media's own artwork and\n"
        "carries no third-party brand asset. The wordmark is set in IBM Plex Sans Bold (OFL-1.1).\n",
        encoding="utf-8",
    )
    (BRAND_DIR / "README.md").write_text(
        f"# Werdens Media brand\n\n"
        f"App icon and wordmark for {APP_NAME}: the mark is traced from the Werdens Media\n"
        "logo, the wordmark is set in IBM Plex Sans Bold (OFL-1.1). Own artwork, no\n"
        "third-party brand assets.\n",
        encoding="utf-8",
    )
    print("icons:", sorted(p.name for p in ICON_DIR.iterdir()))
    print("docs/brand:", sorted(p.name for p in BRAND_DOCS.iterdir()))


if __name__ == "__main__":
    main()

"""Turns finished SVG designs into print-ready PDF and PNG files.

Drawing uses resvg, which supports the masks and filters that Canva, Figma and
Illustrator put in their exports, so the printed result matches the on-screen preview.

Everyone in a batch shares the same artwork. Callers can pass a `blank` version of a
design (the same design without anyone's details); whatever both have in common at the
bottom of the drawing is then drawn once, reused, and stored once in merged PDFs.
"""

import io
import os
import re
import sys
import threading
import xml.etree.ElementTree as ET
from functools import lru_cache
from typing import List, Optional, Tuple

import fitz
import resvg_py
from PIL import Image, ImageFilter

# Length of the longer side of the printed page, in inches
CARD_INCHES = 5.5  # common lanyard badge
CERTIFICATE_INCHES = 11.69  # A4

ARTWORK_DPI = 300
DETAIL_DPI = 450
MAX_PIXELS = 4200  # keeps memory use reasonable for A4 pages

SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")

# Elements that draw nothing themselves but may be needed by later ones
SHARED_TAGS = {"defs", "style", "clipPath", "mask", "filter", "linearGradient", "radialGradient", "pattern", "symbol"}

Layers = Tuple[Optional[str], str]

# Linux has no Microsoft fonts. These take up exactly the same space, so layouts don't move.
# (Georgia has no free twin in Debian. Liberation Serif is the nearest.)
LINUX_FONTS = {
    "Arial": "Liberation Sans", "Times New Roman": "Liberation Serif", "Courier New": "Liberation Mono",
    "Calibri": "Carlito", "Cambria": "Caladea", "Georgia": "Liberation Serif",
}
ON_LINUX = sys.platform not in ("win32", "darwin")


def _font_family(match: re.Match) -> str:
    """Text in a font that isn't installed would vanish, so always end with a standard one."""
    names = [name.strip(" '\"") for name in match.group(1).split(",")]
    if ON_LINUX:
        names = [LINUX_FONTS.get(name, name) for name in names]
    return 'font-family="' + ", ".join(f"'{name}'" if " " in name else name for name in names + ["sans-serif"] if name) + '"'


def _split_layers(svg: str, blank: Optional[str]) -> Layers:
    """Separates the artwork shared with `blank` from the details drawn on top of it."""
    if not blank:
        return None, svg
    root, blank_root = ET.fromstring(svg), ET.fromstring(blank)
    children = list(root)
    shared = 0
    for ours, theirs in zip(children, blank_root):
        if ET.tostring(ours) != ET.tostring(theirs):
            break
        shared += 1
    if all(str(child.tag).split("}")[-1] in SHARED_TAGS for child in children[:shared]):
        return None, svg

    def build(keep: List[ET.Element]) -> str:
        layer = ET.Element(root.tag, root.attrib)
        layer.extend(keep)
        return ET.tostring(layer, encoding="unicode")

    helpers = [child for child in children[:shared] if str(child.tag).split("}")[-1] in SHARED_TAGS]
    return build(children[:shared]), build(helpers + children[shared:])


def _size(svg: str) -> Tuple[float, float]:
    """Proportions of a design, or a square if it does not say."""
    tag = re.search(r"<svg\b[^>]*>", svg)
    attributes = tag.group(0) if tag else ""
    box = re.search(r'\bviewBox="\s*([^"]+?)\s*"', attributes)
    values = re.split(r"[\s,]+", box.group(1))[2:] if box else [
        found.group(1) for found in (re.search(rf'\s{side}="([\d.]+)', attributes) for side in ("width", "height")) if found
    ]
    if len(values) == 2 and all(float(value) > 0 for value in values):
        return float(values[0]), float(values[1])
    return 1.0, 1.0


def _draw(svg: str, pixels: int) -> bytes:
    """Draws an SVG as a transparent PNG whose longer side has the given pixels."""
    width, height = _size(svg)
    if "viewBox" not in svg[:2000] and "width=" not in svg[:2000]:
        svg = svg.replace("<svg", '<svg width="100" height="100"', 1)
    svg = re.sub(r'font-family="([^"]*)"', _font_family, svg)
    fonts = {} if not ON_LINUX else {
        "font_family": "Liberation Sans", "sans_serif_family": "Liberation Sans", "serif_family": "Liberation Serif",
        "monospace_family": "Liberation Mono",
    }
    side = {"width": pixels} if width >= height else {"height": pixels}
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, **side, **fonts))


@lru_cache(maxsize=8)
def _artwork(svg: str, pixels: int) -> Image.Image:
    """Shared artwork on a white page. Cached because every card in a batch uses it."""
    drawing = Image.open(io.BytesIO(_draw(svg, pixels))).convert("RGBA")
    page = Image.new("RGBA", drawing.size, "white")
    page.alpha_composite(drawing)
    return page.convert("RGB")


@lru_cache(maxsize=8)
def _artwork_jpeg(svg: str, pixels: int) -> bytes:
    buffer = io.BytesIO()
    _artwork(svg, pixels).save(buffer, "JPEG", quality=94, subsampling=0)
    return buffer.getvalue()


@lru_cache(maxsize=8)
def _artwork_scaled(svg: str, pixels: int, size: Tuple[int, int]) -> Image.Image:
    return _artwork(svg, pixels).resize(size)


def _details_png(svg: str, artwork: Optional[str], artwork_pixels: int, pixels: int) -> Tuple[bytes, Optional[bytes]]:
    """One person's details to lay over the artwork: the colours, and how see-through each pixel is.

    PDF viewers blend the colour of see-through pixels into the edges next to them,
    which shows as a thin dark outline. Giving those pixels the artwork's colour hides it.
    """
    drawing = _draw(svg, pixels)
    if not artwork:
        return drawing, None
    details = Image.open(io.BytesIO(drawing)).convert("RGBA")
    alpha = details.getchannel("A")
    page = _artwork_scaled(artwork, artwork_pixels, details.size).copy()
    page.paste(details, mask=alpha)
    near_details = alpha.point(lambda value: 255 if value else 0).filter(ImageFilter.MaxFilter(5))
    # Further out, one typical colour is close enough and keeps the file small
    typical = page.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
    result = Image.composite(page, Image.new("RGB", page.size, typical), near_details)
    # Two files, because the PDF library drops the colour of see-through pixels in a single one
    colours, transparency = io.BytesIO(), io.BytesIO()
    result.save(colours, "PNG", compress_level=1)
    alpha.save(transparency, "PNG", compress_level=1)
    return colours.getvalue(), transparency.getvalue()


def write_pdf(pages: List[Tuple[str, Optional[str]]], output_path: str, inches: float) -> None:
    """Writes a PDF with one page per (design, blank design) pair."""
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    with fitz.open() as document:
        for svg, blank in pages:
            artwork, details = _split_layers(svg, blank)
            width, height = _size(svg)
            scale = inches * 72 / max(width, height)
            page = document.new_page(width=width * scale, height=height * scale)
            artwork_pixels = min(MAX_PIXELS, round(inches * ARTWORK_DPI))
            detail_pixels = min(MAX_PIXELS, round(inches * DETAIL_DPI))
            if artwork:
                page.insert_image(page.rect, stream=_artwork_jpeg(artwork, artwork_pixels), keep_proportion=False)
            colours, transparency = _details_png(details, artwork, artwork_pixels, detail_pixels)
            page.insert_image(page.rect, stream=colours, mask=transparency, keep_proportion=False)
        document.save(output_path, garbage=4, deflate=True)


def svg_to_pdf(
    svg_str: str, output_path: str, blank: Optional[str] = None, inches: float = CERTIFICATE_INCHES
) -> None:
    """Writes one design as a single-page PDF."""
    write_pdf([(svg_str, blank)], output_path, inches)


def svg_to_png(
    svg_str: str, output_path: str, dpi: int = 300, blank: Optional[str] = None, inches: float = CERTIFICATE_INCHES
) -> None:
    """Writes one design as a PNG image on a white page."""
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    pixels = round(inches * dpi)
    artwork, details = _split_layers(svg_str, blank)
    drawing = Image.open(io.BytesIO(_draw(details, pixels))).convert("RGBA")
    page = _artwork(artwork, pixels).convert("RGBA") if artwork else Image.new("RGBA", drawing.size, "white")
    page.alpha_composite(drawing)
    page.convert("RGB").save(output_path, dpi=(dpi, dpi), compress_level=4)


def thumbnail(svg: str, output_path: str, pixels: int = 640) -> None:
    """Writes a small picture of a design for lists."""
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    drawing = Image.open(io.BytesIO(_draw(svg, pixels))).convert("RGBA")
    page = Image.new("RGBA", drawing.size, "white")
    page.alpha_composite(drawing)
    # Written under another name first, so nobody is ever sent half a picture
    unfinished = f"{output_path}.{os.getpid()}.{threading.get_ident()}"
    page.convert("RGB").save(unfinished, "JPEG", quality=86)
    os.replace(unfinished, output_path)

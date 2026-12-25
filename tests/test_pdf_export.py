"""Checks that printed files match the design, including effects used by Canva exports."""

import base64
import io

import fitz
from PIL import Image

import pdf_export


def png(size, colour) -> str:
    buffer = io.BytesIO()
    Image.new("RGB", size, colour).save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def design(name: str) -> str:
    """A yellow page with a masked logo (visible on its left half only) and a name bar."""
    half = Image.new("RGB", (100, 50))
    half.paste("white", (0, 0, 50, 50))
    buffer = io.BytesIO()
    half.save(buffer, "PNG")
    mask = "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">
      <defs><mask id="m"><image href="{mask}" width="100" height="50"/></mask></defs>
      <rect width="200" height="100" fill="#ffdd00"/>
      <g mask="url(#m)"><image href="{png((100, 50), 'blue')}" width="100" height="50"/></g>
      <rect x="0" y="60" width="{len(name) * 10}" height="30" fill="#ff0000"/>
      <text x="10" y="80" font-family="No Such Font" font-size="20">{name}</text>
    </svg>"""


def near(actual, expected) -> bool:
    return all(abs(a - e) < 12 for a, e in zip(actual, expected))


def test_masks_and_layers_print_like_the_design(tmp_path) -> None:
    for blank in (None, design("")):
        pdf_path, png_path = str(tmp_path / "a.pdf"), str(tmp_path / "a.png")
        pdf_export.write_pdf([(design("ASHA"), blank)], pdf_path, 4)
        pdf_export.svg_to_png(design("ASHA"), png_path, 100, blank, 4)
        with fitz.open(pdf_path) as document:
            assert document[0].rect == fitz.Rect(0, 0, 288, 144)
            page = document[0].get_pixmap(dpi=100)
        image = Image.open(png_path)
        assert image.size == (400, 200)
        # (left half of logo, masked half of logo, end of the name bar, empty space)
        for spot, colour in (((40, 40), (0, 0, 255)), ((160, 40), (255, 221, 0)), ((76, 175), (255, 0, 0)), ((300, 150), (255, 221, 0))):
            assert near(page.pixel(*spot), colour), (blank is None, spot, page.pixel(*spot))
            assert near(image.getpixel(spot), colour), (blank is None, spot, image.getpixel(spot))
        # An unknown font must fall back to a real one, never disappear
        assert min(image.crop((20, 125, 80, 165)).convert("L").getdata()) < 40


def test_merged_cards_store_shared_artwork_once(tmp_path) -> None:
    noise = Image.effect_noise((600, 300), 80).convert("RGB")
    buffer = io.BytesIO()
    noise.save(buffer, "PNG")
    art = base64.b64encode(buffer.getvalue()).decode()
    card = lambda name: design(name).replace("<g mask", f'<image href="data:image/png;base64,{art}" width="200" height="100"/><g mask')
    sizes = []
    for count in (1, 10):
        with fitz.open() as merged:
            for i in range(count):
                path = str(tmp_path / f"{i}.pdf")
                pdf_export.write_pdf([(card(f"P{i}"), card(""))], path, 4)
                with fitz.open(path) as one:
                    merged.insert_pdf(one)
            sizes.append(len(merged.tobytes(garbage=4, deflate=True)))
    assert sizes[1] < sizes[0] * 2


def test_no_outline_around_details(tmp_path) -> None:
    """A white box on white must be invisible, also when the page is shown small."""
    def page(mark: str) -> str:
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100"><rect width="200" height="100" fill="#fff"/>'
            f'<g><rect x="50.3" y="20.3" width="60" height="60" fill="#fff"/><text x="70" y="55">{mark}</text></g></svg>'
        )
    path = str(tmp_path / "a.pdf")
    pdf_export.write_pdf([(page("A"), page(""))], path, 5.5)
    with fitz.open(path) as document:
        for dpi in (40, 90, 200):
            shown = document[0].get_pixmap(dpi=dpi)
            row = int(shown.height * 0.3)
            assert min(shown.pixel(x, row)[0] for x in range(shown.width)) > 250, dpi

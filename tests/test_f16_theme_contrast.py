"""The web theme keeps text colours readable.

Astryx draws tooltip text, status-dot rings and stepper numbers in the page
background colour (--color-background-surface) on the inverted colour. If that
background is see-through, as glass is, those words vanish: tooltips become
empty white boxes. The glass belongs on the page area (layout-content), not
in this shared colour.
"""
import re
from pathlib import Path

THEME_CSS = Path(__file__).resolve().parent.parent / "web" / "src" / "themes" / "rute" / "rute.css"


def _alpha(hex_colour: str) -> int:
    h = hex_colour.lstrip("#")
    if len(h) in (3, 6):
        return 255
    if len(h) == 4:
        return int(h[3] * 2, 16)
    if len(h) == 8:
        return int(h[6:8], 16)
    raise ValueError(hex_colour)


def _token_colours(name: str) -> list[str]:
    css = THEME_CSS.read_text(encoding="utf-8")
    values = re.findall(rf"{re.escape(name)}:\s*([^;]+);", css)
    assert values, f"{name} not found in the built theme"
    colours: list[str] = []
    for v in values:
        colours += re.findall(r"#[0-9A-Fa-f]{3,8}\b", v)
    assert colours, f"{name} has no hex colour: {values}"
    return colours


def test_surface_colour_is_opaque_so_tooltip_text_shows():
    for colour in _token_colours("--color-background-surface"):
        assert _alpha(colour) == 255, f"surface colour {colour} is see-through; tooltip text would vanish"


def test_page_area_keeps_the_glass():
    css = THEME_CSS.read_text(encoding="utf-8")
    block = re.search(r"\.astryx-layout-content[^{]*\{([^}]*)\}", css)
    assert block, "no layout-content rule in the built theme: the page area would hide the night sky"
    assert "background-color" in block.group(1)

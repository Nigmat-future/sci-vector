"""Share the Studio mark with offline viewers and editable plate imprints."""

from pathlib import Path
from xml.etree import ElementTree as ET

from harness.scene import Layer, read_path

SIGN = Path(__file__).with_name("web") / "sign.svg"


def imprint(layer: Layer, cx: float, cy: float) -> None:
    """Keep each filled path as a separate native shape on the plate."""
    svg = ET.parse(SIGN).getroot()
    x, y, w, h = map(float, svg.attrib["viewBox"].split())
    scale = 50 / max(w, h)

    def place(point):
        a, b = point
        return cx + (a - x - w / 2) * scale, cy + (b - y - h / 2) * scale

    for path in svg.findall("{*}path"):
        ops = read_path(path.attrib["d"])
        layer.path(
            "Imprint",
            [(cmd, *map(place, points)) for cmd, *points in ops],
            path.attrib["fill"].removeprefix("#"),
        )

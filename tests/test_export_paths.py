"""Native export must preserve the path stream, live type and slide geometry."""

from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile

import pytest
from harness import exports
from harness.scene import Box, Scene
from pptx import Presentation
from pptx.util import Pt
from pypdf import PdfReader


def figure(title="A & B", width=600):
    scene = Scene(width, 400, title)
    layer = scene.layer("outer", "node", 'Axon "A" & B')
    layer.rect(Box(10, 10, 110, 120), "123456")
    layer.oval(300, 200, 80, 60, "8899AA", "ABCDEF", opacity=0.75)
    return scene


def test_export_reuses_prepared_svg_and_keeps_native_paths(tmp_path, monkeypatch):
    from reportlab import rl_config

    original = rl_config.useA85
    scene = figure()
    svg = exports.svg_text(scene)
    monkeypatch.setattr(exports, "svg_text", lambda _: pytest.fail("Regenerated SVG"))
    exports.write_set(scene, tmp_path, svg=svg)
    assert (tmp_path / "figure.svg").read_text(encoding="utf8") == svg
    pdf = PdfReader(tmp_path / "figure.pdf").pages[0]
    assert [str(f) for f in pdf["/Contents"]["/Filter"]] == ["/FlateDecode"]
    content = pdf.get_contents().get_data()
    assert all(command in content for command in (b" m ", b" l ", b" c ", b" h"))
    assert rl_config.useA85 == original
    deck = Presentation(tmp_path / "figure.pptx")
    assert len(deck.slides[0].shapes[0].shapes) == 2
    assert 'Axon "A" & B' in deck.slides[0].shapes[0].name


def test_parallel_templates_do_not_share_content_or_dimensions(tmp_path):
    def save(i):
        scene = figure(["Red", "Blue"][i % 2], 500 + i % 3 * 100)
        scene.layers[0].label = f"Label {i}"
        file = tmp_path / f"slide-{i}.pptx"
        exports.write_powerpoint(scene, file)
        deck = Presentation(file)
        assert deck.core_properties.title == scene.title
        w, h, _ = exports.points_size(scene)
        assert (deck.slide_width, deck.slide_height) == (Pt(w), Pt(h))
        assert deck.slides[0].shapes[0].name.endswith(f"Label {i}")
        with ZipFile(file) as archive:
            assert archive.testzip() is None

    with ThreadPoolExecutor(2) as pool:
        list(pool.map(save, range(8)))

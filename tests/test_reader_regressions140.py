"""The small generated fixtures here are separate from the frozen evaluation cases."""

from unittest.mock import patch

import numpy as np
import pytest
from harness.graph import Graph
from harness.scene import typeface
from harness.sources import extract
from narratives.paper import mechanism
from PIL import Image, ImageDraw, ImageFont
from reconstruction import reconstruct, select
from studio._evidence import weigh
from studio.language import Clarification, parse
from studio.state import Sheet


def test_aligned_guess_keeps_independent_label_and_asks_before_recolour(tmp_path):
    image = Image.new("RGB", (460, 300), "white")
    pen = ImageDraw.Draw(image)
    pen.rectangle((110, 20, 310, 122), "#325569")
    face = ImageFont.truetype(typeface()[0], 27)
    pen.text((210, 168), "Motor", anchor="mt", font=face, fill="#212629")
    words = [{"text": "Motor", "box": [163, 165, 257, 192], "confidence": 0.97}]
    path = tmp_path / "sample.png"
    image.save(path)
    with (
        patch("labels.detect", return_value=(words, [])),
        patch("reconstruction.recognition.refine", side_effect=lambda _, x, y: (x, y)),
    ):
        result = reconstruct(path)
    layer = select(result, point=(140, 80))[0]
    word = result.report["labels"][0]
    assert layer != word["id"] and word["layer_id"] == word["id"]
    assert result.scene.get(layer).label == "Motor"
    sheet = Sheet(graph=Graph.model_validate(result.scene))
    facts = weigh(result.report, sheet)
    assert layer in facts.guessed
    with pytest.raises(Clarification) as caught:
        parse(sheet, "Make the motor red", evidence=facts)
    assert caught.value.guessed and caught.value.candidates == (layer,)
    for prompt in ("把Motor改成红色", "Make the motor red"):
        with pytest.raises(Clarification) as issue:
            parse(sheet, prompt, evidence=facts)
        answer = {issue.value.key: layer}
        step = parse(sheet, prompt, evidence=facts, clarifications=answer)[0]
        assert step.ids == (layer,)
    # Explicit IDs distinguish the lettering itself when the name is shared.
    assert parse(sheet, "Make " + word["id"] + " red", evidence=facts)[0].ids == (
        word["id"],
    )


def test_regular_flat_symbol_grid_can_be_grouped_without_losing_ink(tmp_path):
    image = Image.new("RGB", (500, 410), "white")
    draw = ImageDraw.Draw(image)
    for i in range(11, 490, 15):
        for j in range(14, 399, 15):
            draw.rectangle(
                (i - 4, j - 4, i + 4, j + 4), "#3A6879" if i % 2 else "#CB6543"
            )
    path = tmp_path / "grid.png"
    image.save(path)
    result = reconstruct(path, ocr=False)
    np.testing.assert_array_equal(result.index > 0, np.asarray(image).min(axis=2) < 255)
    assert len(result.report["objects"]) < 600
    assert any("grouped" in warning for warning in result.report["warnings"])


def test_scattered_specks_still_refused(tmp_path):
    image = Image.new("RGB", (840, 640), "white")
    draw = ImageDraw.Draw(image)
    rng = np.random.default_rng(7)
    for x, y in rng.integers([10, 10], [830, 630], (1500, 2)):
        draw.rectangle((x - 1, y - 1, x + 1, y + 1), "#031622")
    path = tmp_path / "specks.png"
    image.save(path)
    with pytest.raises(ValueError, match="contours|texture"):
        reconstruct(path, ocr=False)


def test_plain_engineering_nouns_and_conditions(tmp_path):
    path = tmp_path / "report.txt"
    path.write_text(
        "In panel samples, surface roughness increased drag.", encoding="utf8"
    )
    spec = mechanism(extract(path))
    assert spec and len(spec.relations) == 1
    assert "in panel samples" in spec.relations[0].label.casefold()
    for control in (
        "Surface roughness might increase drag.",
        "Surface roughness did not increase drag.",
    ):
        path.write_text(control, encoding="utf8")
        assert mechanism(extract(path)) is None

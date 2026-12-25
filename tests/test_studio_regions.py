"""High-density picture review and selective retracing in the local editor."""

from io import BytesIO

import pytest
import test_desktop_flow
import test_workbench
from PIL import Image, ImageDraw
from pydantic import ValidationError

local = test_workbench.local
page = test_desktop_flow.page


def dense_picture():
    image = Image.new("RGB", (560, 360), "white")
    pen = ImageDraw.Draw(image)
    pen.rectangle((35, 46, 340, 290), fill="#426AB3")
    for y in range(65, 270, 16):
        for x in range(55, 330, 16):
            pen.rectangle((x, y, x + 5, y + 6), fill="white")
    pen.ellipse((400, 170, 500, 270), fill="#AB4317")
    buf = BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def test_studio_reading_budget_matches_replay():
    from reconstruction.model import MAX_EDITS
    from studio.routes import Reviewed

    changes = [{"op": "text", "ids": ["obj_001"], "text": "A"}] * MAX_EDITS
    assert len(Reviewed(expected=1, digest="0" * 64, changes=changes).changes) == 512
    with pytest.raises(ValidationError):
        Reviewed(expected=1, digest="0" * 64, changes=changes + changes[:1])


def test_retrace_is_local_and_undoable(local, monkeypatch):
    monkeypatch.setattr("reconstruction.paint.MAX_SHAPE_OPS", 150)
    opened = local.post("/api/import?kind=png&ocr=false", content=dense_picture())
    assert opened.status_code == 200, opened.text[:250]
    initial = opened.json()
    path = "/api/projects/" + initial["key"]
    (region,) = local.get(path + "/review").json()["simplified"]
    target = region["id"]
    assert target.startswith("obj_")
    result = local.post(
        path + "/correct",
        json={"expected": 1, "change": {"op": "retrace", "ids": [target]}},
    )
    assert result.status_code == 200, result.text[:250]
    assert result.json()["revision"] == 2

    def other(doc):
        return [o for o in doc["objects"] if o["id"] != target]

    assert other(result.json()) == other(initial)
    assert not local.get(path + "/review").json()["simplified"]
    assert local.post(path + "/jump", json={"target": "undo", "expected": 2}).is_success
    assert local.get(path + "/review").json()["simplified"] == [region]


@test_desktop_flow.pytestmark
def test_retrace_from_review_panel(page, monkeypatch):
    from playwright.sync_api import expect

    monkeypatch.setattr("reconstruction.paint.MAX_SHAPE_OPS", 150)
    page.locator("nav [data-panel=files]").click()
    page.get_by_text("Slide and recognition settings", exact=True).click()
    page.get_by_label("Recognize text (OCR)").uncheck()
    page.locator('input[accept*=".png"]').first.set_input_files(
        {"name": "texture.png", "mimeType": "image/png", "buffer": dense_picture()}
    )
    expect(page.locator("#art [data-key^=obj_]").first).to_be_visible()
    page.locator("nav [data-panel=review]").click()
    link = page.locator("#margin .proposed-parts button")
    expect(link).to_have_count(1)
    link.click()
    expect(link).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Retrace this region").click()
    expect(page.get_by_text("Simplified regions", exact=False)).to_have_count(0)
    expect(page.locator("#undo")).to_be_enabled()
    page.locator("#undo").click()
    expect(page.locator("#redo")).to_be_enabled()
    page.locator("nav [data-panel=review]").click()
    expect(link).to_have_count(1)


def test_a_traced_silhouette_is_not_stretched_as_a_connector():
    from harness.graph import Graph
    from harness.scene import Box, Layer
    from studio.edit import apply
    from studio.state import Sheet, Step

    left = Layer("obj_001", "node", "Left", Box(20, 30, 180, 80))
    right = Layer("obj_002", "node", "Right", Box(100, 30, 220, 110))
    arrow = Layer(
        "obj_003",
        "edge",
        "Arrow candidate",
        Box(110, 40, 5, 8),
        source=left.id,
        target=right.id,
    )
    for layer in (left, right, arrow):
        layer.rect(layer.frame, "228BAB", 1, "Outline")
    sheet = Sheet(
        graph=Graph(
            w=400, h=220, title="Overlapping shapes", layers=[left, right, arrow]
        )
    )
    result = apply(sheet, [Step(op="move", ids=(left.id,), dx=12, dy=0)]).sheet
    assert result.objects[left.id] != sheet.objects[left.id]
    assert result.objects[arrow.id] == sheet.objects[arrow.id]
    assert arrow.id in result.review

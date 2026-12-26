"""Studio's new workspace entries open on an ordinary offline installation."""

import os
import sys
from pathlib import Path

import pytest
import test_desktop_flow
import test_workbench

page = test_desktop_flow.page
local = test_workbench.local

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))


@pytest.mark.parametrize("subject", ["muscle", "nephron", "retina"])
def test_layer_names_and_worksheets(local, tmp_path, subject):
    from harness.sources import read_json
    from studio.history import active
    from studio.library import project

    ids = None
    for language in ["en", "zh", "blank"]:
        body = dict(subject=subject, language=language)
        preview = local.get(f"/api/teaching/{subject}/{language}.png")
        assert preview.is_success and preview.content.startswith(b"\x89PNG")
        doc = local.post("/api/teaching", json=body).json()
        folder = project(tmp_path, doc["key"])
        graph = active(folder).graph
        spec = read_json(folder / "teaching.json")
        assert spec["recipe"] == body and spec["independent_review"] == "pending"
        assert all(a["id"] in spec["layers"] for a in spec["objects"])
        assert ids is None or list(spec["layers"]) == ids
        ids = list(spec["layers"])
        for obj in graph.layers:
            for mark in obj.marks:
                if mark.text:
                    b = mark.box
                    assert (
                        b.x >= 0
                        and b.x + b.w <= graph.w
                        and b.y >= 0
                        and b.y + b.h <= graph.h
                    )
                    if language == "blank" and obj.id.startswith("label-"):
                        assert mark.text.isdigit()


@pytest.mark.skipif(not os.environ.get("SCI_VECTOR_BROWSER"), reason="Requires Chrome")
def test_restored_warning_survives_lazy_panel(page, local, tmp_path):
    from playwright.sync_api import expect
    from test_transfer import archive

    _, data = archive(local, tmp_path)
    source = tmp_path / "sample.zip"
    source.write_bytes(data)

    def transfer():
        page.locator("[data-panel=tools]").click()
        page.locator("[data-tool=transfer]").click()

    transfer()
    page.locator("#margin input[type=file]").set_input_files(source)
    expect(page.locator("#margin")).to_contain_text("Restored · v2", timeout=30000)
    expect(page.locator("#margin")).to_contain_text("coordinates are missing")
    transfer()
    expect(page.locator("#margin")).to_contain_text("coordinates are missing")
    page.locator("#undo").click()
    expect(page.locator("#revision")).to_have_text("Fig. 1", timeout=30000)
    transfer()
    expect(page.locator("#margin h2")).to_have_text("Project transfer")
    expect(page.locator("#margin")).not_to_contain_text("Restored · v2")


@pytest.mark.skipif(not os.environ.get("SCI_VECTOR_BROWSER"), reason="Requires Chrome")
def test_workshop_in_browser(page, tmp_path):
    from playwright.sync_api import expect

    page.set_default_timeout(60000)

    def switch(key):
        page.locator("[data-panel=tools]").click()
        page.locator("[data-tool=" + key + "]").click()

    switch("teaching")
    page.get_by_label("Labels", exact=True).select_option("zh")
    page.get_by_label("Study", exact=True).select_option("retina")
    page.get_by_role("button", name="Open as a new project").click()
    expect(page.locator("#art #ganglion-1")).to_be_visible()
    switch("discussion")
    page.get_by_label("Target object").select_option("ganglion-1")
    page.get_by_label("Reviewer code").fill("QA")
    page.get_by_label("Comment", exact=True).fill("Check the caption")
    page.get_by_role("button", name="Add local note").click()
    expect(page.locator(".note-body")).to_contain_text("Check the caption")
    switch("transfer")
    page.get_by_role("button", name="Export private project").click()
    expect(page.locator("#delivery-mode")).to_have_value("project")
    switch("extensions")
    with page.expect_download() as link:
        page.get_by_role("button", name="Download example").click()
    path = tmp_path / "example-pack.json"
    link.value.save_as(path)
    page.locator("#margin input[type=file]").set_input_files(path)
    page.get_by_role("button", name="Validate & install").click()
    expect(page.locator("#margin")).to_contain_text("Example material")
    page.get_by_role("button", name="Disable", exact=True).click()
    expect(page.get_by_role("button", name="Enable", exact=True)).to_be_visible()
    switch("study")
    expect(page.get_by_label("Elevation (°)")).to_have_value("27")
    page.get_by_label("Subject", exact=True).select_option("cell")
    expect(page.get_by_label("Elevation (°)")).to_have_value("41")
    for width in (1440, 1024, 890, 390, 320):
        page.set_viewport_size({"width": width, "height": 900})
        assert page.locator("nav").evaluate("(n)=>n.scrollWidth<=n.offsetWidth+1")
        assert page.locator("#margin").evaluate("(n)=>n.scrollWidth<=n.clientWidth+1")

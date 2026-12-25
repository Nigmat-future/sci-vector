"""Public proofs and private workspace exports use separate data boundaries."""

import json
import os
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
import test_desktop_flow
import test_workbench
from PIL import Image
from pptx import Presentation
from pypdf import PdfReader

local = test_workbench.local
page = test_desktop_flow.page
RAW = {"Content-Type": "application/octet-stream"}


def submit(local, url, mode="share", expected=1, **extra):
    return local.post(
        url + "/deliver", json={"mode": mode, "expected": expected, **extra}
    )


def graph(local, text="Visible"):
    from harness.graph import Graph
    from harness.scene import Box, Scene

    scene = Scene(720, 360, "private-title")
    scene.layer("private-label", "node", "sensitive metadata").text(
        "Do not distribute", 360, 25, 22, "000000", name="secret-mark"
    )
    scene.layer("paper", "ground", "Private author").rect(Box(0, 0, 720, 360), "FFFFFF")
    scene.layer("public", "node", "Author Name").text(text, 360, 180, 24, "000000")
    scene.layer("hidden", "node", "Hidden").text("Hidden label", 360, 275, 22, "000000")
    art = Graph.model_validate(scene).model_dump_json().encode()
    post = local.post("/api/import?kind=json", content=art, headers=RAW)
    assert post.status_code == 200, post.text[:150]
    return "/api/projects/" + post.json()["key"]


def test_share_archives_visible_pixels_only(local, tmp_path):
    url = graph(local)
    folder = tmp_path / url.split("/")[-1]
    info = {
        "items": [
            {"credit": "Dr. Chan • DOI 10.1234/abc"},
            {"credit": "C:/Users/Private"},
        ]
    }
    (folder / "scene-source.json").write_text(json.dumps(info))
    edit = local.post(
        url + "/edit",
        json={"expected": 1, "steps": [{"op": "hide", "ids": ["hidden"]}]},
    )
    assert edit.status_code == 200, edit.text[:200]
    assert local.get(url + "/sharing?expected=1").status_code == 400
    suggestions = local.get(url + "/sharing?expected=2").json()
    assert suggestions["hidden"] == 1
    assert suggestions["credits"] == "Dr. Chan • DOI 10.1234/abc"
    assert submit(local, url, expected=2).status_code == 400
    assert (
        submit(local, url, expected=2, reviewed=True, only=["public"]).status_code
        == 400
    )
    response = submit(
        local, url, expected=2, reviewed=True, credits=suggestions["credits"]
    )
    assert response.status_code == 200, response.text[:240]
    with ZipFile(BytesIO(local.get(response.json()["zip"]).content)) as archive:
        assert set(archive.namelist()) == {
            "figure.png",
            "figure.pdf",
            "figure.pptx",
            "CREDITS.txt",
        }
        assert archive.read("CREDITS.txt").decode().strip() == suggestions["credits"]
        proof = archive.read("figure.png")
        with Image.open(BytesIO(proof)) as image:
            assert image.mode == "RGB"
            assert image.crop((0, 0, 3000, 450)).getextrema() == ((255, 255),) * 3
            assert image.crop((0, 950, 3000, 1500)).getextrema() == ((255, 255),) * 3
            assert image.getextrema()[0][0] < 20
        assert (
            not PdfReader(BytesIO(archive.read("figure.pdf"))).pages[0].extract_text()
        )
        with ZipFile(BytesIO(archive.read("figure.pptx"))) as ppt:
            assert ppt.read("ppt/media/image1.png") == proof
            assert not any("notesSlides/" in name for name in ppt.namelist())
            data = b" ".join(ppt.read(name) for name in ppt.namelist())
            for secret in (
                b"private-",
                b"secret-mark",
                b"sensitive metadata",
                b"Hidden label",
                b"Do not distribute",
                b"Author Name",
                b"SciVector.Checkout",
            ):
                assert secret not in data


@pytest.mark.parametrize(
    "path",
    [
        r"C:\Private\figure.png",
        "/Users/name/file",
        "file:///tmp/secret",
        "/home/researcher/paper.pdf",
        r"\\server\research",
    ],
)
def test_path_review(local, path):
    url = graph(local, path)
    assert local.get(url + "/sharing?expected=1").json()["paths"] == ["public"]
    assert submit(local, url, reviewed=True).status_code == 400


def test_share_notes_and_supplementary_slides_do_not_escape(local, monkeypatch):
    from pptx.util import Inches

    deck = Presentation()
    for label in ("A visible title", "Hidden private slide"):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        slide.shapes.add_textbox(
            Inches(1), Inches(1), Inches(5), Inches(1)
        ).text = label
        slide.notes_slide.notes_text_frame.text = "Private note"
    buf = BytesIO()
    deck.save(buf)
    load = local.post("/api/import?kind=pptx", headers=RAW, content=buf.getvalue())
    assert load.status_code == 200, load.text[:220]
    url = "/api/projects/" + load.json()["key"]
    assert submit(local, url, reviewed=True, credits="/home/person").status_code == 400
    response = submit(local, url, reviewed=True)
    assert response.status_code == 200, response.text[:230]
    data = local.get(response.json()["files"]["figure.pptx"]).content
    copy = Presentation(BytesIO(data))
    assert len(copy.slides) == 1
    assert not copy.slides[0].has_notes_slide
    original = submit(local, url, "office").json()
    assert original["native"]
    assert not original["open_pptx"]
    if os.name == "nt":
        monkeypatch.setattr(
            os, "startfile", lambda p: pytest.fail("Launched original deck")
        )
        assert local.post(original["desktop"] + "pptx").status_code == 400


def test_project_preserves_history_without_recursive_exports(local, tmp_path):
    from studio.library import snapshot

    source = (test_workbench.ROOT / "examples/composition/membrane.json").read_bytes()
    initial = local.post("/api/import?kind=json", content=source, headers=RAW).json()
    key = initial["key"]
    url = "/api/projects/" + key
    step = {"op": "move", "ids": ["middle"], "dx": 5}
    assert (
        local.post(url + "/edit", json={"expected": 1, "steps": [step]}).status_code
        == 200
    )
    (tmp_path / key / "lineage.json").write_text(
        '{"parent":"aa00000000000000","revision":1}'
    )
    (tmp_path / key / "unrelated.txt").write_text("Exclude me")
    assert submit(local, url, "office", expected=2).status_code == 200
    assert submit(local, url, "project").status_code == 400
    response = submit(local, url, "project", expected=2)
    assert response.status_code == 200, response.text[:200]
    with ZipFile(BytesIO(local.get(response.json()["zip"]).content)) as archive:
        assert not any("exports/" in n or "unrelated" in n for n in archive.namelist())
        assert archive.read("scene.json") == source
        assert archive.read("graph.json") == archive.read(
            key + "/revisions/000002/graph.json"
        )
        assert archive.read("scene-source.json") == archive.read(
            key + "/scene-source.json"
        )
        assert archive.read("lineage.json") == archive.read(key + "/lineage.json")
        manifest = json.loads(archive.read("workspace.json"))
        assert manifest["revision"] == 2 and "middle" in manifest["layers"]
        archive.extractall(tmp_path / "restored")
    assert snapshot(tmp_path / "restored" / key) == snapshot(tmp_path / key)


@pytest.mark.skipif(os.name != "nt", reason="Windows desktop actions")
def test_desktop_open_is_session_scoped_and_checks_integrity(
    local, tmp_path, monkeypatch
):
    paths = []
    monkeypatch.setattr(os, "startfile", lambda p: paths.append(Path(p)))
    url = graph(local)
    response = submit(local, url, "office").json()
    prefix = response["desktop"]
    assert local.post(prefix + "pptx").status_code == 200
    assert local.post(prefix + "folder").status_code == 200
    assert paths[0] == paths[1] / "figure.pptx"
    assert paths[1].resolve().is_relative_to(tmp_path.resolve())
    paths[0].write_bytes(b"changed")
    assert local.post(prefix + "pptx").status_code == 400
    assert local.post(prefix + "anything.exe").status_code == 422
    assert local.post(url + "/open/" + "0" * 16 + "/pptx").status_code == 400
    assert len(paths) == 2


def test_print_preset_explicit_and_validated(local):
    api = "/api/preferences/print"
    assert local.get(api).status_code == 400
    values = {"width_mm": 144.5, "min_font_pt": 6, "dpi": 350}
    assert local.post(api, json=values).status_code == 200
    assert local.post(api, json={"width_mm": -10}).status_code == 400
    assert local.post(api, json={"icc": "/tmp/Profile"}).status_code == 422
    saved = local.get(api).json()
    assert all(saved[k] == v for k, v in values.items())


@test_desktop_flow.pytestmark
def test_copy_choices_and_versioned_downloads(page):
    from playwright.sync_api import expect

    page.locator("[data-panel=export]").click()
    mode = page.locator("#delivery-mode")
    mode.select_option("share")
    submit = page.locator("#deliver")
    expect(submit).to_be_disabled()
    checkbox = page.get_by_label("I checked the figure and credits")
    checkbox.check()
    page.get_by_label("Public credits in the ZIP").fill("Study DOI 10.1234/abc")
    expect(submit).to_be_disabled()
    checkbox.check()
    submit.click()
    expect(page.locator("#files")).to_contain_text("CREDITS.txt", timeout=60000)
    with page.expect_download() as result:
        page.get_by_role("button", name="Download all files").click()
    assert result.value.suggested_filename == "Scientific figure-v1-share.zip"
    mode.select_option("project")
    submit.click()
    expect(page.locator("#files")).to_contain_text("REOPEN.txt", timeout=60000)
    with page.expect_download() as result:
        page.get_by_role("button", name="Download PPTX", exact=True).click()
    assert result.value.suggested_filename.endswith("-v1.pptx")
    mode.select_option("print")
    page.get_by_label("Width (mm)").fill("123")
    page.get_by_role("button", name="Save preset").click()
    expect(page.locator("#message")).to_contain_text("Print preset saved")
    page.get_by_label("Width (mm)").fill("88")
    page.get_by_role("button", name="Use saved preset").click()
    expect(page.get_by_label("Width (mm)")).to_have_value("123")

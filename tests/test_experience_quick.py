"""Bilingual prompts, immutable revisions, cooperative interruption and landing screen."""

import hashlib
import json
import sys
from pathlib import Path
from threading import Event, Thread

import pytest
import test_desktop_flow
import test_workbench

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))

from quick import recommend, route
from spatial.examples import vesicle
from spatial.model import Recipe

page = test_desktop_flow.page
local = test_workbench.local


@pytest.mark.parametrize(
    "brief,source,task",
    [
        (
            "帮我画一个囊泡剖面，露出膜和内部颗粒，用于组会。给我能在 PPT 里单独改色的版本。",
            None,
            "spatial",
        ),
        ("Draw a vesicle cutaway I can recolor in PowerPoint.", None, "spatial"),
        ("Draw a vesicle uptake pathway", None, "compose"),
        ("画1AOI，突出 DNA", None, "structures"),
        ("Highlight DNA", "structure.cif", "structures"),
        ("Take this apart in an exploded view", None, "explode"),
        ("把复合体拆开", None, "explode"),
        ("这页右边第二个受体改蓝", None, "edit"),
        ("Make the second receptor blue", None, "edit"),
        ("Keep annotations", "slide.pptx", "edit"),
        ("用这篇论文画机制图", None, "evidence"),
        ("Draw a mechanism for this paper", "manuscript.pdf", "evidence"),
        ("把这张图做成能编辑的 PPT", None, "reconstruct"),
        ("Build editable layers", "example.jpg", "reconstruct"),
        ("Show a kidney cross-section for a cover", None, "spatial"),
    ],
)
def test_routes(brief, source, task):
    assert route(brief, source)["task"] == task


def test_a_brief_names_a_finished_illustration():
    def drawn(brief):
        return (route(brief)["illustration"] or {}).get("name")

    assert drawn("帮我画一个囊泡剖面，用于组会") == "vesicle"
    assert drawn("画一个突触") == "synapse"
    assert drawn("Draw an epithelial tissue block") == "tissue"
    assert drawn("Draw an animal cell") == "cell"
    assert drawn("Draw a vesicle uptake pathway") is None
    assert drawn("画1AOI，突出 DNA") is None


def test_focus_geometry_and_margin():
    original = vesicle()
    result = recommend(original, "talk", ["cargo-1"])
    assert len(result["views"]) == 3
    winner = result["views"][result["selected"]]
    assert winner["margin"] > 0.02 and "cargo-1" not in winner["missing"]
    rec = Recipe.model_validate(result["recipe"])
    assert rec.items == original.items and rec.cuts == original.cuts
    with pytest.raises(ValueError, match="focus"):
        recommend(original, focus=["non-existent"])


def test_revise_without_search_or_overwrite(tmp_path, monkeypatch):
    import sci_vector

    old = tmp_path / "初稿"
    new = tmp_path / "只改两处"

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["sci_vector.py", "quick", *map(str, args)])
        return sci_vector.main()

    assert run("画囊泡剖面", "--compare", "-o", old) == 0

    def signature():
        return {
            f.name: hashlib.sha256(f.read_bytes()).hexdigest() for f in old.iterdir()
        }

    first = signature()
    assert "view-3.png" in first
    assert run("--from", old, "--color", "cargo-8=215499", "-o", new) == 2
    assert not new.exists()
    assert (
        run(
            "--from", old, "--color", "cargo-0=215499", "--cut-offset", "0.6", "-o", new
        )
        == 0
    )
    assert not list(new.glob("view-*.png"))
    expected = json.loads((old / "scene.json").read_bytes())
    expected["cuts"][0]["offset"] = 0.6
    next(x for x in expected["items"] if x["id"] == "cargo-0")["color"] = "215499"
    assert json.loads((new / "scene.json").read_bytes()) == expected
    assert run("--from", new, "-o", old) == 2 and first == signature()
    assert (new / "comparison.png").is_file()
    report = json.loads((new / "project.json").read_bytes())
    assert report["office"] == "not tested" and report["revision"] == 2


def test_cancel_stops_publish_and_preserves_prior_project(local, monkeypatch):
    import quick
    from studio.jobs import checkpoint

    ready = Event()
    wait = Event()
    key = "b" * 32
    project = test_workbench.create(local)
    original = local.get(project).json()

    def delayed(*args, **kwargs):
        checkpoint("Measuring draft")
        ready.set()
        wait.wait(timeout=15)
        checkpoint()
        raise AssertionError("Cancelled job ran to completion")

    monkeypatch.setattr(quick, "recommend", delayed)
    result = []

    def request():
        result.append(
            local.post(
                "/api/spatial/recommend",
                content=vesicle().model_dump_json().encode(),
                headers={"Content-Type": "application/octet-stream", "X-SV-Job": key},
            )
        )

    thread = Thread(target=request)
    thread.start()
    try:
        assert ready.wait(timeout=10)
        assert local.get("/api/jobs/" + key).json()["stage"] == "Measuring draft"
        assert local.post("/api/jobs/" + key + "/cancel", json={}).json()["active"]
    finally:
        wait.set()
        thread.join(15)
    assert result[0].status_code == 400 and "Cancelled" in result[0].text
    assert local.get(project).json() == original


@test_desktop_flow.pytestmark
def test_quick_start_and_resume(page):
    from playwright.sync_api import expect

    expect(
        page.get_by_role("button", name="Open your figure", exact=True)
    ).to_be_visible()
    page.get_by_role("button", name="Start with a description", exact=True).click()
    page.get_by_label("Brief", exact=True).fill(
        "帮我画一个囊泡剖面，用于组会。要能在 PPT 里单独改色。"
    )
    page.get_by_role("button", name="Suggest a first draft").click()
    expect(page.locator("#art #cargo-1")).to_be_visible(timeout=150000)
    expect(page.locator("#message")).to_contain_text("Schematic illustration")
    page.evaluate("localStorage.clear()")
    page.reload()
    expect(page.locator("#art #cargo-1")).to_be_visible(timeout=20000)
    expect(page.locator(".first-steps")).to_have_count(0)

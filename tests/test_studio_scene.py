"""Browser uploads are self-contained. Source recipes stay in the local project."""

import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import test_desktop_flow
import test_workbench

local = test_workbench.local
page = test_desktop_flow.page
SAMPLES = Path(__file__).resolve().parents[1] / "examples/composition"
IMPORT = "/api/import?kind=json"
RAW = {"Content-Type": "application/octet-stream"}


def test_import_edit_export_and_download_original(local, tmp_path):
    content = (SAMPLES / "membrane.json").read_bytes()
    opened = local.post(IMPORT + "&name=Plate", content=content, headers=RAW)
    assert opened.status_code == 200, opened.text[:300]
    initial = opened.json()
    url = "/api/projects/" + initial["key"]
    assert initial["scene"] and initial["name"] == "Plate" and initial["revision"] == 1
    assert initial["warnings"] and not initial["reference"]
    items = {i["id"]: i for i in initial["objects"]}
    assert items["paper"]["locked"] and not items["focus"]["locked"]
    assert items["membrane"]["visible_count"] > 1
    assert "Vesicle in section" in local.get(url + "/art").text
    record = json.loads((tmp_path / initial["key"] / "scene-source.json").read_bytes())
    assert any(row.get("points_to") == "membrane" for row in record["items"])
    request = {"expected": 1, "steps": [{"op": "move", "ids": ["middle"], "dx": 5}]}
    changed = local.post(url + "/edit", json=request)
    assert changed.status_code == 200, changed.text[:300]
    assert changed.json()["changed"] == ["middle"]
    assert local.get(url).json()["scene"]
    original = local.get(url + "/scene")
    assert original.content == content
    assert "scene.json" in original.headers["content-disposition"]
    result = local.post(url + "/deliver", json={"mode": "office", "expected": 2}).json()
    with ZipFile(BytesIO(local.get(result["zip"]).content)) as bundle:
        assert "figure.pptx" in bundle.namelist()
        assert not {"scene.json", "scene-source.json"} & set(bundle.namelist())
        # Graphs remain independent imports with no access to the recipe.
        again = local.post(
            IMPORT, content=bundle.read("graph.json"), headers=RAW
        ).json()
    assert not again["scene"] and again["revision"] == 1
    assert local.get("/api/projects/" + again["key"] + "/scene").status_code == 404


def test_scene_upload_never_reads_paths(local, monkeypatch):
    def reject(*_):
        raise AssertionError(
            "Reject the whole recipe before rendering or resolving inputs."
        )

    monkeypatch.setattr("composition.scene.assemble", reject)
    plan = json.loads((SAMPLES / "leaf.json").read_bytes())
    plan["items"].append(
        {
            "id": "local",
            "kind": "graph",
            "file": "assets/other.json",
            "box": [10, 10, 200, 200],
            "origin": "schematic",
            "credit": "Another drawing",
        }
    )
    response = local.post(IMPORT, content=json.dumps(plan).encode(), headers=RAW)
    assert response.status_code == 400
    detail = response.json()["detail"]
    assert "scene scene.json" in detail and "graph.json" in detail
    assert local.get("/api/projects").json() == []


def test_scene_limits_and_rejections_are_atomic(local):
    source = (SAMPLES / "leaf.json").read_bytes()
    for raw in (
        source + b" " * 1_048_576,
        source.replace(b'"leaf-section"', b'"unknown-motif"'),
        source[:-60],
    ):
        response = local.post(IMPORT, content=raw, headers=RAW)
        assert response.status_code == 400
    assert local.get("/api/projects").json() == []


@test_desktop_flow.pytestmark
def test_file_picker_and_recipe_download(page):
    from playwright.sync_api import expect

    sample = SAMPLES / "leaf.json"
    files = page.locator("nav [data-panel=files]")
    files.click()
    expect(
        page.get_by_text(
            "Open a figure graph or a self-contained scene recipe as JSON."
        )
    ).to_be_visible()
    page.locator("input[accept*='.png']").set_input_files(sample)
    expect(page.locator('[data-key="plastid"]')).to_be_visible()
    files.click()
    with page.expect_download() as result:
        page.get_by_role("button", name="Download original recipe").click()
    assert result.value.suggested_filename == "scene.json"
    assert result.value.path().read_bytes() == sample.read_bytes()

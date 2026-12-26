"""End-to-end checks for the offline, batch publication sheet."""

from __future__ import annotations

import csv
import json
from hashlib import sha256

import pytest
from figure_tools import journal_sheet as sheet
from harness.graph import save_scene
from harness.scene import Box, Scene
from publication import Profile, preflight
from pypdf import PdfReader


def sample(folder, name="panel", title="Scaling study"):
    dest = folder / name
    dest.mkdir()
    scene = Scene(720, 420, title)
    scene.layer("paper", "extra", "Background").rect(Box(0, 0, 720, 420), "FFFFFF")
    lines = scene.layer("annotation", "node", "Test annotation", Box(10, 10, 680, 385))
    lines.text("Scale A", 220, 180, 18, "111111")
    lines.line([(95, 96), (192, 96)], "111111", width=0.55)
    path = dest / "graph.json"
    save_scene(scene, path)
    return path, scene


def test_graphs_across_widths_are_direct_preflight_results(tmp_path):
    path, scene = sample(tmp_path)
    before = path.read_bytes()
    out = tmp_path / "sheet"
    report = sheet.build([path, path.parent], out, widths=[76.2, 152.4], proof_pdf=True)
    assert report == json.loads((out / "report.json").read_text("utf8"))
    assert len(report["figures"]) == 1 and path.read_bytes() == before
    row = report["figures"][0]
    assert row["sha256"] == sha256(before).hexdigest()
    assert [check["page"] for check in row["checks"]] == [1, 2]
    for i, width in enumerate((76.2, 152.4)):
        expected = preflight(scene, Profile.model_validate(report["profiles"][i]))
        assert row["checks"][i]["report"] == expected
        assert expected["metrics"]["smallest_font_pt"] == pytest.approx(5.4 * (i + 1))
        assert expected["metrics"]["smallest_line_pt"] == pytest.approx(0.165 * (i + 1))
        page = PdfReader(out / "proof.pdf").pages[i]
        assert float(page.mediabox.width) == pytest.approx(width * 72 / 25.4)
        assert float(page.mediabox.height) == pytest.approx(
            width * 72 / 25.4 * 420 / 720
        )
        assert not page.images.keys()
    assert report["summary"] == {"pass": 1, "blocked": 0, "review": 1}
    with (out / "matrix.csv").open(encoding="utf-8-sig", newline="") as stream:
        records = list(csv.DictReader(stream))
    assert records[0]["status"] == "review" and records[1]["status"] == "pass"
    assert "line_too_thin" in records[0]["codes"]
    assert "font_too_small" in records[0]["codes"]
    assert "annotation--" in (out / "index.html").read_text("utf8")


def test_bundle_scan_is_shallow_deterministic_and_safe(tmp_path):
    root = tmp_path / "artist"
    root.mkdir()
    b, _ = sample(root, "beta")
    a, _ = sample(root, "=A1", "</title><script>unsafe()</script>")
    sample(root, ".sv-output-123")
    assert sheet.discover([root, b, a.parent]) == [a, b]
    out = tmp_path / "sheet"
    data = sheet.build([root], out, profiles=["nature-single", "nature-double"])
    assert [x["width_mm"] for x in data["profiles"]] == [89, 183]
    assert data["profiles"][0]["sources"]
    assert sum(data["summary"].values()) == 4
    assert data["proof_pages"] == 0 and not (out / "proof.pdf").exists()
    html = (out / "index.html").read_text("utf8")
    assert html.count("data:image/png;base64,") == 2
    assert html.count('class="check ') == 4
    assert "<script>unsafe()" not in html
    assert "&lt;script&gt;unsafe()" in html
    assert str(tmp_path) not in html
    assert "'=A1" in (out / "matrix.csv").read_text("utf-8-sig")


def test_invalid_graph_and_existing_output_are_never_overwritten(tmp_path):
    path, _ = sample(tmp_path)
    bad = tmp_path / "bad.json"
    bad.write_text("{}", encoding="utf8")
    out = tmp_path / "bundle"
    with pytest.raises(ValueError, match="bad.json"):
        sheet.build([path, bad], out)
    assert not out.exists() and not list(tmp_path.glob(".sv-output-*"))
    out.mkdir()
    (out / "report.json").write_text("leave intact", encoding="utf8")
    with pytest.raises(FileExistsError):
        sheet.build([path], out)
    assert (out / "report.json").read_text("utf8") == "leave intact"


@pytest.mark.parametrize("widths", [[float("nan")], [1], [85, 85], [2000]])
def test_invalid_custom_widths(widths):
    with pytest.raises(ValueError):
        sheet.settings(widths=widths)


def test_missing_inputs_and_profile_selection(tmp_path):
    with pytest.raises(ValueError, match="No graph"):
        sheet.discover([tmp_path])
    with pytest.raises(ValueError, match="Missing graph"):
        sheet.discover([tmp_path / "missing.json"])
    with pytest.raises(ValueError):
        sheet.settings(profiles=["nonexistent"])
    assert [p.width_mm for p in sheet.settings()] == [85, 180]
    assert [p.id for p in sheet.settings(["nature-single"], [89])] == [
        "nature-single",
        "custom",
    ]


def test_cli_review_exit_codes(tmp_path):
    path, _ = sample(tmp_path)
    args = [str(path), "--widths-mm", "76.2"]
    assert sheet.main([*args, "-o", str(tmp_path / "standard")]) == 0
    assert sheet.main([*args, "--strict", "-o", str(tmp_path / "strict")]) == 3
    assert (tmp_path / "strict" / "report.json").is_file()


def test_blocked_cells_never_get_a_proof_page(tmp_path):
    scene = Scene(600, 300, "Off sheet")
    scene.layer("x", "node", "X").rect(Box(700, 700, 160, 88), "123456")
    path = tmp_path / "blank.json"
    save_scene(scene, path)
    out = tmp_path / "proof"
    assert sheet.main([str(path), "--proof-pdf", "-o", str(out)]) == 3
    data = json.loads((out / "report.json").read_text(encoding="utf8"))
    assert data["summary"]["blocked"] == 2 and not (out / "proof.pdf").exists()
    assert all(check["page"] is None for check in data["figures"][0]["checks"])

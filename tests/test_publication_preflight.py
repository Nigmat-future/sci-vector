"""Exercise rule selection, print measurements and failure boundaries."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

SCRIPTS = Path(__file__).resolve().parents[1] / "sci-vector" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from harness.scene import Box, Scene


def panel() -> Scene:
    scene = Scene(720, 420, "Legend test")
    scene.layer("ground", "extra", "").rect(Box(0, 0, 720, 420), "FFFFFF")
    node = scene.layer("one", "node", "Group A", Box(90, 90, 240, 100))
    node.rect(node.frame, "111111")
    node.text("First", 180, 125, 18, "222222")
    node.line([(95, 96), (192, 96)], "FAFAFA", width=0.55)
    return scene


def test_profiles_are_reusable_rule_sets() -> None:
    from publication import Profile, profiles

    presets = {p["id"]: p for p in profiles()}
    assert {
        "single",
        "double",
        "nature-single",
        "nature-double",
        "plos-column",
    } <= presets.keys()
    for preset in presets.values():
        assert Profile.model_validate(preset).model_dump(mode="json") == preset
        assert preset["label"]
    assert presets["nature-single"]["width_mm"] == 89
    assert presets["nature-double"]["width_mm"] == 183
    assert presets["plos-column"]["min_font_pt"] == 8
    assert any("nature.com" in url for url in presets["nature-single"]["sources"])
    assert not presets["single"]["sources"]


@pytest.mark.parametrize(
    "values",
    [
        {"width_mm": float("nan")},
        {"dpi": 0},
        {"dpi": 90.5},
        {"color_mode": "LAB"},
        {"max_font_pt": 3, "min_font_pt": 8},
        {"min_line_pt": -1},
        {"min_contrast": 22},
        {"icc_path": "example.icc"},
        {"min_line": 0.5},
    ],
)
def test_invalid_settings(values: dict[str, str | float]) -> None:
    from publication import Profile

    with pytest.raises(ValidationError):
        Profile.model_validate(values)


def test_uses_local_background_and_final_print_units() -> None:
    from publication import Profile, preflight

    report = preflight(panel(), Profile(width_mm=76.2, min_font_pt=6, min_line_pt=0.2))
    assert report == json.loads(json.dumps(report, allow_nan=False))
    metrics = report["metrics"]
    assert metrics["smallest_font_pt"] == pytest.approx(5.4)
    assert metrics["smallest_line_pt"] == pytest.approx(0.165)
    assert metrics["minimum_text_contrast"] < 1.5
    assert metrics["widest_text_mm"] > 0
    assert {"font_too_small", "line_too_thin", "low_contrast"} <= {
        issue["code"] for issue in report["issues"] if issue.get("layer") == "one"
    }
    assert report["status"] == "review"
    assert "Group A" in report["caption"]
    assert len(report["fonts"][0]["sha256"]) == 64


def test_colour_pairs_and_font_width_are_actionable() -> None:
    from publication import Profile, preflight

    scene = panel()
    layer = scene.get("one")
    layer.rect(Box(95, 135, 30, 40), "FF0000")
    layer.rect(Box(130, 135, 30, 40), "00A000")
    layer.text("Overflow", 323, 160, 21, "FFFFFF")
    layer.marks[-1].box = Box(319, 150, 8, 23)
    report = preflight(scene, Profile())
    codes = {issue["code"] for issue in report["issues"]}
    assert {"text_width", "text_overflow", "cvd_pair"} <= codes
    assert any("FF0000" in msg and "00A000" in msg for msg in report["warnings"])
    screen = report["color_vision"]
    assert set(screen) == {"protanopia", "deuteranopia", "tritanopia"}
    assert any(
        item["simulated_delta_e"] < 15 <= item["normal_delta_e"]
        for item in screen.values()
    )


def test_low_opacity_dark_text_is_not_scored_as_opaque() -> None:
    from publication import Profile, preflight

    scene = panel()
    layer = scene.get("one")
    layer.marks[1].fill = "FFFFFF"
    layer.marks[1].opacity = 0.1
    report = preflight(scene, Profile())
    assert report["metrics"]["minimum_text_contrast"] < 1.5
    assert report["metrics"]["transparent_marks"] == 1


def test_no_silent_font_substitution(tmp_path: Path) -> None:
    from publication import Profile, preflight, publish

    scene = panel()
    scene.get("one").marks[1].text = "A\U0010fffd"
    result = preflight(scene, Profile())
    assert result["status"] == "blocked"
    assert "missing_glyph" in {issue["code"] for issue in result["issues"]}
    with pytest.raises(ValueError, match="U\\+10FFFD"):
        publish(scene, tmp_path / "out", Profile())
    assert not (tmp_path / "out").exists()


def test_font_unavailable_is_reported_by_layer(monkeypatch: pytest.MonkeyPatch) -> None:
    from publication import Profile, preflight, typography

    scene = panel()

    def unavailable(family: str, bold: bool) -> None:
        raise OSError("No usable local font")

    monkeypatch.setattr(typography, "typeface", unavailable)
    result = preflight(scene, Profile())
    assert result["status"] == "blocked"
    assert any(
        i["layer"] == "one" and i["code"] == "font_unavailable"
        for i in result["issues"]
    )


def test_modified_journal_limits_are_not_silent() -> None:
    from publication import Profile, preflight

    scene = panel()
    modified = Profile(id="plos-column", dpi=150, min_font_pt=5, max_height_mm=260)
    report = preflight(scene, modified)
    assert {"journal_dpi", "journal_override"} <= {i["code"] for i in report["issues"]}


def test_rejects_invisible_off_canvas_only_scene(tmp_path: Path) -> None:
    from publication import Profile, preflight, publish

    scene = Scene(200, 130, "Off canvas")
    scene.layer("test", "node", "Hidden").rect(Box(250, 20, 40, 30), "153540")
    assert preflight(scene, Profile())["status"] == "blocked"
    with pytest.raises(ValueError, match="canvas"):
        publish(scene, tmp_path / "out", Profile())
    assert not list(tmp_path.iterdir())


def test_size_guard_before_render(tmp_path: Path) -> None:
    from publication import Profile, preflight, publish

    unsafe = Profile(width_mm=500, dpi=2400)
    with pytest.raises(ValueError, match="pixel"):
        preflight(panel(), unsafe)
    with pytest.raises(ValueError, match="pixel"):
        publish(panel(), tmp_path / "out", unsafe)
    assert not list(tmp_path.iterdir())


def test_cli_registration_and_profile_listing(
    capsys: pytest.CaptureFixture[str],
) -> None:
    from publication import profiles
    from publication.cli import register, run

    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd"))
    args = parser.parse_args(["publish", "--list-profiles"])
    assert run(args) == 0
    assert json.loads(capsys.readouterr().out) == profiles()


def test_every_journal_preset_has_a_source_and_its_own_limits() -> None:
    from publication import Profile, preflight
    from publication.profile import JOURNALS, PRESETS, journal

    assert {"cell-double", "pnas-single", "acs-double", "elsevier-middle", "jcb-page"} <= PRESETS.keys()
    for key in PRESETS:
        rules = journal(key)
        assert (rules is None) == (key in ("single", "double"))
        if rules:
            assert all(u.startswith("https://") for u in PRESETS[key]["sources"])
            assert rules.note in preflight(panel(), Profile(id=key))["notes"]
    assert len({j.name for j in JOURNALS.values()}) == len(JOURNALS)
    thin = preflight(panel(), Profile(id="frontiers-double"))
    assert "line_too_thin" in {i["code"] for i in thin["issues"]}
    coarse = preflight(panel(), Profile(id="elsevier-double", dpi=150))
    assert "journal_dpi" in {i["code"] for i in coarse["issues"]}


def test_comparison_measures_the_same_artwork_at_each_width() -> None:
    from publication.checks import compare
    from publication.profile import PRESETS

    rows = {r["id"]: r for r in compare(panel())}
    assert rows.keys() == PRESETS.keys()
    ratio = rows["nature-double"]["smallest_font_pt"] / rows["nature-single"]["smallest_font_pt"]
    assert ratio == pytest.approx(183 / 89, rel=1e-6)

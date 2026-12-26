"""Re-rendering a section never writes over the source sheet."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))


def recipe(subject):
    return dict(
        subject=subject,
        azimuth=8,
        elevation=32,
        section=-0.2,
        light="right",
        accent="BA6942",
        exclude=[],
    )


@pytest.mark.parametrize("subject", ["cell", "vesicle"])
def test_study_plan_and_reapply(tmp_path, subject):
    from sculpt.adjust import Recipe, plan
    from studio.history import active, index, update
    from studio.library import Create, create
    from studio.state import Step
    from studio.study import migrate

    r = Recipe.model_validate(recipe(subject))
    config = plan(r)
    assert config["azimuth"] == 8 and config["light_side"] == "right"
    assert "BA6942" in next(p.ink for p in config["parts"] if p.id == "membrane")
    folder = tmp_path / create(tmp_path, Create())["key"]
    sheet = active(folder)
    steps = [
        Step(op="move", ids=["receptor-1"], dx=9),
        Step(op="recolor", ids=["receptor-1"], color="227799"),
        Step(op="rename", ids=["receptor-1"], text="Marked site"),
        Step(op="lock", ids=["receptor-1"]),
    ]
    update(folder, steps)
    report = migrate(folder, index(folder), sheet)
    assert report["sheet"] == active(folder)
    assert not report["conflicts"]
    assert set(report["applied"]) == {"receptor-1"}
    update(folder, [Step(op="delete", ids=["receptor-2"])])
    report = migrate(folder, index(folder), sheet)
    assert any("receptor-2" in x for x in report["conflicts"])
    assert "receptor-2" not in active(folder).objects
    assert "receptor-2" in report["sheet"].objects
    assert "receptor-1" in report["sheet"].locked
    assert index(folder).head == 3


def test_reject_incomplete_or_executable_recipe():
    from sculpt.adjust import Recipe

    for bad in [
        {"subject": "cell"},
        dict(recipe("vesicle"), subject="other.py"),
        dict(recipe("cell"), path="script.py"),
        dict(recipe("cell"), section=-100),
    ]:
        with pytest.raises(ValueError):
            Recipe.model_validate(bad)

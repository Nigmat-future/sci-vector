"""Bilingual motion, seekable poses and explicit model requests."""

from __future__ import annotations

import argparse
import json
import runpy
from pathlib import Path

import pytest
from harness.graph import Graph, save_scene
from harness.scene import Box, Scene
from motion import Timeline, bind, cli
from motion.language import describe, storyboard, storyboard_task
from motion.storyboard import Beat, Storyboard, direct
from semantics import task

ROOT = Path(__file__).resolve().parents[1]


def drawing():
    scene = Scene(420, 360, "A ligand and its receptor")
    scene.layer("paper", "ground", "Paper").rect(Box(0, 0, 420, 360), "FFFFFF")
    scene.layer("probe", "node", "Ligand").oval(40, 80, 10, 10, "28674B")
    scene.layer("site", "node", "Receptor").oval(260, 80, 18, 18, "ED6817")
    scene.layer("guide", "edge", "Guide").line(
        [(40, 80), (40, 145), (300, 145)], "0F617B"
    )
    return scene


def test_uptake_sentence_moves_existing_cargo_and_crossfades_authored_states():
    demo = runpy.run_path(str(ROOT / "examples/motion/uptake.py"))
    scene = demo["scene"]()
    before = Graph.model_validate(scene)
    board = storyboard(scene, demo["ZH"])
    assert [b.action for b in board.beats] == ["approach", "enter", "highlight"]
    assert board.beats[0].pace == "slow"
    timeline = direct(scene, board)
    assert timeline == describe(scene, demo["EN"])
    tracks = bind(scene, timeline)
    times = timeline.times()
    for t in times:
        assert tracks["particle"].at(t).y == tracks["rna"].at(t).y
    assert tracks["rna"].at(times[-1]).scale > 1
    assert tracks["pit"].at(0).opacity == tracks["pocket"].at(0).opacity == 0
    assert max(tracks["pit"].at(t).opacity for t in times) == 1
    assert tracks["pit"].at(times[-1]).opacity == 0
    assert tracks["pocket"].at(times[-1]).opacity == 1
    assert scene.get("particle").bounds.cy + tracks["particle"].at(
        times[-1]
    ).y == pytest.approx(scene.get("pocket").bounds.cy)
    assert Graph.model_validate(scene) == before


@pytest.mark.parametrize(
    ("english", "chinese", "action"),
    [
        ("Show the ligand", "让配体出现", "appear"),
        ("Fade out the receptor", "让受体淡出", "fade"),
        ("Move the ligand toward the receptor", "让配体靠近受体", "approach"),
        ("The ligand enters the receptor", "配体进入受体", "enter"),
        ("Bind the ligand to the receptor", "让配体与受体结合", "bind"),
        ("Move the ligand along guide", "配体沿着guide移动", "move-along"),
        ("Highlight the receptor", "突出受体", "highlight"),
        ("Grow the receptor", "放大受体", "grow"),
        ("Pulse the receptor", "让受体脉动", "pulse"),
        ("Swap the ligand for the receptor", "把配体替换为受体", "swap"),
        ("Focus on the receptor", "聚焦于受体", "focus"),
    ],
)
def test_bilingual_actions(english, chinese, action):
    scene = drawing()
    board = storyboard(scene, english)
    assert board == storyboard(scene, chinese)
    assert board.beats[0].action == action
    assert direct(scene, board).duration > 0


def test_guide_direction_and_release_after_binding():
    scene = drawing()
    tl = describe(scene, "Move the ligand along guide")
    frames = tl.tracks["probe"]
    assert [(k.x, k.y) for k in frames] == [(0, 0), (0, 65), (260, 65)]
    tl = describe(
        scene, "Bind the ligand to the receptor, then release it from the receptor"
    )
    frames = tl.tracks["probe"]
    assert frames[1].x == frames[2].x == pytest.approx(192)
    assert frames[-1].x < frames[1].x
    assert tl == describe(scene, "配体与受体结合，随后它脱离受体")
    assert tl == describe(
        scene, "Bind the ligand to the receptor, then it leaves the receptor"
    )


def test_holds_reading_time_and_absolute_poses():
    scene = drawing()
    board = Storyboard(
        beats=(
            Beat(action="appear", subject="probe", caption="A long caption. " * 9),
            Beat(action="swap", subject="probe", target="site", caption="Next."),
        )
    )
    tl = direct(scene, board)
    tracks = bind(scene, tl)
    assert tracks["probe"].at(0).opacity == tracks["site"].at(0).opacity == 0
    assert tracks["site"].at(tl.duration).opacity == 1
    assert tracks["probe"].at(tl.duration).opacity == 0
    assert tl.captions[0].end == tl.captions[1].start > 8


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Never pulse the ligand",
        "不要突出配体",
        "Highlight the ligand and invent a cell",
        "Highlight the missing protein",
        "Show uptake",
        "Pulse the ligand, then melt it",
        "Move the receptor along the ligand",
        "Pulse the receptors",
    ],
)
def test_incomplete_motion_does_not_fall_back_to_reveal(text):
    scene = drawing()
    scene.layer("siteB", "node", "Receptor").oval(210, 220, 18, 18, "ED6817")
    with pytest.raises(ValueError):
        describe(scene, text)


def test_task_rejects_fabricated_art_and_unknown_ids():
    scene = drawing()
    question = storyboard_task(scene, "Draw attention to the probe")
    assert "ops" not in json.dumps(question.data)
    with pytest.raises(task.ModelError):
        question.read('{"beats":[{"action":"draw","subject":"probe"}]}')
    reply = question.read('{"beats":[{"action":"appear","subject":"missing"}]}')
    with pytest.raises(ValueError, match="Unknown"):
        direct(scene, reply)


def test_animation_cli_model_choice_and_folder_replay(tmp_path, capsys, monkeypatch):
    parser = argparse.ArgumentParser()
    cli.register(parser.add_subparsers())
    graph = tmp_path / "source.json"
    save_scene(drawing(), graph)
    args = ["animate", str(graph), "--say", "Pulse the ligand"]
    folder = tmp_path / "task"
    out = tmp_path / "out"
    assert cli.run(parser.parse_args([*args, "--ask", str(folder)])) == 0
    assert json.loads(capsys.readouterr().out)["task"] == str(folder / "task.json")
    reply = '{"beats":[{"action":"pulse","subject":"probe"}]}'
    (folder / "reply.json").write_text(reply)
    providers = []
    monkeypatch.setattr(
        task, "ask", lambda q, provider: providers.append(provider) or q.read(reply)
    )
    for name, choice in [
        ("offline", []),
        ("agent", ["--reply", str(folder)]),
        ("provider", ["--model", "local"]),
    ]:
        output = out / name
        assert cli.run(parser.parse_args([*args, *choice, "-o", str(output)])) == 0
        assert Timeline.model_validate_json(
            (output / "timeline.json").read_bytes()
        ) == describe(drawing(), args[-1])
    assert providers == ["local"]

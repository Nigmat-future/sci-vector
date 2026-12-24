"""Exercise the real scene loader and argparse composition without Office."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "sci-vector" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from harness.scene import Scene
from publication import Profile, publish
from publication.cli import register, run
from studio.document import load_scene, save_scene


def command(*args: str) -> int:
    parser = argparse.ArgumentParser()
    register(parser.add_subparsers(dest="cmd", required=True))
    return run(parser.parse_args(["publish", *args]))


@pytest.fixture
def source(tmp_path: Path) -> Path:
    project = tmp_path / "input"
    project.mkdir()
    scene = Scene(1000, 500, "Schematic")
    label = scene.layer("label", "node", "Test group")
    label.text("Test group", 500, 240, 24, "111111", bold=True)
    graph = project / "graph.json"
    save_scene(scene, graph)
    return graph


def test_preflight_directory_writes_nothing(
    source: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    original = source.read_bytes()
    assert (
        command(str(source.parent), "--profile", "nature-single", "--preflight-only")
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "pass"
    assert report["profile"]["width_mm"] == 89
    assert report["files"] == {}
    assert list(source.parent.iterdir()) == [source]
    assert source.read_bytes() == original


def test_publish_cli_preserves_source_and_hashes_files(
    source: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    original = source.read_bytes()
    out = tmp_path / "paper"
    assert (
        command(
            str(source),
            "-o",
            str(out),
            "--width-mm",
            "101.6",
            "--dpi",
            "300",
            "--color-mode",
            "cmyk",
            "--min-font-pt",
            "8.3",
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["dimensions"]["width_px"] == 1200
    assert report["dimensions"]["height_px"] == 600
    assert report["profile"]["color_mode"] == "CMYK"
    assert report["status"] == "review"
    for name, checksum in report["files"].items():
        assert hashlib.sha256((out / name).read_bytes()).hexdigest() == checksum
    assert source.read_bytes() == original
    with pytest.raises(FileExistsError):
        command(str(source), "-o", str(source))
    assert source.read_bytes() == original


def test_cli_rejects_invalid_requests(source: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    for args in (
        (),
        (str(source),),
        (str(source), "-o", str(out), "--preflight-only"),
        (str(source), "-o", str(out), "--profile", "ghost"),
        (str(source), "-o", str(out), "--width-mm", "nan"),
    ):
        with pytest.raises(ValueError):
            command(*args)
        assert not out.exists()


def test_failure_after_partial_write_cleans_only_staging(
    source: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import publication.export as writer

    def fail(scene: Scene, path: Path, *, width_mm: float) -> None:
        assert path.with_suffix(".png").is_file()
        raise OSError("Simulated full disk")

    monkeypatch.setattr(writer, "write_pdf", fail)
    original = source.read_bytes()
    with pytest.raises(OSError, match="full disk"):
        publish(load_scene(source), tmp_path / "out", Profile())
    assert list(tmp_path.iterdir()) == [source.parent]
    assert source.read_bytes() == original


def test_example_loads_and_is_printed_at_journal_size(
    capsys: pytest.CaptureFixture[str],
) -> None:
    graph = ROOT / "examples" / "publication" / "graph.json"
    assert command(str(graph), "--preflight-only", "--profile", "nature-single") == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "pass"
    assert result["metrics"]["text_count"] >= 2
    assert result["metrics"]["stroke_count"] > 0

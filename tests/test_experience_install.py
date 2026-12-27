"""Exercise only the release Skill ZIP under a throwaway Codex home, offline."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from package_review import ROOT, skill_files


def test_release_version_matches_studio_and_guides():
    skill = ROOT / "sci-vector"
    version = json.loads((skill / "scripts/version.json").read_bytes())["version"]
    studio = (ROOT / "docs/play/import.html").read_text(encoding="utf8")
    assert f'content="Sci Vector Studio {version}"' in studio
    assert f"## V{version}\n" in (skill / "SKILL.md").read_text(encoding="utf8")
    guide = f"docs/v{version}.md"
    assert f"]({guide})" in (ROOT / "README.md").read_text(encoding="utf8")
    assert f"/download/v{version}/Sci-Vector-Web.zip" in (ROOT / guide).read_text(
        encoding="utf8"
    )


@pytest.fixture(scope="module")
def release(tmp_path_factory):
    archive = tmp_path_factory.mktemp("zip") / "sci-vector.zip"
    with ZipFile(archive, "x", ZIP_DEFLATED) as z:
        for p in skill_files():
            z.write(p, p.relative_to(ROOT))
    with ZipFile(archive) as z:
        assert z.testzip() is None
        assert {name.split("/")[0] for name in z.namelist()} == {"sci-vector"}
        assert not any(
            "/.deps/" in name or "/.runtime/" in name for name in z.namelist()
        )
        assert {
            "sci-vector/scripts/version.json",
            "sci-vector/scripts/bootstrap.py",
            "sci-vector/scripts/spatial/examples.py",
        } <= set(z.namelist())
    return archive


def test_the_package_holds_every_file_of_the_skill(release):
    """A new kind of file, such as a picture in the guide, is easily left out."""
    done = subprocess.run(
        ["git", "-c", "core.quotepath=off", "ls-files", "sci-vector"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf8",
        check=False,
    )
    if done.returncode or not done.stdout:
        pytest.skip("Needs a Git checkout")
    with ZipFile(release) as z:
        assert set(done.stdout.split("\n")) - {""} <= set(z.namelist())


@pytest.fixture
def package(release, tmp_path):
    with ZipFile(release) as z:
        z.extractall(tmp_path / "新 下载")
    return tmp_path / "新 下载/sci-vector"


def run(source, *args, stdlib=False, cli=False, expected=0):
    # Run outside the source tree. Even a mistaken default destination stays local.
    cwd = source.parent / "空 工作区"
    cwd.mkdir(exist_ok=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() not in {"PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"}
    }
    env.update(
        CODEX_HOME=str(cwd / "隔离目录"),
        PIP_NO_INDEX="1",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONIOENCODING="utf8",
    )
    script = source / "scripts" / ("sci_vector.py" if cli else "bootstrap.py")
    result = subprocess.run(
        [sys.executable, *(["-S"] if stdlib else []), script, *args],
        cwd=cwd,
        check=False,
        env=env,
        timeout=150,
        capture_output=True,
        encoding="utf8",
    )
    assert result.returncode == expected, (result.stdout[-1200:], result.stderr[-1200:])
    return result


def test_figure_commands_work_outside_the_checkout(package, tmp_path):
    help_text = run(package, "--help", cli=True).stdout
    for name in (
        "scene",
        "editions",
        "orbit",
        "atlas",
        "axial",
        "layer-explorer",
        "colour-proof",
        "journal-sheet",
    ):
        assert name in help_text
    scripts = package / "scripts"
    assert (scripts / "spatial_motion/player.html").is_file()
    assert (scripts / "studio/web/palette.js").is_file()
    assert (scripts / "studio/web/palette.css").is_file()
    assert (scripts / "exploded/recipes/assemblies/bearing.json").is_file()
    lens = tmp_path / "光学组件"
    run(package, "axial", "optics", "-o", lens, cli=True)
    assert json.loads((lens / "verification.json").read_bytes())["status"] == "pass"
    assert (lens / "open-close.html").is_file()
    with ZipFile(lens / "open-close.pptx") as z:
        assert "ppt/slides/slide2.xml" in z.namelist()
    page = tmp_path / "lesson.html"
    run(package, "layer-explorer", lens, "--lang", "zh", "-o", page, cli=True)
    assert 'lang="zh-CN"' in page.read_text("utf8")
    proof = tmp_path / "colours"
    run(package, "colour-proof", lens, "-o", proof, cli=True)
    assert (proof / "proof.pdf").read_bytes().startswith(b"%PDF")
    sizes = tmp_path / "sizes"
    run(
        package,
        "journal-sheet",
        lens,
        "--widths-mm",
        "85",
        "180",
        "-o",
        sizes,
        cli=True,
    )
    assert json.loads((sizes / "report.json").read_bytes())["summary"]["blocked"] == 0


def test_stdlib_doctor_unpacked_without_dependency_imports(package):
    manifest = json.loads((package / "scripts/version.json").read_bytes())
    assert (
        run(package, "--version", stdlib=True, cli=True).stdout.strip()
        == manifest["version"]
    )
    result = run(package, "doctor", stdlib=True, cli=True, expected=1)
    assert "Traceback" not in result.stderr
    data = json.loads(result.stdout)
    assert data["version"] == manifest["version"]
    assert data["repair"]
    assert "fontTools" in data["missing_by_task"]["spatial"]
    assert "rapidocr_onnxruntime" in data["missing_by_task"]["OCR"]
    assert "rapidocr_onnxruntime" not in data["missing_by_task"]["spatial"]
    assert "PowerPoint" in data and "ffmpeg" in data
    assert not (package / ".verified.json").exists()


def install(source, target, expected=0):
    result = run(
        source, "install", "--use-current", "--target", target, expected=expected
    )
    if not expected:
        return json.loads(result.stdout)
    return result


def test_release_install_cache_upgrade_and_failed_sample_rollback(
    package, tmp_path, release
):
    target = tmp_path / "用户 空间/skills/sci-vector"
    version_file = package / "scripts/version.json"
    manifest = json.loads(version_file.read_bytes())
    version_file.write_text(
        json.dumps({**manifest, "version": "1.3.0"}), encoding="utf8"
    )
    first = install(package, target)
    assert first["version"] == "1.3.0" and first["backup"] is None
    assert first["groups"] > 0 and first["recipe"] == "reopened"
    assert first["office"] == "not tested"
    assert Path(json.loads((target / ".python.json").read_bytes())).samefile(
        sys.executable
    )
    assert not (target / ".runtime").exists()
    assert not (target / ".deps").exists()
    receipt = target / ".verified.json"
    verified = receipt.stat().st_mtime_ns
    run(target, "run", "scene", "--help")
    assert receipt.stat().st_mtime_ns == verified
    # The next call must revalidate after a package fingerprint change.
    with (target / "requirements.txt").open("a", encoding="utf8") as f:
        f.write("\n# local environment changed\n")
    run(target, "run", "scene", "--help")
    assert json.loads(receipt.read_bytes())["fingerprint"] != first["fingerprint"]
    run(target, "run", "invalid-subcommand", expected=2)
    assert not receipt.exists()
    run(target, "run", "scene", "--help")
    assert json.loads(receipt.read_bytes())["groups"] > 0

    art = Path("assets/自定义/配色.json")
    (target / art).parent.mkdir(parents=True)
    (target / art).write_text('{"blue":"0055aa"}', encoding="utf8")
    guide = Path("references/notes/自用.md")
    (target / guide).parent.mkdir(parents=True)
    (target / guide).write_text("figure notes", encoding="utf8")
    version_file.write_text(json.dumps(manifest), encoding="utf8")
    upgrade = install(package, target)
    backup = Path(upgrade["backup"])
    assert backup.is_dir() and not backup.is_relative_to(target.parent)
    assert (
        json.loads((backup / "scripts/version.json").read_bytes())["version"] == "1.3.0"
    )
    assert upgrade["version"] == manifest["version"]
    assert (backup / art).read_bytes() == (target / art).read_bytes()
    assert (backup / guide).read_bytes() == (target / guide).read_bytes()
    assert run(target, "run", "--version").stdout.strip() == manifest["version"]

    # A new release with the sample module missing must not replace a working install.
    damaged = tmp_path / "缺件"
    with ZipFile(release) as z:
        z.extractall(
            damaged,
            members=[
                n for n in z.namelist() if n != "sci-vector/scripts/spatial/examples.py"
            ],
        )
    previous = receipt.read_bytes()
    install(damaged / "sci-vector", target, expected=2)
    assert (target / "scripts/spatial/examples.py").is_file()
    assert receipt.read_bytes() == previous
    assert (target / art).read_bytes() == (backup / art).read_bytes()
    assert not (target.parent / ".sci-vector-install").exists()
    assert run(target, "run", "--version").stdout.strip() == manifest["version"]


def test_interrupted_upgrade_restores_previous_install(package, tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "release_bootstrap", package / "scripts/bootstrap.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    target = tmp_path / "旧版本/skills/sci-vector"
    target.mkdir(parents=True)
    original = "---\nname: sci-vector\n---\nprevious"
    (target / "SKILL.md").write_text(original, encoding="utf8")
    (target / "private.txt").write_text("kept", encoding="utf8")

    def interrupted(root, *args, **kwargs):
        assert root == target.resolve() and (root / "scripts/version.json").is_file()
        raise KeyboardInterrupt

    monkeypatch.setattr(module, "check", interrupted)
    with pytest.raises(KeyboardInterrupt):
        module.install(target, current=True)
    assert (target / "SKILL.md").read_text(encoding="utf8") == original
    assert (target / "private.txt").read_text(encoding="utf8") == "kept"
    assert not (target / "scripts").exists()
    assert not (target.parent / ".sci-vector-install").exists()


def test_reject_overlap_unrelated_directory_and_concurrent_install(package, tmp_path):
    marker = (package / "SKILL.md").read_bytes()
    install(package, package, expected=2)
    assert (package / "SKILL.md").read_bytes() == marker
    target = tmp_path / "用户/skills/sci-vector"
    target.mkdir(parents=True)
    (target / "mine.txt").write_text("private", encoding="utf8")
    install(package, target, expected=2)
    assert not (target / "SKILL.md").exists()
    assert (target / "mine.txt").read_text(encoding="utf8") == "private"
    (target / "SKILL.md").write_bytes(marker)
    lock = target.parent / ".sci-vector-install"
    lock.mkdir()
    install(package, target, expected=2)
    assert lock.is_dir()
    assert (target / "SKILL.md").read_bytes() == marker


@pytest.mark.parametrize("override", [False, True])
def test_installed_skill_finds_retained_models(
    package, tmp_path, monkeypatch, override
):
    """Frozen CLI looks outside its runtime for models left by a Python install."""
    from types import SimpleNamespace

    spec = importlib.util.spec_from_file_location(
        "release_bootstrap", package / "scripts/bootstrap.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    models = package / "models/slimsam"
    models.mkdir(parents=True)
    monkeypatch.setattr(module, "DESKTOP", package / ".runtime")
    monkeypatch.setattr(sys, "argv", ["Sci Vector.exe", "--skill", "doctor"])
    # installed() can create the variable even when it was absent on entry.
    # Keep its temporary model path out of subsequent segmentation tests.
    monkeypatch.setattr(os, "environ", os.environ.copy())
    os.environ.pop("SCIVECTOR_MODEL", None)
    if override:
        os.environ["SCIVECTOR_MODEL"] = str(tmp_path / "custom")

    def probe():
        expected = tmp_path / "custom" if override else models
        assert Path(os.environ["SCIVECTOR_MODEL"]) == expected
        return 0

    monkeypatch.setitem(sys.modules, "sci_vector", SimpleNamespace(main=probe))
    assert module.installed() == 0

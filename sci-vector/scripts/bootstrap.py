"""Standard-library-only installer and dispatcher. Does not modify the system Python."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import venv
import zipfile
from pathlib import Path
from xml.etree import ElementTree

FROZEN = getattr(sys, "frozen", False)
HERE = Path(__file__).resolve().parent
VERSION = json.loads((HERE / "version.json").read_bytes())["version"]
BINARY = "Sci Vector.exe" if os.name == "nt" else "Sci Vector"
DESKTOP = Path(sys.executable).resolve().parent
SOURCE = DESKTOP / "Skill" / "sci-vector" if FROZEN else HERE.parent


def inspect_sample(folder):
    with zipfile.ZipFile(folder / "figure.pptx") as deck:
        root = ElementTree.fromstring(deck.read("ppt/slides/slide1.xml"))
        groups = len(root.findall(".//{*}grpSp"))
        if not groups or root.findall(".//{*}pic"):
            raise ValueError("Expected native PowerPoint groups.")
    if not (folder / "figure.png").read_bytes().startswith(b"\x89PNG"):
        raise ValueError("Missing preview.")
    return groups


def command(root):
    runtime = root / ".runtime"
    if (runtime / BINARY).is_file():
        return [str(runtime / BINARY), "--cli"]
    python = runtime / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    pin = root / ".python.json"
    if pin.is_file():
        python = Path(json.loads(pin.read_bytes()))
    if not python.is_file():
        if pin.exists() or runtime.exists() or FROZEN:
            raise ValueError("Missing runtime. Reinstall from the original ZIP.")
        python = Path(sys.executable)
    return [str(python), str(root / "scripts/sci_vector.py")]


def fingerprint(root, cmd):
    digest = hashlib.sha256()
    for p in [
        Path(cmd[0]),
        root / "requirements.txt",
        *sorted((root / "scripts").rglob("*.py")),
        root / "scripts/version.json",
    ]:
        stat = p.stat()
        digest.update(str((p, stat.st_size, stat.st_mtime_ns)).encode())
    if cmd[-1] == "--cli":
        paths = [Path(cmd[0]).parent / "_internal"]
    else:
        paths = [
            Path(p)
            for p in json.loads(
                subprocess.check_output(
                    [cmd[0], "-c", "import sys,json; print(json.dumps(sys.path))"]
                )
            )
            if p.endswith(("site-packages", "dist-packages"))
        ]
    for path in [*paths, root / ".deps"]:
        if path.is_dir():
            for p in sorted(path.iterdir()):
                digest.update(str((p, p.stat().st_mtime_ns)).encode())
    return digest.hexdigest()


def check(root, force=False):
    cmd = command(root)
    receipt = root / ".verified.json"
    if not force and receipt.is_file():
        try:
            cached = json.loads(receipt.read_bytes())
            if cached.get("fingerprint") == fingerprint(root, cmd):
                return cached
        except (ValueError, AttributeError):
            pass
    receipt.unlink(missing_ok=True)

    def call(*args):
        return subprocess.check_output([*cmd, *args], cwd=root, encoding="utf8").strip()

    if call("--version") != VERSION:
        raise ValueError(
            "Skill and runtime versions differ. Reinstall from a matching package."
        )
    with tempfile.TemporaryDirectory(dir=root) as temp:
        sample = Path(temp) / "sample"
        call("scene", "vesicle", "-o", sample)
        count = inspect_sample(sample)
        reopened = Path(temp) / "reopened"
        call("scene", sample / "scene.json", "--draft", "-o", reopened)
        inspect_sample(reopened)
        if json.loads((sample / "scene.json").read_bytes()) != json.loads(
            (reopened / "scene.json").read_bytes()
        ):
            raise ValueError("Recipe round trip failed.")
    data = {
        "version": VERSION,
        "groups": count,
        "recipe": "reopened",
        "office": "not tested",
        "fingerprint": fingerprint(root, cmd),
    }
    receipt.write_text(json.dumps(data), encoding="utf8")
    return data


def install(target, current=False):
    if target.is_symlink() or (
        target.exists() and target.parent.resolve() / target.name != target.resolve()
    ):
        raise ValueError("Use a regular Skill directory.")
    target = target.resolve()
    source = SOURCE.resolve()
    if FROZEN and target.exists():
        from updates.swap import running

        if running(target):
            raise ValueError("Close Codex and all running Skill commands first.")
    if (
        target.name != "sci-vector"
        or target.is_relative_to(source)
        or source.is_relative_to(target)
        or (FROZEN and target.is_relative_to(DESKTOP))
    ):
        raise ValueError(
            "Install from a separate package into a directory named sci-vector."
        )
    if target.exists() and (
        not (target / "SKILL.md").is_file()
        or "name: sci-vector"
        not in (target / "SKILL.md").read_text(encoding="utf8")[:300]
    ):
        raise ValueError("Destination is not a Skill. Choose a different folder.")
    target.parent.mkdir(parents=True, exist_ok=True)
    backups = target.parent.parent / "sci-vector-backups"
    backups.mkdir(exist_ok=True)
    if backups.is_symlink() or backups.resolve().is_relative_to(target):
        raise ValueError("The backup directory must be outside the Skill.")
    backup = backups / str(time.time_ns())
    lock = target.parent / ".sci-vector-install"
    if lock.exists():
        raise ValueError(
            f"An install is in progress or was interrupted. If stopped, check {lock} for the last backup before retrying."
        )
    lock.mkdir()
    try:
        (lock / "restore.txt").write_text(
            f"Restore the previous folder from {backup} to {target} if it exists. Keep failed copies separate.",
            encoding="utf8",
        )
        if target.exists():
            target.rename(backup)
        try:
            target.mkdir()
            for item in (
                "scripts",
                "references",
                "agents",
                "SKILL.md",
                "requirements.txt",
            ):
                src = source / item
                if src.is_dir():
                    shutil.copytree(
                        src,
                        target / item,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
                    )
                else:
                    shutil.copyfile(src, target / item)
            if backup.exists():
                for item in backup.iterdir():
                    if (
                        item.name.startswith(".")
                        or (target / item.name).exists()
                        or item.is_symlink()
                    ):
                        continue
                    if item.is_dir():
                        shutil.copytree(item, target / item.name, symlinks=True)
                    else:
                        shutil.copy2(item, target / item.name)
                # Preserve extra resources without merging old executable code.
                for name in ("references", "assets"):
                    base = backup / name
                    if not base.is_dir() or base.is_symlink():
                        continue
                    for f in base.rglob("*"):
                        dest = target / f.relative_to(backup)
                        if (
                            f.is_file()
                            and not f.is_symlink()
                            and not dest.exists()
                            and f.resolve().is_relative_to(base)
                        ):
                            dest.parent.mkdir(exist_ok=True, parents=True)
                            shutil.copy2(f, dest)
            runtime = target / ".runtime"
            if FROZEN:
                runtime.mkdir()
                for item in ("_internal", "Licenses"):
                    shutil.copytree(DESKTOP / item, runtime / item)
                shutil.copy2(DESKTOP / BINARY, runtime / BINARY)
                shutil.copy2(DESKTOP / "LICENSE.txt", runtime / "LICENSE.txt")
                for path in DESKTOP.glob("*.txt"):
                    if path.name not in ("LICENSE.txt", "Start here.txt"):
                        shutil.copy2(path, runtime / path.name)
            elif current:
                (target / ".python.json").write_text(
                    json.dumps(sys.executable), encoding="utf8"
                )
            else:
                venv.EnvBuilder(with_pip=True).create(runtime)
                subprocess.run(
                    [
                        command(target)[0],
                        "-m",
                        "pip",
                        "install",
                        # Do not depend on a writable user or machine-wide pip cache.
                        "--no-cache-dir",
                        "--disable-pip-version-check",
                        "-r",
                        target / "requirements.txt",
                    ],
                    check=True,
                )
            if os.name == "nt":
                runner = (
                    '"%~dp0.runtime\\Sci Vector.exe" --skill'
                    if FROZEN
                    else (
                        '"%~dp0.runtime\\Scripts\\python.exe" "%~dp0scripts\\bootstrap.py" run'
                        if not current
                        else f'"{sys.executable.replace("%", "%%")}" "%~dp0scripts\\bootstrap.py" run'
                    )
                )
                (target / "run.cmd").write_text(
                    "@echo off\n"
                    + ("chcp 65001 >nul\n" if current else "")
                    + runner
                    + " %*\n",
                    encoding="utf8",
                )
            result = check(target, True)
        except BaseException:
            if target.exists():
                target.rename(backups / ("failed-" + str(time.time_ns())))
            if backup.exists():
                backup.rename(target)
            raise
        return dict(
            target=str(target),
            backup=str(backup) if backup.exists() else None,
            **result,
        )
    finally:
        (lock / "restore.txt").unlink(missing_ok=True)
        lock.rmdir()


def installed():
    """Dispatch an installed offline Skill through the same runtime as Studio."""
    root = DESKTOP.parent
    # Models retained during an upgrade live beside scripts, outside the frozen runtime.
    models = root / "models" / "slimsam"
    if models.is_dir():
        os.environ.setdefault("SCIVECTOR_MODEL", str(models))
    args = sys.argv[2:]
    if args[:1] not in [["doctor"], ["--version"], ["update"]]:
        try:
            check(root)
        except (
            OSError,
            ValueError,
            subprocess.CalledProcessError,
            zipfile.BadZipFile,
        ) as error:
            print(
                "Runtime verification failed. Reinstall from a complete Windows package.",
                error,
                file=sys.stderr,
            )
            return 2
    from sci_vector import main as cli

    del sys.argv[1]
    code = cli()
    if code and args[:1] != ["update"]:
        (root / ".verified.json").unlink(missing_ok=True)
    return code


def main():
    if sys.argv[1:2] == ["run"]:
        args = sys.argv[2:]
        if args[:1] not in [["doctor"], ["--version"], ["update"]]:
            check(SOURCE)
        rc = subprocess.call([*command(SOURCE), *args])
        if rc and args[:1] != ["update"]:
            (SOURCE / ".verified.json").unlink(missing_ok=True)
        return rc
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "check"))
    parser.add_argument(
        "--target",
        type=Path,
        default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
        / "skills/sci-vector",
    )
    parser.add_argument(
        "--use-current",
        action="store_true",
        help="Use this pre-provisioned Python without installing packages",
    )
    args = parser.parse_args()
    result = (
        install(args.target, args.use_current)
        if args.action == "install"
        else check(SOURCE, True)
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def entry():
    try:
        return main()
    except (
        OSError,
        RuntimeError,
        ValueError,
        subprocess.CalledProcessError,
        zipfile.BadZipFile,
    ) as err:
        print(
            f"Setup failed: {err}. Check the package and destination, then retry from a fresh ZIP.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    sys.exit(entry())

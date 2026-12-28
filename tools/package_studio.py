"""Build the optional offline desktop folder. Run inside an isolated environment."""

import argparse
import sys
from importlib.metadata import PackageNotFoundError, distribution
from io import BytesIO
from pathlib import Path
from shutil import copyfile, copytree
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "sci-vector" / "scripts"


def startup_art(folder: Path) -> None:
    """Pre-render the built-in drawing with the exact exporter shipped in this build."""
    from hashlib import sha256

    from harness.exports import svg_text
    from harness.graph import Graph
    from studio.plate import specimen

    graph = Graph.model_validate(specimen())
    digest = sha256(graph.model_dump_json().encode("utf8")).hexdigest()
    (folder / f"plate-{digest}.svg").write_bytes(svg_text(graph.scene()).encode("utf8"))


def notices(folder: Path) -> None:
    """Keep license files from the runtime wheels without copying installer metadata."""
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name

    destination = folder / "Licenses"
    destination.mkdir()
    for filename in ("LICENSE_PYTHON.txt", "LICENSE.txt"):
        path = Path(sys.base_prefix) / filename
        if path.is_file():
            copyfile(path, destination / "Python.txt")
            break
    requirements = (SCRIPTS.parent / "requirements.txt").read_text(encoding="utf8")
    pending = [s for s in requirements.splitlines() if s and not s.startswith("#")]
    pending.extend(("pyinstaller", "setuptools", "packaging", "opentelemetry-api"))
    installed = {}
    while pending:
        requirement = Requirement(pending.pop())
        key = canonicalize_name(requirement.name)
        if key in installed or (
            requirement.marker and not requirement.marker.evaluate()
        ):
            continue
        try:
            package = distribution(key)
        except PackageNotFoundError:
            continue
        pending.extend(package.requires or ())
        installed[key] = package.version
        seen = set()
        for item in package.files or ():
            if not item.name.lower().startswith(
                ("license", "copying", "notice", "thirdparty")
            ):
                continue
            path = Path(package.locate_file(item))
            if not path.is_file() or path.suffix.lower() not in {
                "",
                ".txt",
                ".md",
                ".rst",
            }:
                continue
            data = path.read_bytes()
            if data in seen:
                continue
            seen.add(data)
            (destination / f"{key}-{len(seen)}.txt").write_bytes(data)
    lines = [
        "Installed runtime and build dependencies",
        "",
        f"Python {sys.version.split()[0]}",
    ]
    lines.extend(f"{key} {version}" for key, version in sorted(installed.items()))
    lines.extend(
        [
            "",
            "License files supplied by the installed wheels are included where available.",
            "Check native library, model and dependency terms before distributing a build.",
        ]
    )
    (destination / "Packages.txt").write_text("\n".join(lines) + "\n", encoding="utf8")


def match_ssl_runtime(folder: Path) -> None:
    """PyInstaller can collect mismatched OpenSSL DLLs from unrelated wheels."""
    import ctypes
    import ssl

    # Resolve the pair already loaded by this interpreter. Do not search PATH.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetModuleHandleW.restype = ctypes.c_void_p
    for pattern in ("libcrypto-*.dll", "libssl-*.dll"):
        for dest in folder.glob(pattern):
            handle = kernel.GetModuleHandleW(dest.name)
            if not handle:
                continue
            buf = ctypes.create_unicode_buffer(32768)
            length = kernel.GetModuleFileNameW(ctypes.c_void_p(handle), buf, len(buf))
            if not 0 < length < len(buf):
                raise ctypes.WinError(ctypes.get_last_error())
            src = Path(buf.value).resolve()
            if not src.is_relative_to(Path(sys.base_prefix).resolve()):
                raise RuntimeError(f"Unexpected Python runtime library at {src}")
            copyfile(src, dest)
    print(f"Matched the Python runtime ({ssl.OPENSSL_VERSION}).", flush=True)


def bundle(target: Path) -> None:
    import resvg_py
    from PIL import Image
    from PyInstaller.__main__ import run

    target = target.resolve()
    app = target / "Sci Vector"
    if app.exists() or app.is_symlink():
        raise FileExistsError(
            f"Choose a new distribution folder. Already exists: {app}"
        )
    target.mkdir(exist_ok=True, parents=True)
    web = SCRIPTS / "studio" / "web"
    with TemporaryDirectory(dir=target, prefix=".build-") as work:
        dist = Path(work) / "dist"
        icon = Path(work) / "studio.ico"
        # The small drawing keeps its cut open in the taskbar and title bar.
        frames = []
        for size in (256, 128, 64, 48, 32, 24, 16):
            source = web / ("sign.svg" if size > 32 else "icon.svg")
            graphic = resvg_py.svg_to_bytes(
                svg_string=source.read_text(encoding="utf8"), width=size
            )
            frames.append(Image.open(BytesIO(graphic)))
        frames[0].save(
            icon,
            format="ICO",
            sizes=[frame.size for frame in frames],
            append_images=frames[1:],
        )
        options = [
            "--name",
            "Sci Vector",
            "--onedir",
            "--noupx",
            "--log-level",
            "WARN",
            "--workpath",
            work,
            "--specpath",
            work,
            "--distpath",
            str(dist),
            "--paths",
            str(SCRIPTS),
            "--add-data",
            f"{web}:studio/web",
            "--add-data",
            f"{SCRIPTS / 'motion/player.html'}:motion",
            "--add-data",
            f"{SCRIPTS / 'spatial_motion/player.html'}:spatial_motion",
            "--hidden-import",
            "figure_tools.colour_proof",
            "--hidden-import",
            "figure_tools.journal_sheet",
            "--hidden-import",
            "figure_tools.layer_explorer",
            "--hidden-import",
            "figure_tools.swarm",
            "--hidden-import",
            "exploded.recipes.axial",
            "--collect-submodules",
            "uvicorn",
            "--collect-submodules",
            "fontTools.ttLib.tables",
            "--collect-data",
            "rapidocr_onnxruntime",
            "--collect-data",
            "pptx",
            "--collect-data",
            "reportlab",
            "--collect-binaries",
            "onnxruntime",
        ]
        options.extend(["--add-data", f"{SCRIPTS / 'version.json'}:."])
        for f in (SCRIPTS / "exploded").rglob("*.json"):
            options.extend(["--add-data", f"{f}:{f.parent.relative_to(SCRIPTS)}"])
        for package in (
            "studio",
            "updates",
            "reconstruction",
            "motion",
            "narratives",
            "publication",
            "structures",
            "composition",
            "exploded",
            "sculpt",
            "editions",
            "structure_atlas",
            "spatial_motion",
        ):
            options.extend(["--hidden-import", package + ".cli"])
        # Subjects are chosen by name at runtime.
        for module in sorted((SCRIPTS / "sculpt/subjects").glob("[a-z]*.py")):
            options.extend(["--hidden-import", f"sculpt.subjects.{module.stem}"])
            # `sculpt --list` names these files, so that a new subject can start as a copy.
            options.extend(["--add-data", f"{module}:sculpt/subjects"])
        # What a new subject file may import beside numpy.
        for name in (
            "colorsys",
            "random",
            "scipy.interpolate",
            "scipy.ndimage",
            "scipy.spatial",
            "scipy.spatial.transform",
        ):
            options.extend(["--hidden-import", name])
        if sys.platform == "win32":
            options.extend(["--icon", str(icon)])
        # Drawing modules are chosen at runtime by a bilingual component catalogue.
        for module in sorted((SCRIPTS / "harness/motifs").rglob("*.py")):
            if module.stem != "__init__":
                options.extend(
                    [
                        "--hidden-import",
                        ".".join(module.relative_to(SCRIPTS).with_suffix("").parts),
                    ]
                )
        for name in (
            "pytest",
            "playwright",
            "IPython",
            "matplotlib",
            "jupyter",
            "tkinter",
            "pandas",
            "distutils.tests",
            "torch",
            "onnxruntime.tools",
        ):
            options.extend(["--exclude-module", name])
        run([*options, str(ROOT / "tools/launch_studio.py")])
        staged = dist / app.name
        copyfile(ROOT / "LICENSE", staged / "LICENSE.txt")
        for item in (SCRIPTS.parent / "references/upstream").glob("*.txt"):
            copyfile(item, staged / item.name)
        guide = (ROOT / "tools/studio-start.txt").read_text(encoding="utf8")
        if sys.platform != "win32":
            guide = guide.replace("Sci Vector.exe", "Sci Vector")
        import json

        version = json.loads((SCRIPTS / "version.json").read_bytes())
        (staged / "Start here.txt").write_text(
            guide.replace("{version}", version["version"]), encoding="utf8"
        )
        copyfile(SCRIPTS / "version.json", staged / "version.json")
        from package_review import skill_files

        for source in skill_files():
            dest = staged / "Skill" / source.relative_to(ROOT)
            dest.parent.mkdir(parents=True, exist_ok=True)
            copyfile(source, dest)
        (staged / "Install Skill.cmd").write_text(
            '@echo off\n"%~dp0Sci Vector.exe" --install-skill\nif errorlevel 1 (echo Installation failed.) else (echo Ready. Start a new Codex session.)\npause\n',
            encoding="ascii",
        )
        (staged / "Start-Cursor-Swarm.cmd").write_text(
            '@echo off\n"%~dp0Sci Vector.exe" --cli swarm %*\nif errorlevel 1 pause\n',
            encoding="ascii",
        )
        notices(staged)
        sys.path.insert(0, str(SCRIPTS))
        startup_art(staged / "_internal/studio")
        if sys.platform == "win32":
            match_ssl_runtime(staged / "_internal")
            import subprocess
            from updates.archive import inventory
            from harness.delivery import new_output

            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "PyInstaller",
                    "--name",
                    "Sci Vector Updater",
                    "--onedir",
                    "--noupx",
                    "--log-level",
                    "WARN",
                    "--workpath",
                    work,
                    "--specpath",
                    work,
                    "--distpath",
                    str(dist),
                    "--paths",
                    str(SCRIPTS),
                    "--icon",
                    str(icon),
                    str(ROOT / "tools/launch_updater.py"),
                ],
                check=True,
            )
            (dist / "Sci Vector Updater").rename(staged / "Updater")
            inventory(staged)

            # Inherit the destination ACL instead of moving the private build ACL.
            with new_output(app) as output:
                copytree(staged, output, dirs_exist_ok=True)
        else:
            staged.rename(app)
    print(app)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    bundle(parser.parse_args().output)

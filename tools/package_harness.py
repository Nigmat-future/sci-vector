"""Make a minimal self-contained Codex skill from an allowlist, with no private papers."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "sci-vector"
LIB = (
    "__init__",
    "cli",
    "design",
    "exports",
    "gate",
    "glyphs",
    "graph",
    "layout",
    "pack",
    "plots",
    "proof",
    "regions",
    "routing",
    "scene",
    "sculpt",
    "sources",
    "spec",
)
SAMPLES = (
    "brief.txt",
    "cell-states.json",
    "recolor.json",
    "retrieval.json",
    "retrieval.txt",
    "inspection.json",
    "inspection.txt",
    "inspection-design.json",
    "inspection-purple.json",
    "vesicles.json",
    "vesicles.txt",
    "recognition.json",
    "recognition-design.json",
    "recognition.txt",
)
DOCS = (
    "recognition.gif",
    "recognition.pptx",
    "cell-states.png",
    "cell-states.pptx",
    "retrieval.pptx",
    "poster.pptx",
    "poster.png",
    "retrieval.png",
    "edit-test.json",
)


def files(repo=False):
    for key in (
        "SKILL.md",
        "agents/openai.yaml",
        "requirements.txt",
        "scripts/paper_harness.py",
    ):
        yield key, ROOT / "standalone" / (key + ".in" if key == "SKILL.md" else key)
    yield "LICENSE", ROOT / "LICENSE"
    for key in (
        "harness.md",
        "upstream/README.md",
        "upstream/PaperHarness-LICENSE.txt",
        "upstream/PaperHarness-NOTICE.txt",
    ):
        yield "references/" + key, SOURCE / "references" / key
    for name in LIB:
        path = f"scripts/harness/{name}.py"
        yield path, SOURCE / path
    for script in sorted((SOURCE / "scripts/harness/motifs").rglob("*.py")):
        yield script.relative_to(SOURCE).as_posix(), script
    for name in SAMPLES:
        path = "examples/harness/" + name
        yield path, ROOT / path
    if repo:
        for name in DOCS:
            path = "docs/harness/" + name
            yield path, ROOT / path
        for path in ("tools/prove_plate.py", "tests/test_harness.py"):
            yield path, ROOT / path
        yield "README.md", ROOT / "standalone" / "README.md.in"
        yield ".gitignore", ROOT / "standalone" / ".gitignore"


def package(dest, repo=False):
    pairs = list(files(repo))
    missing = [str(s) for _, s in pairs if not s.is_file() or s.is_symlink()]
    if missing:
        raise ValueError(f"Missing or symlinked distribution sources: {missing}")
    if dest.suffix == ".zip":
        with ZipFile(dest, "x", ZIP_DEFLATED, compresslevel=9) as output:
            for path, source in pairs:
                output.write(source, "paper-harness/" + path)
    else:
        if dest.exists() and any(dest.iterdir()):
            raise ValueError("Choose an empty directory.")
        dest.mkdir(exist_ok=True, parents=True)
        for path, source in pairs:
            to = dest / path
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, to)
    print(f"{len(pairs)} files written to {dest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--repository",
        action="store_true",
        help="Include the public gallery, README and tests",
    )
    args = parser.parse_args()
    package(args.out, args.repository)

"""Reproduce the public vesicle demonstration from a fresh, local project."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.graph import Graph
from studio.delivery import deliver
from studio.detail import DetailSettings, export_detail
from studio.history import active, fresh_folder, start, update
from studio.language import parse
from studio.plate import specimen
from studio.state import Sheet

COMMAND = "Make the second receptor blue."


def make(dest: Path, video: bool = False) -> None:
    with TemporaryDirectory() as tmp, fresh_folder(dest) as out:
        project = Path(tmp) / "project"
        original = Sheet(
            graph=Graph.model_validate(specimen()), locked=frozenset({"paper"})
        )
        start(project, original)
        deliver(project, out / "original")
        print("Original figure exported.", flush=True)
        edit = update(project, parse(original, COMMAND), expected=1, title=COMMAND)
        final = active(project)
        changed = [k for k, o in original.objects.items() if final.objects[k] != o]
        if changed != ["receptor-2"] or edit.current.changed != tuple(changed):
            raise ValueError("Unexpected edit scope.")
        deliver(project, out / "edited")
        deliver(project, out / "extracted", only=("receptor-2",))
        for name in ("original", "edited", "extracted"):
            with ZipFile(out / name / "figure.pptx") as deck:
                if any(n.startswith("ppt/media/") for n in deck.namelist()):
                    raise ValueError(
                        "Expected native curves in the demonstration deck."
                    )
        detail = final.objects["receptor-2"]
        report = {
            "command": COMMAND,
            "changed": changed,
            "unchanged": [k for k in original.objects if k not in changed],
            "layers": len(final.graph.layers),
            "marks": sum(len(o.marks) for o in final.graph.layers),
            "detail_marks": len(detail.marks),
            "detail_path_commands": sum(len(m.ops) for m in detail.marks),
            "note": "Schematic drawing. The enlargement is relative to the drawing, not an optical measurement.",
        }
        (out / "edit.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf8"
        )
        print(report, flush=True)
        export_detail(
            final,
            out / "plate",
            tuple(changed),
            DetailSettings(
                title="Vesicle in section", label="Membrane receptor", folio="Plate I"
            ),
            formats=("html", "pptx", "mp4") if video else ("html", "pptx"),
        )
        print("Plate and motion files saved.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument(
        "--video", action="store_true", help="Render the silent MP4 with FFmpeg"
    )
    args = parser.parse_args()
    make(args.destination, args.video)

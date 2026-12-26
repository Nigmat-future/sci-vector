"""Open only scratch illustrations created by this script. Requires local PowerPoint."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))

from harness.gate import verify_office
from harness.graph import Graph
from harness.sources import save_json
from spatial.examples import EXAMPLES
from studio.content import Topic
from studio.delivery import deliver, sync
from studio.history import active, index, read, restore, update
from studio.library import Create, create
from studio.state import Step
from studio.teaching import STUDIES, build
from studio.variations_editions import Pick, choose


def office_edition(root: Path, name: str) -> dict:
    import win32com.client

    source = root / create(root, Create(kind="blank"))["key"]
    data = choose(
        root,
        source,
        Pick(
            expected=1,
            recipe=EXAMPLES[name](),
            finishes=["contour"],
            palettes=["original"],
            index=0,
        ),
    )
    project = root / data["key"]
    initial = active(project)
    layer = next(
        o.id for o in initial.graph.layers if o.role == "node" and len(o.marks) > 1
    )
    update(project, [Step(op="recolor", ids=(layer,), color="3267AC")])
    dest = root / "checkout"
    deliver(project, dest, expected=2)
    base = active(project)
    app = win32com.client.Dispatch("PowerPoint.Application")
    source_file = dest / "figure.pptx"
    manual = dest / "returned.pptx"
    doc = app.Presentations.Open(str(source_file), True, True, False)
    try:
        slide = doc.Slides(1)
        target = next(
            i
            for i in range(1, slide.Shapes.Count + 1)
            if slide.Shapes(i).Name.startswith(layer + " ")
        )
        shape = slide.Shapes(target)
        count = shape.GroupItems.Count
        left = shape.Left
        shape.Left = left + 9
        doc.SaveCopyAs(str(manual), 24)
    finally:
        doc.Saved = True
        doc.Close()
    doc = app.Presentations.Open(str(manual), True, False, False)
    try:
        shape = doc.Slides(1).Shapes(target)
        delta = float(shape.Left) - left
        assert abs(delta - 9) < 0.04 and shape.GroupItems.Count == count
    finally:
        doc.Close()
    journal = sync(project, manual, expected=2)
    assert (
        journal.head == 3
        and read(project, journal, 3).objects[layer] != base.objects[layer]
    )
    assert index(source).head == 1
    restore(project, 1, expected=3)
    assert active(project) == initial
    restore(project, 3, expected=1)
    return dict(
        subject=name,
        moved=layer,
        points=delta,
        members=count,
        roundtrip=3,
        original_restored=True,
    )


def main():
    from harness.exports import write_set

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    report = {}
    for name in ["vesicle", "chloroplast", *STUDIES]:
        folder = root / name
        folder.mkdir()
        try:
            if name in STUDIES:
                scene, _ = build(Topic(subject=name, language="zh"))
                Graph.model_validate(scene)
                write_set(scene, folder)
                result = verify_office(scene, folder)
            else:
                result = office_edition(folder, name)
            report[name] = dict(ok=True, **result)
        except Exception as exc:
            report[name] = dict(ok=False, reason=str(exc))
        print(name, report[name], flush=True)
        save_json(root / "office.json", report)
    if not all(v["ok"] for v in report.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

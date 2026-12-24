"""Offline diagram reconstruction CLI, with no Office or network dependency."""

from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory

MAX_CORRECTION_BYTES = 1024 * 1024
MAX_OUTPUT_BYTES = 96 * 1024 * 1024


def register(subparsers):
    from semantics.task import add_arguments

    cmd = subparsers.add_parser(
        "reconstruct", help="Split a local PNG/JPEG schematic into editable objects"
    )
    cmd.add_argument(
        "input", type=Path, help="A schematic panel only, never raw experiment images"
    )
    cmd.add_argument(
        "-o", "--out", required=True, type=Path, help="New output directory"
    )
    cmd.add_argument("--no-ocr", action="store_true", help="Keep lettering as geometry")
    cmd.add_argument(
        "--detail", action="store_true", help="Finer working resolution and more tones"
    )
    cmd.add_argument(
        "--corrections", type=Path, help="Reviewed JSON edits in original image pixels"
    )
    add_arguments(cmd)
    return cmd


def _edits(result, path):
    from . import correct

    if str(path).startswith(("\\\\", "//")) or not path.is_file():
        raise ValueError("Choose a local corrections file.")
    with path.open("rb") as stream:
        raw = stream.read(MAX_CORRECTION_BYTES + 1)
    if len(raw) > MAX_CORRECTION_BYTES:
        raise ValueError("Use a corrections file under 1 MiB.")
    try:
        data = json.loads(raw.decode("utf-8-sig"))
    except RecursionError as exc:
        raise ValueError("Expected a flat list of correction operations.") from exc
    if isinstance(data, dict):
        keys = {
            "source_sha256",
            "initial_partition_sha256",
            "detail",
            "ocr",
            "corrections",
        }
        if set(data) != keys:
            raise ValueError(
                "Expected the saved corrections envelope or a JSON array of edits."
            )
        if any(data[k] != result.report[k] for k in keys - {"corrections"}):
            raise ValueError(
                "Corrections belong to a different source, partition, OCR or detail setting."
            )
        data = data["corrections"]
    if not isinstance(data, list):
        raise TypeError("Expected a JSON array of corrections.")
    return correct(result, data)


def comparison(result, folder):
    """Use the same input/output transforms down to rounding of the short side."""
    from harness.exports import svg_text
    from PIL import Image
    from sci_vector import compare

    src = Image.fromarray(result._state.original)
    svg = svg_text(result.scene)
    width, height = result.scene.w, result.scene.h
    svg = svg.replace(
        f'width="{width}" height="{height}"',
        f'width="{src.width}" height="{src.height}" preserveAspectRatio="none"',
        1,
    )
    return compare(src, svg, folder)


def _export(result, folder):
    from harness.exports import write_set
    from PIL import Image
    from rebuild import audit, dump, keymap
    from studio.document import save_scene

    state = result._state
    save_scene(result.scene, folder / "graph.json")
    write_set(result.scene, folder)
    report = dict(result.report)
    report["audit"] = audit(folder / "figure.pptx", report["native_shapes"])
    report["metrics"] = comparison(result, folder)
    report["metrics"]["canvas"] = report["working_canvas"]
    Image.fromarray(state.index).save(folder / "index.png")
    original = Image.fromarray(state.original)
    page = Image.new("RGB", original.size, "white")
    page.paste(original, mask=original.getchannel("A"))
    # Bound keymap's per-object full-frame passes on dense work.
    index = state.index
    if index.size * len(state.parts) > 160_000_000:
        import cv2

        k = (160_000_000 / (index.size * len(state.parts))) ** 0.5
        page.thumbnail((round(page.width * k), round(page.height * k)))
        index = cv2.resize(index, page.size, interpolation=cv2.INTER_NEAREST)
    from scipy.ndimage import find_objects

    items = [
        {"id": k, "box": [c.start, r.start, c.stop, r.stop]}
        for k, roi in enumerate(find_objects(index), 1)
        if roi
        for r, c in [roi]
    ]
    keymap(page, index, items, folder / "parts.png")
    dump(folder / "report.json", report)
    envelope = {
        key: report[key]
        for key in (
            "source_sha256",
            "initial_partition_sha256",
            "ocr",
            "detail",
            "corrections",
        )
    }
    path = folder / "corrections.json"
    dump(path, envelope)
    # Expanding a compact input array with hundreds of IDs per operation can
    # exceed the replay limit solely through indentation.
    if path.stat().st_size > MAX_CORRECTION_BYTES:
        compact = json.dumps(envelope, ensure_ascii=False, separators=(",", ":"))
        path.write_text(compact, encoding="utf-8")
        if path.stat().st_size > MAX_CORRECTION_BYTES:
            raise ValueError("Correction history exceeds 1 MiB. Use fewer edits.")
    if sum(f.stat().st_size for f in folder.iterdir()) > MAX_OUTPUT_BYTES:
        raise ValueError("Output exceeds 96 MiB. Crop a panel or disable detail.")
    return report


def run(args) -> int:
    from semantics.task import requested, resolve

    from . import reconstruct

    for path in (args.out, getattr(args, "ask", None), getattr(args, "reply", None)):
        if path and str(path).startswith(("\\\\", "//")):
            raise ValueError("Choose a local folder.")
    out = args.out.absolute()
    if out.exists():
        raise FileExistsError(f"Choose a new output directory. Already exists: {out}")
    if getattr(args, "ask", None) and args.ask.resolve().is_relative_to(out.resolve()):
        raise ValueError("Keep the question folder outside the output directory.")
    if getattr(args, "reply", None):
        question = args.reply / "task.json"
        if question.is_file() and question.stat().st_size > MAX_CORRECTION_BYTES:
            raise ValueError("Question exceeds 1 MiB. Export the task again.")
    result = reconstruct(args.input, ocr=not args.no_ocr, detail=args.detail)
    if args.corrections:
        result = _edits(result, args.corrections)
    if requested(args):
        from .reading import apply_reading, reading_task

        reply = resolve(reading_task(result), args)
        if reply is None:
            return 0
        result = apply_reading(result, reply)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".reconstruct-", dir=out.parent) as tmp:
        folder = Path(tmp) / "result"
        folder.mkdir()
        report = _export(result, folder)
        if out.exists():
            raise FileExistsError(str(out))
        folder.rename(out)
    print(
        json.dumps(
            {
                "output": str(out),
                "objects": len(report["objects"]),
                "live_text": report["live_text"],
                **({"reading": report["reading"]} if "reading" in report else {}),
                "arrow_candidates": len(report["arrows"]),
                "review": len(report["review"]),
                "metrics": report["metrics"],
                "warnings": report["warnings"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0

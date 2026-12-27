"""Pack the reviewed reference plate and two schematic examples for the gallery."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))


def pack(name: str, directory: Path, output: Path) -> None:
    from harness.exports import render_png, svg_text
    from harness.graph import load_graph

    graph = load_graph(directory / "graph.json")
    meta = json.loads((directory / "source.json").read_text(encoding="utf-8"))
    if name == "paired" and meta.get("pdb") != "1AOI":
        raise ValueError("The paired view expects 1AOI.")
    # Allow only public attribution fields, never local filenames or project inputs.
    keys = ("pdb", "assembly", "doi", "note", "surface", "composition")
    record = {k: meta[k] for k in keys if k in meta}
    data = {"graph": graph.model_dump(), "record": record, "page": "FCFCF8"}
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    output.mkdir(parents=True, exist_ok=True)
    with (
        (output / f"{name}.svz").open("wb") as stream,
        gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as archive,
    ):
        archive.write(payload)
    (output / f"{name}.png").write_bytes(render_png(svg_text(graph.scene()), 320))
    if name == "membrane":
        (output / "studio-plate.png").write_bytes(
            render_png(svg_text(graph.scene()), 1440)
        )
    print(name, len(graph.layers), "layers")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("paired", "membrane", "leaf"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    for key, folder in vars(args).items():
        pack(key, folder, ROOT / "docs/play/plates")

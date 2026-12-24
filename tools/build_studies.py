"""Build six editable browser examples from the same PNG inputs as the benchmark."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))

from harness.graph import Graph
from reconstruction import reconstruct

IMAGES = ROOT / "examples" / "reconstruction" / "external"
SITE = ROOT / "docs" / "play" / "studies"


def build() -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    for key in ("binary", "capacitor", "carnot", "earth", "eclipse", "pn"):
        src = IMAGES / (key + ".png")
        result = reconstruct(src)
        graph = Graph.model_validate(result.scene)
        data = {
            "graph": graph.model_dump(mode="json"),
            "source": json.loads(src.with_suffix(".json").read_text("utf-8"))[
                "license_page"
            ],
            "objects": [
                {k: obj[k] for k in ("id", "color", "geometry", "reasons") if k in obj}
                for obj in result.report["objects"]
            ],
        }
        copyfile(src, SITE / src.name)
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        packed = gzip.compress(payload, mtime=0)
        (SITE / (key + ".svz")).write_bytes(packed)
        print(key, len(graph.layers), len(packed), flush=True)


if __name__ == "__main__":
    build()

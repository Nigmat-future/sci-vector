"""The built-in teaching figure must be a real editable project."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))


def test_plate_is_editable_and_stays_inside_canvas() -> None:
    from harness.graph import Graph
    from harness.scene import Box
    from studio.plate import specimen

    plate = specimen()
    graph = Graph.model_validate(plate)
    assert len(graph.layers) >= 8
    assert sum(o.id.startswith("receptor-") for o in graph.layers) == 5
    assert any(o.id == "rna" for o in graph.layers)
    assert all(
        not layer.bounds.outside(Box(0, 0, plate.w, plate.h)) for layer in plate.layers
    )

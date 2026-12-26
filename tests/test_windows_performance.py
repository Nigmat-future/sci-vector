"""Reporting must never turn an incomplete benchmark into a speedup."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from windows_performance import summarize


def test_compare_only_complete_pairs_and_common_stages():
    rows = [
        {
            "case": "studio_ui",
            "side": side,
            "pair": i,
            "cpu_s": i,
            "preview_s": i * factor,
            "output_bytes": 0,
        }
        for i in (1, 2, 3)
        for side, factor in (("base", 1), ("candidate", 0.75))
    ]
    assert not summarize(rows)
    assert not summarize(rows[:-1], 3)
    assert not summarize([*rows[:-1], rows[0]], 3)
    rows[0]["other_s"] = 1
    report = summarize(rows, 3)["studio_ui"]
    assert set(report) == {"cpu_s", "preview_s", "output_bytes"}
    assert report["preview_s"] == {
        "base": 2,
        "candidate": 1.5,
        "relative_change": -0.25,
        "review": False,
    }
    assert report["output_bytes"]["relative_change"] is None

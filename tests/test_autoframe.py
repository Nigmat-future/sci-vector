"""An asymmetric test rectangle independent of the research evaluation cases."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))


@pytest.mark.parametrize("masthead", [True, False])
def test_two_sided_fit_uses_the_visible_section(masthead):
    from harness.scene import Box, Scene
    from quick import balance_view
    from spatial.geometry import View

    scene = Scene(1200, 800, "Asymmetric solid")
    scene.layer("solid", "node", "Block").rect(Box(110, 235, 550, 395), "457A89")
    view = View(np.eye(3), np.array([1.0, -2.0, 4.0]), 0.01, 1200, 800)
    camera = dict(target=view.origin.tolist(), span=8)
    assert balance_view(camera, view, scene, 0.10, masthead=masthead)
    assert camera["target"][2] == 4
    assert camera["target"][0] == pytest.approx(1 - 2.15)
    fitted = View(
        view.basis, np.array(camera["target"]), camera["span"] / 800, 1200, 800
    )
    x, y, _ = fitted.project(np.array([[-3.9, -0.35, 4], [1.6, -4.30, 4]]))
    assert x.mean() + 0.5 == pytest.approx(600)
    assert y.mean() + 0.5 == pytest.approx(416 if masthead else 400, abs=0.02)
    assert y[0] + 0.5 == pytest.approx(112 if masthead else 80, abs=0.02)
    assert y[1] + 0.5 == pytest.approx(720, abs=0.02)

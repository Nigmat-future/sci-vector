"""Sculpted 2.5D scenes: solid forms, one light, matte washes, native vector paths.

A subject file imports what it needs from here and defines `build()`.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .field import (
        Cloud,
        ball,
        bore,
        box,
        disc,
        egg,
        lattice,
        length,
        merge,
        plane,
        rod,
        smax,
        smin,
        spline,
        tube,
        wave,
    )
    from .forms import (
        centriole,
        cloud,
        golgi,
        lysosome,
        mitochondrion,
        nucleus,
        protein,
        vessel,
    )
    from .march import Part

__all__ = [
    "Cloud", "Part", "ball", "bore", "box", "centriole", "cloud", "disc", "egg", "golgi", "lattice", "length", "lysosome",
    "merge", "mitochondrion", "nucleus", "plane", "protein", "rod", "smax", "smin", "spline", "tube", "vessel", "wave",
]  # fmt: skip


def __getattr__(name: str):
    """Loading the study schema or subject list needs no rendering libraries."""
    if name not in __all__:
        raise AttributeError(name)
    from . import field, forms, march

    for module in (field, forms, march):
        if hasattr(module, name):
            return getattr(module, name)
    raise AttributeError(name)

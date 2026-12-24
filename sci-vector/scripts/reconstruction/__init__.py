"""Local diagram reconstruction into the shared editable Scene."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .model import Correction, Reconstruction
    from .reading import Reading


def __getattr__(name: str):
    if name in {"Correction", "Reconstruction"}:
        from . import model

        return getattr(model, name)
    raise AttributeError(name)


__all__ = ["Correction", "Reconstruction", "apply", "correct", "reconstruct", "select"]


def reconstruct(
    path: Path, *, ocr: bool = True, detail: bool = False
) -> Reconstruction:
    """Recover editable geometry in EXIF-oriented input pixels, without downloading models."""
    from .scene import assemble
    from .source import read_source

    return assemble(read_source(path, ocr, detail))


def apply(result: Reconstruction, reply: Reading | dict) -> Reconstruction:
    """Validate a reading reply and record accepted and skipped edits in the report."""
    from .reading import apply_reading

    return apply_reading(result, reply)


def correct(result: Reconstruction, corrections: list[Correction]) -> Reconstruction:
    """Apply a batch atomically without changing the prior result."""
    from .edits import correct as apply

    return apply(result, corrections)


def select(
    result: Reconstruction, *, point=None, box=None, color=None, tolerance=24
) -> list[str]:
    """Hit-test a point, a rectangle or a dominant RGB paint in the original input."""
    from .edits import select as hit_test

    return hit_test(result, point=point, box=box, color=color, tolerance=tolerance)

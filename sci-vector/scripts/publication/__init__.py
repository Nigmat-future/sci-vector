"""Publication API. Keep CLI registration usable before installing the drawing stack."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

    from harness.scene import Scene
    from pydantic import JsonValue

    from .profile import Profile
    from .report import Report

__all__ = ["Profile", "preflight", "profiles", "publish"]


def __getattr__(name: str) -> type[Profile]:
    if name == "Profile":
        from .profile import Profile

        return Profile
    raise AttributeError(name)


def profiles() -> list[dict[str, JsonValue]]:
    """Return independent, JSON-compatible profile definitions."""
    from .profile import PRESETS, Profile

    return [Profile(id=key).model_dump(mode="json") for key in PRESETS]


def preflight(scene: Scene, profile: Profile) -> Report:
    """Inspect final-size artwork without creating any files."""
    from .checks import inspect

    return inspect(scene, profile)


def publish(scene: Scene, folder: Path, profile: Profile) -> Report:
    """Write a new figure package and return its JSON report."""
    from .export import deliver

    return deliver(scene, folder, profile)

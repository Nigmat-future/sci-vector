"""Transports for a model task. Every connection is explicit, single-request and bounded."""

from __future__ import annotations

from typing import Any

from .task import ModelError, Task


def send(task: Task[Any], provider: str) -> str:
    raise ModelError(f"The {provider} connection is not available in this build.")

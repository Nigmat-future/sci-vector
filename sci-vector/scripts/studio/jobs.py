"""Cooperative interruption at safe boundaries. No shared state on disk."""

from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class Job:
    stage: str = ""
    cancelled: bool = False


current: ContextVar[Job | None] = ContextVar("studio_job", default=None)


def checkpoint(stage=""):
    job = current.get()
    if job:
        if job.cancelled:
            raise ValueError("Cancelled. Your previous results are unchanged.")
        if stage:
            job.stage = stage

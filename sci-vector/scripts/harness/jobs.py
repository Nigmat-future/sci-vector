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


def checked(items, every=1):
    """Check long paths and frame sequences without wrapping offline CLI loops."""
    if current.get() is None:
        return items

    def iterate():
        for i, item in enumerate(items):
            if i % every == 0:
                checkpoint()
            yield item

    return iterate()

"""Publish a complete local bundle with its destination directory's permissions."""

from __future__ import annotations

import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4


@contextmanager
def new_output(folder: Path) -> Iterator[Path]:
    """Yield a fresh sibling, then rename it into place after a successful export.

    On Windows a private TemporaryDirectory can leave the author unable to
    read a bundle created by a separate rendering account. An ordinary sibling
    inherits the destination parent's ACL and stays on the same volume.
    """
    folder = folder.absolute()
    parent = folder.parent.resolve()
    target = parent / folder.name
    # On Windows a dangling directory junction is neither an existing
    # directory nor a symbolic link. Its own directory entry still matters.
    if os.path.lexists(target):
        raise FileExistsError(
            f"Choose a new output directory. Already exists: {folder}"
        )
    parent.mkdir(parents=True, exist_ok=True)
    stage = parent / (".sv-output-" + uuid4().hex)
    stage.mkdir()
    created = stage.stat()

    def original() -> bool:
        try:
            return (
                not stage.is_symlink()
                and os.path.samestat(created, stage.lstat())
                and stage.resolve() == stage
            )
        except (OSError, RuntimeError):
            return False

    try:
        yield stage
        if not original():
            raise OSError("The staging directory changed during export.")
        if os.path.lexists(target):
            raise FileExistsError(str(folder))
        stage.rename(target)
    except BaseException:
        if original():
            shutil.rmtree(stage, ignore_errors=True)
        raise

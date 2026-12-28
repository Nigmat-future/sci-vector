"""Per-user state. Transactions use OS locks released even on abrupt exit."""

import json
import os
import stat
import tempfile
from contextlib import contextmanager
from pathlib import Path


def home():
    return (
        Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share")
        / "Sci Vector"
    )


def plain(path):
    for item in (path, *path.parents):
        try:
            info = item.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("Use a local folder without links or junctions.")
    return path


def write(path, data):
    plain(path).parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(json.dumps(data, ensure_ascii=False).encode())
        f.flush()
        os.fsync(f.fileno())
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


@contextmanager
def lock(name="transaction"):
    root = plain(home())
    root.mkdir(parents=True, exist_ok=True)
    with plain(root / (name + ".lock")).open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("An update is already in progress.") from exc
        yield


def read():
    try:
        data = json.loads(plain(home() / "update.json").read_bytes())
        if isinstance(data, dict):
            return {
                k: v
                for k, v in data.items()
                if (k == "auto" and type(v) is bool)
                or (k == "skip" and isinstance(v, str))
                or (
                    k in ("last", "retry", "failures", "next", "automatic")
                    and type(v) in (int, float)
                    and 0 <= v < 1e12
                )
            }
    except (ValueError, OSError, RecursionError):
        pass
    return {}


def save(**values):
    with lock("settings"):
        write(home() / "update.json", read() | values)

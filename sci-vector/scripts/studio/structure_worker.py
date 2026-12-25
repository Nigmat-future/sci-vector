"""Run a long local drawing command in its own cancellable process tree."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from structures.cif import StructureError

from .jobs import checkpoint


def _windows_tree(pid):
    """The view starts several spawn pools. Closing this job also stops their workers."""
    import win32api
    import win32con
    import win32job

    job = win32job.CreateJobObject(None, "")
    limits = win32job.JobObjectExtendedLimitInformation
    info = win32job.QueryInformationJobObject(job, limits)
    info["BasicLimitInformation"]["LimitFlags"] |= (
        win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    )
    win32job.SetInformationJobObject(job, limits, info)
    rights = win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE
    handle = win32api.OpenProcess(rights, False, pid)
    try:
        win32job.AssignProcessToJobObject(job, handle)
    finally:
        handle.Close()
    return job


def _close_tree(job):
    """Wait for every descendant to release its log and project handles."""
    import win32job

    try:
        info = win32job.JobObjectBasicAccountingInformation
        if win32job.QueryInformationJobObject(job, info)["ActiveProcesses"]:
            win32job.TerminateJobObject(job, 1)
            deadline = time.monotonic() + 10
            while win32job.QueryInformationJobObject(job, info)["ActiveProcesses"]:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.04)
    finally:
        job.Close()


def _run(args, work, failed="The exploded view could not be drawn. Try a draft or keep the assembled view."):
    windows = sys.platform == "win32"
    with subprocess.Popen(
        args,
        cwd=work,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        start_new_session=not windows,
    ) as process:
        job = None
        # Drain stderr independently so a long error or a stalled renderer can't
        # block cancellation. No file handle is inherited by grandchildren.
        lines = deque(maxlen=16)
        reader = Thread(target=lines.extend, args=(process.stderr,), daemon=True)
        reader.start()
        try:
            if windows:
                job = _windows_tree(process.pid)
            while process.poll() is None:
                update = lines[-1].decode("utf-8", "replace").strip() if lines else ""
                checkpoint(
                    update if update.startswith(("Drawing ", "Writing ")) else ""
                )
                try:
                    process.wait(timeout=0.15)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if job is not None:
                _close_tree(job)
            elif not windows and process.returncode is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if process.poll() is None:
                process.kill()
            reader.join(timeout=5)
        if process.returncode:
            detail = b"".join(lines).decode("utf-8", "replace")
            _, sep, reason = detail.rpartition("sci-vector: ")
            raise StructureError(
                reason.strip()[:400]
                if sep
                else failed
            )


def _command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--cli"]
    script = Path(__file__).resolve().parents[1] / "sci_vector.py"
    return [sys.executable, "-B", str(script)]


def run_sculpt(name: str, folder: Path, draft: bool) -> Path:
    """Draw a ready subject and return its graph."""
    args = [*_command(), "sculpt", name, "--graph", "-o", str(folder / "drawing")]
    if draft:
        args.append("--draft")
    _run(args, folder, "The illustration could not be drawn. Try again.")
    return folder / "drawing" / "graph.json"


def run_explode(cif: Path, output: Path, names: list[str], draft: bool) -> None:
    """Publish a complete editable graph and exports only on successful completion."""
    if cif.suffix.lower() not in (".cif", ".mmcif") or not cif.is_file():
        raise StructureError("Open a local mmCIF before separating its layers.")
    if (
        output.is_symlink()
        or output.exists()
        and (not output.is_dir() or any(output.iterdir()))
    ):
        raise StructureError("Choose a new output folder for the exploded view.")
    checkpoint(
        "Preparing an exploded draft…" if draft else "Preparing the full exploded view…"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".explode-") as staging:
        work = Path(staging).resolve()
        result = work / "result"
        args = [*_command(), "explode", str(cif.resolve()), "--offline", "-o", str(result)]
        if draft:
            args.append("--draft")
        if names:
            path = work / "names.json"
            path.write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")
            args.extend(["--names-json", str(path)])
        _run(args, work)
        checkpoint("Opening the editable layers…")
        if not all(
            (result / name).is_file()
            for name in ("graph.json", "source.json", "figure.pptx")
        ):
            raise StructureError("The exploded view is incomplete. Retry with a draft.")
        if output.exists():
            output.rmdir()  # only accept an empty destination
        result.rename(output)

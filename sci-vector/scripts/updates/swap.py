"""Windows handoff. This module and its imports must remain stdlib only."""

import ctypes
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import archive, store
from .archive import EXE, HELPER
from .model import digest, require

RECOVER = "Recover Sci Vector.cmd"
ROOT = Path(sys.executable).absolute().parent
RETRY = 30
WAIT = 60


def portable(root=ROOT):
    return (
        sys.platform == "win32"
        and getattr(sys, "frozen", False)
        and root.name != ".runtime"
        and (root / "Skill").is_dir()
        and (root / "files.json").is_file()
    )


def eligible(root, workspace=None):
    require(
        portable(root)
        and not str(root).startswith("\\\\")
        and root.name.lower() != ".sv-up"
        and root == store.plain(root).resolve()
        and os.access(root, os.W_OK)
        and os.access(root.parent, os.W_OK)
        and not store.home().resolve().is_relative_to(root)
        and not (workspace and workspace.resolve().is_relative_to(root)),
        "This folder needs a manual update. Use a writable local folder outside the workspace.",
    )
    store.plain(root.parent / ".sv-up")
    # Windows reports os.access(..., W_OK) for directories with a deny ACL.
    # tempfile retries that case as name collisions, so probe exactly once.
    for directory in (root, root.parent):
        probe = directory / (".sv-write-" + secrets.token_hex(8))
        with probe.open("xb"):
            pass
        probe.unlink()


def running(root):
    return next(processes(root), None) is not None


def processes(root):
    """Compare full image paths. Windows can rename live executables."""
    if os.name != "nt":
        return False
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    needed = ctypes.c_ulong()
    ids = (ctypes.c_ulong * 65536)()
    if not ctypes.windll.psapi.EnumProcesses(
        ids, ctypes.sizeof(ids), ctypes.byref(needed)
    ) or needed.value >= ctypes.sizeof(ids):
        raise OSError("Cannot list running applications.")
    buf = ctypes.create_unicode_buffer(32768)
    for pid in ids[: needed.value // ctypes.sizeof(ctypes.c_ulong)]:
        if pid == os.getpid():
            continue
        handle = ctypes.c_void_p(k.OpenProcess(0x1000, False, pid))
        if not handle:
            continue
        try:
            size = ctypes.c_ulong(len(buf))
            if k.QueryFullProcessImageNameW(
                handle, 0, buf, ctypes.byref(size)
            ) and Path(buf.value).is_relative_to(root):
                yield pid
        finally:
            k.CloseHandle(handle)
    return False


def spawn(args, cwd, console=False):
    # The bootloader inherits both the DLL directory and private _PYI_ state.
    env = {k: v for k, v in os.environ.items() if not k.startswith("_PYI_")}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    frozen = os.name == "nt" and getattr(sys, "frozen", False)
    if frozen:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        return subprocess.Popen(
            args,
            cwd=cwd,
            env=env,
            creationflags=(
                subprocess.CREATE_NEW_CONSOLE
                if console
                else subprocess.CREATE_NO_WINDOW
            )
            if os.name == "nt"
            else 0,
            **(
                {}
                if console
                else {
                    "stdin": subprocess.DEVNULL,
                    "stdout": subprocess.DEVNULL,
                    "stderr": subprocess.DEVNULL,
                }
            ),
        )
    finally:
        if frozen:
            ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)


def test(folder, progress=lambda *_: None):
    with tempfile.TemporaryDirectory() as tmp:
        process = spawn([folder / EXE, "--self-test"], tmp)
        until = time.monotonic() + 120
        try:
            while process.poll() is None:
                progress("checking", 0)
                require(time.monotonic() < until, "Studio self-test timed out.")
                time.sleep(0.2)
            require(process.returncode == 0, "Studio self-test failed.")
        finally:
            if process.poll() is None:
                process.kill()  # Only our disposable self-test, never an editor.
                process.wait()


def space(root, artifact):
    require(bool(store.home().anchor), "Missing user data location.")
    local = store.plain(store.home())
    local.mkdir(exist_ok=True, parents=True)
    known = set(archive.index(root))
    extra = sum(
        f.stat().st_size
        for f in archive.walk(root)
        if f.relative_to(root).as_posix() not in known
    )
    need = artifact["unpacked_size"] * 2 + extra
    download = artifact["size"] + 50_000_000
    require(
        shutil.disk_usage(local).free >= download
        and shutil.disk_usage(root).free
        >= need + (download if root.drive == local.drive else 0),
        "Not enough disk space.",
    )


def retire_helper(root):
    # Only reclaim the previous, inactive assistant recorded by this installation.
    ident = previous(root).get("helper")
    if ident and re.fullmatch("[0-9a-f]{8}", ident):
        folder = store.plain(store.home() / "helper" / ident)
        if (
            folder.is_dir()
            and not (folder / "pending.json").exists()
            and not running(folder)
        ):
            shutil.rmtree(folder, ignore_errors=True)


def stage(root):
    parent = store.plain(root.parent / ".sv-up")
    parent.mkdir(exist_ok=True)
    job = parent / secrets.token_hex(4)
    job.mkdir()
    return job


def prepare(root, file, target, artifact, progress):
    job = stage(root)
    try:
        archive.extract(file, job / "new", target, artifact, progress)
        test(job / "new", progress)
        return job
    except BaseException:
        shutil.rmtree(job, ignore_errors=True)
        raise


def incomplete(root):
    """A launch during a pending switch must never open the user's library."""
    cmd = root.parent / RECOVER
    if not cmd.is_file() or cmd.stat().st_size > 1024:
        return False
    match = re.search(rb"--recover ([a-f0-9]{8}) ", cmd.read_bytes())
    if match:
        ident = match[1].decode()
        ticket = store.plain(store.home() / "helper" / ident / "pending.json")
        return (
            ticket.is_file() and Path(json.loads(ticket.read_bytes())["root"]) == root
        )
    return False


def history(root):
    key = hashlib.sha256(str(root).casefold().encode()).hexdigest()[:24]
    return store.home() / "installs" / (key + ".json")


def previous(root):
    try:
        return json.loads(store.plain(history(root)).read_bytes())
    except (ValueError, OSError):
        return {}


def job_path(root, ident):
    require(re.fullmatch("[a-f0-9]{8}", ident), "Invalid update ID.")
    return store.plain(root.parent / ".sv-up" / ident)


def backup(root):
    ident = previous(root).get("backup")
    if ident:
        directory = store.plain(job_path(root, ident) / "old")
        if directory.is_dir():
            return directory


def size(folder):
    return (
        sum(f.stat().st_size for f in archive.walk(store.plain(folder)))
        if folder and folder.is_dir()
        else 0
    )


def restore_stage(root):
    old = backup(root)
    require(
        old and not running(old), "No available backup. Close other copies of Studio."
    )
    target = json.loads((old / "version.json").read_bytes())["version"]
    require(
        digest(old / "files.json") == previous(root)["inventory"],
        "Backup inventory changed.",
    )
    archive.verify(old, target, exact=False)
    job = stage(root)
    try:
        for name in [*archive.index(old), "files.json"]:
            dest = job / "new" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old / name, dest)
        archive.verify(job / "new", target)
        test(job / "new")
        return job, target
    except BaseException:
        shutil.rmtree(job, ignore_errors=True)
        raise


def preserve(root, new):
    old = archive.index(root)
    kept = []
    copied = []
    for f in archive.walk(root):
        rel = f.relative_to(root)
        name = rel.as_posix()
        dest = new / rel
        if name == "files.json":
            continue
        if name in old:
            if archive.record(f) != old[name]:
                kept.append(name)
        elif (
            rel.parts[0].lower() in ("_internal", "updater", "skill")
            or dest.exists()
            or any(p.is_file() for p in dest.parents)
        ):
            kept.append(name)
        else:
            store.plain(dest).parent.mkdir(parents=True, exist_ok=True)
            with f.open("rb") as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out)
            copied.append(name)
    return kept, copied


def move(src, dest):
    until = time.monotonic() + RETRY
    while True:
        try:
            store.plain(src).rename(store.plain(dest))
            return
        except OSError as exc:
            if time.monotonic() >= until:
                raise RuntimeError(
                    "Close terminals and files in the application folder, then retry."
                ) from exc
            time.sleep(0.25)


def checkpoint(job, data, state):
    store.write(job / "journal.json", data | {"state": state})
    data["state"] = state


def script(ident):
    # Leave the batch context before the helper removes the recovery file.
    return (
        '@echo off\r\nsetlocal DisableDelayedExpansion\r\n(goto) 2>nul & "%LOCALAPPDATA%\\Sci Vector\\helper\\'
        + ident
        + '\\Sci Vector Updater.exe" --recover '
        + ident
        + " || (pause & exit /b 1)\r\n"
    ).encode("ascii")


def finish(root, job, data):
    prior = previous(root)
    if data["state"] == "committed":
        store.write(
            history(root),
            {
                "backup": job.name,
                "helper": job.name,
                "inventory": data["old_hash"],
                "kept": data["kept"],
                "result": "committed",
                "version": data["target"],
            },
        )
        # Never silently remove the only copy of a modified or user file.
        if (
            prior.get("backup")
            and prior["backup"] != job.name
            and not prior.get("kept")
        ):
            older = job_path(root, prior["backup"]) / "old"
            if older.is_dir() and not running(older):
                try:
                    archive.verify(
                        older,
                        json.loads((older / "version.json").read_bytes())["version"],
                        exact=False,
                    )
                    previous_files = set(archive.index(older)) | {"files.json"}
                    for file in archive.walk(older):
                        rel = file.relative_to(older)
                        if rel.as_posix() not in previous_files:
                            require(
                                (root / rel).is_file()
                                and digest(file) == digest(root / rel),
                                "Retain user data.",
                            )
                    shutil.rmtree(older)
                except (OSError, ValueError):
                    pass
    else:
        store.write(
            history(root),
            prior
            | {
                "result": "restored",
                "helper": job.name,
                "detail": data.get("detail", "The update was interrupted."),
            },
        )
    cmd = root.parent / RECOVER
    if cmd.is_file() and cmd.read_bytes() == script(job.name):
        cmd.unlink()
    (store.home() / "helper" / job.name / "pending.json").unlink(missing_ok=True)


def recover(root, job, data):
    """Directory presence disambiguates a crash before or after either rename."""
    old = store.plain(job / "old")
    if data["state"] != "committed":
        if old.exists():
            if root.exists():
                move(root, job / "failed")
            move(old, root)
        require((root / EXE).is_file(), "Cannot find the original installation.")
        checkpoint(job, data, "restored")
        if store.plain(job / "new").exists():
            shutil.rmtree(job / "new", ignore_errors=True)
    finish(root, job, data)


def switch(root, job, data):
    try:
        until = time.monotonic() + WAIT
        while running(root):
            require(time.monotonic() < until, "Close other copies of Studio.")
            time.sleep(0.2)
        new = job / "new"
        require(
            digest(store.plain(new / "files.json")) == data["new_hash"],
            "Staged application changed.",
        )
        archive.verify(new, data["target"])
        require(
            digest(root / "files.json") == data["old_hash"],
            "Installed inventory changed.",
        )
        data["kept"], data["copied"] = preserve(root, new)
        checkpoint(job, data, "moving_old")
        require(not running(root), "Close other copies of Studio.")
        move(root, job / "old")
        checkpoint(job, data, "old_moved")
        checkpoint(job, data, "moving_new")
        move(new, root)
        checkpoint(job, data, "testing")
        test(root)
        checkpoint(job, data, "committed")
    except Exception as error:  # noqa: BLE001 - any failure before commit needs recovery
        data["detail"] = str(error)
        recover(root, job, data)
        return
    finish(root, job, data)


def launch(root, job, target, workspace=None, port=0):
    eligible(root, workspace)
    require(not running(root), "Close other copies of Studio first.")
    require(not (root.parent / RECOVER).exists(), "Run Recover Sci Vector.cmd first.")
    require(job == job_path(root, job.name), "Invalid update location.")
    retire_helper(root)
    helper = store.plain(store.home() / "helper" / job.name)
    helper.parent.mkdir(parents=True, exist_ok=True)
    files = archive.index(root)
    expected = {n for n in files if n.startswith("Updater/")}
    require(
        {p.relative_to(root).as_posix() for p in archive.walk(root / "Updater")}
        == expected,
        "Missing updater files.",
    )
    for file in archive.walk(root / "Updater"):
        require(
            archive.record(file) == files.get(file.relative_to(root).as_posix()),
            "Invalid updater files.",
        )
    shutil.copytree(root / "Updater", helper)
    data = {
        "root": str(root),
        "target": target,
        "workspace": str(workspace) if workspace else None,
        "port": port,
        "old_hash": digest(root / "files.json"),
        "new_hash": digest(job / "new/files.json"),
    }
    checkpoint(job, data, "prepared")
    store.write(helper / "pending.json", data)
    with (root.parent / RECOVER).open("xb") as f:
        f.write(script(job.name))
        f.flush()
        os.fsync(f.fileno())
    try:
        spawn([helper / Path(HELPER).name, job.name], helper)
    except OSError:
        (root.parent / RECOVER).unlink()
        (helper / "pending.json").unlink()
        raise


def main(ident, recovery=False):
    helper = Path(sys.executable).parent
    require(
        helper == store.plain(store.home() / "helper" / ident)
        and re.fullmatch("[0-9a-f]{8}", ident),
        "Invalid helper location.",
    )
    ticket = json.loads((helper / "pending.json").read_bytes())
    root = store.plain(Path(ticket["root"]))
    job = job_path(root, ident)
    data = json.loads(store.plain(job / "journal.json").read_bytes())
    require(
        all(ticket[k] == data[k] for k in ticket if k != "state"),
        "Update journal differs from the local request.",
    )
    until = time.monotonic() + 10
    while True:
        try:
            with store.lock():
                if recovery:
                    require(not running(root), "Close Studio before recovery.")
                    recover(root, job, data)
                else:
                    require(data["state"] == "prepared", "Run Recover Sci Vector.cmd.")
                    switch(root, job, data)
                break
        except RuntimeError as exc:
            if (
                str(exc) != "An update is already in progress."
                or time.monotonic() > until
            ):
                raise
            time.sleep(0.2)
    if data["workspace"]:
        spawn(
            [
                root / EXE,
                "--workspace",
                data["workspace"],
                "--port",
                str(data["port"]),
                "--resume",
            ],
            helper,
            True,
        )

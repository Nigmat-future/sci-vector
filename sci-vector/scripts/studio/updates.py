"""Private Studio routes. A download never takes the editor's drawing lock."""

import asyncio
import json
import os
import shutil
import threading
from pathlib import Path

from bootstrap import VERSION
from fastapi import Body, HTTPException, Request
from updates import cli, source, store, swap
from updates.model import digest, require, version


def skill_info(path=""):
    target = Path(
        path
        or Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
        / "skills/sci-vector"
    )
    require(
        target.is_absolute()
        and target.name == "sci-vector"
        and not str(target).startswith("\\\\")
        and ".." not in target.parts,
        "Choose the installed sci-vector folder.",
    )
    store.plain(target)
    lock = store.plain(target.parent / ".sci-vector-install")
    info = {
        "target": str(target),
        "bytes": swap.size(target.parent.parent / "sci-vector-backups"),
    }
    if lock.exists():
        note = store.plain(lock / "restore.txt")
        info["recovery"] = (
            note.read_text(encoding="utf8")[:2000]
            if note.exists()
            else f"Check the interrupted installation at {lock}."
        )
    elif store.plain(target / "SKILL.md").is_file():
        metadata = store.plain(target / "scripts/version.json")
        if metadata.is_file():
            info["version"] = json.loads(metadata.read_bytes())["version"]
    return info


def install_skill(path):
    require(swap.portable(), "Install from a Windows package.")
    info = skill_info(path)
    target = Path(info["target"])
    require(not info.get("recovery"), info.get("recovery", ""))
    require(
        info.get("version") and version(info["version"]) < version(VERSION),
        "Choose an older installed Skill.",
    )
    require(not swap.running(target), "Close Codex before upgrading the Skill.")
    process = swap.spawn(
        [swap.ROOT / swap.EXE, "--install-skill", "--target", target], swap.ROOT.parent
    )
    require(
        process.wait() == 0,
        "Skill upgrade failed. Check the previous installation and its backup.",
    )
    return skill_info(path)


class Controller:
    def __init__(self, workspace):
        self.workspace = workspace
        self.result = {"status": "idle"}
        self.busy = threading.Lock()
        self.stop = threading.Event()
        self.job = None
        self.seal = None
        self.phase = ""
        self.received = 0
        self.error = ""

    def start(self):
        if store.read().get("auto") and not source.disabled():

            def automatic():
                if self.busy.acquire(False):
                    try:
                        self.phase = "checking_release"
                        self.result = source.check(VERSION, True) or self.result
                    except (OSError, ValueError, RuntimeError):
                        self.result = {"status": "unavailable"}
                    finally:
                        self.phase = ""
                        self.busy.release()

            threading.Thread(target=automatic, daemon=True).start()

    def snapshot(self, details=False):
        info = (
            cli.status()
            | self.result
            | {"phase": self.phase, "received": self.received, "error": self.error}
        )
        if details and info["portable"]:
            try:
                swap.eligible(swap.ROOT, self.workspace)
            except (ValueError, OSError):
                info["portable"] = False
            info.update(
                history=swap.previous(swap.ROOT),
                backup=swap.size(swap.backup(swap.ROOT)),
            )
            try:
                info["skill"] = skill_info()
            except (ValueError, OSError, KeyError):
                pass
        return info

    def discard(self):
        if self.job and not (self.job / "journal.json").exists():
            shutil.rmtree(self.job, ignore_errors=True)
            self.job = None

    def progress(self, phase, n):
        if self.stop.is_set():
            raise InterruptedError()
        self.phase = phase
        self.received = n

    def begin(self):
        if not self.busy.acquire(False):
            raise HTTPException(409, "An update is already in progress.")
        self.error = ""

    def download(self, m):
        try:
            with store.lock():
                self.job = cli.fetch(m, self.progress, self.workspace)
                self.seal = digest(self.job / "new/files.json")
                self.phase = "ready"
        except InterruptedError:
            self.phase = ""
        except Exception as error:  # noqa: BLE001 - report worker failures to the panel
            self.error = str(error)
            self.phase = ""
        finally:
            self.busy.release()

    def handoff(self, state, rollback, body):
        with store.lock():
            if rollback:
                require(
                    body.get("confirm") is True,
                    "Back up your projects and confirm rollback.",
                )
                job, target = swap.restore_stage(swap.ROOT)
            else:
                require(
                    self.phase == "ready" and self.job, "Download the release first."
                )
                m = cli.available()
                target = m["version"]
                artifact = m["artifacts"]["windows-x64"]
                require(
                    target == body.get("version") == self.result["manifest"]["version"]
                    and artifact["sha256"] == body.get("sha256")
                    and artifact == self.result["manifest"]["artifacts"]["windows-x64"]
                    and self.seal == digest(self.job / "new/files.json"),
                    "Release changed. Check and confirm again.",
                )
                job = self.job
            swap.launch(swap.ROOT, job, target, self.workspace, state.port)


def register(router, root, active_swarm):
    @router.get("/updates")
    def status(request: Request, details: bool = False):
        return request.app.state.updates.snapshot(details)

    @router.post("/updates/settings")
    def settings(request: Request, body: dict):
        require(
            set(body) <= {"auto", "skip"} and type(body.get("auto", False)) is bool,
            "Invalid update setting.",
        )
        if "skip" in body and body["skip"] != "":
            version(body["skip"])
        store.save(**body)
        return request.app.state.updates.snapshot()

    @router.post("/updates/check")
    def check(request: Request):
        c = request.app.state.updates
        c.begin()
        try:
            c.discard()
            c.phase = "checking_release"
            c.result = source.check(VERSION)
        finally:
            c.phase = ""
            c.busy.release()
        return c.snapshot()

    @router.post("/updates/download", status_code=202)
    def download(request: Request, body: dict):
        c = request.app.state.updates
        c.begin()
        try:
            m = c.result.get("manifest")
            require(
                c.result["status"] == "available"
                and not c.job
                and m["version"] == body.get("version")
                and m["artifacts"]["windows-x64"]["sha256"] == body.get("sha256"),
                "Check and confirm this version first.",
            )
            c.phase = "downloading"
            c.received = 0
            c.stop.clear()
            threading.Thread(target=c.download, args=(m,), daemon=True).start()
        except Exception:
            c.busy.release()
            raise
        return c.snapshot()

    @router.post("/updates/cancel")
    def cancel(request: Request):
        c = request.app.state.updates
        c.stop.set()
        return c.snapshot()

    @router.post("/updates/skill")
    def skill(request: Request, body: dict):
        c = request.app.state.updates
        c.begin()
        try:
            with store.lock():
                path = body.get("target", "")
                return (
                    install_skill(path)
                    if body.get("confirm") is True
                    else skill_info(path)
                )
        except (ValueError, RuntimeError, OSError) as exc:
            raise HTTPException(409, str(exc)) from exc
        finally:
            c.busy.release()

    @router.post("/updates/cleanup")
    def cleanup(request: Request, confirm: bool = Body(embed=True)):
        require(confirm and swap.portable(), "Confirm removal first.")
        with store.lock():
            old = swap.backup(swap.ROOT)
            require(old and not swap.running(old), "Backup is missing or still in use.")
            swap.size(old)
            shutil.rmtree(old)
            store.write(swap.history(swap.ROOT), {})
        return {}

    @router.post("/updates/apply", status_code=202)
    @router.post("/updates/rollback", status_code=202)
    async def restart(request: Request, body: dict):
        state = request.app.state
        if state.closing or state.writers or state.tasks or active_swarm():
            raise HTTPException(
                409,
                "Finish or stop the running drawing first. Apply or discard any Swarm layers.",
            )
        c = state.updates
        c.begin()
        state.closing = True
        try:
            require(
                getattr(state, "server", None) and swap.portable(),
                "This installation needs a manual update.",
            )
            require(not swap.running(swap.ROOT), "Close other copies of Studio first.")
            await asyncio.to_thread(
                c.handoff, state, request.url.path.endswith("/rollback"), body
            )
            state.server.should_exit = True
            return {"status": "restarting"}
        except Exception as exc:
            state.closing = False
            raise HTTPException(409, str(exc)) from exc
        finally:
            c.busy.release()

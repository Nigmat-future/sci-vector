"""Exercise real Windows onedir updates in a disposable, Python-free environment."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "sci-vector/scripts"
sys.path.insert(0, str(SCRIPTS))
from updates import archive, model, store, swap


def log(name):
    print(name, flush=True)


def run(*args, ok=True, cwd=None):
    result = subprocess.run(
        args,
        check=False,
        cwd=cwd,
        capture_output=True,
        encoding="utf8",
        errors="replace",
        timeout=240,
        input="",
    )
    if (result.returncode == 0) != ok:
        raise RuntimeError(
            f"{args} returned {result.returncode}: {result.stdout[-1000:]} {result.stderr[-1000:]}"
        )
    return result.stdout.strip()


def wait_for(condition, timeout=160):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if condition():
            return
        time.sleep(0.15)
    raise TimeoutError("The frozen helper did not complete.")


def clone(src, dest):
    # All fixture files are immutable. Replace a link before editing its contents.
    shutil.copytree(src, dest, copy_function=os.link)


def crash_build(base):
    """Test-only onedir: stop immediately after a durable checkpoint, without cleanup."""
    launcher = base / "interrupt.py"
    launcher.write_text(
        """
import os,sys
from updates import swap
save=swap.checkpoint
def interrupt(job,data,state):
    save(job,data,state)
    if state==sys.argv[2]:os._exit(71)
swap.checkpoint=interrupt
if sys.argv[2]=='prepared':os._exit(71)
if sys.argv[2]=='restored':
    def fail(*_):raise ValueError('injected final failure')
    swap.test=fail
swap.main(sys.argv[1])
""",
        encoding="utf8",
    )
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--onedir",
        "--noupx",
        "--log-level",
        "WARN",
        "--paths",
        SCRIPTS,
        "--specpath",
        base,
        "--distpath",
        base,
        "--workpath",
        base / "work",
        launcher,
    )
    return base / "interrupt"


def make_fixture(root, base, current):
    higher = base / "higher"
    clone(root, higher)
    major, minor, patch_version = model.version(current)
    target = f"{major}.{minor}.{patch_version + 1}"
    for name in archive.VERSIONS:
        file = higher / name
        store.write(
            file, json.loads(file.read_bytes()) | {"version": target, "base": current}
        )
    archive.inventory(higher)
    file = base / "local-only.zip"
    with ZipFile(file, "x", ZIP_DEFLATED) as z:
        for f in archive.walk(higher):
            z.write(f, "Sci Vector/" + f.relative_to(higher).as_posix())
    return higher, target, file


def interruptions(root, higher, target, current, instrument):
    states = [
        "prepared",
        "moving_old",
        "old_moved",
        "moving_new",
        "testing",
        "restored",
        "committed",
    ]
    for state in states:
        job = swap.stage(root)
        clone(higher, job / "new")
        helper = store.home() / "helper" / job.name
        with (
            patch.object(swap, "portable", return_value=True),
            patch.object(swap, "spawn"),
        ):
            swap.launch(root, job, target)
        clone(instrument, helper / "probe")
        # Run the instrumented helper beside its ticket with its own DLL directory.
        shutil.copyfile(helper / "pending.json", helper / "probe/pending.json")
        sibling = helper.with_name(job.name + "-original")
        helper.rename(sibling)
        (sibling / "probe").rename(helper)
        res = subprocess.run(
            [helper / "interrupt.exe", job.name, state],
            cwd=helper,
            check=False,
            timeout=120,
        )
        assert res.returncode == 71, (state, res.returncode)
        assert json.loads((job / "journal.json").read_bytes())["state"] == state
        helper.rename(sibling / "probe")
        sibling.rename(helper)
        run(
            os.environ["COMSPEC"],
            "/d",
            "/c",
            "call",
            root.parent / swap.RECOVER,
            cwd=root.parent,
        )
        assert run(root / archive.EXE, "--self-test") == (
            target if state == "committed" else current
        )
        assert not (root.parent / swap.RECOVER).exists()
        log("Interrupted and recovered: " + state)
    return states


def skill(root, base):
    exe = root / archive.EXE
    target = base / "Codex/skills/sci-vector"
    cmd = [exe, "--install-skill", "--target", target]
    data = json.loads(run(*cmd))
    (target / "references/my notes.md").write_bytes(b"private")
    launcher = target / ".runtime" / archive.EXE
    with subprocess.Popen(
        [launcher, "--workspace", base / "other", "--no-browser"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as p:
        try:
            assert any(b"http://127." in line for line in p.stdout)
            assert swap.running(target)
            run(*cmd, ok=False)
            from studio.updates import install_skill

            with (
                patch.object(swap, "portable", return_value=True),
                patch("studio.updates.VERSION", "99.0.0"),
            ):
                try:
                    install_skill(str(target))
                except ValueError as exc:
                    assert "Close Codex" in str(exc)
                else:
                    raise AssertionError("Running Skill accepted")
        finally:
            p.terminate()
    receipt = (target / ".verified.json").read_bytes()
    run(launcher, "--skill", "update", "apply", "--yes", ok=False)
    assert receipt == (target / ".verified.json").read_bytes()
    version = root / "_internal/pptx/templates/default.pptx"
    old = version.read_bytes()
    try:
        store.write(version, {"broken": "template"})
        run(*cmd, ok=False)
    finally:
        version.write_bytes(old)
    assert receipt == (target / ".verified.json").read_bytes()
    assert (target / "references/my notes.md").read_bytes() == b"private"
    return data["version"], target


def api_upgrade(root, workspace, current, target, package):
    """Inject the release transport only. The real helper restarts a frozen server."""
    import io
    import socket
    from types import SimpleNamespace
    from urllib.request import ProxyHandler, Request, build_opener
    from urllib.response import addinfourl

    from fastapi.testclient import TestClient
    from studio.service import application
    from updates import source

    with ZipFile(package) as z:
        dims = archive.inspect_zip(z)
    items = {
        k: {"name": n, "size": 1, "sha256": "0" * 64} for k, n in model.NAMES.items()
    }
    items["windows-x64"].update(dims | archive.record(package))
    m = model.validate(
        {
            "schema": "sci-vector.update/1",
            "product": "sci-vector",
            "channel": "stable",
            "version": target,
            "base": current,
            "withdrawn": model.WITHDRAWN,
            "signature": None,
            "commit": "0" * 40,
            "built_at": "2026-12-28T00:00:00Z",
            "min_updater": 1,
            "artifacts": items,
        }
    )
    calls = []

    def fixture(request, timeout):
        url = request.full_url
        calls.append(url)
        assert request.get_header("User-agent") == "sci-vector"
        if url == model.RELEASES + "latest/download/update-v1.json":
            body = io.BytesIO(json.dumps(m).encode())
        else:
            assert (
                url
                == model.RELEASES
                + "download/v"
                + target
                + "/"
                + model.NAMES["windows-x64"]
            )
            body = package.open("rb")
        return addinfourl(body, {}, url, 200)

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    host = f"http://127.0.0.1:{port}"
    app = application(workspace)
    app.state.port = port
    app.state.server = SimpleNamespace(should_exit=False)
    with (
        patch.dict(os.environ, {"SCI_VECTOR_NO_UPDATE_CHECK": "0"}),
        patch.object(swap, "ROOT", root),
        patch.object(swap, "portable", return_value=True),
        patch.object(
            source, "build_opener", return_value=SimpleNamespace(open=fixture)
        ),
        TestClient(app, base_url=host) as client,
    ):
        app.state.updates.start()
        token = client.get("/").text.split('name="sv-token" content="')[1].split('"')[0]
        client.headers["x-sci-vector"] = token
        assert client.get("/api/updates").is_success and not calls
        result = client.post("/api/updates/check", json={})
        assert result.json()["status"] == "available", result.text
        pick = {"version": target, "sha256": items["windows-x64"]["sha256"]}
        assert client.post("/api/updates/download", json=pick).status_code == 202
        wait_for(lambda: not app.state.updates.busy.locked())
        assert app.state.updates.phase == "ready", app.state.updates.error
        assert client.post("/api/updates/apply", json=pick).status_code == 202
        assert app.state.server.should_exit and len(calls) == 3
    local = build_opener(ProxyHandler({}))

    def restarted():
        try:
            with local.open(host, timeout=2) as page:
                fresh = (
                    page.read()
                    .decode()
                    .split('name="sv-token" content="')[1]
                    .split('"')[0]
                )
            assert fresh != token
            with local.open(
                Request(host + "/api/updates", headers={"X-Sci-Vector": fresh}),
                timeout=5,
            ) as page:
                result = json.load(page)
                assert result["current"] == target, result
            return True
        except OSError:
            return False

    try:
        wait_for(restarted)
    finally:
        for pid in swap.processes(root):
            os.kill(pid, 15)
        wait_for(lambda: not swap.running(root))
    log("Confirmed API update, same-port restart and token rotation")


def readonly(base):
    """Deny file creation only on a new, empty, disposable directory."""
    folder = base / "read only"
    folder.mkdir()
    sid = run("whoami.exe", "/user", "/fo", "csv", "/nh").rsplit(",", 1)[1].strip('"')
    assert sid.startswith("S-1-")
    try:
        run("icacls.exe", folder, "/deny", f"*{sid}:(WD,AD)")
        with patch.object(swap, "portable", return_value=True):
            try:
                swap.eligible(folder)
            except (PermissionError, ValueError):
                log("Read-only installation refused")
            else:
                raise AssertionError("Read-only folder accepted")
    finally:
        run("icacls.exe", folder, "/remove:d", "*" + sid)


def check(base, file, instrument):
    current = json.loads((SCRIPTS / "version.json").read_bytes())["version"]
    with ZipFile(file) as z:
        item = archive.inspect_zip(z) | archive.record(file)
    readonly(base)
    root = base / "图版 Studio"
    archive.extract(file, root, current, item)
    exe = root / archive.EXE
    assert run(exe, "--self-test") == current
    assert not json.loads(run(exe, "--cli", "update", "status"))["auto"]
    assert json.loads(run(exe, "--cli", "update", "check"))["status"] == "unavailable"
    log("Fresh extraction and offline launch passed")
    higher, target, package = make_fixture(root, base, current)
    assert run(higher / archive.EXE, "--self-test") == target
    workspace = base / "工作区 Library"
    workspace.mkdir()
    (workspace / "private.json").write_bytes(b"private")
    before = archive.record(workspace / "private.json")
    for name in ("models/slimsam/test.onnx", "lens/figure.svg"):
        f = root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"preserve")
    (root / "_internal/obsolete.py").write_bytes(b"old")
    with subprocess.Popen(
        [exe, "--no-browser", "--workspace", workspace],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as p:
        try:
            assert any(b"http://127." in line for line in p.stdout)
            assert swap.running(root)
            error = json.loads(
                run(exe, "--cli", "update", "rollback", "--yes", ok=False)
            )
            assert "Close Studio" in error["detail"], error
        finally:
            p.terminate()
    log("Second instance refused")
    with patch.object(swap, "RETRY", 0.35):
        with (root / "lens/figure.svg").open("rb"):
            try:
                swap.move(root, base / "locked")
            except RuntimeError:
                pass
            else:
                raise AssertionError("An open file did not block the move")
        with subprocess.Popen(
            [os.environ["COMSPEC"], "/d", "/q"],
            cwd=root,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
        ) as cmd:
            try:
                try:
                    swap.move(root, base / "locked")
                except RuntimeError:
                    pass
                else:
                    raise AssertionError("An open terminal did not block the move")
            finally:
                cmd.terminate()
    log("Open file and terminal refused")
    skill_version, installed = skill(root, base)
    assert skill_version == current
    log(
        "Skill install, busy detection, receipt retention and failed install recovery passed"
    )
    args = [
        exe,
        "--cli",
        "update",
        "apply",
        "--from",
        package,
        "--sha256",
        model.digest(package),
    ]
    refusal = run(*args, ok=False)
    assert "--yes" in refusal, refusal
    null_input = subprocess.run(
        args, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=45
    )
    assert null_input.returncode and b"--yes" in null_input.stdout

    def finish(*params):
        result = json.loads(run(*params))
        journal = Path(result["journal"])
        wait_for(lambda: not (root.parent / swap.RECOVER).exists())
        report = json.loads(journal.read_bytes())
        assert report["state"] == "committed", report
        for name in ("models/slimsam/test.onnx", "lens/figure.svg"):
            assert (root / name).read_bytes() == b"preserve"
        assert not (root / "_internal/obsolete.py").exists()
        assert archive.record(workspace / "private.json") == before
        return report

    result = finish(*args, "--yes")
    assert "_internal/obsolete.py" in result["kept"]
    assert run(exe, "--self-test") == target
    upgraded = json.loads(run(exe, "--install-skill", "--target", installed))
    assert upgraded["version"] == target and upgraded["backup"]
    assert (installed / "references/my notes.md").read_bytes() == b"private"
    log("Offline update to " + target + " and independent Skill upgrade passed")
    finish(exe, "--cli", "update", "rollback", "--yes")
    assert run(exe, "--self-test") == current
    assert run(installed / ".runtime" / archive.EXE, "--skill", "--version") == target
    log("Manual rollback passed")
    broken = base / "broken"
    clone(higher, broken)
    (broken / "_internal/studio/web/updates.js").unlink()
    archive.inventory(broken)
    try:
        swap.test(broken)
    except ValueError:
        pass
    else:
        raise AssertionError("Invalid release accepted")
    job = swap.stage(root)
    broken.rename(job / "new")
    with patch.object(swap, "portable", return_value=True):
        swap.launch(root, job, target)
    wait_for(lambda: not (root.parent / swap.RECOVER).exists())
    result = json.loads((job / "journal.json").read_bytes())
    assert result["state"] == "restored" and "self-test failed" in result["detail"], (
        result
    )
    assert run(exe, "--self-test") == current
    log("Both self-test failures contained")
    api_upgrade(root, workspace, current, target, package)
    finish(exe, "--cli", "update", "rollback", "--yes")
    states = interruptions(root, higher, target, current, instrument)
    return {
        "same_port_restart": True,
        "default_requests": 0,
        "version": current,
        "local_fixture": target,
        "recovered": states,
        "workspace_unchanged": archive.record(workspace / "private.json") == before,
        "skill": "installed, busy, failed, upgraded independently",
        "rollback": "automatic and manual",
        "python_on_path": False,
        "sha256": model.digest(file),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("This check requires Windows.")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            str(ROOT / "tests/test_updates_studio.py"),
        ],
        check=True,
        cwd=ROOT,
    )
    with tempfile.TemporaryDirectory(prefix="sv-update-") as tmp:
        base = Path(tmp)
        instrument = crash_build(base)
        with patch.dict(
            os.environ,
            {
                "LOCALAPPDATA": str(base / "本地 Settings"),
                "CODEX_HOME": str(base / "Codex"),
                "SCI_VECTOR_NO_UPDATE_CHECK": "1",
                "PATH": str(Path(os.environ["SYSTEMROOT"]) / "System32"),
            },
        ):
            assert not shutil.which("python")
            result = check(base, args.file.resolve(), instrument)
            assert result["workspace_unchanged"]
            store.write(args.report.resolve(), result)
            log("Windows update acceptance passed")


if __name__ == "__main__":
    main()

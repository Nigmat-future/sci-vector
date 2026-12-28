"""JSON CLI and operations shared by the Studio controller."""

import json
import sys
from pathlib import Path
from zipfile import ZipFile

from bootstrap import VERSION

from . import archive, source, store, swap
from .model import LIMIT, RELEASES, WITHDRAWN, digest, newer, require


def instructions():
    if swap.portable():
        return "Back up projects and extract the Windows ZIP into a new folder."
    if swap.ROOT.name == ".runtime":
        return "Close Codex and run Install Skill.cmd from the new Windows package."
    if (Path(__file__).resolve().parents[3] / ".git").exists():
        return "Review local changes and run git pull --ff-only."
    return "Download sci-vector.zip and run scripts/bootstrap.py install from a fresh copy."


def status():
    return {
        "current": VERSION,
        "withdrawn": VERSION in WITHDRAWN,
        "portable": swap.portable(),
        "instructions": instructions(),
        "disabled": source.disabled(),
        "auto": False,
        **store.read(),
    }


def available():
    result = source.check(VERSION)
    require(
        result["status"] == "available",
        result.get("detail", "No newer stable release."),
    )
    m = result["manifest"]
    require(m["min_updater"] <= 1, "Update manually from GitHub.")
    return m


def fetch(m, progress, workspace=None):
    swap.eligible(swap.ROOT, workspace)
    require(
        m["min_updater"] <= 1 and newer(m["version"], VERSION, m["withdrawn"]),
        "Manual update required.",
    )
    artifact = m["artifacts"]["windows-x64"]
    swap.space(swap.ROOT, artifact)
    file = source.download(m, progress)
    return swap.prepare(swap.ROOT, file, m["version"], artifact, progress)


def offline(file, checksum):
    require(
        checksum and file.stat().st_size <= LIMIT and digest(file) == checksum.lower(),
        "Supply a trusted matching --sha256.",
    )
    with ZipFile(file) as z:
        artifact = archive.inspect_zip(z) | {
            "size": file.stat().st_size,
            "sha256": checksum.lower(),
        }
        info = z.getinfo("Sci Vector/version.json")
        require(info.file_size < 4096)
        version = json.loads(z.read(info))["version"]
        require(newer(version, VERSION), "A newer stable version is required.")
    return version, artifact


def register(sub):
    parser = sub.add_parser(
        "update", help="Check, install or roll back a Studio release"
    )
    actions = parser.add_subparsers(dest="action", required=True)
    for name in (
        "status",
        "check",
        "enable",
        "disable",
        "download",
        "apply",
        "rollback",
    ):
        cmd = actions.add_parser(name)
        if name in ("apply", "rollback"):
            cmd.add_argument("--yes", action="store_true")
        if name == "apply":
            cmd.add_argument("--from", dest="archive", type=Path)
            cmd.add_argument("--sha256")


def confirm(args, message):
    print(message, file=sys.stderr)
    if not args.yes:
        require(
            sys.stdin.isatty(), "Use --yes to confirm in a non-interactive session."
        )
        print("Continue? [y/N]", file=sys.stderr)
        reply = sys.stdin.readline()
        require(reply, "Use --yes to confirm in a non-interactive session.")
        require(reply.strip().lower() == "y", "Cancelled.")


def execute(args):
    action = args.action
    if action in ("enable", "disable"):
        store.save(auto=action == "enable")
    if action in ("status", "enable", "disable"):
        return status() | {
            "history": swap.previous(swap.ROOT) if swap.portable() else {}
        }
    if action == "check":
        result = source.check(VERSION)
        return status() | result
    swap.eligible(swap.ROOT)
    require(not swap.running(swap.ROOT), "Close Studio before running this command.")
    with store.lock():
        if action == "rollback":
            confirm(
                args,
                "Back up projects first. Restore the previous Studio installation?",
            )
            job, target = swap.restore_stage(swap.ROOT)
        else:
            last = None

            def progress(state, n):
                nonlocal last
                key = (state, n // 10_000_000)
                if key != last:
                    print(state, n, file=sys.stderr)
                last = key

            if action == "apply" and args.archive:
                target, a = offline(args.archive, args.sha256)
                swap.space(swap.ROOT, a)
                source_name = str(args.archive)
            else:
                require(not getattr(args, "sha256", None), "Use --sha256 with --from.")
                m = available()
                target = m["version"]
                a = m["artifacts"]["windows-x64"]
                source_name = RELEASES + "download/v" + target + "/" + a["name"]
            if action == "apply":
                confirm(
                    args,
                    f"Unsigned Sci Vector {target} from {source_name}, {a['size']} bytes, SHA-256 {a['sha256']}",
                )
            if action == "apply" and args.archive:
                job = swap.prepare(swap.ROOT, args.archive, target, a, progress)
            else:
                if action == "download":
                    swap.space(swap.ROOT, a)
                    source.download(m, progress)
                    return {
                        "status": "downloaded",
                        "version": target,
                        "sha256": a["sha256"],
                        "file": str(
                            store.home() / "downloads" / target / (a["name"] + ".part")
                        ),
                    }
                job = fetch(m, progress)
                latest = available()
                require(
                    latest["version"] == target
                    and latest["artifacts"]["windows-x64"] == a,
                    "Release changed. Confirm again.",
                )
        swap.launch(swap.ROOT, job, target)
        return {
            "status": "restarting" if action == "apply" else "rolling_back",
            "version": target,
            "journal": str(job / "journal.json"),
        }


def run(args):
    try:
        result = execute(args)
    except Exception as error:  # noqa: BLE001 - keep the CLI response machine-readable
        print(json.dumps({"status": "error", "detail": str(error)}))
        return 2
    print(json.dumps(result))
    return 0

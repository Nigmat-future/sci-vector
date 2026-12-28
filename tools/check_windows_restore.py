"""Replay check_migration.py's generated sample in the unpacked Windows app."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


@contextmanager
def desktop(program: Path, workspace: Path):
    env = os.environ.copy()
    env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32")
    env["CODEX_HOME"] = str(workspace.parent / "local")
    with subprocess.Popen(
        [program, "--no-browser", "--workspace", workspace],
        cwd=workspace.parent,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    ) as app:
        try:
            assert app.stdout
            for line in app.stdout:
                match = re.search(rb"http://127\.0\.0\.1:\d+", line)
                if match:
                    yield match[0].decode()
                    return
            raise RuntimeError("No local Studio URL received")
        finally:
            if app.poll() is None:
                app.terminate()
                try:
                    app.wait(12)
                except subprocess.TimeoutExpired:
                    app.kill()


def verify(exe: Path, sample: Path, out: Path):
    archive = sample / "private.zip"
    original = json.loads((sample / "origin.json").read_bytes())
    expected = sorted(o["id"] for o in original["objects"] if not o["hidden"])
    assert original["revision"] == 2 and expected
    before = hashlib.sha256(archive.read_bytes()).digest()
    out.mkdir(parents=True)
    workspace = out / "迁移 副本"
    errors = []
    outbound = []
    with sync_playwright() as pw:
        chrome = pw.chromium.launch(channel="chrome")
        for first in (True, False):
            with desktop(exe, workspace) as url:
                page = chrome.new_page(viewport={"width": 1440, "height": 900})
                page.set_default_timeout(60000)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.on(
                    "request",
                    lambda req: (
                        outbound.append(req.url)
                        if req.url.startswith(("http:", "https:"))
                        and not req.url.startswith(url + "/")
                        else None
                    ),
                )
                page.goto(url)
                version = page.locator("#revision")
                if first:
                    expect(page.locator("#art #receptor-1")).to_be_visible(timeout=60000)
                    expect(version).to_have_text("Fig. 1", timeout=60000)
                    page.locator("[data-panel=tools]").click()
                    for tool in (
                        "study editions atlas moire teaching orbit explorer panels proof "
                        "reconstruct evidence discussion transfer extensions updates"
                    ).split():
                        expect(page.locator(f"[data-tool={tool}]")).to_have_count(1, timeout=20000)
                    page.locator("[data-tool=updates]").click()
                    expect(page.locator("#margin")).to_contain_text("Check now")
                    page.locator("[data-panel=tools]").click()
                    page.locator("[data-tool=transfer]").click()
                    page.locator("#margin input[type=file]").set_input_files(archive)
                    expect(page.locator("#margin")).to_contain_text(
                        "Restored · v2", timeout=60000
                    )
                    expect(page.locator("#margin")).to_contain_text("Legacy archive")
                    page.locator("#undo").click()
                    expect(version).to_have_text("Fig. 1", timeout=60000)
                    page.locator("#redo").click()
                expect(version).to_have_text("Fig. 2", timeout=60000)
                groups = page.locator("#art>svg>g[data-key]")
                expect(groups).to_have_count(len(expected), timeout=30000)
                assert (
                    sorted(
                        groups.evaluate_all("nodes => nodes.map(el => el.dataset.key)")
                    )
                    == expected
                )
                if not first:
                    page.locator("[data-panel=tools]").click()
                    page.screenshot(path=out / "reopened.png")
                page.close()
        chrome.close()
    assert not errors and not outbound, (errors, outbound)
    assert before == hashlib.sha256(archive.read_bytes()).digest()
    result = {
        "version": json.loads((exe.parent / "version.json").read_bytes())["version"],
        "chrome": True,
        "separate_desktop_launches": 2,
        "legacy_warning": True,
        "undo_redo": True,
        "revision_after_restart": 2,
        "visible_layer_ids": len(expected),
        "archive_unchanged": True,
        "external_page_requests": len(outbound),
        "page_errors": len(errors),
        "second_physical_machine": False,
    }
    (out / "reopened.json").write_text(json.dumps(result, indent=2), encoding="utf8")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("migration_sample", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    verify(args.exe.resolve(), args.migration_sample.resolve(), args.output.resolve())

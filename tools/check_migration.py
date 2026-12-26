"""Exercise an older Skill in a separate Python process, with no shared project library."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import sys


def old(scripts: Path, folder: Path) -> None:
    sys.path.insert(0, str(scripts))
    import re
    from fastapi.testclient import TestClient
    from spatial.examples import vesicle
    from studio.service import application

    with TestClient(
        application(folder / "library-a"), base_url="http://127.0.0.1:8101"
    ) as client:
        token = re.search(
            '<meta name="sv-token" content="([^"]+)">', client.get("/").text
        )[1]
        client.headers.update({"X-Sci-Vector": token})
        recipe = vesicle()
        response = client.post(
            "/api/import?kind=json",
            content=recipe.model_dump_json(),
            headers={"Content-Type": "application/octet-stream"},
        )
        assert response.is_success, response.text[:150]
        first = response.json()
        home = "/api/projects/" + first["key"]
        target = next(
            o["id"] for o in first["objects"] if o["role"] == "node" and not o["locked"]
        )
        second = client.post(
            home + "/edit",
            json=dict(expected=1, steps=[dict(op="move", ids=[target], dx=4)]),
        )
        assert second.json()["revision"] == 2
        package = client.post(
            home + "/deliver", json={"mode": "project", "expected": 2}
        )
        assert package.is_success, package.text[:200]
        (folder / "private.zip").write_bytes(client.get(package.json()["zip"]).content)
        (folder / "origin.json").write_text(json.dumps(second.json()), encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scripts", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--original", action="store_true")
    args = parser.parse_args()
    scripts = args.scripts.resolve()
    output = args.output.resolve()
    if args.original:
        old(scripts, output)
        return
    output.mkdir(parents=True)
    subprocess.run(
        [
            sys.executable,
            "-I",
            str(Path(__file__).resolve()),
            str(scripts),
            str(output),
            "--original",
        ],
        check=True,
    )
    current = Path(__file__).resolve().parents[1] / "sci-vector/scripts"
    sys.path.insert(0, str(current))
    from studio.portable import restore_copy
    from studio.history import active, restore, index
    from studio.state import Step
    from studio.history import update

    workspace = output / "library-b"
    workspace.mkdir()
    origin = json.loads((output / "origin.json").read_bytes())
    original = output / "library-a" / origin["key"] / "project.json"
    stamp = sha256(original.read_bytes()).hexdigest()
    copied = restore_copy(workspace, (output / "private.zip").read_bytes())
    state = copied["project"]
    project = workspace / state["key"]
    assert state["key"] != origin["key"] and state["revision"] == 2
    assert state["objects"] == origin["objects"] and state["scene"]
    assert (
        index(project).current.graph_hash == index(original.parent).current.graph_hash
    )
    layer = next(
        o["id"] for o in state["objects"] if o["role"] == "node" and not o["locked"]
    )
    before = active(project)
    update(project, [Step(op="recolor", ids=(layer,), color="343FB4")], expected=2)
    restore(project, "undo", expected=3)
    assert (
        active(project) == before and sha256(original.read_bytes()).hexdigest() == stamp
    )
    versions = [
        json.loads((p / "version.json").read_bytes())["version"]
        for p in (scripts, current)
    ]
    result = dict(
        versions=versions,
        separate_windows_libraries=True,
        second_physical_machine=False,
        layers=len(state["objects"]),
        history_matches=True,
        edit_and_undo=True,
        original_unchanged=True,
        warnings=copied["warnings"],
    )
    (output / "migration.json").write_text(
        json.dumps(result, indent=2), encoding="utf8"
    )
    print(result)


if __name__ == "__main__":
    main()

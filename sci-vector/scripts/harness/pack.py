"""An immutable plan with named drafts and non-destructive handoffs.

Drafts remain available for inspection when the gate blocks delivery. A
presentation in a delivery directory belongs to its user and is never replaced.
"""

from __future__ import annotations

import re
import shutil
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .design import Design, merge, variant
from .exports import write_set
from .graph import save_scene
from .gate import inspect, preference, verify_office
from .layout import draw
from .proof import board, instruction
from .sources import evidence, fingerprint, read_json, save_json
from .spec import load_spec, spec_markdown

FORMAT = "sci-vector.pack/1"
EXPORTS = ("figure.pptx", "figure.svg", "figure.pdf", "figure.png")
ID = re.compile(r"^(?:[A-F]|R[0-9]{3,6})$")


def fresh(dest: Path):
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError(
            f"Choose a new output directory. Refusing to overwrite {dest}."
        )
    dest.mkdir(parents=True, exist_ok=True)


def hashes(directory):
    return {
        file.name: fingerprint(file)
        for file in sorted(directory.iterdir())
        if file.is_file()
    }


def integrity(directory, expected):
    changed = []
    for k, h in expected.items():
        if k != Path(k).name or ":" in k or "\\" in k or "/" in k:
            raise ValueError("Invalid filename in manifest.")
        file = directory / k
        if file.is_symlink() or not file.is_file() or fingerprint(file) != h:
            changed.append(k)
    if changed:
        raise ValueError(
            f"Frozen files differ in {directory}: {', '.join(changed)}. Keep edits in copies and build a new pack if needed."
        )


@contextmanager
def transaction(folder):
    path = folder / ".editing"
    try:
        path.mkdir()
    except FileExistsError as exc:
        raise ValueError(
            "This pack is busy. If a run crashed, check for active writers before clearing .editing."
        ) from exc
    try:
        yield
    finally:
        path.rmdir()


def record(folder, state):
    file = folder / ("manifest-" + uuid4().hex + ".tmp")
    save_json(file, state)
    file.replace(folder / "pack.json")


def state_of(folder):
    data = read_json(folder / "pack.json")
    if data.get("format") != FORMAT:
        raise ValueError("Unrecognized project format.")
    if not {"figure_spec.json", "evidence.json"} <= data["inputs"].keys():
        raise ValueError("Incomplete project inputs.")
    integrity(folder, data["inputs"])
    if any(not ID.fullmatch(k) for k in data["versions"]):
        raise ValueError("Invalid version id.")
    for entry in data["history"]:
        if not re.fullmatch(r"\d{3,8}-(?:[A-F]|R[0-9]{3,6})", entry["name"]):
            raise ValueError("Invalid delivery path.")
    return data


def open_version(folder, state, key):
    if key not in state["versions"]:
        raise ValueError(f"Choose one of {', '.join(state['versions'])}.")
    item = state["versions"][key]
    directory = folder / "versions" / key
    if directory.is_symlink():
        raise ValueError("Unexpected version link.")
    expected = {"report.json", "design.json"}
    if item["status"] == "pass":
        expected.update((*EXPORTS, "layout.json"))
    if not expected <= item["files"].keys():
        raise ValueError(f"{key}: incomplete file manifest.")
    integrity(directory, item["files"])
    return directory, read_json(directory / "report.json")


def reference(folder, state):
    return (
        (folder / "blueprint.bin").read_bytes()
        if "blueprint.bin" in state["inputs"]
        else None
    )


def evidence_of(folder, state, spec):
    source = (
        read_json(folder / "sources.json")
        if "sources.json" in state["inputs"]
        else None
    )
    if evidence(spec, source) != read_json(folder / "evidence.json"):
        raise ValueError("Evidence no longer matches the frozen spec.")


def check_changes(folder, state, parent, patch, review):
    _, old = open_version(folder, state, parent)
    now = review.get("layer_hashes", {})
    before = old.get("layer_hashes", {})
    if not before or not now:
        return
    changed = sorted(k for k in set(now) | set(before) if now.get(k) != before.get(k))
    review["changed_layers"] = changed
    if not changed:
        review["errors"].append("This edit changes no visible object.")
    # For a local edit, keep every untargeted component pixel-for-pixel stable
    # in the SVG. Group outlines and rerouted edges are listed separately.
    if set(patch) <= {"nodes", "edges"}:
        allowed = set(patch.get("nodes") or {}) | set(patch.get("edges") or {})
        protected = [
            k
            for k in changed
            if k not in allowed and not k.startswith(("group-", "edge-"))
        ]
        if protected:
            review["errors"].append(f"Unrequested changes to {protected}.")
        auxiliary = [k for k in changed if k not in allowed]
        if auxiliary:
            review["warnings"].append(
                "Check dependent layout changes: " + ", ".join(auxiliary)
            )
    if review["errors"]:
        review["status"] = "blocked"


def compile_version(
    root, state, spec, design, key, parent=None, patch=None, index=None
):
    folder = root / "versions" / key
    folder.mkdir(parents=True, exist_ok=False)
    save_json(
        folder / "design.json", design.model_dump(exclude_defaults=True, mode="json")
    )
    if patch is not None:
        save_json(folder / "patch.json", patch)
    (folder / "prompt.txt").write_text(
        instruction(spec, design, index) + "\n", encoding="utf8"
    )
    try:
        scene = draw(spec, design)
        save_scene(scene, folder / "graph.json")
        write_set(scene, folder)
        save_json(
            folder / "layout.json",
            {
                "canvas": [scene.w, scene.h],
                "objects": [
                    dict(
                        id=layer.id,
                        role=layer.role,
                        frame=layer.frame.coords(),
                        owner=layer.owner,
                        label=layer.label,
                        source=layer.source,
                        target=layer.target,
                        plane=layer.plane,
                        marks=len(layer.marks),
                    )
                    for layer in scene.layers
                ],
            },
        )
        review = inspect(scene, spec, folder, reference(root, state))
        if parent:
            check_changes(root, state, parent, patch, review)
    except ValueError as exc:
        review = {"status": "blocked", "errors": [str(exc)], "warnings": []}
    save_json(folder / "report.json", review)
    state["versions"][key] = {
        "style": design.style,
        "theme": design.theme,
        "status": review["status"],
        "parent": parent,
        "files": hashes(folder),
    }
    return review


def build(
    folder,
    spec,
    source=None,
    count=4,
    designs=None,
    blueprint=None,
    pick="auto",
    verify=False,
):
    if not 1 <= count <= 6:
        raise ValueError("Choose one to six candidates.")
    anchors = evidence(spec, source)
    if isinstance(designs, list):
        if not 1 <= len(designs) <= 6:
            raise ValueError("Supply one to six custom directions.")
        plans = [variant(i, d) for i, d in enumerate(designs)]
    else:
        plans = [variant(i, designs) for i in range(count)]
    for plan in plans:
        plan.check(spec)
    if verify and pick == "none":
        raise ValueError("Desktop verification requires a selected version.")
    if blueprint:
        from .regions import open_rgb

        open_rgb(blueprint)
    if pick not in ("auto", "none") and pick not in list("ABCDEF"[: len(plans)]):
        raise ValueError("Unknown initial choice.")
    fresh(folder)
    with transaction(folder):
        save_json(
            folder / "figure_spec.json",
            spec.model_dump(mode="json", exclude_defaults=True),
        )
        (folder / "plan.md").write_text(spec_markdown(spec) + "\n", encoding="utf8")
        if blueprint:
            (folder / "blueprint.bin").write_bytes(blueprint)
        if source:
            save_json(folder / "sources.json", source)
        save_json(folder / "evidence.json", anchors)
        state = {
            "format": FORMAT,
            "inputs": hashes(folder),
            "versions": {},
            "selection": None,
            "history": [],
        }
        reviews = {}
        for i, plan in enumerate(plans):
            key = chr(65 + i)
            reviews[key] = compile_version(folder, state, spec, plan, key, index=i)
            record(folder, state)
        ok = [k for k in reviews if reviews[k]["status"] == "pass"]
        best = min(ok, key=lambda k: preference(reviews[k])) if ok else None
        state["recommended"] = best
        board(folder, spec, state["versions"], best)
        record(folder, state)
        key = best if pick == "auto" else (None if pick == "none" else pick)
        if key:
            choose(folder, state, key, verify)
    return summary(folder, state)


def choose(folder, state, key, verify=False):
    version, review = open_version(folder, state, key)
    if review["status"] != "pass":
        raise ValueError(f"{key} is blocked. " + " ".join(review["errors"][:3]))
    spec = load_spec(folder / "figure_spec.json")
    evidence_of(folder, state, spec)
    scene = draw(spec, Design.model_validate(read_json(version / "design.json")))
    current = inspect(scene, spec, version, reference(folder, state))
    if current["status"] != "pass":
        raise ValueError(f"Recheck failed on {key}: " + " ".join(current["errors"][:3]))
    n = len(state["history"]) + 1
    while (folder / "deliveries" / f"{n:03d}-{key}").exists():
        n += 1
    name = f"{n:03d}-{key}"
    dest = folder / "deliveries" / name
    dest.mkdir(parents=True, exist_ok=False)
    for file in (*EXPORTS, "layout.json", "report.json"):
        shutil.copyfile(version / file, dest / file)
    save_scene(scene, dest / "graph.json")
    if verify:
        # For desktop automation open only a freshly compiled native slide.
        # Never trust a PowerPoint binary supplied with a shared pack.
        from .exports import write_powerpoint

        write_powerpoint(scene, dest / "figure.pptx")
        office = verify_office(scene, dest)
        save_json(dest / "powerpoint-check.json", office)
    state["selection"] = key
    state["history"].append(
        {
            "name": name,
            "version": key,
            "files": hashes(dest),
            "powerpoint_verified": verify,
        }
    )
    record(folder, state)
    return dest


def pick_version(folder, key, verify=False):
    with transaction(folder):
        state = state_of(folder)
        choose(folder, state, key, verify)
        return summary(folder, state)


def edit(folder, patch, base=None, verify=False, select=True):
    if not isinstance(patch, dict) or not patch:
        raise ValueError("Use a non-empty design merge patch.")
    with transaction(folder):
        state = state_of(folder)
        base = base or state["selection"]
        if not base:
            raise ValueError("Specify --base A or pick a candidate first.")
        file, _ = open_version(folder, state, base)
        spec = load_spec(folder / "figure_spec.json")
        original = read_json(file / "design.json")
        design = Design.model_validate(merge(original, patch))
        design.check(spec)
        n = 1
        while (folder / "versions" / f"R{n:03d}").exists():
            n += 1
        key = f"R{n:03d}"
        review = compile_version(folder, state, spec, design, key, base, patch)
        record(folder, state)
        if select and review["status"] == "pass":
            choose(folder, state, key, verify)
        result = summary(folder, state)
        result["edit"] = {
            "id": key,
            "base": base,
            "status": review["status"],
            "changed": review.get("changed_layers", []),
            "errors": review["errors"],
            "warnings": review["warnings"],
        }
        return result


def summary(folder, state):
    root = folder.resolve()
    selected = state["selection"]
    item = state["history"][-1] if state["history"] else None
    result = {
        "pack": str(root),
        "proof": str(root / "proof.png"),
        "source_mode": read_json(root / "evidence.json")["mode"],
        "evidence": str(root / "evidence.json"),
        "status": {k: v["status"] for k, v in state["versions"].items()},
        "recommended": state.get("recommended"),
        "selected": selected,
        "delivery": str(root / "deliveries" / item["name"]) if item else None,
        "powerpoint_verified": bool(item and item["powerpoint_verified"]),
    }
    blocked = {}
    for k, v in state["versions"].items():
        if v["status"] == "blocked":
            blocked[k] = read_json(root / "versions" / k / "report.json")["errors"][:3]
    if blocked:
        result["blocked"] = blocked
    if item:
        directory = root / "deliveries" / item["name"]
        if item["powerpoint_verified"]:
            result["desktop_report"] = str(directory / "powerpoint-check.json")
        result["editable"] = str(directory / "figure.pptx")
        result["preview"] = str(
            directory
            / ("PowerPoint.png" if item["powerpoint_verified"] else "figure.png")
        )
        review = read_json(root / "versions" / selected / "report.json")
        result["metrics"] = review["metrics"]
        result["warnings"] = review["warnings"]
    return result


def check(folder, all_versions=False, verify=False):
    state = state_of(folder)
    spec = load_spec(folder / "figure_spec.json")
    evidence_of(folder, state, spec)
    chosen = state["selection"]
    if not chosen and verify:
        raise ValueError("Pick a passing version before running desktop verification.")
    keys = list(state["versions"]) if all_versions or not chosen else [chosen]
    audited = {}
    for k in keys:
        d, review = open_version(folder, state, k)
        if review["status"] != "pass":
            audited[k] = "blocked draft"
            continue
        scene = draw(spec, Design.model_validate(read_json(d / "design.json")))
        current = inspect(scene, spec, d, reference(folder, state))
        if current["status"] != "pass":
            raise ValueError(f"{k}: " + " ".join(current["errors"][:3]))
        audited[k] = "pass"
    data = summary(folder, state)
    data["audited"] = audited
    data["source_mode"] = read_json(folder / "evidence.json")["mode"]
    if state["history"]:
        item = state["history"][-1]
        d = folder / "deliveries" / item["name"]
        actual = hashes(d)
        data["manually_changed"] = [
            k for k, h in item["files"].items() if actual.get(k) != h
        ]
        if data["manually_changed"]:
            data["powerpoint_verified"] = False
            data["warnings"].append(
                "The handoff has post-export edits. Its own contents have not passed this audit."
            )
        if verify:
            if data["manually_changed"]:
                raise ValueError(
                    "The delivery was edited. Keep the edited files and pick the version again into a new folder."
                )
            with transaction(folder):
                state = state_of(folder)
                if state["history"][-1]["name"] != item["name"]:
                    raise ValueError("Selection changed. Check the pack again.")
                choose(folder, state, chosen, True)
                data.update(summary(folder, state))
    return data

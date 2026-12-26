"""Exercise a packaged Studio with a disposable library in a separate process."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def exercise(base: str, mmcif: Path | None = None) -> None:
    opener = build_opener(ProxyHandler({}))
    with opener.open(base, timeout=40) as handle:
        match = re.search(
            r'<meta name="sv-token" content="([^"]+)">', handle.read().decode()
        )
    if not match:
        raise ValueError("Missing workbench token.")
    headers = {"X-Sci-Vector": match[1]}

    def fetch(path, data=None, raw=False):
        body = (
            data
            if isinstance(data, bytes) or data is None
            else json.dumps(data).encode()
        )
        ct = (
            "application/octet-stream"
            if isinstance(data, bytes)
            else "application/json"
        )
        req = Request(base + path, body, headers={"Content-Type": ct, **headers})
        try:
            with opener.open(req, timeout=120) as response:
                return response.read() if raw else json.load(response)
        except HTTPError as exc:
            raise ValueError(f"{path} failed. {exc.read()[:300]!r}") from exc

    catalog = fetch("/api/catalog")
    assert len(catalog["profiles"]) == 24
    assert {"t-cell", "b-cell", "gpcr", "tumor-cell"} <= {
        item["id"] for item in catalog["items"]
    }
    assert "configured" in catalog["assistance"]
    assert b"submitEdit" in fetch("/assets/plans.js", raw=True)
    assert b"pictureReader" in fetch("/assets/reader.js", raw=True)
    assert fetch(
        "/assets/fonts/newsreader-latin-wght-normal.woff2", raw=True
    ).startswith(b"wOF2")
    for obj in catalog["items"]:
        assert b"<path" in fetch("/api/icons/" + obj["id"], raw=True)
    print("Loaded all artwork, profiles and fonts.", flush=True)
    for name in ("workshop", "study", "exchange", "readers140", "plates", "variations"):
        assert fetch(f"/assets/{name}.js", raw=True)
    assert fetch("/api/content") == []
    assert len(fetch("/api/studies/vesicle")["parts"]) > 1
    sheet = fetch("/api/teaching", {"subject": "retina", "language": "zh"})
    home = "/api/projects/" + sheet["key"]
    archive = fetch(home + "/deliver", {"mode": "project", "expected": 1})
    restored = fetch("/api/restore", fetch(archive["zip"], raw=True))
    assert restored["project"]["key"] != sheet["key"]
    assert restored["project"]["objects"] == sheet["objects"]
    print("Opened the V1.4.0 tools and restored an independent teaching project.", flush=True)
    recipe = (ROOT / "examples/composition/membrane.json").read_bytes()
    scene = fetch("/api/import?kind=json", recipe)
    home = "/api/projects/" + scene["key"]
    assert scene["scene"] and fetch(home + "/scene", raw=True) == recipe
    moved = fetch(
        home + "/edit",
        {"expected": 1, "steps": [{"op": "move", "ids": ["middle"], "dx": 5}]},
    )
    assert moved["changed"] == ["middle"]
    assert fetch(home + "/scene", raw=True) == recipe
    print("Imported and edited a scene without changing its recipe.", flush=True)
    examples = fetch("/api/spatial/examples")
    assert {
        "cell",
        "tissue",
        "vesicle",
        "kidney",
        "chloroplast",
        "mitochondrion",
        "planet",
        "cable",
        "spiral",
        "weave",
    } <= set(examples)
    assert b"export function palette" in fetch("/assets/palette.js", raw=True)
    assert fetch("/assets/palette.css", raw=True)
    recipe = json.dumps(examples["kidney"]).encode()
    preview = fetch("/api/spatial/preview", recipe)
    assert "<path" in preview["svg"] and "<image" not in preview["svg"]
    section = fetch("/api/import?kind=json", recipe)
    assert section["scene"] and any(o["id"] == "cortex" for o in section["objects"])
    assert fetch("/api/projects/" + section["key"] + "/scene", raw=True) == recipe
    print("Rendered and reopened a 2.5D mesh section.", flush=True)
    gallery = fetch("/api/illustrations")
    for item in gallery:
        thumb = fetch(f"/assets/illustrations/{item['name']}.webp", raw=True)
        assert thumb.startswith(b"RIFF"), item["name"]
        drawn = fetch("/api/illustrations/draw", {"name": item["name"], "draft": True})
        assert drawn["title"] and len(drawn["objects"]) >= 12, item["name"]
        art = fetch("/api/projects/" + drawn["key"] + "/art", raw=True)
        assert b"<path" in art and b"<image" not in art, item["name"]
    print("Drew", len(gallery), "finished 2.5D illustrations.", flush=True)
    if mmcif is not None:
        protein = fetch("/api/import?kind=mmcif&look=ribbon", mmcif.read_bytes())
        assert not protein["image"]
        assert any(
            obj["role"] == "node" and obj["visible_count"] for obj in protein["objects"]
        )
        svg = fetch("/api/projects/" + protein["key"] + "/art", raw=True)
        assert b"<path" in svg and b"<image" not in svg
        print("Imported local mmCIF as an editable ribbon.", flush=True)
        # Every look is a module of its own that the build has to include.
        page = fetch("/assets/molecule.js", raw=True).decode()
        for look in re.search(r"const looks='([^']+)'", page)[1].split():
            drawing = fetch("/api/import?kind=mmcif&look=" + look, mmcif.read_bytes())
            home = "/api/projects/" + drawing["key"]
            plain = fetch(home + "/art", raw=True)
            part = next(o["id"] for o in drawing["objects"] if o["role"] == "node")
            for op in ("spotlight", "spotlight-off"):
                step = {"op": op, "ids": [part]}
                body = {"expected": drawing["revision"], "steps": [step]}
                drawing = fetch(home + "/edit", body)
                same = fetch(home + "/art", raw=True) == plain
                assert same == (op == "spotlight-off"), look
        print("Drew every look and switched its spotlight.", flush=True)
    paper = fetch("/api/drafts?kind=txt", b"AA may activate BB.")
    assert not paper["edges"]
    citation = dict(
        **paper["sentences"][0],
        subject="AA",
        verb="may activate",
        target="BB",
        optional=True,
    )
    cited = fetch("/api/drafts/" + paper["key"] + "/cite", citation)
    assert (
        len(cited["layouts"]) == 4 and cited["edges"][0]["quote"] == citation["quote"]
    )
    filtered = fetch("/api/drafts/" + cited["key"] + "/redraw", {"omit": ["edge-1"]})
    assert not filtered["edges"] and filtered["key"] != cited["key"]
    print("Checked source citations and redrew all four views.", flush=True)
    plan = fetch("/api/drafts?kind=idea", "绘制神经元、突触和线粒体。".encode())
    assert len(plan["layouts"]) == 4
    sheet = fetch("/api/choose", {"draft": plan["key"], "layout": "focus"})
    home = "/api/projects/" + sheet["key"]
    assert fetch(home + "/review")["objects"]
    assert (
        fetch(home + "/edit", {"prompt": "把node-1改成蓝色", "expected": 1})["revision"]
        == 2
    )
    for mode in ["office", "print", "motion", "detail"]:
        options = {"expected": 2, "mode": mode}
        if mode == "detail":
            options.update(only=["node-1"], detail={"label": "Study"}, formats=[])
        if mode == "motion":
            options["formats"] = ["html", "gif", "pptx"]
            options["fps"] = 3
            options["width"] = 360
        result = fetch(home + "/deliver", options)
        with ZipFile(BytesIO(fetch(result["zip"], raw=True))) as package:
            assert not set(package.namelist()) & {
                "sources.json",
                "review.json",
                "project.json",
                "spec.json",
                "source.pptx",
            }
            assert not package.testzip()
            print(mode, package.namelist(), flush=True)
            if mode == "detail":
                assert b"detail-node-1" in package.read("plate.svg")
                assert "plate.pptx" in package.namelist()
            if mode == "office":
                restored = fetch("/api/import?kind=pptx", package.read("figure.pptx"))
                assert restored["native"]
    pic = (ROOT / "examples/reconstruction/sample/mechanism/source.png").read_bytes()
    imported = fetch("/api/import?kind=png&ocr=true", pic)
    assert imported["image"]
    review = fetch("/api/projects/" + imported["key"] + "/review")
    print(
        "Raster:",
        len(review["objects"]),
        "objects,",
        len(review["labels"]),
        "labels.",
        flush=True,
    )
    assert len(review["labels"]) >= 1
    picture = "/api/projects/" + imported["key"] + "/reading/"
    with ZipFile(BytesIO(fetch(picture + "question?expected=1", raw=True))) as package:
        task = json.loads(package.read("task.json"))
        reply = json.loads(package.read("reply-template.json"))
        assert task["digest"] == reply["digest"] and package.read("page.png")
    reply["reply"] = {
        "parts": [],
        "corrections": [{"id": review["labels"][0]["id"], "text": "Test"}],
    }
    proposal = fetch(picture + "preview?expected=1", {"file": json.dumps(reply)})
    assert len(proposal["changes"]) == 1 and proposal["digest"] == task["digest"]
    saved = fetch(
        picture + "apply", {k: proposal[k] for k in ("digest", "expected", "changes")}
    )
    assert saved["revision"] == 2
    print("Previewed and applied a source-bound OCR correction.", flush=True)
    sample = fetch("/api/new", {"kind": "sample"})
    assert len(sample["objects"]) == 10
    study = "/api/projects/" + sample["key"]
    preview = fetch(
        study + "/timeline/preview",
        {"expected": 1, "prompt": "Highlight the first receptor"},
    )
    assert "receptor-1" in preview["tracks"]
    request = {
        "expected": 1,
        "prompt": "Make the receptor blue and move it up 12 px.",
        "preview": True,
    }
    question = fetch(study + "/edit", request)["question"]
    assert "receptor-2" in question["candidates"]
    request["clarifications"] = {question["key"]: "receptor-2"}
    plan = fetch(study + "/edit", request)
    assert [step["op"] for step in plan["steps"]] == ["recolor", "move"]
    assert plan["revision"] == 1 and plan["untouched"] == 9
    revised = fetch(study + "/edit", {**request, "preview": False})
    assert revised["revision"] == 2
    assert revised["changed"] == ["receptor-2"]
    proof = {
        "expected": 2,
        "only": ["receptor-2"],
        "detail": {"title": "A membrane receptor", "folio": "Plate II"},
    }
    unfolded = fetch(study + "/unfold", proof)
    assert len(unfolded["timeline"]["tracks"]) == 475
    result = fetch(
        study + "/deliver", {**proof, "mode": "unfold", "formats": ["pptx", "html"]}
    )
    with ZipFile(BytesIO(fetch(result["zip"], raw=True))) as archive:
        assert archive.read("source.svg").decode() == unfolded["svg"]
        assert archive.testzip() is None
        with ZipFile(BytesIO(archive.read("animation.pptx"))) as deck:
            assert deck.read("ppt/slides/slide2.xml").count(b"!!part-") == 475
    print("Receptor: 475 editable paths, two views and an offline player.")
    print("Desktop self-test passed.")


def check(exe: Path, mmcif: Path | None = None) -> None:
    with TemporaryDirectory(prefix="sv-check-") as work:
        args = [
            str(exe.resolve()),
            "--no-browser",
            "--workspace",
            str(Path(work) / "图版"),
        ]
        with subprocess.Popen(
            args,
            cwd=work,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as process:
            try:
                assert process.stdout
                for raw in process.stdout:
                    if found := re.search(rb"http://127\.0\.0\.1:\d+", raw):
                        exercise(found[0].decode(), mmcif)
                        return
                    print(raw.decode(errors="replace").strip(), flush=True)
                raise RuntimeError("Studio exited during startup.")
            finally:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(20)
                except subprocess.TimeoutExpired:
                    process.kill()
                if process.stdout:
                    print(process.stdout.read().decode(errors="replace")[-1200:])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path)
    parser.add_argument("--mmcif", type=Path, help="Also import a local protein fold")
    args = parser.parse_args()
    check(args.app, args.mmcif)

"""Prepare the public Sci Vector site for a direct Cloudflare Pages upload."""

import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAY = ROOT / "docs" / "play"
GITHUB = "https://nigmat-future.github.io"
STATIC_ONLY = {".nojekyll", "cod-ids.svz", "cod.js", "crystals.js"}
PAGES = ("molecules", "crystals", "chemistry", "sections", "moire")
PUBLIC_EXTENSIONS = {
    ".css",
    ".html",
    ".js",
    ".mjs",
    ".txt",
    ".svg",
    ".svz",
    ".png",
    ".pyz",
    ".woff2",
    ".json",
}
FINISHES = ("focused", "original", "etched")
STUDIO_FILES = {
    "plates/studio-plate.png",
    "bridge.js",
    "bridge.css",
    "crystal-studio.js",
    "visual-graphs.js",
    "workbench.js",
    "figure-key.js",
    "chart-start.js",
    "studio-review.js",
    "plates/vesicle.png",
    "workbench.css",
    "geometry.js",
    "gestures.js",
    "project-state.js",
    "projects.js",
    "projects.css",
    "science.js",
    "science.css",
    "science-graphs.js",
    "science-structures.js",
}
SECTION_FILES = {
    f"section-plates/{cut}-{finish}.pdf"
    for cut in ("shallow", "middle", "deep")
    for finish in FINISHES
} | {f"section-plates/{finish}.pptx" for finish in FINISHES}


def build(output: Path, domain: str) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,61}[a-z0-9]\.pages\.dev", domain):
        raise ValueError("Supply the assigned Pages production hostname.")
    origin = "https://" + domain
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "docs/play"], cwd=ROOT
    ).decode("utf8")
    names = {
        path.removeprefix("docs/play/") for path in tracked.split("\0") if path
    } - STATIC_ONLY
    # Only this public application is staged. Exclude personal inputs, tests,
    # build folders and the snapshot lookup used by the GitHub Pages version.
    names.update(("crystals.html", "crystals.css", "chemistry.html"))
    names.update(SECTION_FILES)
    names.update(STUDIO_FILES)
    names.update(
        "chemistry/" + item
        for item in (
            "app.js",
            "complexes.js",
            "complexes.json",
            "ligand.js",
            "ligand-index.js",
            "ligand-names.js",
            "ligand-models.json",
            "diagram.js",
            "engine.js",
            "lookup.js",
            "model.js",
            "style.css",
            "validate.js",
            "ocl/openchemlib.js",
            "ocl/resources.json",
            "ocl/LICENSE.txt",
        )
    )
    names.update(
        "crystal/" + p.name
        for p in (PLAY / "crystal").iterdir()
        if p.suffix in {".js", ".css"}
    )
    # The local replay and agent experiments are not part of the public site.
    # Exclude them even after their files have been added to the Git index.
    names = {name for name in names if not name.startswith(("swarm.", "swarm-"))}
    output.mkdir(parents=True, exist_ok=False)
    for name in sorted(names):
        source = PLAY / name
        if (
            not source.resolve().is_relative_to(PLAY)
            or source.is_symlink()
            or (name not in SECTION_FILES and source.suffix not in PUBLIC_EXTENSIONS)
        ):
            raise ValueError("Unexpected public asset " + name)
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        data = source.read_bytes()
        if source.suffix in {".html", ".js", ".mjs"}:
            text = data.decode("utf8")
            if name in {
                "import.html",
                "connected.html",
                "import.js",
                "connected.js",
                "assistant.js",
                "workbench.js",
            }:
                text = re.sub(
                    r"(?ms)^[ \t]*(?:<!-- local-only -->|// local-only)\r?\n"
                    r".*?^[ \t]*(?:<!-- end-local -->|// end-local)\r?\n",
                    "",
                    text,
                )
                if re.search(
                    r"local-only|end-local|swarm|agent-replay|agents\b",
                    text,
                    re.IGNORECASE,
                ):
                    raise ValueError(f"Unreleased Studio code in {name}")
            if source.suffix == ".html":
                text = text.replace(GITHUB + "/sci-vector/", origin + "/")
                text = text.replace(" https://datasets-server.huggingface.co/rows", "")
                for page in (*PAGES, "studies"):
                    text = text.replace(
                        origin + "/" + page + ".html", origin + "/" + page
                    )
            if name == "sci-vector.mjs":
                # Retain the connector's single trusted origin.
                text = text.replace(
                    "const origin = '" + GITHUB + "';",
                    "const origin = '" + origin + "';",
                )
            for page in PAGES:
                text = text.replace('href="' + page + '.html"', 'href="/' + page + '"')
            data = text.encode("utf8")
        target.write_bytes(data)

    launcher = (ROOT / "tools/crystal_entry.js").read_text(encoding="utf8")
    # Only the full site includes Studio. Keep the standalone viewer independent.
    launcher = (
        launcher.replace("import { mount, fileText }", "import { fileText }")
        .replace(
            "import { downloadFile } from './files.js';",
            "import { mountCrystal } from './crystal-studio.js';",
        )
        .replace(
            "mount(host, { download: downloadFile, fetchCod, direct: true });",
            "mountCrystal(host, { fetchCod, direct: true });",
        )
    )
    launcher = launcher.replace(GITHUB + "/sci-vector/molecules.html", "/molecules")
    launcher = launcher.replace("https://sci-vector.pages.dev/chemistry", "/chemistry")
    (output / "crystals.js").write_text(launcher, encoding="utf8")
    (output / "_worker.js").write_bytes((ROOT / "tools/crystal_pages.mjs").read_bytes())
    routes = {"version": 1, "include": ["/api/*"], "exclude": []}
    (output / "_routes.json").write_text(json.dumps(routes) + "\n", encoding="utf8")
    (output / "404.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Page missing · Sci Vector</title><link rel="stylesheet" href="/play.css">'
        '<h1>Page not found</h1><p>Go to <a href="/">Sci Vector</a>, '
        '<a href="/molecules">Molecules</a>, <a href="/crystals">Crystals</a> '
        'or <a href="/chemistry">Chemistry</a>.</p></html>\n',
        encoding="utf8",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New, empty output directory")
    parser.add_argument(
        "--domain", required=True, help="Production hostname without https://"
    )
    args = parser.parse_args()
    build(args.output, args.domain)

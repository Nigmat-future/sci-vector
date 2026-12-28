"""Package desktop CI archives or signpost an existing set of final ZIPs."""

import argparse
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "sci-vector/scripts"
sys.path.insert(0, str(SCRIPTS))
from updates import archive, model


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def package(folder, desktop):
    from package_review import build

    folder.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=folder) as temp:
        site = Path(temp) / "review"
        build(site)
        shutil.move(site / "sci-vector.zip", folder / model.NAMES["skill"])
        for key, root in [("web", site), ("windows-x64", desktop)]:
            with ZipFile(folder / model.NAMES[key], "w", ZIP_DEFLATED) as z:
                for f in sorted(archive.walk(root)):
                    z.write(f, f.relative_to(root if key == "web" else root.parent))


def build(folder):
    meta = json.loads((SCRIPTS / "version.json").read_bytes())
    v = meta["version"]
    commit = git("rev-parse", "HEAD")
    tag = "v" + v
    if git("tag", "--list", tag) and git("rev-list", "-1", tag) != commit:
        raise ValueError(f"{tag} already exists at another commit.")
    artifacts = {}
    for key, name in model.NAMES.items():
        file = folder / name
        item = {"name": name, **archive.record(file)}
        with ZipFile(file) as z:
            if key == "windows-x64":
                item.update(archive.inspect_zip(z))
                for n in archive.VERSIONS:
                    model.require(
                        json.loads(z.read("Sci Vector/" + n)) == meta,
                        "Windows version mismatch.",
                    )
                files = json.loads(z.read("Sci Vector/files.json"))
                model.require(
                    {"Sci Vector/" + n for n in files} | {"Sci Vector/files.json"}
                    == {i.filename for i in z.infolist() if not i.is_dir()},
                    "Unexpected packaged files.",
                )
                for n, entry in files.items():
                    with z.open("Sci Vector/" + n) as f:
                        import hashlib

                        model.require(
                            z.getinfo("Sci Vector/" + n).file_size == entry["size"]
                            and hashlib.file_digest(f, "sha256").hexdigest()
                            == entry["sha256"],
                            "Package inventory mismatch.",
                        )
            if key == "skill":
                model.require(
                    json.loads(z.read("sci-vector/scripts/version.json")) == meta,
                    "Skill version mismatch.",
                )
            if key == "web":
                model.require(
                    f'content="Sci Vector Studio {v}"'.encode()
                    in z.read("docs/play/import.html"),
                    "Browser version mismatch.",
                )
        artifacts[key] = item
    manifest = model.validate(
        {
            "schema": "sci-vector.update/1",
            "product": "sci-vector",
            "channel": "stable",
            "version": v,
            "base": meta["base"],
            "commit": commit,
            "built_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "min_updater": 1,
            "withdrawn": model.WITHDRAWN,
            "artifacts": artifacts,
            "signature": None,
        }
    )
    (folder / model.MANIFEST).write_bytes(
        (json.dumps(manifest, indent=2) + "\n").encode()
    )
    sums = "".join(
        f"{model.digest(f)}  {f.name}\n"
        for f in sorted(folder.iterdir())
        if f.is_file() and f.name != "SHA256SUMS.txt"
    )
    (folder / "SHA256SUMS.txt").write_bytes(sums.encode())
    print(f"Verified {tag} at {commit} and wrote the manifest and checksums.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument(
        "--desktop",
        type=Path,
        help="Create all three archives from this Sci Vector directory and the current checkout",
    )
    args = parser.parse_args()
    if args.desktop:
        package(args.folder, args.desktop)
    build(args.folder)

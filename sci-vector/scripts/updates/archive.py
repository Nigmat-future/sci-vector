"""Bounded extraction and the portable application's file inventory."""

import json
import re
import stat
from zipfile import ZipFile

from .model import LIMIT, MAX_ENTRIES, digest, require, version
from .store import plain, write

VERSIONS = (
    "version.json",
    "_internal/version.json",
    "Skill/sci-vector/scripts/version.json",
)
EXE = "Sci Vector.exe"
HELPER = "Updater/Sci Vector Updater.exe"


def path_parts(name):
    parts = name.split("/")
    for part in parts:
        require(
            part
            and not part.endswith((" ", "."))
            and not re.search(r'[\x00-\x1f<>:"\\|?*]', part)
            and not re.fullmatch(
                r"CON|AUX|PRN|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]",
                part.split(".")[0].rstrip().upper(),
            ),
            "Unsafe Windows filename.",
        )
    return parts


def walk(folder):
    for item in folder.iterdir():
        plain(item)
        if item.is_dir():
            yield from walk(item)
        elif item.is_file():
            yield item
        else:
            raise ValueError("Unsupported file type.")


def record(file):
    return {"size": file.stat().st_size, "sha256": digest(file)}


def inventory(folder):
    write(
        folder / "files.json",
        {
            f.relative_to(folder).as_posix(): record(f)
            for f in sorted(walk(folder))
            if f != folder / "files.json"
        },
    )


def index(folder):
    result = json.loads(plain(folder / "files.json").read_bytes())
    require(
        isinstance(result, dict) and {EXE, HELPER, *VERSIONS} <= result.keys(),
        "Incomplete application.",
    )
    for name, entry in result.items():
        path_parts(name)
        require(
            isinstance(entry, dict)
            and type(entry.get("size")) is int
            and re.fullmatch("[a-f0-9]{64}", str(entry.get("sha256"))),
            "Invalid file inventory.",
        )
    require(len({n.casefold() for n in result}) == len(result), "Duplicate filename.")
    return result


def verify(folder, target, progress=lambda *_: None, *, exact=True):
    files = index(folder)
    if exact:
        actual = {p.relative_to(folder).as_posix() for p in walk(folder)}
        require(
            actual == files.keys() | {"files.json"}, "Unexpected files in application."
        )
    for name, expected in files.items():
        progress("checking", 0)
        require(
            record(plain(folder / name)) == expected,
            "Application file mismatch: " + name,
        )
    docs = [json.loads((folder / name).read_bytes()) for name in VERSIONS]
    require(
        docs[0] == docs[1] == docs[2]
        and docs[0].get("name") == "sci-vector"
        and docs[0]["version"] == target
        and version(target) > version(docs[0]["base"]),
        "Application versions differ.",
    )


def inspect_zip(z):
    count = len(z.infolist())
    total = sum(i.file_size for i in z.infolist())
    require(
        0 < count <= MAX_ENTRIES and 0 < total <= LIMIT,
        "Archive exceeds update limits.",
    )
    seen = set()
    for i in z.infolist():
        mode = stat.S_IFMT(i.external_attr >> 16)
        require(
            mode in (0, stat.S_IFREG, stat.S_IFDIR)
            and not i.external_attr & 0x400
            and not i.flag_bits & 1
            and i.orig_filename == i.filename,
            "Unsafe archive entry.",
        )
        name = i.filename.removesuffix("/")
        parts = path_parts(name)
        require(
            parts[0] == "Sci Vector"
            and (len(parts) > 1 or i.is_dir())
            and name.casefold() not in seen,
            "Unexpected or duplicate ZIP path.",
        )
        seen.add(name.casefold())
    return {"entries": count, "unpacked_size": total, "root": "Sci Vector"}


def extract(file, folder, target, artifact, progress=lambda *_: None):
    require(
        file.stat().st_size == artifact["size"] and digest(file) == artifact["sha256"],
        "Wrong ZIP size or SHA-256.",
    )
    with ZipFile(file) as z:
        require(
            inspect_zip(z).items() <= artifact.items(), "Unexpected archive dimensions."
        )
        plain(folder).mkdir()
        total = 0
        for i in z.infolist():
            dest = plain(folder.joinpath(*i.filename.split("/")[1:]))
            if i.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as src, plain(dest).open("xb") as out:
                while chunk := src.read(256 * 1024):
                    progress("checking", 0)
                    total += len(chunk)
                    require(total <= artifact["unpacked_size"], "Archive too large.")
                    out.write(chunk)
                require(out.tell() == i.file_size, "Truncated file.")
        require(total == artifact["unpacked_size"], "Incomplete archive.")
    verify(folder, target, progress)

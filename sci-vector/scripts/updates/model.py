"""Stable release protocol. No URLs or executable arguments come from JSON."""

import hashlib
import re
from datetime import datetime

RELEASES = "https://github.com/Nigmat-future/sci-vector/releases/"
MANIFEST = "update-v1.json"
NAMES = {
    "windows-x64": "Sci-Vector-Windows.zip",
    "skill": "sci-vector.zip",
    "web": "Sci-Vector-Web.zip",
}
WITHDRAWN = ["1.5.1"]
LIMIT = 1_000_000_000
MAX_ENTRIES = 5000


def require(condition, message="Invalid release manifest."):
    if not condition:
        raise ValueError(message)


def version(value):
    require(
        isinstance(value, str)
        and re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,9}){2}", value),
        "Invalid stable version.",
    )
    return tuple(map(int, value.split(".")))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def newer(target, current, withdrawn=()):
    return version(target) > version(current) and all(
        version(target) != version(v) for v in [*WITHDRAWN, *withdrawn]
    )


def validate(data):
    require(
        isinstance(data, dict)
        and set(data)
        == {
            "schema",
            "product",
            "channel",
            "version",
            "base",
            "commit",
            "built_at",
            "min_updater",
            "withdrawn",
            "artifacts",
            "signature",
        }
    )
    require(
        data["schema"] == "sci-vector.update/1"
        and data["product"] == "sci-vector"
        and data["channel"] == "stable"
        and data["signature"] is None
    )
    require(
        isinstance(data["commit"], str) and re.fullmatch("[a-f0-9]{40}", data["commit"])
    )
    datetime.strptime(str(data["built_at"]), "%Y-%m-%dT%H:%M:%SZ")
    require(type(data["min_updater"]) is int and data["min_updater"] >= 1)
    require(isinstance(data["withdrawn"], list))
    for item in data["withdrawn"]:
        version(item)
    require(
        newer(data["version"], data["base"], data["withdrawn"]),
        "Withdrawn or invalid release.",
    )
    items = data["artifacts"]
    require(isinstance(items, dict) and items.keys() == NAMES.keys())
    for key, name in NAMES.items():
        a = items[key]
        fields = {"name", "size", "sha256"}
        if key == "windows-x64":
            fields.update(("entries", "root", "unpacked_size"))
            require(isinstance(a, dict) and a.get("root") == "Sci Vector")
            for field, limit in [("entries", MAX_ENTRIES), ("unpacked_size", LIMIT)]:
                require(type(a.get(field)) is int and 0 < a[field] <= limit)
        require(isinstance(a, dict) and set(a) == fields and a["name"] == name)
        require(
            type(a["size"]) is int
            and 0 < a["size"] <= LIMIT
            and isinstance(a["sha256"], str)
            and re.fullmatch("[a-f0-9]{64}", a["sha256"])
        )
    return data

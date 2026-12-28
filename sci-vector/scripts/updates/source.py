"""Only the fixed GitHub release endpoint and its asset CDN may be contacted."""

import json
import os
import ssl
import time
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from . import store
from .model import (
    MANIFEST,
    NAMES,
    RELEASES,
    WITHDRAWN,
    digest,
    newer,
    require,
    validate,
    version,
)


class ManualRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def allowed(url):
    u = urlsplit(url)
    require(
        u.scheme == "https"
        and u.port in (None, 443)
        and u.username is None
        and not any(ord(c) <= 32 or c == "\\" for c in url)
        and (
            u.hostname == "release-assets.githubusercontent.com"
            or u.hostname == "github.com"
            and u.path.startswith(urlsplit(RELEASES).path)
            and "%" not in u.path
            and not {".", ".."} & set(u.path.split("/"))
        ),
        "Unexpected redirect. Download manually from GitHub.",
    )


def disabled():
    return os.environ.get("SCI_VECTOR_NO_UPDATE_CHECK") == "1"


def retry_delay(value):
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError, OverflowError):
            return 3600


def get(url, offset=0, opener=None):
    require(not disabled(), "Update requests are disabled.")
    if opener is None:
        import certifi

        opener = build_opener(
            ManualRedirect(),
            HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())),
        )
    headers = {"User-Agent": "sci-vector"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    for hop in range(4):
        allowed(url)
        require(not disabled(), "Update requests are disabled.")
        require(
            store.read().get("retry", 0) <= time.time(),
            "GitHub requested a delay. Try again later.",
        )
        try:
            return opener.open(Request(url, headers=headers), timeout=20)
        except HTTPError as error:
            error.close()
            if (
                error.code in (301, 302, 303, 307, 308)
                and error.headers.get("Location")
                and hop < 3
            ):
                url = urljoin(url, error.headers["Location"])
                continue
            if error.code == 429 or error.headers.get("Retry-After"):
                store.save(
                    retry=time.time()
                    + retry_delay(error.headers.get("Retry-After", "3600"))
                )
            raise ValueError(
                f"GitHub returned HTTP {error.code}. Try again later."
            ) from None


def check(current, automatic=False, opener=None):
    with store.lock("check"):
        now = time.time()
        settings = store.read()
        if automatic and (
            not settings.get("auto")
            or disabled()
            or now
            < max(
                settings.get("last", 0) + 86400,
                settings.get("automatic", 0) + 86400,
                settings.get("retry", 0),
                settings.get("next", 0),
            )
        ):
            return {}
        if automatic:
            store.save(automatic=now)
        try:
            with get(
                RELEASES + "latest/download/" + MANIFEST, opener=opener
            ) as response:
                raw = response.read(65537)
                require(response.status == 200 and len(raw) <= 65536)
                m = validate(json.loads(raw))
        except Exception as error:  # noqa: BLE001 - offline checks must remain non-fatal
            n = int(settings.get("failures", 0))
            store.save(
                failures=n + 1, next=now + (3600, 21600, 86400, 604800)[min(n, 3)]
            )
            return {
                "status": "unavailable",
                "detail": str(error)
                if type(error) is ValueError
                else "Cannot reach GitHub. Check your connection.",
            }
        store.save(last=now, failures=0, next=0)
        available = newer(m["version"], current, m["withdrawn"])
        skipped = automatic and m["version"] == settings.get("skip")
        return {
            "status": "skipped"
            if skipped and available
            else "available"
            if available
            else "current",
            "withdrawn": current in WITHDRAWN + m["withdrawn"],
            "manifest": m,
        }


def download(manifest, progress, opener=None):
    require(not disabled(), "Update requests are disabled.")
    validate(manifest)
    v = manifest["version"]
    version(v)
    a = manifest["artifacts"]["windows-x64"]
    name = NAMES["windows-x64"]
    file = store.plain(store.home() / "downloads" / v / (name + ".part"))
    file.parent.mkdir(parents=True, exist_ok=True)
    offset = file.stat().st_size if file.exists() else 0
    if offset == a["size"] and digest(file) == a["sha256"]:
        return file
    if offset >= a["size"]:
        offset = 0
    with get(RELEASES + f"download/v{v}/{name}", offset, opener) as response:
        if response.status == 200:
            offset = 0
        elif (
            response.status != 206
            or not offset
            or response.headers.get("Content-Range")
            != f"bytes {offset}-{a['size'] - 1}/{a['size']}"
        ):
            file.unlink(missing_ok=True)
            raise ValueError("Invalid download range. Retry the download.")
        with file.open("ab" if offset else "wb") as out:
            while True:
                progress("downloading", offset)
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                offset += len(chunk)
                require(offset <= a["size"], "Download exceeds expected size.")
                out.write(chunk)
    require(offset == a["size"], "Incomplete download. Retry to resume.")
    progress("checking", offset)
    if digest(file) != a["sha256"]:
        file.unlink()
        raise ValueError("Download checksum mismatch.")
    return file

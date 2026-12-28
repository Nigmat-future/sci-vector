import hashlib
import io
import json
import time
from urllib.error import HTTPError

import pytest
from updates import model, source, store


@pytest.fixture(autouse=True)
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("SCI_VECTOR_NO_UPDATE_CHECK", raising=False)


def manifest():
    data = b"payload"
    entries = {
        key: {
            "name": name,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        for key, name in model.NAMES.items()
    }
    entries["windows-x64"].update(root="Sci Vector", entries=1, unpacked_size=5)
    return {
        "schema": "sci-vector.update/1",
        "product": "sci-vector",
        "channel": "stable",
        "version": "1.5.3",
        "base": "1.5.2",
        "withdrawn": ["1.5.1"],
        "signature": None,
        "commit": "a" * 40,
        "built_at": "2026-12-28T00:00:00Z",
        "min_updater": 1,
        "artifacts": entries,
    }


class Reply(io.BytesIO):
    def __init__(self, body, status=200, **headers):
        super().__init__(body)
        self.status = status
        self.headers = headers


class Network:
    def __init__(self, *replies):
        self.calls = []
        self.replies = iter(replies)

    def open(self, request, timeout):
        self.calls.append((request.full_url, dict(request.header_items())))
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_versions():
    assert model.version("1.5.1") < model.version("1.5.2") < model.version("1.5.10")
    assert not model.newer("1.5.1", "1.4.8") and not model.newer("1.5.2", "1.5.10")
    for bad in ("1.5.2-rc1", "1.5", "v1.5.2", "1.5.2\n", "1.5.２", None):
        with pytest.raises(ValueError):
            model.version(bad)
    for change in (
        {"version": "1.5.1"},
        {"base": "1.5.3"},
        {"withdrawn": ["1.5.3"]},
        {"schema": "other"},
        {"url": "https://example.com"},
        {"min_updater": True},
        {"signature": "x"},
    ):
        with pytest.raises(ValueError):
            model.validate(manifest() | change)


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/a",
        "https://github.com/other/releases/a",
        "https://user@github.com/Nigmat-future/sci-vector/releases/",
        "https://github.com:444/Nigmat-future/sci-vector/releases/latest",
        "https://release-assets.githubusercontent.com.evil/a",
        "https://github.com/Nigmat-future/sci-vector/releases/%2e%2e/a",
        "https://example.org/a",
    ],
)
def test_redirect(url):
    opener = Network(HTTPError("", 302, "", {"Location": url}, None))
    assert source.check("1.5.2", opener=opener)["status"] == "unavailable"
    assert len(opener.calls) == 1


def test_private_and_offline(monkeypatch):
    net = Network(
        HTTPError(
            "",
            302,
            "",
            {"Location": "https://release-assets.githubusercontent.com/file"},
            None,
        ),
        Reply(json.dumps(manifest()).encode()),
    )
    assert not source.check("1.5.1", True, net) and not net.calls
    store.save(auto=True)
    result = source.check("1.5.1", True, net)
    assert result["status"] == "available" and result["withdrawn"]
    assert net.calls[0][0] == model.RELEASES + "latest/download/update-v1.json"
    assert all(headers == {"User-agent": "sci-vector"} for _, headers in net.calls)
    assert not source.check("1.5.1", True, net)
    monkeypatch.setenv("SCI_VECTOR_NO_UPDATE_CHECK", "1")
    assert source.check("1.5.2", opener=net)["status"] == "unavailable"
    with pytest.raises(ValueError):
        source.download(manifest(), lambda *_: None, net)
    assert len(net.calls) == 2


def test_limits_and_retry():
    redirect = lambda: HTTPError("", 302, "", {"Location": model.RELEASES + "x"}, None)
    net = Network(
        *[redirect() for _ in range(4)],
        Reply(b"x" * 65537),
        OSError("offline"),
        HTTPError("", 429, "", {"Retry-After": "120"}, None),
    )
    for _ in range(5):
        assert source.check("1.5.2", opener=net)["status"] == "unavailable"
    assert len(net.calls) == 7 and store.read()["retry"] > time.time() + 110


def test_resume():
    part = store.home() / "downloads/1.5.3/Sci-Vector-Windows.zip.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(b"pay")
    net = Network(
        Reply(b"load", 206, **{"Content-Range": "bytes 3-6/7"}),
        Reply(b"bad", 206, **{"Content-Range": "bytes 2-4/7"}),
        Reply(b"wrong!!"),
    )
    assert source.download(manifest(), lambda *_: None, net).read_bytes() == b"payload"
    assert net.calls[0][1]["Range"] == "bytes=3-"
    part.write_bytes(b"pay")
    for _ in range(2):
        with pytest.raises(ValueError):
            source.download(manifest(), lambda *_: None, net)
        assert not part.exists()


def test_settings_and_lock():
    store.home().mkdir()
    (store.home() / "update.json").write_bytes(b"{")
    assert store.read() == {}
    with store.lock(), pytest.raises(RuntimeError), store.lock():
        pass
    with store.lock():
        store.save(auto=True)
    assert store.read() == {"auto": True}

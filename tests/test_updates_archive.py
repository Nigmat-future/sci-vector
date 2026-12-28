import io
import json
import stat
from zipfile import ZipFile, ZipInfo

import pytest
from updates import archive, swap


@pytest.mark.parametrize(
    "name",
    [
        "../a",
        "/a",
        "..",
        "C:/a",
        "CON.txt",
        "prn",
        "NUL .a",
        "COM1.txt",
        "LPT²",
        "x:stream",
        r"x\y",
        "x.",
        "x ",
        "a//b",
        "aux.foo.bar",
        "*.exe",
        "a/../b",
        "foo\x01",
    ],
)
def test_names(name):
    with pytest.raises(ValueError):
        archive.path_parts(name)


@pytest.mark.parametrize(
    "kind", ["duplicate", "symlink", "reparse", "other", "size", "count"]
)
def test_archive_limits(kind):
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        item = ZipInfo("Other/a" if kind == "other" else "Sci Vector/a")
        if kind == "symlink":
            item.external_attr = (stat.S_IFLNK | 0o777) << 16
        if kind == "reparse":
            item.external_attr = 0x400
        z.writestr(item, b"x")
        if kind == "duplicate":
            z.writestr("Sci Vector/A", b"x")
    with ZipFile(buf) as z:
        if kind == "size":
            z.infolist()[0].file_size = archive.LIMIT + 1
        if kind == "count":
            z.filelist *= 5001
        with pytest.raises(ValueError):
            archive.inspect_zip(z)


def test_inventory_and_space(tmp_path, monkeypatch):
    for name in [archive.EXE, archive.HELPER, *archive.VERSIONS]:
        file = tmp_path / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_text(
            json.dumps({"name": "sci-vector", "version": "1.5.2", "base": "1.5.0"})
        )
    archive.inventory(tmp_path)
    archive.verify(tmp_path, "1.5.2")
    (tmp_path / "extra").touch()
    with pytest.raises(ValueError):
        archive.verify(tmp_path, "1.5.2")
    (tmp_path / "extra").unlink()
    (tmp_path / archive.VERSIONS[1]).write_bytes(b"{}")
    with pytest.raises(ValueError):
        archive.verify(tmp_path, "1.5.2")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(
        swap.shutil, "disk_usage", lambda _: type("Disk", (), {"free": 0})
    )
    with pytest.raises(ValueError, match="disk space"):
        swap.space(tmp_path, {"size": 5, "unpacked_size": 8})


def test_recovery_sentinel(tmp_path, monkeypatch):
    from updates import store

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "settings"))
    app = tmp_path / "app"
    ticket = store.home() / "helper" / "1234abcd" / "pending.json"
    store.write(ticket, {"root": str(app)})
    (tmp_path / swap.RECOVER).write_bytes(swap.script("1234abcd"))
    assert swap.incomplete(app)
    assert not swap.incomplete(tmp_path / "another")
    ticket.unlink()
    assert not swap.incomplete(app)


def test_preserve_conflicts(tmp_path):
    old = tmp_path / "before"
    new = tmp_path / "after"
    for name in [archive.EXE, archive.HELPER, *archive.VERSIONS, "Read me.txt"]:
        file = old / name
        file.parent.mkdir(exist_ok=True, parents=True)
        file.write_bytes(b"published")
    archive.inventory(old)
    (old / "Read me.txt").write_bytes(b"local changes")
    (old / "lens").mkdir()
    (old / "lens/result.svg").write_bytes(b"private")
    (old / "conflict").write_bytes(b"private")
    (old / "Updater/test.dll").write_bytes(b"obsolete")
    new.mkdir()
    (new / "conflict").write_bytes(b"new")
    kept, copied = swap.preserve(old, new)
    assert set(kept) == {"conflict", "Read me.txt", "Updater/test.dll"}
    assert copied == ["lens/result.svg"]
    assert (new / "lens/result.svg").read_bytes() == b"private"
    assert (new / "conflict").read_bytes() == b"new"
    assert not (new / "Updater/test.dll").exists()

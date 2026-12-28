import asyncio
import socket
import threading
import time
from types import SimpleNamespace

import pytest
import uvicorn
from fastapi.testclient import TestClient
from studio import live_session, service
from test_updates_protocol import manifest
from updates import cli, source, store, swap


@pytest.fixture
def studio(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.delenv("SCI_VECTOR_NO_UPDATE_CHECK", raising=False)
    app = service.application(tmp_path / "workspace")
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        assert client.get("/api/updates").status_code == 403
        client.headers["x-sci-vector"] = (
            client.get("/").text.split('name="sv-token" content="')[1].split('"')[0]
        )
        yield client


def test_offline_by_default(studio, monkeypatch):
    calls = []
    monkeypatch.setattr(source, "get", lambda *a, **kw: calls.append(a))
    studio.app.state.updates.start()
    assert not studio.get("/api/updates").json()["auto"]
    assert studio.post("/api/new", json={"kind": "sample"}).is_success
    assert (
        studio.post(
            "/api/updates/check", headers={"Origin": "https://evil.invalid"}, json={}
        ).status_code
        == 403
    )
    assert studio.post(
        "/api/updates/settings", json={"auto": True, "skip": "1.5.3"}
    ).is_success
    assert store.read() == {"auto": True, "skip": "1.5.3"}
    monkeypatch.setenv("SCI_VECTOR_NO_UPDATE_CHECK", "1")
    studio.app.state.updates.start()
    assert not calls


def test_busy_and_swarm(studio, monkeypatch):
    state = studio.app.state
    state.tasks["active"] = True
    endpoint = "/api/updates/apply"
    assert studio.post(endpoint, json={}).status_code == 409
    state.tasks.clear()

    async def hold(self, url):
        await asyncio.Event().wait()

    monkeypatch.setattr(live_session.Session, "run", hold)
    doc = studio.post(
        "/api/new",
        json={"kind": "blank", "title": "Swarm", "width": 1600, "height": 900},
    ).json()
    result = studio.post(
        f"/api/projects/{doc['key']}/live",
        json={"expected": 1, "brief": "Some cells", "agents": 2},
    )
    assert result.is_success
    response = studio.post(endpoint, json={})
    assert response.status_code == 409 and "Swarm" in response.text
    studio.post("/api/live/" + result.json()["id"] + "/discard", json={})


def test_reconfirm_and_apply(studio, tmp_path, monkeypatch):
    m = manifest()
    body = {"version": m["version"], "sha256": m["artifacts"]["windows-x64"]["sha256"]}
    state = studio.app.state
    state.server = SimpleNamespace(should_exit=False)
    state.port = 8000
    monkeypatch.setattr(swap, "portable", lambda: True)
    monkeypatch.setattr(swap, "running", lambda root: False)
    monkeypatch.setattr(
        source, "check", lambda *_: {"status": "available", "manifest": m}
    )
    assert studio.post("/api/updates/check", json={}).is_success
    job = tmp_path / "job"
    (job / "new").mkdir(parents=True)
    (job / "new/files.json").write_bytes(b"{}")
    monkeypatch.setattr(cli, "fetch", lambda *_: job)
    assert studio.post("/api/updates/download", json=body).status_code == 202
    with state.updates.busy:
        assert state.updates.phase == "ready"
    calls = []
    monkeypatch.setattr(swap, "launch", lambda *a: calls.append(a))
    monkeypatch.setattr(cli, "available", lambda: m | {"version": "1.5.4"})
    assert studio.post("/api/updates/apply", json=body).status_code == 409
    monkeypatch.setattr(cli, "available", lambda: m)
    assert (
        studio.post("/api/updates/apply", json=body | {"sha256": "0" * 64}).status_code
        == 409
    )
    assert not calls and not state.closing
    assert studio.post("/api/updates/apply", json=body).status_code == 202
    assert state.server.should_exit and calls[0][2:] == (
        "1.5.3",
        tmp_path / "workspace",
        8000,
    )


def test_cancel(studio, monkeypatch):
    m = manifest()
    controller = studio.app.state.updates
    controller.result = {"status": "available", "manifest": m}
    started = threading.Event()

    def fetch(m, progress, root):
        started.set()
        for _ in range(100):
            progress("checking", 0)
            time.sleep(0.02)
        raise AssertionError("Cancellation not observed")

    monkeypatch.setattr(cli, "fetch", fetch)
    assert (
        studio.post(
            "/api/updates/download",
            json={
                "version": m["version"],
                "sha256": m["artifacts"]["windows-x64"]["sha256"],
            },
        ).status_code
        == 202
    )
    assert started.wait(3)
    assert studio.post("/api/updates/cancel", json={}).is_success
    with controller.busy:
        assert not controller.error and not controller.phase


def test_port_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    opened = []
    monkeypatch.setattr(service.webbrowser, "open", lambda url, new: opened.append(url))
    monkeypatch.setattr(uvicorn.Server, "run", lambda *args, **kwargs: None)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        port = sock.getsockname()[1]
        service.serve(tmp_path, port, False, resume=True)
        assert len(opened) == 1 and f":{port}/" not in opened[0]


def test_unsafe_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(swap, "portable", lambda root: True)
    with pytest.raises(ValueError):
        swap.eligible(tmp_path, tmp_path / "workspace")
    monkeypatch.setattr(swap.os, "access", lambda *_: False)
    with pytest.raises(ValueError):
        swap.eligible(tmp_path)

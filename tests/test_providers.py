"""Transports for a model task: what is sent, to whom, and what is refused."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from pydantic import BaseModel, ConfigDict

sys.path.insert(0, str(Path(__file__).parents[1] / "sci-vector" / "scripts"))
from semantics import providers
from semantics.task import ModelError, Picture, Task, ask

PNG = b"\x89PNG\r\n\x1a\nfigure"


class Name(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str


TASK = Task("name", "Name the object.", {"width": 40}, Name, (Picture("page.png", PNG, "The page"),))
REPLIES = {
    "chat": {"choices": [{"finish_reason": "stop", "message": {"content": '{"name":"cell"}'}}]},
    "responses": {
        "status": "completed",
        "output": [
            {"type": "reasoning", "summary": []},
            {"type": "message", "content": [{"type": "output_text", "text": '{"name":"cell"}'}]},
        ],
    },
    "messages": {
        "stop_reason": "end_turn",
        "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": '{"name":"cell"}'}],
    },
}


@pytest.fixture
def server():
    """A loopback provider that records requests and plays back one reply."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            self.server.seen.append((self.path, dict(self.headers), json.loads(body)))
            status, reply, headers = self.server.play
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(json.dumps(reply).encode())

        def log_message(self, *_):
            pass

    http = HTTPServer(("127.0.0.1", 0), Handler)
    http.seen, http.play = [], (200, REPLIES["chat"], {})
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield http
    http.shutdown()
    http.server_close()


@pytest.fixture
def api(monkeypatch, server):
    monkeypatch.setenv("SCI_VECTOR_API_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("SCI_VECTOR_API_MODEL", "vision-1")
    monkeypatch.setenv("SCI_VECTOR_API_KEY", "secret-key")
    return server


@pytest.mark.parametrize("form", providers.FORMATS)
def test_each_wire_format_sends_one_request_with_the_picture(api, monkeypatch, form):
    monkeypatch.setenv("SCI_VECTOR_API_FORMAT", form)
    api.play = (200, REPLIES[form], {})
    assert ask(TASK, "api").name == "cell"
    ((path, headers, body),) = api.seen
    assert path == "/v1" + providers.FORMATS[form]
    assert body["model"] == "vision-1" and "tools" not in body
    text = json.dumps(body)
    assert "iVBORw0KGgpmaWd1cmU=" in text and "Name the object." in text
    assert "secret-key" not in text
    sent = {k.lower(): v for k, v in headers.items()}
    assert "secret-key" in sent["x-api-key" if form == "messages" else "authorization"]


@pytest.mark.parametrize(
    ("form", "reply"),
    [
        ("chat", {"choices": [{"finish_reason": "length", "message": {"content": '{"name":"c"}'}}]}),
        ("messages", {"stop_reason": "refusal", "content": [{"type": "text", "text": "{}"}]}),
        ("messages", {"stop_reason": "schema_enforcement_failed", "content": []}),
        ("responses", {"status": "incomplete", "output": []}),
        ("chat", {"error": "x"}),
        ("chat", {"choices": [{"finish_reason": "stop", "message": {"content": ""}}]}),
    ],
)
def test_unfinished_and_foreign_replies_are_refused(form, reply):
    with pytest.raises(ModelError):
        providers.answer(reply, form)


def test_a_redirect_is_not_followed_and_errors_do_not_echo(api):
    api.play = (302, {}, {"Location": f"http://127.0.0.1:{api.server_port}/elsewhere"})
    with pytest.raises(ModelError, match="302"):
        ask(TASK, "api")
    api.play = (401, {"error": "bad key secret-key"}, {})
    with pytest.raises(ModelError, match="401") as error:
        ask(TASK, "api")
    assert "secret" not in str(error.value)
    assert len(api.seen) == 2


@pytest.mark.parametrize(
    "base",
    ["http://example.org/v1", "https://key@example.org/v1", "https://example.org/v1?k=1", "ftp://x", "https:///v1"],
)
def test_unsafe_addresses_are_refused(base):
    with pytest.raises(ModelError):
        providers.endpoint(base, "chat")


def test_addresses_are_completed_once():
    assert providers.endpoint("https://api.example.org", "messages") == "https://api.example.org/v1/messages"
    full = "https://api.example.org/v1/responses"
    assert providers.endpoint(full, "responses") == full
    with pytest.raises(ModelError):
        providers.endpoint(full, "chat")


def test_nothing_is_sent_without_configuration(monkeypatch):
    for name in ("URL", "MODEL", "KEY", "FORMAT"):
        monkeypatch.delenv(f"SCI_VECTOR_API_{name}", raising=False)
    monkeypatch.delenv("SCI_VECTOR_MODEL_PORT", raising=False)
    for provider in ("api", "local"):
        with pytest.raises(ModelError, match="Set SCI_VECTOR"):
            ask(TASK, provider)
    monkeypatch.setenv("SCI_VECTOR_API_URL", "https://api.example.org")
    monkeypatch.setenv("SCI_VECTOR_API_MODEL", "m")
    with pytest.raises(ModelError, match="API_KEY"):
        ask(TASK, "api")


def test_the_local_model_stays_on_this_computer(server, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://127.0.0.1:9")
    monkeypatch.setenv("SCI_VECTOR_MODEL_PORT", str(server.server_port))
    monkeypatch.setenv("SCI_VECTOR_MODEL_ID", "studio-local")
    assert ask(TASK, "local").name == "cell"
    ((path, headers, body),) = server.seen
    assert path == "/v1/chat/completions" and "Authorization" not in headers
    assert body["response_format"]["json_schema"]["schema"] == Name.model_json_schema()


def test_signed_in_clients_run_without_tools_or_settings(monkeypatch):
    calls = []

    def run(command, text, folder):
        calls.append((command, text))
        if "exec" in command:
            assert (folder / "picture-1.png").read_bytes() == PNG
            (folder / "reply.txt").write_text('{"name":"cell"}', encoding="utf-8")
            return ""
        return '{"type":"system"}\n' + json.dumps({"type": "result", "is_error": False, "result": '{"name":"cell"}'})

    monkeypatch.setattr(providers, "_client", lambda name, _: name)
    monkeypatch.setattr(providers, "_run", run)
    assert ask(TASK, "claude").name == ask(TASK, "codex").name == "cell"
    (claude, turn), (codex, prompt) = calls
    assert claude[claude.index("--tools") + 1] == "" and "--safe-mode" in claude
    assert codex[codex.index("-s") + 1] == "read-only" and "--ignore-user-config" in codex
    # `-i` takes several values, so the stdin marker has to come first.
    assert codex.index("-") < codex.index("-i")
    # The question travels on stdin. A command line is visible to other programs.
    assert "Name the object." in prompt and "width" in turn
    assert not any("width" in part for part in [*claude, *codex])


def test_a_missing_client_is_explained(monkeypatch):
    monkeypatch.delenv("SCI_VECTOR_CODEX", raising=False)
    monkeypatch.setattr(providers.shutil, "which", lambda _: None)
    with pytest.raises(ModelError, match="--ask"):
        ask(TASK, "codex")

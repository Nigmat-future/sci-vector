"""Transports for a model task. Every connection is explicit, single-request and bounded.

`api` and `local` speak HTTP. `claude` and `codex` hand the question to the client
the user has already signed in to. Drawing agents use the client's model settings.
None of them reads a credential file, retries, or falls back to another provider.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import ssl
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from .task import MAX_REPLY, ModelError, Task

TIMEOUT = 600
MAX_TOKENS = 32_000
MAX_REQUEST = 24 * 1024 * 1024
FORMATS = {
    "chat": "/chat/completions",
    "responses": "/responses",
    "messages": "/messages",
}
_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_EMPTY = "The model returned no usable text. The figure is unchanged."


def send(task: Task[Any], provider: str) -> str:
    """Return the raw reply text. The task validates it."""
    return _SEND[provider](task)


def question(task: Task[Any]) -> str:
    """The user turn. Pictures follow in the same order."""
    pictures = [
        {"picture": i, "name": p.name, "note": p.note}
        for i, p in enumerate(task.pictures, 1)
    ]
    return json.dumps(
        {
            "data": task.data,
            "pictures": pictures,
            "reply_schema": task.reply.model_json_schema(),
        },
        ensure_ascii=False,
    )


# HTTP


def endpoint(base: str, form: str) -> str:
    """Accept a base URL or a full endpoint. Plain HTTP is only for this computer."""
    raw = base.strip()
    url = urlsplit(raw)
    if (
        not re.match(r"https?://[^/]", raw)
        or url.username
        or url.password
        or re.search(r"[?#\\\s]", raw)
        or len(raw) > 1024
    ):
        raise ModelError(
            "Use a base URL without credentials, spaces, query parameters or fragments."
        )
    if url.scheme != "https" and url.hostname not in _LOOPBACK:
        raise ModelError("Use HTTPS, or HTTP on this computer.")
    path = url.path.rstrip("/")
    known = next((s for s in FORMATS.values() if path.endswith(s)), None)
    if known and known != FORMATS[form]:
        raise ModelError("The base URL and SCI_VECTOR_API_FORMAT do not match.")
    if not known:
        path = (path or "/v1") + FORMATS[form]
    return urlunsplit((url.scheme, url.netloc, path, "", ""))


def _configured() -> tuple[str, str, str, str]:
    base, model = (
        os.getenv("SCI_VECTOR_API_URL", ""),
        os.getenv("SCI_VECTOR_API_MODEL", "").strip(),
    )
    key, form = (
        os.getenv("SCI_VECTOR_API_KEY", ""),
        os.getenv("SCI_VECTOR_API_FORMAT", "chat"),
    )
    if not base or not model:
        raise ModelError(
            "Set SCI_VECTOR_API_URL and SCI_VECTOR_API_MODEL to use an API."
        )
    if form not in FORMATS:
        raise ModelError(f"SCI_VECTOR_API_FORMAT must be one of {', '.join(FORMATS)}.")
    if len(model) > 256 or not model.isprintable():
        raise ModelError("Check SCI_VECTOR_API_MODEL.")
    if len(key) > 4096 or (key and not re.fullmatch(r"[\x21-\x7e]+", key)):
        raise ModelError("Check SCI_VECTOR_API_KEY for spaces or invalid characters.")
    url = endpoint(base, form)
    if not key and urlsplit(url).hostname not in _LOOPBACK:
        raise ModelError("Set SCI_VECTOR_API_KEY for this provider.")
    return url, model, key, form


def payload(task: Task[Any], model: str, form: str) -> dict[str, Any]:
    """One request body in the chosen wire format. No tools and no stored conversation."""
    text = question(task)
    shots = [base64.b64encode(p.png).decode("ascii") for p in task.pictures]
    if form == "messages":
        images = [
            {
                "type": "image",
                "source": {"type": "base64", "media_type": "image/png", "data": s},
            }
            for s in shots
        ]
        return {
            "model": model,
            "max_tokens": MAX_TOKENS,
            "system": task.system,
            "messages": [
                {"role": "user", "content": [*images, {"type": "text", "text": text}]}
            ],
        }
    urls = [f"data:image/png;base64,{s}" for s in shots]
    if form == "responses":
        images = [
            {"type": "input_image", "image_url": u, "detail": "high"} for u in urls
        ]
        return {
            "model": model,
            "store": False,
            "instructions": task.system,
            "input": [
                {
                    "role": "user",
                    "content": [*images, {"type": "input_text", "text": text}],
                }
            ],
        }
    images = [
        {"type": "image_url", "image_url": {"url": u, "detail": "high"}} for u in urls
    ]
    return {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": task.system},
            {
                "role": "user",
                "content": [*images, {"type": "text", "text": text}]
                if images
                else text,
            },
        ],
    }


def answer(reply: Any, form: str) -> str:
    """Take the final text only from a turn that ended normally."""
    try:
        if form == "messages":
            stop, blocks = reply["stop_reason"], reply["content"]
            done = stop in ("end_turn", "stop_sequence")
            parts = [b["text"] for b in blocks if b.get("type") == "text"]
        elif form == "responses":
            stop = reply.get("status", "completed")
            done = stop == "completed"
            parts = [
                c["text"]
                for m in reply["output"]
                if m.get("type") == "message"
                for c in m["content"]
                if c.get("type") == "output_text"
            ]
        else:
            choice = reply["choices"][0]
            stop = choice.get("finish_reason") or "stop"
            done = stop == "stop"
            parts = [choice["message"].get("content") or ""]
    except (AttributeError, IndexError, KeyError, TypeError):
        raise ModelError(
            "Unexpected reply. Check the base URL and SCI_VECTOR_API_FORMAT."
        ) from None
    if not done:
        raise ModelError(f"The model stopped early ({stop}). The figure is unchanged.")
    text = "".join(parts).strip()
    if not text:
        raise ModelError(_EMPTY)
    return text


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_: Any, **__: Any) -> None:
        return None  # A redirect could carry the key and the figure somewhere else.


def _post(
    url: str, headers: dict[str, str], body: dict[str, Any], *, proxies: bool = True
) -> Any:
    import certifi

    data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
    if len(data) > MAX_REQUEST:
        raise ModelError("The question is too large for one request.")
    opener = build_opener(
        ProxyHandler(None if proxies else {}),
        HTTPSHandler(context=ssl.create_default_context(cafile=certifi.where())),
        _NoRedirect(),
    )
    request = Request(
        url,
        data,
        {"Content-Type": "application/json", "User-Agent": "sci-vector", **headers},
    )
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            raw = response.read(4 * MAX_REPLY + 1)
    except HTTPError as exc:
        # Never repeat the response body. It can echo the request.
        hint = {
            400: "Check the model ID, format and picture support.",
            401: "Check the API key.",
            403: "Check access to this model.",
            404: "Check the base URL and model ID.",
            413: "The question is too large for this provider.",
            429: "Check your quota or try again later.",
        }.get(exc.code, "Try again or check the provider.")
        raise ModelError(f"The provider returned HTTP {exc.code}. {hint}") from None
    except (URLError, OSError, ValueError):
        raise ModelError("Could not reach the provider, or it timed out.") from None
    if len(raw) > 4 * MAX_REPLY:
        raise ModelError("The reply is too large.")
    try:
        return json.loads(raw)
    except ValueError:
        raise ModelError(
            "The provider did not return JSON. Check the base URL."
        ) from None


def _api(task: Task[Any]) -> str:
    url, model, key, form = _configured()
    headers: dict[str, str] = {}
    if form == "messages":
        headers["anthropic-version"] = "2023-06-01"
    if key:
        headers |= (
            {"x-api-key": key}
            if form == "messages"
            else {"Authorization": f"Bearer {key}"}
        )
    return answer(_post(url, headers, payload(task, model, form)), form)


def _local(task: Task[Any]) -> str:
    """The Studio's loopback server. It never uses a proxy and never leaves this computer."""
    from studio.assist_local import configuration

    try:
        port, model = configuration()
    except ValueError as exc:
        raise ModelError(str(exc)) from None
    body = payload(task, model, "chat") | {
        "temperature": 0,
        "max_tokens": 2048
        if task.name in {"reading.boxes", "narratives.relations"}
        else 8192,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "reply",
                "strict": True,
                "schema": task.reply.model_json_schema(),
            },
        },
    }
    return answer(
        _post(f"http://127.0.0.1:{port}/v1/chat/completions", {}, body, proxies=False),
        "chat",
    )


# Signed-in clients


def _client(name: str, variable: str) -> str:
    path = os.getenv(variable) or shutil.which(name)
    if not path or not Path(path).is_file():
        raise ModelError(
            f"Install {name} and sign in first, or use --ask to work through a folder."
        )
    return str(path)


def _run(command: list[str], text: str, folder: Path) -> str:
    from harness.jobs import checkpoint, current

    # A client started by another agent session would otherwise join that session.
    env = {
        k: v
        for k, v in os.environ.items()
        if not re.match(r"CLAUDECODE$|CLAUDE_(CODE_|PID$|AGENT_)", k)
    }
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    try:
        if current.get() is None:
            done = subprocess.run(
                command, input=text, cwd=folder, env=env, timeout=TIMEOUT, creationflags=flags,
                capture_output=True, encoding="utf-8", errors="replace", check=False,
            )  # fmt: skip
        else:
            from time import monotonic

            checkpoint()
            with subprocess.Popen(
                command, cwd=folder, env=env, creationflags=flags,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                encoding="utf-8", errors="replace",
            ) as child:
                deadline = monotonic() + TIMEOUT
                try:
                    while True:
                        checkpoint()
                        try:
                            output, _ = child.communicate(text, timeout=0.25)
                            break
                        except subprocess.TimeoutExpired:
                            text = None
                            if monotonic() >= deadline:
                                raise
                finally:
                    if child.poll() is None:
                        child.kill()
                        child.communicate()
                done = subprocess.CompletedProcess(command, child.returncode, output)
    except subprocess.TimeoutExpired:
        raise ModelError("The model client did not finish in time.") from None
    except OSError:
        raise ModelError("The model client could not start.") from None
    if done.returncode:
        raise ModelError(
            "The model client stopped with an error. Check that it is signed in."
        )
    return done.stdout


def _claude(task: Task[Any]) -> str:
    """Claude Code with no tools, no personal settings and no saved session."""
    content: list[dict[str, Any]] = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": "image/png",
                "data": base64.b64encode(p.png).decode("ascii"),
            },
        }
        for p in task.pictures
    ]
    content.append({"type": "text", "text": question(task)})
    turn = {"type": "user", "message": {"role": "user", "content": content}}
    with tempfile.TemporaryDirectory(prefix="sci-vector-") as tmp:
        folder = Path(tmp)
        rules = folder / "rules.txt"
        rules.write_text(task.system, encoding="utf-8")
        command = [
            _client("claude", "SCI_VECTOR_CLAUDE"), "-p", "--safe-mode", "--strict-mcp-config",
            "--tools", "", "--no-session-persistence", "--system-prompt-file", str(rules),
            "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
        ]  # fmt: skip
        out = _run(command, json.dumps(turn, ensure_ascii=False) + "\n", folder)
    for line in reversed(out.splitlines()):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            text = event.get("result")
            if event.get("is_error") or not isinstance(text, str) or not text.strip():
                break
            return text
    raise ModelError(_EMPTY)


def _codex(task: Task[Any]) -> str:
    """Use a temporary read-only folder. Only the swarm opts in to the client profile."""
    with tempfile.TemporaryDirectory(prefix="sci-vector-") as tmp:
        folder = Path(tmp)
        settings = ["--ignore-user-config", "--ignore-rules"]
        if task.name.startswith("swarm."):
            settings = [
                "--disable", "shell_tool", "--disable", "apps", "--disable", "hooks",
                "-c", 'web_search="disabled"',
            ]
        command = [
            _client("codex", "SCI_VECTOR_CODEX"), "exec", "--ephemeral", "--skip-git-repo-check",
            *settings, "--no-subagents", "-s", "read-only",
            "--color", "never", "-C", str(folder), "-o", str(folder / "reply.txt"), "-",
        ]  # fmt: skip
        for i, p in enumerate(task.pictures, 1):
            path = folder / f"picture-{i}.png"
            path.write_bytes(p.png)
            command += ["-i", str(path)]
        text = f"{task.system}\nAnswer from this message and the attached pictures alone. Use no tools.\n\n{question(task)}"
        _run(command, text, folder)
        reply = folder / "reply.txt"
        if (
            not reply.is_file()
            or reply.stat().st_size > MAX_REPLY
            or not reply.stat().st_size
        ):
            raise ModelError(_EMPTY)
        return reply.read_text(encoding="utf-8")


_SEND: dict[str, Callable[[Task[Any]], str]] = {
    "api": _api,
    "local": _local,
    "claude": _claude,
    "codex": _codex,
}

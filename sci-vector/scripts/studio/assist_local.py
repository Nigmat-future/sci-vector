"""Single-request transport for an explicitly configured, local chat server."""

from __future__ import annotations

import json
import os
import re
import socket
from concurrent.futures import Future
from contextlib import suppress
from http.client import HTTPConnection, HTTPException
from threading import Timer
from time import monotonic
from typing import Any

from .state import EditError

_TIMEOUT = 90
_MAX_REPLY = 64 * 1024
_INVALID = "The local model returned an invalid reply. No changes were made."


def configuration() -> tuple[int, str]:
    port = os.getenv("SCI_VECTOR_MODEL_PORT", "")
    model = os.getenv("SCI_VECTOR_MODEL_ID", "")
    if not (
        re.fullmatch(r"[1-9][0-9]{0,4}", port)
        and int(port) <= 65535
        and len(model) <= 128
        and re.fullmatch(
            r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:[/:][A-Za-z0-9][A-Za-z0-9_.-]*)*", model
        )
    ):
        raise EditError(
            "Local assistance is off. Set SCI_VECTOR_MODEL_PORT and "
            "SCI_VECTOR_MODEL_ID before starting Studio."
        )
    return int(port), model


def model_status() -> dict[str, str | bool]:
    """Report configuration only. Never probe a port or load a model."""
    try:
        _, model = configuration()
    except EditError as exc:
        return {"configured": False, "model": "", "message": str(exc)}
    return {
        "configured": True,
        "model": model,
        "message": "Local model configured. Availability is checked only on request.",
    }


def _post(port: int, body: bytes, cancelled: Future | None = None) -> bytes:
    # HTTPConnection uses neither environment proxies nor a redirect handler.
    if len(body) > 1_100_000:
        raise EditError("Select fewer objects for the local model.")
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.connect()
        sock = conn.sock
        assert sock is not None
        sock.settimeout(_TIMEOUT)

        def expire() -> None:
            # A per-read timeout alone would let a trickling reply run forever.
            with suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)

        if cancelled is not None:
            cancelled.add_done_callback(lambda _: expire())
        stop = monotonic() + _TIMEOUT
        deadline = Timer(_TIMEOUT, expire)
        deadline.start()
        try:
            conn.request(
                "POST",
                "/v1/chat/completions",
                body,
                {"Content-Type": "application/json", "Connection": "close"},
            )
            with conn.getresponse() as response:
                if response.status != 200:
                    raise EditError(
                        f"Local server returned HTTP {response.status}. Check the model ID, "
                        "JSON schema support and vision support for picture requests."
                    )
                if response.length and response.length > _MAX_REPLY:
                    raise EditError(_INVALID)
                data = response.read(_MAX_REPLY + 1)
                if monotonic() >= stop:
                    raise TimeoutError
                if len(data) > _MAX_REPLY or response.length:
                    raise EditError(_INVALID)
                return data
        finally:
            deadline.cancel()
    except (OSError, HTTPException, OverflowError):
        raise EditError(
            "Local model unavailable or timed out. Check the server and port."
        ) from None
    finally:
        conn.close()


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key.")
    return obj


def ask(
    config: tuple[int, str],
    system: str,
    content: str | list[dict[str, Any]],
    key: str,
    schema: dict[str, Any],
    *,
    cancelled: Future | None = None,
) -> list[Any]:
    """Accept a single JSON object containing exactly one named array."""
    port, model = config
    request = {
        "model": model,
        "stream": False,
        "temperature": 0,
        "max_tokens": 640,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": key,
                "strict": True,
                "schema": record(**{key: schema}),
            },
        },
    }
    body = json.dumps(request, allow_nan=False).encode("ascii")
    data = _post(port, body, cancelled) if cancelled is not None else _post(port, body)
    try:
        reply = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
        (choice,) = reply["choices"]
        message = choice["message"]
        if (
            choice.get("finish_reason", "stop") != "stop"
            or message.get("role", "assistant") != "assistant"
            or any(message.get(k) for k in ("tool_calls", "function_call", "refusal"))
        ):
            raise ValueError
        result = json.loads(message["content"], object_pairs_hook=_unique)
        if (
            not isinstance(result, dict)
            or result.keys() != {key}
            or not isinstance(result[key], list)
        ):
            raise ValueError
        return result[key]
    except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
        raise EditError(_INVALID) from None


def record(**properties: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }

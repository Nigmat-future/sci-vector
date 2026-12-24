"""Opt-in assistance with synthetic layers and a single local HTTP fixture."""

from __future__ import annotations

import base64
import json
import socket
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path
from threading import Event, Thread

import pytest
from harness.graph import Graph
from harness.scene import Box, Scene
from PIL import Image, ImageDraw
from studio import assist, assist_local
from studio.edit import apply
from studio.history import active
from studio.language import parse
from studio.panels import open_picture
from studio.state import EditError, Sheet, Step

MOVE = {"op": "move", "ids": ["disk"], "dx": 12, "dy": -3}
MODEL = "local/Qwen3-VL-2B-Instruct"


def completion(value, *, finish="stop", **extra):
    content = value if isinstance(value, str) else json.dumps(value)
    message = {"role": "assistant", "content": content, **extra}
    return json.dumps(
        {"choices": [{"message": message, "finish_reason": finish}]}
    ).encode()


@pytest.fixture
def sheet():
    scene = Scene(480, 220, "Private title")
    scene.layer("paper", "ground", "Paper").rect(Box(0, 0, 480, 220), "FFFFFF")
    disk = scene.layer("disk", "node", "Violet disk")
    disk.oval(90, 100, 36, 36, "733DB5")
    disk.text("Secret wording", 90, 100, 10, "FFFFFF")
    for x, key in enumerate(("square", "secret", "protected"), 2):
        scene.layer(key, "node", key).rect(Box(x * 100, 80, 45, 45), "108274")
    scene.layer("caption", "label", "Sensitive").text("Sensitive", 24, 34, 11, "000000")
    ocr = scene.layer("ocr", "node", "Private OCR")
    ocr.oval(160, 32, 32, 14, "115699")
    ocr.text("Private OCR", 160, 32, 10, "FFFFFF")
    scene.layer("edge", "edge", "Link", source="disk", target="square").line(
        [(130, 100), (200, 100)], "141414"
    )
    return Sheet(
        graph=Graph.model_validate(scene), hidden={"secret"}, locked={"protected"}
    )


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("SCI_VECTOR_MODEL_PORT", "8142")
    monkeypatch.setenv("SCI_VECTOR_MODEL_ID", MODEL)
    monkeypatch.setattr(
        assist_local, "_post", lambda *_: pytest.fail("Unexpected request")
    )


@pytest.fixture
def server(monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            requests.append((self.path, dict(self.headers), json.loads(body)))
            self.send_response(reply["status"])
            self.send_header("Content-Type", "application/json")
            self.send_header(
                "Location", f"http://127.0.0.1:{self.server.server_port}/redirect"
            )
            self.send_header("Content-Length", str(len(reply["body"])))
            self.end_headers()
            if reply.get("stall"):
                release.wait(timeout=2)
                return
            self.wfile.write(reply["body"])

        def log_message(self, *args):
            pass

    requests = []
    release = Event()
    reply = {"status": 200, "body": completion({"steps": [MOVE]})}
    with HTTPServer(("127.0.0.1", 0), Handler) as http:
        monkeypatch.setenv("SCI_VECTOR_MODEL_PORT", str(http.server_port))
        monkeypatch.setenv("SCI_VECTOR_MODEL_ID", MODEL)
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
        monkeypatch.setenv("NO_PROXY", "")
        thread = Thread(target=http.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            yield requests, reply
        finally:
            release.set()
            http.shutdown()
            thread.join()


@pytest.mark.parametrize(
    ("port", "model"),
    [
        ("", ""),
        ("8142", ""),
        ("", MODEL),
        ("+1", MODEL),
        ("0", MODEL),
        ("65536", MODEL),
        ("bad:50", MODEL),
        ("80", "http://invalid.test"),
        ("80", "../../file"),
        ("80", "alias\nextra"),
        ("80", "a" * 129),
    ],
)
def test_invalid_configuration_is_off(
    monkeypatch, configured, sheet, port, model, tmp_path
):
    monkeypatch.setenv("SCI_VECTOR_MODEL_PORT", port)
    monkeypatch.setenv("SCI_VECTOR_MODEL_ID", model)
    assert assist.model_status()["configured"] is False
    with pytest.raises(EditError, match="off"):
        assist.propose_steps(sheet, "move it")
    with pytest.raises(EditError, match="off"):
        assist.suggest_names(tmp_path, sheet, ["disk"])


def test_status_and_regular_edits_do_not_probe_the_model(monkeypatch, sheet):
    def unavailable(endpoint, *args, **kwargs):
        assert endpoint == ("127.0.0.1", 65535)
        raise ConnectionRefusedError("private diagnostics")

    monkeypatch.setenv("SCI_VECTOR_MODEL_PORT", "65535")
    monkeypatch.setenv("SCI_VECTOR_MODEL_ID", MODEL)
    monkeypatch.setattr(socket, "create_connection", unavailable)
    status = assist.model_status()
    assert status["configured"] is True and status["model"] == MODEL
    assert apply(sheet, parse(sheet, "Move disk left 12")).changed
    with pytest.raises(EditError, match="unavailable") as error:
        assist.propose_steps(sheet, "Give the disk some space.")
    assert "private" not in str(error.value)


def test_loopback_contract_and_scoped_payload(sheet, server):
    requests, _ = server
    original = sheet.model_dump_json()
    prompt = "让这个圆片往右挪十二格，再往上挪三格。"
    assert assist.propose_steps(sheet, prompt, ["disk"]) == (Step(**MOVE),)
    assert sheet.model_dump_json() == original
    ((path, headers, body),) = requests
    assert path == "/v1/chat/completions" and headers["Host"].startswith("127.0.0.1:")
    assert "Authorization" not in headers and "tools" not in body
    assert body["model"] == MODEL and body["stream"] is False
    schema = body["response_format"]["json_schema"]
    assert schema["strict"] and schema["schema"]["additionalProperties"] is False
    options = schema["schema"]["properties"]["steps"]["items"]["anyOf"]
    assert all(v["properties"]["ids"]["items"]["enum"] == ["disk"] for v in options)
    data = json.loads(body["messages"][1]["content"])
    assert data["request"] == prompt and data["selection"] == ["disk"]
    assert [o["id"] for o in data["layers"]] == ["disk"]
    assert data["layers"][0]["color"] == "733DB5"
    for secret in (
        "square",
        "Private title",
        "Secret wording",
        "Sensitive",
        "protected",
    ):
        assert secret not in json.dumps(data)
    assist.propose_steps(sheet, prompt)
    inventory = json.loads(requests[1][2]["messages"][1]["content"])["layers"]
    assert {row["id"] for row in inventory} == {
        "disk",
        "square",
        "edge",
        "caption",
        "ocr",
    }
    assert "Sensitive" not in json.dumps(inventory)
    assert "Private OCR" not in json.dumps(inventory)


def test_no_redirects_retries_or_server_error_echo(sheet, server):
    requests, reply = server
    for status in (307, 404, 503):
        reply.update(status=status, body=b"Secret model error")
        with pytest.raises(EditError, match=str(status)) as error:
            assist.propose_steps(sheet, "Make a little room.")
        assert "Secret" not in str(error.value)
    assert [r[0] for r in requests] == ["/v1/chat/completions"] * 3
    reply.update(status=200, body=completion({"steps": [MOVE]}) + b" " * 65536)
    with pytest.raises(EditError, match="invalid"):
        assist.propose_steps(sheet, "Make a little room.")


def test_timeout_and_request_size_limit(monkeypatch, sheet, server):
    requests, reply = server
    monkeypatch.setattr(assist_local, "_TIMEOUT", 0.1)
    reply["stall"] = True
    with pytest.raises(EditError, match="timed out"):
        assist.propose_steps(sheet, "Make a little room.")
    with pytest.raises(EditError, match="fewer"):
        assist_local._post(assist_local.configuration()[0], b"x" * 1_100_001)
    assert len(requests) == 1


def test_bound_inputs_before_sending(configured, sheet):
    for ids in (["secret"], ["protected"], ["disk", "disk"], ["missing"], ["paper"]):
        with pytest.raises(EditError):
            assist.propose_steps(sheet, "Move this.", ids)
    for prompt in (" ", "a" * 1601):
        with pytest.raises(EditError):
            assist.propose_steps(sheet, prompt)
    many = tuple(
        sheet.objects["disk"].model_copy(update={"id": f"o{i}"}) for i in range(33)
    )
    large = Sheet(graph=sheet.graph.model_copy(update={"layers": many}))
    with pytest.raises(EditError, match="Select"):
        assist.propose_steps(large, "Move a few.")


@pytest.mark.parametrize(
    "reply",
    [
        b"<html>",
        b"\xff",
        b"{}",
        b'{"choices":[]}',
        b"[" * 1500,
        completion("Here is the plan {}"),
        completion('{"steps":[],"steps":[]}'),
        completion({"steps": [MOVE], "command": "delete"}),
        completion({"steps": "bad"}),
        completion({"steps": [MOVE]}, finish="length"),
        completion({"steps": [MOVE]}, tool_calls=[{"type": "function"}]),
        completion({"steps": [MOVE]}, function_call={"name": "tool"}),
    ],
)
def test_invalid_chat_responses_are_rejected(configured, sheet, reply, monkeypatch):
    monkeypatch.setattr(assist_local, "_post", lambda *_: reply)
    with pytest.raises(EditError, match="invalid"):
        assist.propose_steps(sheet, "Please adjust the spacing.")


@pytest.mark.parametrize(
    "row",
    [
        *(
            {"op": op, "ids": ["disk"]}
            for op in ("delete", "unlock", "lock", "hide", "duplicate", "front")
        ),
        {"op": "text", "text": "changed", "ids": ["disk"]},
        {**MOVE, "ids": ["square"]},
        {**MOVE, "ids": ["secret"]},
        {**MOVE, "ids": ["protected"]},
        {**MOVE, "ids": ["fake"]},
        {**MOVE, "ids": ["disk", "disk"]},
        {**MOVE, "ids": "disk"},
        {**MOVE, "dx": 800},
        {**MOVE, "dy": float("nan")},
        {**MOVE, "dy": "9"},
        {**MOVE, "dx": True},
        {**MOVE, "factor": 1},
        {**MOVE, "cmd": "execute"},
        {"op": "opacity", "ids": ["disk"], "alpha": 0},
        {"op": "rotate", "ids": ["disk"], "degrees": 361},
        {"op": "scale", "ids": ["disk"], "factor": 0.1},
        {"op": "recolor", "ids": ["disk"], "color": "red"},
        None,
        {},
        {"op": ["move"]},
    ],
)
def test_whole_batch_fails_closed(configured, sheet, row, monkeypatch):
    rows = [{"op": "scale", "ids": ["disk"], "factor": 1.2}, row]
    monkeypatch.setattr(assist_local, "_post", lambda *_: completion({"steps": rows}))
    with pytest.raises(EditError):
        assist.propose_steps(sheet, "Scale this up by 20% and move it.", ["disk"])


def test_guard_dependent_locks_limit_and_abstention(configured, sheet, monkeypatch):
    rows = [MOVE]
    monkeypatch.setattr(assist_local, "_post", lambda *_: completion({"steps": rows}))
    with pytest.raises(EditError, match="locked connector"):
        assist.propose_steps(sheet.model_copy(update={"locked": {"edge"}}), "Move it.")
    for rows in ([], [MOVE, MOVE], [MOVE] * 9):
        with pytest.raises(EditError):
            assist.propose_steps(sheet, "Move it.")
    rows = [
        MOVE,
        {"op": "scale", "ids": ["disk"], "factor": 1.1},
        {"op": "rotate", "ids": ["disk"], "degrees": 45},
        {"op": "recolor", "ids": ["disk"], "color": "046F7A"},
        {"op": "opacity", "ids": ["disk"], "alpha": 0.7},
    ]
    proposals = assist.propose_steps(
        sheet,
        "Move disk right and up, scale to 110%, rotate 45 degrees, recolor #046F7A and set opacity to 70%.",
    )
    assert list(proposals) == [Step(**row) for row in rows]
    assert apply(sheet, proposals).dependent == ("edge",)


@pytest.mark.parametrize(
    ("prompt", "rows"),
    [
        ("Lift the disk by 9 pixels.", [{**MOVE, "dx": 9, "dy": 0}]),
        ("Drop it by 18 pixels.", [{**MOVE, "dx": 0, "dy": -18}]),
        ("Nudge the disk to the left.", [{**MOVE, "dx": 3, "dy": 0}]),
        ("下移 7 像素。", [{**MOVE, "dx": 0, "dy": 5}]),
        ("往右挪 8 像素并改成蓝色。", [{**MOVE, "dx": 8, "dy": 0}]),
        ("Move right 12 px and up 6 px.", [MOVE]),
        (
            "Give these a dusty green tint.",
            [{"op": "recolor", "ids": ["disk"], "color": "808080"}],
        ),
        (
            "Paint this #447711 without changing its position.",
            [{"op": "recolor", "ids": ["disk"], "color": "447711"}, MOVE],
        ),
        (
            "Leave the color fixed and rotate 45 degrees counterclockwise.",
            [{"op": "rotate", "ids": ["disk"], "degrees": 45}],
        ),
        ("透明度改成40%。", [{"op": "opacity", "ids": ["disk"], "alpha": 0.4}]),
        ("Make it 15% smaller.", [{"op": "scale", "ids": ["disk"], "factor": 1.15}]),
    ],
)
def test_explicit_actions_and_values_are_verified_after_decoding(
    configured, sheet, monkeypatch, prompt, rows
):
    sent = []

    def reply(_, data):
        sent.append(json.loads(data))
        return completion({"steps": rows})

    monkeypatch.setattr(assist_local, "_post", reply)
    with pytest.raises(EditError):
        assist.propose_steps(sheet, prompt, ["disk"])
    assert len(sent) == 1


def test_selection_requires_atomic_coverage(configured, sheet, monkeypatch):
    color = {"op": "recolor", "ids": ["square"], "color": "12825B"}
    monkeypatch.setattr(
        assist_local, "_post", lambda *_: completion({"steps": [color]})
    )
    with pytest.raises(EditError, match="targets"):
        assist.propose_steps(sheet, "Make them both green.", ["disk", "square"])


def test_conflicting_instructions_are_refused_before_inference(configured, sheet):
    for invalid in (
        "Change everything.",
        "Delete it and change the color.",
        "别把它改成绿色。",
        "Don't move it.",
        "Move left and right.",
        "Move up 16px without changing the position.",
        "Give it a blue tint but preserve its color.",
        "Move it down 10 px while moving it up 5 px.",
        "保持大小不变，再把它放大20%。",
        "Make it blue and pink.",
        "Rotate it 450 degrees.",
        "Move layer-999 up 12 px.",
    ):
        with pytest.raises(EditError):
            assist.propose_steps(sheet, invalid, ["disk"])
    with pytest.raises(EditError):
        assist.propose_steps(sheet, "Move disk right 3 px and make square blue.")
    with pytest.raises(EditError):
        assist.propose_steps(sheet, "Turn the selected object red.")


def test_structured_values_use_palette_and_axes(sheet, server):
    requests, reply = server
    reply["body"] = completion(
        {
            "steps": [
                {"op": "recolor", "ids": ["square", "disk"], "color": "47856F"},
                {"op": "move", "ids": ["square", "disk"], "dx": 0, "dy": 23},
            ]
        }
    )
    changes = assist.propose_steps(
        sheet,
        "Could you lower both by 23 pixels and use a muted green tint?",
        ["disk", "square"],
    )
    assert changes[0].color == "47856F" and changes[1].dy == 23
    fields = requests[0][2]["response_format"]["json_schema"]["schema"]["properties"][
        "steps"
    ]
    options = {
        v["properties"]["op"]["enum"][0]: v["properties"]
        for v in fields["items"]["anyOf"]
    }
    assert options.keys() == {"move", "recolor"}
    assert options["move"]["dx"]["enum"] == [0] and options["move"]["dy"]["enum"] == [
        23
    ]
    assert options["recolor"]["color"]["enum"] == ["47856F"]


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        (
            "Slide this 19 pixels down, then give it a soft red tint.",
            [
                {"op": "move", "ids": ["disk"], "dx": 0, "dy": 19},
                {"op": "recolor", "ids": ["disk"], "color": "E39D92"},
            ],
        ),
        (
            "保持位置不变，麻烦把透明度改成40%，逆时针旋转25度。",
            [
                {"op": "opacity", "ids": ["disk"], "alpha": 0.6},
                {"op": "rotate", "ids": ["disk"], "degrees": -25},
            ],
        ),
        (
            "Scale it up by 15% without moving it.",
            [
                {"op": "scale", "ids": ["disk"], "factor": 1.15},
            ],
        ),
    ],
)
def test_english_and_chinese_constraints_reach_the_model(
    server, sheet, prompt, expected
):
    requests, reply = server
    reply["body"] = completion({"steps": expected})
    assert assist.propose_steps(sheet, prompt, ["disk"]) == tuple(
        Step(**row) for row in expected
    )
    data = json.loads(requests[0][2]["messages"][1]["content"])
    assert sorted(data["required_actions"], key=lambda a: a["op"]) == sorted(
        [{k: v for k, v in row.items() if k != "ids"} for row in expected],
        key=lambda a: a["op"],
    )


@pytest.fixture
def picture(tmp_path: Path):
    source = tmp_path / "private.png"
    image = Image.new("RGBA", (560, 240), (255, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((30, 65, 140, 175), fill="#733DB5")
    draw.rectangle((330, 38, 522, 200), fill="#108274")
    image.save(source)
    project = open_picture(tmp_path, source, ocr=False, detail=False)
    folder = tmp_path / project["key"]
    sheet = active(folder)
    ids = sorted(sheet.objects, key=lambda k: sheet.objects[k].frame.x)
    assert len(ids) == 2
    return folder, sheet, ids


def test_names_use_original_crops_and_never_write(picture, server):
    folder, sheet, ids = picture
    moved = apply(sheet, [Step(op="move", ids=(ids[0],), dx=300)]).sheet
    requests, reply = server
    reply["body"] = completion(
        {
            "suggestions": [
                {"id": ids[0], "name": "Circle", "cue": "rounded outline"},
                {"id": ids[1], "name": "", "cue": "unclear boundary"},
            ]
        }
    )

    def files():
        return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}

    original = files()
    first, other = assist.suggest_names(folder, moved, ids)
    assert files() == original
    assert first["name"] == "Circle" and first["category"] == "shape"
    assert "#733DB5" in first["evidence"].upper()
    assert other["name"] == other["category"] == "" and "unclear" in other["evidence"]
    ((_, _, request),) = requests
    assert "private.png" not in json.dumps(request) and str(folder) not in str(request)
    parts = request["messages"][1]["content"]
    assert len(parts) == 4
    assert json.loads(parts[0]["text"])["names"] == ["Circle", ""]
    assert json.loads(parts[2]["text"])["names"] == ["Rectangle", ""]
    for part, rgb in zip(parts[1::2], ((115, 61, 181), (16, 130, 116)), strict=True):
        url = part["image_url"]["url"]
        assert url.startswith("data:image/png;base64,")
        with Image.open(BytesIO(base64.b64decode(url.split(",")[1]))) as thumbnail:
            assert thumbnail.mode == "RGB" and thumbnail.size == (192, 192)
            assert thumbnail.getpixel((96, 96)) == rgb
            assert thumbnail.getpixel((0, 0)) == (255, 255, 255)
            assert not thumbnail.info


def test_reject_missing_or_invalid_original_before_request(picture, configured):
    folder, sheet, ids = picture
    for keys in ([], ["unknown"], ids * 4):
        with pytest.raises(EditError):
            assist.suggest_names(folder, sheet, keys)
    with pytest.raises(EditError):
        assist.suggest_names(folder, sheet.model_copy(update={"reference": ""}), ids)
    path = folder / sheet.reference / "review.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["objects"][0]["ink_box"][0] = -100
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(EditError):
        assist.suggest_names(folder, sheet, ids)


def test_suggestion_contract_blocks_claims_and_extra_operations(
    configured, picture, monkeypatch
):
    folder, sheet, ids = picture
    item = {"id": ids[0], "name": "Circle", "cue": "rounded outline"}
    monkeypatch.setattr(
        assist_local, "_post", lambda *_: completion({"suggestions": rows})
    )
    for rows in (
        [],
        [item] * 2,
        [{**item, "id": ids[1]}],
        [{**item, "op": "rename"}],
        [{**item, "name": "42 nM"}],
        [{**item, "name": "Cell"}],
        [{**item, "name": "Rectangle"}],
        [{**item, "cue": "central opening"}],
        [{**item, "cue": "hidden layer behind the circle"}],
    ):
        with pytest.raises(EditError, match="invalid"):
            assist.suggest_names(folder, sheet, ids[:1])


def test_only_visible_solid_convex_ink_constrains_polygon_choices():
    image = Image.new("RGBA", (128, 128), (10, 25, 35, 0))
    draw = ImageDraw.Draw(image)
    box = [0, 0, 128, 128]
    color = "#0A1923"
    assert assist._polygon(image, box, color) == "contour"
    draw.polygon([(64, 0), (127, 127), (0, 127)], fill=color)
    assert assist._polygon(image, box, color) == "triangle"
    draw.rectangle((50, 70, 75, 100), fill=(10, 25, 35, 0))
    assert assist._polygon(image, box, color) == "contour"
    draw.rectangle((0, 0, 127, 127), fill="white")
    draw.polygon([(64, 0), (127, 64), (64, 127), (0, 64)], fill=color)
    assert assist._polygon(image, box, color) == "diamond"


def test_scientific_name_requires_corresponding_source_label(picture, server):
    folder, sheet, ids = picture
    key = ids[0]
    path = folder / sheet.reference / "review.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    item = next(row for row in report["objects"] if row["id"] == key)
    item.update(geometry="compound contour", labels=["word"])
    report["labels"] = [
        {
            "id": "word",
            "method": "ocr",
            "layer_id": key,
            "text": "Cell",
            "association": "aligned",
        }
    ]
    requests, reply = server
    reply["body"] = completion(
        {"suggestions": [{"id": key, "name": "Cell", "cue": "contrasting center"}]}
    )
    path.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(EditError, match="invalid"):
        assist.suggest_names(folder, sheet, [key])
    report["labels"][0]["association"] = "inside"
    path.write_text(json.dumps(report), encoding="utf-8")
    (suggestion,) = assist.suggest_names(folder, sheet, [key])
    assert suggestion["name"] == "Cell" and "OCR" in suggestion["evidence"]
    for index, (_, _, data) in enumerate(requests):
        hints = json.loads(data["messages"][1]["content"][0]["text"])
        assert ("Cell" in hints["names"]) == (index == 1)
        assert "Virus" not in hints["names"]

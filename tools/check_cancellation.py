"""Cancel live Studio jobs and check the original project bytes and export tree."""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))
from spatial.examples import vesicle
from studio.service import application


def inventory(root):
    return {
        p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file()
    }


def run(root, trials):
    with (
        TestClient(application(root), base_url="http://127.0.0.1:8101") as api,
        ThreadPoolExecutor(1) as worker,
    ):
        api.headers.update(
            {
                "X-Sci-Vector": re.search(
                    '<meta name="sv-token" content="([^"]+)">', api.get("/").text
                )[1]
            }
        )
        doc = api.post("/api/new", json={"kind": "blank"}).json()
        before = inventory(root)
        commands = {
            "small": (
                "/api/spatial/recommend",
                dict(content=vesicle().model_dump_json().encode()),
            ),
            "dense": ("/api/illustrations/draw", dict(json={"name": "vesicle"})),
            "editions": (
                "/api/projects/" + doc["key"] + "/editions/deliver",
                dict(
                    json={
                        "expected": 1,
                        "recipe": vesicle().model_dump(mode="json"),
                        "finishes": ["halo", "woodcut"],
                        "palettes": ["original", "dusk"],
                    }
                ),
            ),
        }
        for task, (url, body) in commands.items():
            for i in range(trials):
                ident = uuid4().hex
                headers = {"X-SV-Job": ident}
                if "content" in body:
                    headers["Content-Type"] = "application/octet-stream"
                started = time.perf_counter()
                job = worker.submit(api.post, url, headers=headers, **body)
                key = "/api/jobs/" + ident
                stage = ""
                while (
                    not stage and not job.done() and time.perf_counter() - started < 120
                ):
                    stage = api.get(key).json().get("stage")
                    time.sleep(0.025)
                assert stage, (task, job.result().text[:160])
                stop = time.perf_counter()
                assert api.post(key + "/cancel", json={}).json()["active"]
                response = job.result(timeout=180)
                duration = time.perf_counter() - stop
                assert response.status_code == 400 and "Cancelled" in response.text, (
                    response.text[:150]
                )
                assert before == inventory(root)
                assert list(root.iterdir()) == [root / doc["key"]]
                yield dict(
                    task=task,
                    trial=i + 1,
                    stage=stage,
                    stage_s=round(stop - started, 4),
                    cancel_s=round(duration, 4),
                    unchanged=True,
                    partial_files=0,
                )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with (
        TemporaryDirectory(dir=args.output.parent) as tmp,
        args.output.open("x", encoding="utf8") as log,
    ):
        for result in run(Path(tmp), 5):
            print(json.dumps(result), file=log, flush=True)
            print(result, flush=True)


if __name__ == "__main__":
    main()

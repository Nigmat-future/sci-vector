"""Draw what an agent sees, in separate processes.

The renderer holds Python's global lock for seconds on a rich canvas. Inside Studio
that would freeze every cursor whenever one agent looks. This file also runs by itself
as the worker, so it imports nothing from the rest of Sci Vector.
"""

from __future__ import annotations

import asyncio
import json
import os
import struct
import subprocess
import sys
import threading
from collections.abc import Callable
from io import BytesIO
from pathlib import Path

WORKERS = 4


def photo(marks: str, region, long_edge: int = 1152) -> bytes:
    """What an agent sees. Rulers in canvas units surround the art."""
    import resvg_py
    from PIL import Image, ImageDraw, ImageFont

    x, y, w, h = region
    scale = long_edge / max(w, h)
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    head = f'<svg xmlns="http://www.w3.org/2000/svg" width="{size[0]}" height="{size[1]}" viewBox="{x} {y} {w} {h}">'
    art = Image.open(BytesIO(resvg_py.svg_to_bytes(svg_string=head + marks + "</svg>", width=size[0]))).convert("RGBA")
    m = 30
    sheet = Image.new("RGB", (size[0] + m, size[1] + m), "white")
    sheet.paste(art, (m, m), art)
    pen = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(11)
    step = next(s for s in (10, 20, 50, 100, 200, 500, 1000, 5000) if max(w, h) / s <= 16)
    for axis, (start, span) in enumerate(((x, w), (y, h))):
        tick = -(-start // step) * step
        while tick <= start + span:
            at = m + (tick - start) * scale
            if axis:
                pen.line((m - 6, at, m, at), fill="#222")
                pen.text((1, at - 6), f"{tick:.0f}", fill="#222", font=font)
            else:
                pen.line((at, m - 6, at, m), fill="#222")
                pen.text((at, 8), f"{tick:.0f}", fill="#222", font=font, anchor="ma")
            tick += step
    out = BytesIO()
    sheet.save(out, "JPEG", quality=86)
    return out.getvalue()


async def launch(start, end):
    """Start a process on a thread. A caller cancelled meanwhile never leaves it running."""
    lock, made, gone = threading.Lock(), [], threading.Event()

    def begin():
        child = start()
        with lock:
            if not gone.is_set():
                made.append(child)
                return child
        end(child)

    try:
        return await asyncio.to_thread(begin)
    except asyncio.CancelledError:
        with lock:
            gone.set()
        for child in made:
            asyncio.get_running_loop().run_in_executor(None, end, child)
        raise


class Camera:
    """A few render processes that start when they are first needed."""

    def __init__(self, workers: int = WORKERS):
        self.slots = asyncio.Semaphore(workers)
        self.idle: list[subprocess.Popen] = []
        self.busy: set[subprocess.Popen] = set()
        self.closed = False

    async def shoot(self, marks: Callable[[], str], region) -> bytes:
        async with self.slots:
            self.check()
            art = marks()  # The newest canvas, not the one from before the wait.
            if not getattr(sys, "frozen", False):
                try:
                    return await self.ask(art, region)
                except (OSError, ValueError, EOFError):
                    self.check()  # Otherwise draw it here. That is slower but always works.
            return await asyncio.to_thread(photo, art, region)

    def check(self) -> None:
        if self.closed:
            raise ValueError("The session has ended. Stop now.")

    async def ask(self, art: str, region) -> bytes:
        worker = self.idle.pop() if self.idle else await launch(self.start, end)
        self.busy.add(worker)
        good = False
        try:
            self.check()
            image = await asyncio.to_thread(self.exchange, worker, art, region)
            good = True
            return image
        finally:
            self.busy.discard(worker)
            if good and not self.closed:
                self.idle.append(worker)
            else:
                end(worker)

    @staticmethod
    def start() -> subprocess.Popen:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        return subprocess.Popen(
            [sys.executable, "-P", str(Path(__file__).resolve())], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, creationflags=flags,
        )  # fmt: skip

    @staticmethod
    def exchange(worker: subprocess.Popen, art: str, region) -> bytes:
        send(worker.stdin, json.dumps([art, list(region)]).encode())
        image = receive(worker.stdout)
        if not image:
            raise ValueError("The picture could not be drawn.")
        return image

    def close(self) -> None:
        self.closed = True
        for worker in [*self.idle, *self.busy]:
            end(worker)
        self.idle.clear()


def end(worker: subprocess.Popen) -> None:
    worker.kill()
    worker.wait(timeout=10)


def send(pipe, data: bytes) -> None:
    pipe.write(struct.pack(">I", len(data)))
    pipe.write(data)
    pipe.flush()


def receive(pipe) -> bytes:
    head = pipe.read(4)
    size = int.from_bytes(head, "big")
    data = pipe.read(size)
    if len(head) < 4 or len(data) < size:
        raise EOFError("The pipe closed early.")
    return data


def work() -> None:
    """Answer requests until Studio closes the pipe."""
    while True:
        try:
            art, region = json.loads(receive(sys.stdin.buffer))
        except EOFError:
            return
        try:
            image = photo(art, region)
        except (ValueError, OSError, RuntimeError, MemoryError):
            image = b""
        send(sys.stdout.buffer, image)


if __name__ == "__main__":
    work()

"""Cold worker for windows_performance. Instrument only the child under test."""

from __future__ import annotations

import json
import os
import runpy
import sys
from pathlib import Path
from time import perf_counter, process_time


def memory():
    import win32api
    import win32process

    return win32process.GetProcessMemoryInfo(win32api.GetCurrentProcess())


def instrument(task, metrics):
    """Measure whole stages without tracing inner loops or changing the product."""
    from harness import exports, graph

    def wrap(module, name, label):
        original = getattr(module, name)

        def timed(*args, **kwargs):
            start = perf_counter()
            cpu = process_time()
            result = original(*args, **kwargs)
            for suffix, elapsed in (
                ("_s", perf_counter() - start),
                ("_cpu_s", process_time() - cpu),
            ):
                key = label + suffix
                metrics[key] = metrics.get(key, 0) + elapsed
            # A stage boundary sample, not the high-water mark of the process.
            key = label + "_working_set_bytes"
            metrics[key] = max(metrics.get(key, 0), memory()["WorkingSetSize"])
            return result

        setattr(module, name, timed)

    wrap(graph, "save_scene", "graph")
    for name in ("svg_text", "render_png", "write_powerpoint", "write_pdf"):
        wrap(exports, name, name)
    if task == "dense":
        from sculpt import wash as renderer
    else:
        from spatial import render as renderer
    if task == "editions" and hasattr(renderer, "Projection"):
        # Shared projection and all repaints together replace N independent draws.
        wrap(renderer.Projection, "__init__", "render")
        wrap(renderer, "paint_view", "render")
    else:
        wrap(renderer, "draw", "render")
    if task == "editions":
        from editions import build

        wrap(build, "compile_deck", "comparison")


def studio(workspace, metrics):
    import socket
    import threading

    from playwright.sync_api import sync_playwright

    with (
        sync_playwright() as tools,
        tools.chromium.launch(
            channel=os.environ.get("SCI_VECTOR_BROWSER", "chrome")
        ) as browser,
        socket.socket() as sock,
    ):
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(60000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        sock.bind(("127.0.0.1", 0))
        sock.listen(40)
        # Exclude browser launch. Start before loading the application in this process.
        cold = perf_counter()
        import uvicorn
        from studio.service import application

        server = uvicorn.Server(
            uvicorn.Config(application(workspace), log_level="warning", ws="none")
        )
        runner = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        runner.start()

        def ready(revision, blue=False, preview=False):
            page.wait_for_function(
                """([revision,blue,preview]) => {
                  const art = document.querySelector('#art #receptor-1');
                  return art && art.getBoundingClientRect().width > 0 &&
                    !document.documentElement.hasAttribute('aria-busy') &&
                    document.querySelector('#revision').textContent === 'Fig. ' + revision &&
                    document.querySelector('#proposal').hidden !== preview &&
                    !!document.querySelector('#art #receptor-2 [stroke="#2459B6"]') === blue;
                }""",
                arg=[revision, blue, preview],
            )
            page.evaluate(
                "() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r())))"
            )
            if errors:
                raise RuntimeError(errors)

        try:
            start = perf_counter()
            page.goto(f"http://127.0.0.1:{sock.getsockname()[1]}")
            ready(1)
            metrics["first_art_s"] = perf_counter() - cold
            metrics["page_s"] = perf_counter() - start
            page.locator("#request").fill("Make the second receptor blue")
            start = perf_counter()
            page.keyboard.press("Enter")
            ready(1, True, True)
            metrics["preview_s"] = perf_counter() - start
            for action, revision in (("apply", 2), ("undo", 1), ("redo", 2)):
                start = perf_counter()
                page.locator("#" + action).click()
                ready(revision, revision == 2)
                metrics[action + "_s"] = perf_counter() - start
            start = perf_counter()
            page.reload()
            ready(2, True)
            metrics["reopen_s"] = perf_counter() - start
        finally:
            server.should_exit = True
            runner.join(timeout=12)
            if runner.is_alive():
                raise RuntimeError("Studio failed to stop.")


def main():
    # The Windows venv launcher is a separate process. Read the worker's own counters.
    scripts, output, task, *cli = sys.argv[1:]
    sys.path.insert(0, scripts)
    destination = Path(output)
    metrics = {}
    try:
        if task == "cold_studio":
            from studio.service import application

            assert application(destination).routes
        elif task == "studio_ui":
            studio(destination, metrics)
        else:
            if task != "cold_cli":
                instrument(task, metrics)
            sys.argv = [str(Path(scripts) / "sci_vector.py"), *cli]
            runpy.run_path(sys.argv[0], run_name="__main__")
    finally:
        metrics["cpu_s"] = process_time()
        info = memory()
        results = {k: round(v, 4) for k, v in metrics.items()}
        results["peak_bytes"] = info["PeakWorkingSetSize"]
        destination.with_suffix(".metrics.json").write_text(
            json.dumps(results), encoding="utf8"
        )


if __name__ == "__main__":
    main()

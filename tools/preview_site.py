"""Serve the static gallery on loopback. Works from a checkout or a review bundle."""

from __future__ import annotations

import argparse
import functools
import time
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "docs/play"


class StaticPage(SimpleHTTPRequestHandler):
    def list_directory(self, path):
        self.send_error(404)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument(
        "--studio", action="store_true", help="Open the figure workspace"
    )
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not (SITE / "gallery.html").is_file():
        raise SystemExit("Extract the full review bundle before starting the gallery.")
    handler = functools.partial(StaticPage, directory=SITE)
    with ThreadingHTTPServer(("127.0.0.1", args.port), handler) as site:
        entry = "import.html" if args.studio else "gallery.html?plate=paired"
        url = f"http://127.0.0.1:{site.server_port}/{entry}"
        print(url, flush=True)
        print("Keep this window open. Ctrl+C stops the preview.")
        if not args.no_browser:
            webbrowser.open(url)
        site.timeout = 10
        deadline = time.monotonic() + 4 * 3600
        try:
            while time.monotonic() < deadline:
                site.handle_request()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

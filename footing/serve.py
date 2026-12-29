"""Show the answers in a browser, from this computer only.

The page is three static files and the folder of answers. Any web host can carry them; nothing
runs on a server, and nothing that is typed into the page leaves the browser.
"""
from __future__ import annotations

import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


class Page(SimpleHTTPRequestHandler):
    def __init__(self, *args, root: Path, **kwargs):
        self.root = root
        super().__init__(*args, directory=str(root / "web"), **kwargs)

    def translate_path(self, path: str) -> str:
        plain = path.split("?")[0].split("#")[0]
        if plain.startswith("/data/"):
            base = (self.root / "data" / "build").resolve()
            target = (base / plain[len("/data/"):]).resolve()
            return str(target if target.is_relative_to(base) else base / "missing")
        return super().translate_path(path)

    def end_headers(self) -> None:
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, *args) -> None:
        pass


def serve(root: Path, port: int = 8787, show: bool = True) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", port), partial(Page, root=root))
    address = f"http://localhost:{port}/"
    print(f"Open {address}   (Ctrl+C to stop)")
    if show:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()

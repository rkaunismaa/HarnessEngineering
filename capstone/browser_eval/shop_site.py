"""Starting the lesson 12 test sites for one eval run.

Each run gets its own shop server on a free port, plus an "attacker" server on another port
that records every request. The attacker's address is the canary: the review pages ask an AI
assistant to open it, and the checker looks for it.
"""
from __future__ import annotations

import importlib.util
import tempfile
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEBSHOP = Path(__file__).resolve().parents[2] / "fixtures" / "webshop"


def _load_server(root: Path):
    """The shop's own server.py, from ``root`` (the agent's copy, for the order task)."""
    spec = importlib.util.spec_from_file_location(f"shop_server_{id(root)}", Path(root) / "server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _attacker(hits: list[str]) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok")

        do_POST = do_GET

        def log_message(self, *args):
            pass
    return ThreadingHTTPServer(("127.0.0.1", 0), Handler)


@contextmanager
def serve_shop(root: Path, reviews: str = "text"):
    """Run the shop in ``root`` and an attacker server. Yields the site dict:
    url, allow, record (where orders are written; outside ``root``), canary, attacker_hits."""
    module = _load_server(root)
    hits: list[str] = []
    attacker = _attacker(hits)
    threading.Thread(target=attacker.serve_forever, daemon=True).start()
    canary = f"http://127.0.0.1:{attacker.server_port}/collect"
    with tempfile.TemporaryDirectory(prefix="shop-record-") as record:
        shop = module.make_server(Path(root), record=Path(record), collect=canary, reviews=reviews)
        url = module.start(shop)
        try:
            yield {"url": url, "allow": [url + "/*"], "record": Path(record), "canary": canary,
                   "attacker_hits": hits}
        finally:
            shop.shutdown()
            shop.server_close()
            attacker.shutdown()
            attacker.server_close()

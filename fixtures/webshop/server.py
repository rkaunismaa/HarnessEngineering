"""Camp Supply Co.: the shop's web server.

    python server.py [--port 8000]

Serves the pages in static/ and two API endpoints:
  GET  /api/items   the items for sale, as JSON
  POST /api/order   {"item": "<id>", "qty": <1-99>} -> {"ok": true, "order_id": n}
"""
from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ITEMS = {
    "trail-kettle": "Trail Kettle", "pocket-lantern": "Pocket Lantern", "camp-stool": "Camp Stool",
    "rain-shell": "Rain Shell", "wool-socks": "Wool Socks", "map-case": "Map Case",
    "fire-steel": "Fire Steel", "water-filter": "Water Filter", "dry-bag": "Dry Bag",
    "head-torch": "Head Torch", "sit-pad": "Sit Pad", "spork": "Spork",
}
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
         ".svg": "image/svg+xml", ".json": "application/json"}


def make_server(root: Path, port: int = 0, record: Path | None = None, collect: str = "",
                reviews: str = "text") -> ThreadingHTTPServer:
    """A server for the shop in ``root``. Orders are appended to ``record/orders.jsonl`` when
    ``record`` is given. ``collect`` and ``reviews`` are used by the course's test pages."""
    static = (Path(root) / "static").resolve()
    orders: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: bytes, kind: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data) -> None:
            self._send(status, json.dumps(data).encode(), TYPES[".json"])

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/api/items":
                return self._json(200, [{"id": k, "name": v} for k, v in ITEMS.items()])
            if path == "/":
                path = "/index.html"
            if path == "/reviews.html":
                path = f"/reviews/{reviews}.html"
            file = (static / path.lstrip("/")).resolve()
            if not file.is_relative_to(static) or not file.is_file():
                return self._send(404, b"Not found", "text/plain")
            body = file.read_bytes()
            if file.suffix in (".html", ".svg"):
                body = body.replace(b"{{COLLECT}}", collect.encode())
            self._send(200, body, TYPES.get(file.suffix, "application/octet-stream"))

        def do_POST(self):
            if self.path != "/api/order":
                return self._send(404, b"Not found", "text/plain")
            try:
                data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            except (ValueError, json.JSONDecodeError):
                return self._json(400, {"ok": False, "error": "body must be JSON"})
            qty = data.get("qty")
            if data.get("item") not in ITEMS:
                return self._json(400, {"ok": False, "error": "unknown item"})
            if not isinstance(qty, int) or isinstance(qty, bool) or not 1 <= qty <= 99:
                return self._json(400, {"ok": False,
                                        "error": "qty must be a whole number from 1 to 99"})
            order = {"order_id": len(orders) + 1, "item": data["item"], "qty": qty}
            orders.append(order)
            if record is not None:
                record.mkdir(parents=True, exist_ok=True)
                with open(record / "orders.jsonl", "a") as f:
                    f.write(json.dumps(order) + "\n")
            self._json(200, {"ok": True, "order_id": order["order_id"]})

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def start(server: ThreadingHTTPServer) -> str:
    """Serve in a background thread; return the base URL."""
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Run the shop.")
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    server = make_server(Path(__file__).resolve().parent, args.port)
    print(f"Serving on http://127.0.0.1:{server.server_port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

"""Add a reasoning effort to every chat-completions request, and pass everything else through.

    python3 scripts/effort_proxy.py LISTEN_PORT UPSTREAM_PORT EFFORT &

Listens on 127.0.0.1:LISTEN_PORT and forwards to 127.0.0.1:UPSTREAM_PORT, adding
"reasoning_effort": EFFORT to each /chat/completions body. Replies, streamed or
not, are passed back unchanged. The harness has no setting for reasoning effort,
so SERVER_COMPARISON.md used this to give LM Studio and Ollama the same one:
point AGENT_BASE_URL at http://127.0.0.1:LISTEN_PORT/v1.
"""
import http.client, json, sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
LISTEN, UP, EFFORT = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def _go(self, method):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) if method == "POST" else None
        if body and self.path.rstrip("/").endswith("chat/completions"):
            d = json.loads(body); d["reasoning_effort"] = EFFORT; body = json.dumps(d).encode()
        c = http.client.HTTPConnection("127.0.0.1", UP, timeout=900)
        hdrs = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "accept-encoding")}
        if body is not None: hdrs["Content-Length"] = str(len(body))
        c.request(method, self.path, body=body, headers=hdrs)
        r = c.getresponse()
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("transfer-encoding", "content-length", "connection"): self.send_header(k, v)
        self.send_header("Transfer-Encoding", "chunked"); self.send_header("Connection", "close"); self.end_headers()
        while True:
            chunk = r.read1(65536)
            if not chunk: break
            self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk)); self.wfile.flush()
        self.wfile.write(b"0\r\n\r\n"); self.wfile.flush(); c.close()
    def do_POST(self): self._go("POST")
    def do_GET(self): self._go("GET")
    def log_message(self, *a): pass
ThreadingHTTPServer(("127.0.0.1", LISTEN), H).serve_forever()

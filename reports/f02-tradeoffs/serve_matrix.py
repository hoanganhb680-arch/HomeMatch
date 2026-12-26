"""Test-only loopback bridge to a native Valhalla actor. No stored queries."""

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import valhalla


class MatrixHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/sources_to_targets":
            return self.send_error(404)
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 8192:
            return self.send_error(413)
        try:
            payload = json.loads(self.rfile.read(length))
            result = actor.matrix(payload)
            data = json.dumps(result).encode()
        except (ValueError, RuntimeError):
            return self.send_error(422)
        self.send_response(200)
        self.send_header("Content-type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    actor = valhalla.Actor(json.loads(Path(sys.argv[1]).read_text("utf8")))
    with HTTPServer(("127.0.0.1", int(sys.argv[2])), MatrixHandler) as server:
        server.timeout = 2
        until = time.monotonic() + int(sys.argv[3])
        while time.monotonic() < until:
            server.handle_request()

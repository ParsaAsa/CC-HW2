"""HTTP API for the lab queue.

Bodies are plain text, not JSON:
  GET  /health                  200  ok
  POST /join   {"name": "..."}  200  ticket number, or 400 if the name is rejected
  POST /next                    200  name, or 404 empty

Listen on PORT (default 8000). The queue file is DATA_DIR/queue.txt
(DATA_DIR defaults to /data). main() must bind 0.0.0.0 so the published
port is reachable. serve() must use the host it is given.
"""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path

from app.queue import join, take


def _make_handler(queue_file: Path):
    class QueueHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _send_plain(self, status_code: int, body: str) -> None:
            raw = body.encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(raw)

        def _read_body(self) -> bytes:
            length_header = self.headers.get("Content-Length")
            if length_header is None:
                return b""
            try:
                length = int(length_header)
            except ValueError:
                return b""
            if length < 0:
                return b""
            return self.rfile.read(length)

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send_plain(200, "ok")
            else:
                self._send_plain(404, "not found")

        def do_POST(self) -> None:
            if self.path == "/join":
                raw = self._read_body()
                try:
                    payload = json.loads(raw.decode("utf-8"))
                except Exception:
                    self._send_plain(400, "invalid json")
                    return

                if not isinstance(payload, dict) or not isinstance(payload.get("name"), str):
                    self._send_plain(400, "name must be a string")
                    return

                try:
                    ticket = join(queue_file, payload["name"])
                except ValueError as exc:
                    self._send_plain(400, str(exc))
                    return

                self._send_plain(200, str(ticket))
                return

            if self.path == "/next":
                try:
                    person = take(queue_file)
                except LookupError:
                    self._send_plain(404, "empty")
                    return

                self._send_plain(200, person)
                return

            self._send_plain(404, "not found")

        def log_message(self, format: str, *args) -> None:
            print(f"[server] {self.client_address[0]} - {format % args}", flush=True)

    return QueueHandler


def serve(host: str, port: int, data_dir: str) -> None:
    """Listen until the process is stopped. Use join and take from app.queue."""
    queue_file = Path(data_dir) / "queue.txt"
    server = ThreadingHTTPServer((host, port), _make_handler(queue_file))
    try:
        server.serve_forever()
    finally:
        server.server_close()


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    serve("0.0.0.0", port, data_dir)


if __name__ == "__main__":
    main()

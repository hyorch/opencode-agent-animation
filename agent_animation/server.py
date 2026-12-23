from __future__ import annotations

import json
import logging
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from .client import OpenCodeClientError
from .demo import current_demo_agents
from .model import Agent, build_state_payload

STATIC_DIR = Path(__file__).resolve().parent / "static"
logger = logging.getLogger(__name__)

StateProvider = Callable[[], list[Agent]]


def static_file_for_path(url_path: str, static_dir: Path = STATIC_DIR) -> Path | None:
    relative = "index.html" if url_path == "/" else url_path.lstrip("/")
    base = static_dir.resolve()
    candidate = (base / relative).resolve()
    if candidate.parent != base or not candidate.is_file():
        return None
    return candidate


def content_type_for(path: Path) -> str:
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


class AgentRequestHandler(BaseHTTPRequestHandler):
    state_provider: StateProvider = staticmethod(current_demo_agents)
    static_dir: Path = STATIC_DIR

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/state":
            try:
                agents = self.state_provider()
            except OpenCodeClientError as exc:
                logger.warning("Failed to read agents: %s", exc)
                payload = {"error": "OpenCode server is unavailable"}
                self._send_body(
                    503,
                    json.dumps(payload).encode("utf-8"),
                    "application/json; charset=utf-8",
                )
                return

            payload = build_state_payload(agents)
            self._send_body(
                200,
                json.dumps(payload).encode("utf-8"),
                "application/json; charset=utf-8",
            )
            return

        file_path = static_file_for_path(path, self.static_dir)
        if file_path is None:
            self._send_body(404, b"Not Found", "text/plain; charset=utf-8")
            return
        self._send_body(200, file_path.read_bytes(), content_type_for(file_path))

    def _send_body(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        logger.info("%s - %s", self.address_string(), format % args)


def create_server(
    host: str,
    port: int,
    state_provider: StateProvider = current_demo_agents,
) -> ThreadingHTTPServer:
    handler = type(
        "ConfiguredAgentRequestHandler",
        (AgentRequestHandler,),
        {"state_provider": staticmethod(state_provider)},
    )
    return ThreadingHTTPServer((host, port), handler)


def serve(host: str, port: int, state_provider: StateProvider = current_demo_agents) -> None:
    server = create_server(host, port, state_provider)
    actual_host, actual_port = server.server_address[:2]
    print(f"Serving agent animation at http://{actual_host}:{actual_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

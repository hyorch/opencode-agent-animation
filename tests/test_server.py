import io
import json
import threading
import unittest
from contextlib import redirect_stdout
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError
from urllib.request import urlopen

from agent_animation.client import OpenCodeClientError
from agent_animation.model import Agent, AgentStatus
from agent_animation.server import (
    STATIC_DIR,
    content_type_for,
    create_server,
    serve,
    static_file_for_path,
)


class StaticFileTests(unittest.TestCase):
    def test_root_maps_to_index_html(self) -> None:
        path = static_file_for_path("/")
        self.assertEqual(path, STATIC_DIR / "index.html")

    def test_known_static_assets_are_resolved(self) -> None:
        self.assertEqual(static_file_for_path("/style.css"), STATIC_DIR / "style.css")
        self.assertEqual(static_file_for_path("/app.js"), STATIC_DIR / "app.js")

    def test_missing_file_returns_none(self) -> None:
        self.assertIsNone(static_file_for_path("/missing.txt"))

    def test_parent_traversal_is_rejected(self) -> None:
        self.assertIsNone(static_file_for_path("/../server.py"))

    def test_content_type_for_static_assets(self) -> None:
        self.assertEqual(content_type_for(STATIC_DIR / "index.html"), "text/html")
        self.assertEqual(content_type_for(STATIC_DIR / "style.css"), "text/css")
        self.assertIn(
            content_type_for(STATIC_DIR / "app.js"),
            {"text/javascript", "application/javascript"},
        )
        self.assertEqual(content_type_for(STATIC_DIR / "unknown.bin"), "application/octet-stream")


class ServerEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.agents = [
            Agent(id="main", name="Manager", status=AgentStatus.IDLE, is_main=True),
            Agent(id="builder", name="Builder", status=AgentStatus.WORKING),
        ]
        self.server = create_server("127.0.0.1", 0, state_provider=lambda: self.agents)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_api_state_returns_agents_json(self) -> None:
        with urlopen(f"{self.base_url}/api/state") as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers["Content-Type"], "application/json; charset=utf-8")
            payload = json.loads(response.read().decode("utf-8"))

        self.assertEqual(
            payload,
            {
                "agents": [
                    {
                        "id": "main",
                        "name": "Manager",
                        "status": "idle",
                        "is_main": True,
                        "rooms": ["rest"],
                    },
                    {
                        "id": "builder",
                        "name": "Builder",
                        "status": "working",
                        "is_main": False,
                        "rooms": ["work"],
                    },
                ]
            },
        )

    def test_root_serves_index_html(self) -> None:
        with urlopen(f"{self.base_url}/") as response:
            body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers["Content-Type"], "text/html")
        self.assertIn("OpenCode Agent Animation", body)

    def test_known_assets_are_served(self) -> None:
        with urlopen(f"{self.base_url}/style.css") as response:
            self.assertEqual(response.status, 200)
            self.assertGreater(len(response.read()), 0)
        with urlopen(f"{self.base_url}/app.js") as response:
            self.assertEqual(response.status, 200)
            self.assertGreater(len(response.read()), 0)

    def test_unknown_path_returns_404(self) -> None:
        with self.assertRaises(HTTPError) as context:
            urlopen(f"{self.base_url}/does-not-exist")
        self.assertEqual(context.exception.code, 404)
        self.assertEqual(context.exception.read(), b"Not Found")


class UnavailableProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        def failing_provider() -> list[Agent]:
            raise OpenCodeClientError("OpenCode server is down")

        self.server = create_server("127.0.0.1", 0, state_provider=failing_provider)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_api_state_returns_503_json_when_provider_unavailable(self) -> None:
        with self.assertLogs("agent_animation.server", level="WARNING"):
            with self.assertRaises(HTTPError) as context:
                urlopen(f"{self.base_url}/api/state")

        self.assertEqual(context.exception.code, 503)
        self.assertEqual(
            context.exception.headers["Content-Type"],
            "application/json; charset=utf-8",
        )
        self.assertEqual(
            json.loads(context.exception.read().decode("utf-8")),
            {"error": "OpenCode server is unavailable"},
        )

    def test_static_page_still_works_when_provider_unavailable(self) -> None:
        with urlopen(f"{self.base_url}/") as response:
            self.assertEqual(response.status, 200)


class ServeTests(unittest.TestCase):
    def test_serve_prints_url_and_closes_server_on_keyboard_interrupt(self) -> None:
        fake_server = MagicMock()
        fake_server.server_address = ("127.0.0.1", 8123)
        fake_server.serve_forever.side_effect = KeyboardInterrupt
        provider = lambda: []

        with patch(
            "agent_animation.server.create_server", return_value=fake_server
        ) as create_server_mock:
            output = io.StringIO()
            with redirect_stdout(output):
                serve("127.0.0.1", 8123, provider)

        create_server_mock.assert_called_once_with("127.0.0.1", 8123, provider)
        fake_server.serve_forever.assert_called_once_with()
        fake_server.server_close.assert_called_once_with()
        self.assertEqual(
            output.getvalue().strip(),
            "Serving agent animation at http://127.0.0.1:8123",
        )


if __name__ == "__main__":
    unittest.main()

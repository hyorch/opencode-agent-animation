import base64
import json
import os
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from agent_animation.client import (
    DEFAULT_OPENCODE_URL,
    RECENT_SESSION_WINDOW_MS,
    OpenCodeClient,
    OpenCodeClientError,
    agents_from_sessions,
    basic_auth_header,
    create_client,
    discover_service_config,
    is_session_visible,
    session_last_activity_ms,
)
from agent_animation.model import AgentStatus, room_names_for


@contextmanager
def mock_opencode(routes):
    recorded = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            recorded.append((self.path, self.headers.get("Authorization")))
            route = routes.get(self.path)
            if route is None:
                status, body = 404, {"error": "not found"}
            else:
                status, body = route
            raw = (
                body
                if isinstance(body, bytes)
                else json.dumps(body).encode("utf-8")
            )
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", recorded
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


class AuthHelperTests(unittest.TestCase):
    def test_basic_auth_header_encodes_credentials(self) -> None:
        expected = base64.b64encode(b"opencode:secret").decode("ascii")
        self.assertEqual(basic_auth_header("opencode", "secret"), f"Basic {expected}")


class DiscoverServiceConfigTests(unittest.TestCase):
    def test_reads_url_and_password_from_state_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "service.json"
            state_file.write_text(
                json.dumps({"url": "http://127.0.0.1:1234", "password": "pw"}),
                encoding="utf-8",
            )
            self.assertEqual(
                discover_service_config(state_file),
                ("http://127.0.0.1:1234", "pw"),
            )

    def test_missing_file_uses_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "missing.json"
            self.assertEqual(
                discover_service_config(state_file),
                (DEFAULT_OPENCODE_URL, None),
            )

    def test_invalid_json_uses_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "service.json"
            state_file.write_text("not json", encoding="utf-8")
            self.assertEqual(
                discover_service_config(state_file),
                (DEFAULT_OPENCODE_URL, None),
            )

    def test_non_object_json_uses_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "service.json"
            state_file.write_text("[]", encoding="utf-8")
            self.assertEqual(
                discover_service_config(state_file),
                (DEFAULT_OPENCODE_URL, None),
            )

    def test_partial_fields_fall_back_individually(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_file = Path(temp_dir) / "service.json"
            state_file.write_text(
                json.dumps({"url": "http://127.0.0.1:9999"}),
                encoding="utf-8",
            )
            self.assertEqual(
                discover_service_config(state_file),
                ("http://127.0.0.1:9999", None),
            )

    def test_uses_xdg_state_home_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            state_dir = Path(temp_dir) / "opencode"
            state_dir.mkdir()
            (state_dir / "service.json").write_text(
                json.dumps({"url": "http://127.0.0.1:7777", "password": "abc"}),
                encoding="utf-8",
            )
            with patch.dict(os.environ, {"XDG_STATE_HOME": temp_dir}):
                self.assertEqual(
                    discover_service_config(),
                    ("http://127.0.0.1:7777", "abc"),
                )


class CreateClientTests(unittest.TestCase):
    def test_explicit_url_and_password(self) -> None:
        with patch(
            "agent_animation.client.discover_service_config",
            return_value=("http://127.0.0.1:1234", "discovered-pw"),
        ):
            client = create_client("http://127.0.0.1:8001/", "explicit-pw")

        self.assertEqual(client.base_url, "http://127.0.0.1:8001")
        self.assertEqual(client.password, "explicit-pw")

    def test_uses_discovered_url_and_password_when_url_is_omitted(self) -> None:
        with patch(
            "agent_animation.client.discover_service_config",
            return_value=("http://127.0.0.1:1234", "discovered-pw"),
        ):
            client = create_client()

        self.assertEqual(client.base_url, "http://127.0.0.1:1234")
        self.assertEqual(client.password, "discovered-pw")

    def test_uses_discovered_password_for_matching_explicit_url(self) -> None:
        with patch(
            "agent_animation.client.discover_service_config",
            return_value=("http://127.0.0.1:1234", "discovered-pw"),
        ):
            client = create_client("http://127.0.0.1:1234/")

        self.assertEqual(client.password, "discovered-pw")

    def test_does_not_reuse_discovered_password_for_another_url(self) -> None:
        with patch(
            "agent_animation.client.discover_service_config",
            return_value=("http://127.0.0.1:1234", "discovered-pw"),
        ):
            client = create_client("http://127.0.0.1:9999")

        self.assertEqual(client.base_url, "http://127.0.0.1:9999")
        self.assertIsNone(client.password)

    def test_explicit_password_overrides_discovered_password(self) -> None:
        with patch(
            "agent_animation.client.discover_service_config",
            return_value=("http://127.0.0.1:1234", "discovered-pw"),
        ):
            client = create_client(password="override")

        self.assertEqual(client.password, "override")


class AgentsFromSessionsTests(unittest.TestCase):
    def test_maps_root_sessions_as_main_and_children_as_subagents(self) -> None:
        sessions = [
            {"id": "ses_root", "agent": "build"},
            {"id": "ses_child", "agent": "tester", "parentID": "ses_root"},
        ]
        agents = agents_from_sessions(sessions, {"ses_root"})

        self.assertEqual(len(agents), 2)
        root, child = agents
        self.assertEqual(root.id, "ses_root")
        self.assertEqual(root.name, "build")
        self.assertEqual(root.status, AgentStatus.WORKING)
        self.assertTrue(root.is_main)
        self.assertEqual(room_names_for(root), ("management",))

        self.assertEqual(child.id, "ses_child")
        self.assertEqual(child.name, "tester")
        self.assertEqual(child.status, AgentStatus.IDLE)
        self.assertFalse(child.is_main)
        self.assertEqual(room_names_for(child), ("rest",))

    def test_idle_main_and_working_subagent_room_assignments(self) -> None:
        sessions = [
            {"id": "ses_root", "agent": "build"},
            {"id": "ses_child", "agent": "tester", "parentID": "ses_root"},
        ]
        agents = agents_from_sessions(sessions, {"ses_child"})

        self.assertEqual(room_names_for(agents[0]), ("rest",))
        self.assertEqual(room_names_for(agents[1]), ("work",))

    def test_skips_sessions_without_valid_id(self) -> None:
        agents = agents_from_sessions(
            [
                {"agent": "build"},
                {"id": "", "agent": "build"},
                {"id": "ses_ok", "agent": "build"},
            ],
            set(),
        )
        self.assertEqual([agent.id for agent in agents], ["ses_ok"])

    def test_unknown_agent_name_falls_back(self) -> None:
        agents = agents_from_sessions([{"id": "ses_ok"}], set())
        self.assertEqual(agents[0].name, "Unknown")

    def test_empty_parent_id_is_treated_as_main(self) -> None:
        agents = agents_from_sessions(
            [{"id": "ses_ok", "agent": "build", "parentID": ""}],
            set(),
        )
        self.assertTrue(agents[0].is_main)


class SessionVisibilityTests(unittest.TestCase):
    def test_last_activity_returns_updated_timestamp(self) -> None:
        session = {"id": "ses_one", "time": {"updated": 12345}}
        self.assertEqual(session_last_activity_ms(session), 12345)

    def test_last_activity_handles_missing_or_invalid_values(self) -> None:
        self.assertIsNone(session_last_activity_ms({}))
        self.assertIsNone(session_last_activity_ms({"time": "bad"}))
        self.assertIsNone(session_last_activity_ms({"time": {}}))
        self.assertIsNone(session_last_activity_ms({"time": {"updated": "bad"}}))
        self.assertIsNone(session_last_activity_ms({"time": {"updated": True}}))

    def test_active_session_is_always_visible(self) -> None:
        session = {"id": "ses_active", "time": {"updated": 0}}
        self.assertTrue(
            is_session_visible(
                session,
                {"ses_active"},
                now_ms=999_999_999,
            )
        )

    def test_recent_idle_session_is_visible(self) -> None:
        now_ms = 10_000_000
        session = {
            "id": "ses_recent",
            "time": {"updated": now_ms - RECENT_SESSION_WINDOW_MS},
        }
        self.assertTrue(is_session_visible(session, set(), now_ms=now_ms))

    def test_old_idle_session_is_hidden(self) -> None:
        now_ms = 10_000_000
        session = {
            "id": "ses_old",
            "time": {"updated": now_ms - RECENT_SESSION_WINDOW_MS - 1},
        }
        self.assertFalse(is_session_visible(session, set(), now_ms=now_ms))

    def test_idle_session_without_valid_timestamp_is_hidden(self) -> None:
        self.assertFalse(is_session_visible({"id": "ses_one"}, set(), now_ms=1))
        self.assertFalse(
            is_session_visible(
                {"id": "ses_one", "time": {"updated": "bad"}},
                set(),
                now_ms=1,
            )
        )


class OpenCodeClientTests(unittest.TestCase):
    def test_normalizes_base_url(self) -> None:
        client = OpenCodeClient("http://127.0.0.1:1234/")
        self.assertEqual(client.base_url, "http://127.0.0.1:1234")

    def test_get_active_sessions_returns_only_running_ids(self) -> None:
        routes = {
            "/api/session/active": (
                200,
                {
                    "data": {
                        "ses_one": {"type": "running"},
                        "ses_two": {"type": "stopped"},
                        "ses_three": "malformed",
                    }
                },
            )
        }
        with mock_opencode(routes) as (base_url, recorded):
            client = OpenCodeClient(base_url, password="secret")
            active = client.get_active_sessions()

        self.assertEqual(active, {"ses_one"})
        self.assertEqual(recorded[0][0], "/api/session/active")
        self.assertEqual(
            recorded[0][1],
            basic_auth_header("opencode", "secret"),
        )

    def test_get_sessions_returns_only_dict_items(self) -> None:
        routes = {
            "/api/session?limit=50&archived=false": (
                200,
                {
                    "data": [
                        {"id": "ses_one", "agent": "build"},
                        "ignored",
                    ]
                },
            )
        }
        with mock_opencode(routes) as (base_url, recorded):
            client = OpenCodeClient(base_url)
            sessions = client.get_sessions()

        self.assertEqual(sessions, [{"id": "ses_one", "agent": "build"}])
        self.assertEqual(recorded[0][0], "/api/session?limit=50&archived=false")
        self.assertIsNone(recorded[0][1])

    def test_fetch_agents_combines_sessions_and_active_state(self) -> None:
        routes = {
            "/api/session/active": (
                200,
                {"data": {"ses_root": {"type": "running"}}},
            ),
            "/api/session?limit=50&archived=false": (
                200,
                {
                    "data": [
                        {"id": "ses_root", "agent": "build"},
                        {
                            "id": "ses_child",
                            "agent": "tester",
                            "parentID": "ses_root",
                            "time": {"updated": 900_000},
                        },
                    ]
                },
            ),
        }
        with mock_opencode(routes) as (base_url, recorded):
            client = OpenCodeClient(base_url, password="secret")
            agents = client.fetch_agents(now_ms=1_000_000)

        self.assertEqual(len(agents), 2)
        self.assertEqual(agents[0].status, AgentStatus.WORKING)
        self.assertEqual(agents[1].status, AgentStatus.IDLE)
        self.assertEqual(
            [path for path, _header in recorded],
            [
                "/api/session/active",
                "/api/session?limit=50&archived=false",
            ],
        )

    def test_fetch_agents_hides_inactive_sessions_older_than_one_hour(self) -> None:
        now_ms = 10_000_000
        routes = {
            "/api/session/active": (
                200,
                {"data": {"ses_active": {"type": "running"}}},
            ),
            "/api/session?limit=50&archived=false": (
                200,
                {
                    "data": [
                        {"id": "ses_active", "agent": "build", "time": {"updated": 0}},
                        {
                            "id": "ses_recent",
                            "agent": "tester",
                            "parentID": "ses_active",
                            "time": {"updated": now_ms - RECENT_SESSION_WINDOW_MS},
                        },
                        {
                            "id": "ses_old",
                            "agent": "reviewer",
                            "parentID": "ses_active",
                            "time": {
                                "updated": now_ms - RECENT_SESSION_WINDOW_MS - 1
                            },
                        },
                        {"id": "ses_no_time", "agent": "reviewer"},
                    ]
                },
            ),
        }
        with mock_opencode(routes) as (base_url, _recorded):
            client = OpenCodeClient(base_url)
            agents = client.fetch_agents(now_ms=now_ms)

        self.assertEqual([agent.id for agent in agents], ["ses_active", "ses_recent"])
        self.assertEqual(agents[0].status, AgentStatus.WORKING)
        self.assertEqual(agents[1].status, AgentStatus.IDLE)

    def test_fetch_agents_uses_current_time_when_now_ms_is_omitted(self) -> None:
        routes = {
            "/api/session/active": (200, {"data": {}}),
            "/api/session?limit=50&archived=false": (
                200,
                {
                    "data": [
                        {
                            "id": "ses_recent",
                            "agent": "build",
                            "time": {"updated": 900_000},
                        },
                        {
                            "id": "ses_old",
                            "agent": "build",
                            "time": {"updated": 0},
                        },
                    ]
                },
            ),
        }
        with mock_opencode(routes) as (base_url, _recorded), patch(
            "agent_animation.client.time.time", return_value=4_000.0
        ):
            client = OpenCodeClient(base_url)
            agents = client.fetch_agents()

        self.assertEqual([agent.id for agent in agents], ["ses_recent"])

    def test_http_error_raises_client_error(self) -> None:
        with mock_opencode({}) as (base_url, _recorded):
            client = OpenCodeClient(base_url)
            with self.assertRaisesRegex(OpenCodeClientError, "HTTP 404"):
                client.get_sessions()

    def test_network_error_raises_client_error(self) -> None:
        client = OpenCodeClient("http://127.0.0.1:1234")
        with patch(
            "agent_animation.client.urllib.request.urlopen",
            side_effect=URLError("connection refused"),
        ):
            with self.assertRaisesRegex(
                OpenCodeClientError, "Could not reach OpenCode API"
            ):
                client.get_sessions()

    def test_invalid_json_raises_client_error(self) -> None:
        with mock_opencode({"/api/session/active": (200, b"not json")}) as (
            base_url,
            _recorded,
        ):
            client = OpenCodeClient(base_url)
            with self.assertRaisesRegex(OpenCodeClientError, "invalid JSON"):
                client.get_active_sessions()

    def test_non_object_json_raises_client_error(self) -> None:
        with mock_opencode({"/api/session/active": (200, [])}) as (
            base_url,
            _recorded,
        ):
            client = OpenCodeClient(base_url)
            with self.assertRaisesRegex(OpenCodeClientError, "unexpected payload"):
                client.get_active_sessions()

    def test_unexpected_active_shape_raises_client_error(self) -> None:
        with mock_opencode(
            {"/api/session/active": (200, {"data": []})}
        ) as (base_url, _recorded):
            client = OpenCodeClient(base_url)
            with self.assertRaisesRegex(
                OpenCodeClientError, "Unexpected response from /api/session/active"
            ):
                client.get_active_sessions()

    def test_unexpected_sessions_shape_raises_client_error(self) -> None:
        with mock_opencode(
            {"/api/session?limit=50&archived=false": (200, {"data": {}})}
        ) as (base_url, _recorded):
            client = OpenCodeClient(base_url)
            with self.assertRaisesRegex(
                OpenCodeClientError, "Unexpected response from /api/session"
            ):
                client.get_sessions()


if __name__ == "__main__":
    unittest.main()

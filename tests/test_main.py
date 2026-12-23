import io
import os
import unittest
from argparse import Namespace
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import MagicMock, patch

from agent_animation.__main__ import build_parser, main, resolve_password
from agent_animation.process import (
    ServerAlreadyRunningError,
    ServerStartError,
    ServerStopError,
)


class ParserTests(unittest.TestCase):
    def test_serve_defaults(self) -> None:
        args = build_parser().parse_args(["serve"])
        self.assertEqual(args.command, "serve")
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 8000)
        self.assertIsNone(args.opencode_url)
        self.assertIsNone(args.opencode_password)
        self.assertFalse(args.demo)

    def test_serve_custom_options(self) -> None:
        args = build_parser().parse_args(
            [
                "serve",
                "--host",
                "0.0.0.0",
                "--port",
                "9000",
                "--opencode-url",
                "http://127.0.0.1:1234",
                "--opencode-password",
                "secret",
                "--demo",
            ]
        )
        self.assertEqual(args.command, "serve")
        self.assertEqual(args.host, "0.0.0.0")
        self.assertEqual(args.port, 9000)
        self.assertEqual(args.opencode_url, "http://127.0.0.1:1234")
        self.assertEqual(args.opencode_password, "secret")
        self.assertTrue(args.demo)

    def test_start_command_parses_server_options(self) -> None:
        args = build_parser().parse_args(
            ["start", "--host", "0.0.0.0", "--port", "9002", "--demo"]
        )
        self.assertEqual(args.command, "start")
        self.assertEqual(args.host, "0.0.0.0")
        self.assertEqual(args.port, 9002)
        self.assertTrue(args.demo)

    def test_stop_command(self) -> None:
        args = build_parser().parse_args(["stop"])
        self.assertEqual(args.command, "stop")

    def test_command_is_required(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build_parser().parse_args([])


class ResolvePasswordTests(unittest.TestCase):
    def test_cli_password_has_priority(self) -> None:
        with patch.dict(
            os.environ, {"OPENCODE_PASSWORD": "env-password"}, clear=True
        ):
            self.assertEqual(
                resolve_password(Namespace(opencode_password="cli-password")),
                "cli-password",
            )

    def test_uses_environment_password(self) -> None:
        with patch.dict(
            os.environ, {"OPENCODE_PASSWORD": "env-password"}, clear=True
        ):
            self.assertEqual(
                resolve_password(Namespace(opencode_password=None)),
                "env-password",
            )

    def test_returns_none_when_no_password_is_configured(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(resolve_password(Namespace(opencode_password=None)))


class MainTests(unittest.TestCase):
    def test_main_runs_serve_with_live_provider(self) -> None:
        client = MagicMock()
        with patch.dict(os.environ, {}, clear=True), patch(
            "agent_animation.__main__.create_client", return_value=client
        ) as create_client_mock, patch(
            "agent_animation.__main__.serve"
        ) as serve_mock:
            result = main(
                [
                    "serve",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "9001",
                    "--opencode-url",
                    "http://127.0.0.1:1234",
                ]
            )

        self.assertEqual(result, 0)
        create_client_mock.assert_called_once_with(
            "http://127.0.0.1:1234",
            password=None,
        )
        serve_mock.assert_called_once_with(
            "0.0.0.0",
            9001,
            client.fetch_agents,
        )

    def test_main_uses_default_host_port_and_environment_password(self) -> None:
        client = MagicMock()
        with patch.dict(
            os.environ, {"OPENCODE_PASSWORD": "env-password"}, clear=True
        ), patch(
            "agent_animation.__main__.create_client", return_value=client
        ) as create_client_mock, patch(
            "agent_animation.__main__.serve"
        ) as serve_mock:
            result = main(["serve"])

        self.assertEqual(result, 0)
        create_client_mock.assert_called_once_with(
            None,
            password="env-password",
        )
        serve_mock.assert_called_once_with(
            "127.0.0.1",
            8000,
            client.fetch_agents,
        )

    def test_cli_password_overrides_environment_password(self) -> None:
        client = MagicMock()
        with patch.dict(
            os.environ, {"OPENCODE_PASSWORD": "env-password"}, clear=True
        ), patch(
            "agent_animation.__main__.create_client", return_value=client
        ) as create_client_mock, patch("agent_animation.__main__.serve"):
            result = main(["serve", "--opencode-password", "cli-password"])

        self.assertEqual(result, 0)
        create_client_mock.assert_called_once_with(
            None,
            password="cli-password",
        )

    def test_demo_uses_demo_provider_without_creating_client(self) -> None:
        demo_provider = MagicMock()
        with patch(
            "agent_animation.__main__.current_demo_agents", demo_provider
        ), patch("agent_animation.__main__.create_client") as create_client_mock, patch(
            "agent_animation.__main__.serve"
        ) as serve_mock:
            result = main(["serve", "--demo", "--port", "9100"])

        self.assertEqual(result, 0)
        create_client_mock.assert_not_called()
        serve_mock.assert_called_once_with("127.0.0.1", 9100, demo_provider)

    def test_start_command_starts_background_server(self) -> None:
        output = io.StringIO()
        with patch.dict(os.environ, {}, clear=True), patch(
            "agent_animation.__main__.start_server", return_value=4321
        ) as start_mock, patch(
            "agent_animation.__main__.create_client"
        ) as create_client_mock, redirect_stdout(output):
            result = main(
                [
                    "start",
                    "--host",
                    "0.0.0.0",
                    "--port",
                    "9000",
                    "--opencode-url",
                    "http://127.0.0.1:1234",
                    "--opencode-password",
                    "secret",
                    "--demo",
                ]
            )

        self.assertEqual(result, 0)
        create_client_mock.assert_not_called()
        start_mock.assert_called_once_with(
            host="0.0.0.0",
            port=9000,
            opencode_url="http://127.0.0.1:1234",
            opencode_password="secret",
            demo=True,
        )
        self.assertEqual(
            output.getvalue().strip(),
            "Started agent animation at http://0.0.0.0:9000 (PID 4321)",
        )

    def test_start_command_uses_environment_password(self) -> None:
        with patch.dict(
            os.environ, {"OPENCODE_PASSWORD": "env-password"}, clear=True
        ), patch(
            "agent_animation.__main__.start_server", return_value=4321
        ) as start_mock, redirect_stdout(io.StringIO()):
            result = main(["start"])

        self.assertEqual(result, 0)
        start_mock.assert_called_once_with(
            host="127.0.0.1",
            port=8000,
            opencode_url=None,
            opencode_password="env-password",
            demo=False,
        )

    def test_start_command_reports_errors(self) -> None:
        for error in (
            ServerAlreadyRunningError("already running"),
            ServerStartError("could not start"),
        ):
            with self.subTest(error=error), patch(
                "agent_animation.__main__.start_server", side_effect=error
            ), redirect_stderr(io.StringIO()) as stderr:
                result = main(["start"])
            self.assertEqual(result, 1)
            self.assertIn(str(error), stderr.getvalue())

    def test_stop_command_stops_server(self) -> None:
        output = io.StringIO()
        with patch(
            "agent_animation.__main__.stop_server", return_value=4321
        ), redirect_stdout(output):
            result = main(["stop"])

        self.assertEqual(result, 0)
        self.assertEqual(
            output.getvalue().strip(),
            "Stopped agent animation server (PID 4321)",
        )

    def test_stop_command_reports_when_not_running(self) -> None:
        output = io.StringIO()
        with patch(
            "agent_animation.__main__.stop_server", return_value=None
        ), redirect_stdout(output):
            result = main(["stop"])

        self.assertEqual(result, 0)
        self.assertEqual(
            output.getvalue().strip(),
            "Agent animation server is not running.",
        )

    def test_stop_command_reports_errors(self) -> None:
        with patch(
            "agent_animation.__main__.stop_server",
            side_effect=ServerStopError("could not stop"),
        ), redirect_stderr(io.StringIO()) as stderr:
            result = main(["stop"])

        self.assertEqual(result, 1)
        self.assertIn("could not stop", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()

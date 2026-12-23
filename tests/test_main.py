import io
import os
import unittest
from contextlib import redirect_stderr
from unittest.mock import MagicMock, patch

from agent_animation.__main__ import build_parser, main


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

    def test_command_is_required(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build_parser().parse_args([])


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


if __name__ == "__main__":
    unittest.main()

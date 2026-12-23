import io
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from agent_animation.__main__ import build_parser, main


class ParserTests(unittest.TestCase):
    def test_serve_defaults(self) -> None:
        args = build_parser().parse_args(["serve"])
        self.assertEqual(args.command, "serve")
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 8000)

    def test_serve_custom_host_and_port(self) -> None:
        args = build_parser().parse_args(
            ["serve", "--host", "0.0.0.0", "--port", "9000"]
        )
        self.assertEqual(args.command, "serve")
        self.assertEqual(args.host, "0.0.0.0")
        self.assertEqual(args.port, 9000)

    def test_command_is_required(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build_parser().parse_args([])


class MainTests(unittest.TestCase):
    def test_main_runs_serve_with_parsed_arguments(self) -> None:
        with patch("agent_animation.__main__.serve") as serve_mock:
            result = main(["serve", "--host", "0.0.0.0", "--port", "9001"])

        self.assertEqual(result, 0)
        serve_mock.assert_called_once_with("0.0.0.0", 9001)

    def test_main_uses_default_host_and_port(self) -> None:
        with patch("agent_animation.__main__.serve") as serve_mock:
            result = main(["serve"])

        self.assertEqual(result, 0)
        serve_mock.assert_called_once_with("127.0.0.1", 8000)


if __name__ == "__main__":
    unittest.main()

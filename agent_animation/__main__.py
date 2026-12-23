from __future__ import annotations

import argparse
import os
import sys

from .client import create_client
from .demo import current_demo_agents
from .process import (
    ServerAlreadyRunningError,
    ServerStartError,
    ServerStopError,
    start_server,
    stop_server,
)
from .server import serve


def add_server_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--host", default="127.0.0.1", help="Interface to bind")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on")
    parser.add_argument(
        "--opencode-url",
        default=None,
        help="OpenCode v2 server URL (overrides auto-discovery)",
    )
    parser.add_argument(
        "--opencode-password",
        default=None,
        help="OpenCode Basic auth password (defaults to OPENCODE_PASSWORD)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Use demo data instead of connecting to OpenCode",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-animation",
        description="Animate the agents and subagents running on an OpenCode server.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    serve_parser = subparsers.add_parser("serve", help="Run the web server in the foreground")
    add_server_options(serve_parser)

    start_parser = subparsers.add_parser("start", help="Start the web server in the background")
    add_server_options(start_parser)

    subparsers.add_parser("stop", help="Stop the background web server")
    return parser


def resolve_password(args: argparse.Namespace) -> str | None:
    if args.opencode_password is not None:
        return args.opencode_password
    return os.environ.get("OPENCODE_PASSWORD")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "serve":
        password = resolve_password(args)
        if args.demo:
            state_provider = current_demo_agents
        else:
            client = create_client(args.opencode_url, password=password)
            state_provider = client.fetch_agents
        serve(args.host, args.port, state_provider)
        return 0

    if args.command == "start":
        try:
            pid = start_server(
                host=args.host,
                port=args.port,
                opencode_url=args.opencode_url,
                opencode_password=resolve_password(args),
                demo=args.demo,
            )
        except (ServerAlreadyRunningError, ServerStartError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        print(f"Started agent animation at http://{args.host}:{args.port} (PID {pid})")
        return 0

    if args.command == "stop":
        try:
            pid = stop_server()
        except ServerStopError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        if pid is None:
            print("Agent animation server is not running.")
        else:
            print(f"Stopped agent animation server (PID {pid})")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())

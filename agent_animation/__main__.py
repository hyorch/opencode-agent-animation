from __future__ import annotations

import argparse
import os

from .client import create_client
from .demo import current_demo_agents
from .server import serve


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-animation",
        description="Animate the agents and subagents running on an OpenCode server.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    serve_parser = subparsers.add_parser("serve", help="Run the web server in the foreground")
    serve_parser.add_argument("--host", default="127.0.0.1", help="Interface to bind")
    serve_parser.add_argument("--port", type=int, default=8000, help="Port to listen on")
    serve_parser.add_argument(
        "--opencode-url",
        default=None,
        help="OpenCode v2 server URL (overrides auto-discovery)",
    )
    serve_parser.add_argument(
        "--opencode-password",
        default=None,
        help="OpenCode Basic auth password (defaults to OPENCODE_PASSWORD)",
    )
    serve_parser.add_argument(
        "--demo",
        action="store_true",
        help="Use demo data instead of connecting to OpenCode",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.demo:
        state_provider = current_demo_agents
    else:
        password = args.opencode_password
        if password is None:
            password = os.environ.get("OPENCODE_PASSWORD")
        client = create_client(args.opencode_url, password=password)
        state_provider = client.fetch_agents
    serve(args.host, args.port, state_provider)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

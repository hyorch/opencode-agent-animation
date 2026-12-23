from __future__ import annotations

import base64
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .model import Agent, AgentStatus

DEFAULT_OPENCODE_URL = "http://127.0.0.1:4096"
DEFAULT_USERNAME = "opencode"
SESSION_LIMIT = 50
RECENT_SESSION_WINDOW_MS = 60 * 60 * 1000


class OpenCodeClientError(RuntimeError):
    pass


def basic_auth_header(username: str, password: str) -> str:
    token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
    return f"Basic {token}"


def discover_service_config(
    state_file: Path | None = None,
) -> tuple[str, str | None]:
    if state_file is None:
        state_home = os.environ.get("XDG_STATE_HOME")
        base = Path(state_home) if state_home else Path.home() / ".local" / "state"
        state_file = base / "opencode" / "service.json"

    try:
        payload = json.loads(state_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_OPENCODE_URL, None

    if not isinstance(payload, dict):
        return DEFAULT_OPENCODE_URL, None

    url = payload.get("url")
    password = payload.get("password")
    resolved_url = url if isinstance(url, str) and url else DEFAULT_OPENCODE_URL
    resolved_password = password if isinstance(password, str) and password else None
    return resolved_url, resolved_password


def create_client(
    opencode_url: str | None = None,
    password: str | None = None,
) -> "OpenCodeClient":
    discovered_url, discovered_password = discover_service_config()

    if opencode_url is None:
        url = discovered_url
        resolved_password = password if password is not None else discovered_password
    else:
        url = opencode_url.rstrip("/")
        resolved_password = password
        if resolved_password is None and url == discovered_url.rstrip("/"):
            resolved_password = discovered_password

    return OpenCodeClient(url, password=resolved_password)


def agents_from_sessions(
    sessions: list[dict[str, Any]],
    active_ids: set[str],
) -> list[Agent]:
    agents: list[Agent] = []
    for session in sessions:
        session_id = session.get("id")
        if not isinstance(session_id, str) or not session_id:
            continue

        agent_id = session.get("agent")
        name = agent_id if isinstance(agent_id, str) and agent_id else "Unknown"
        parent_id = session.get("parentID")
        is_main = not isinstance(parent_id, str) or not parent_id
        status = AgentStatus.WORKING if session_id in active_ids else AgentStatus.IDLE
        agents.append(
            Agent(
                id=session_id,
                name=name,
                status=status,
                is_main=is_main,
            )
        )
    return agents


def session_last_activity_ms(session: dict[str, Any]) -> int | None:
    time_info = session.get("time")
    if not isinstance(time_info, dict):
        return None
    updated = time_info.get("updated")
    if isinstance(updated, bool) or not isinstance(updated, (int, float)):
        return None
    return int(updated)


def is_session_visible(
    session: dict[str, Any],
    active_ids: set[str],
    now_ms: int,
    window_ms: int = RECENT_SESSION_WINDOW_MS,
) -> bool:
    session_id = session.get("id")
    if isinstance(session_id, str) and session_id in active_ids:
        return True
    last_activity = session_last_activity_ms(session)
    if last_activity is None:
        return False
    return now_ms - last_activity <= window_ms


class OpenCodeClient:
    def __init__(
        self,
        base_url: str = DEFAULT_OPENCODE_URL,
        username: str = DEFAULT_USERNAME,
        password: str | None = None,
        timeout: float = 5.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout

    def _request_json(self, path: str) -> dict[str, Any]:
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            headers={"Accept": "application/json"},
        )
        if self.password:
            request.add_header(
                "Authorization",
                basic_auth_header(self.username, self.password),
            )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw_body = response.read()
        except urllib.error.HTTPError as exc:
            raise OpenCodeClientError(
                f"OpenCode API returned HTTP {exc.code} for {path}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OpenCodeClientError(
                f"Could not reach OpenCode API at {self.base_url}: {exc}"
            ) from exc

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise OpenCodeClientError(
                f"OpenCode API returned invalid JSON for {path}"
            ) from exc

        if not isinstance(payload, dict):
            raise OpenCodeClientError(
                f"OpenCode API returned an unexpected payload for {path}"
            )
        return payload

    def get_active_sessions(self) -> set[str]:
        payload = self._request_json("/api/session/active")
        data = payload.get("data")
        if not isinstance(data, dict):
            raise OpenCodeClientError(
                "Unexpected response from /api/session/active"
            )
        return {
            session_id
            for session_id, info in data.items()
            if isinstance(session_id, str)
            and isinstance(info, dict)
            and info.get("type") == "running"
        }

    def get_sessions(self) -> list[dict[str, Any]]:
        payload = self._request_json(
            f"/api/session?limit={SESSION_LIMIT}&archived=false"
        )
        data = payload.get("data")
        if not isinstance(data, list):
            raise OpenCodeClientError("Unexpected response from /api/session")
        return [item for item in data if isinstance(item, dict)]

    def fetch_agents(self, now_ms: int | None = None) -> list[Agent]:
        active_ids = self.get_active_sessions()
        sessions = self.get_sessions()
        current_ms = int(time.time() * 1000) if now_ms is None else now_ms
        visible_sessions = [
            session
            for session in sessions
            if is_session_visible(session, active_ids, current_ms)
        ]
        return agents_from_sessions(visible_sessions, active_ids)

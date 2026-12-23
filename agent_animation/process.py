from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_PID_FILE = Path(tempfile.gettempdir()) / "opencode-agent-animation.pid"
DEFAULT_LOG_FILE = Path(tempfile.gettempdir()) / "opencode-agent-animation.log"
STOP_TIMEOUT_SECONDS = 5.0
STARTUP_TIMEOUT_SECONDS = 5.0


class ServerProcessError(RuntimeError):
    pass


class ServerAlreadyRunningError(ServerProcessError):
    pass


class ServerStartError(ServerProcessError):
    pass


class ServerStopError(ServerProcessError):
    pass


def read_pid(pid_file: Path = DEFAULT_PID_FILE) -> int | None:
    try:
        raw = pid_file.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        pid = int(raw)
    except ValueError:
        return None
    return pid if pid > 0 else None


def write_pid(pid_file: Path, pid: int) -> None:
    pid_file.parent.mkdir(parents=True, exist_ok=True)
    pid_file.write_text(f"{pid}\n", encoding="utf-8")


def remove_pid_file(pid_file: Path) -> None:
    try:
        pid_file.unlink()
    except FileNotFoundError:
        pass


def _is_zombie_process(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return False
    try:
        fields = stat.rsplit(")", 1)[1].split()
    except IndexError:
        return False
    return bool(fields) and fields[0] == "Z"


def is_process_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return not _is_zombie_process(pid)


def wait_for_process_exit(
    pid: int,
    timeout: float,
    poll_interval: float = 0.05,
) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        if not is_process_running(pid):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(poll_interval)


def port_is_available(host: str, port: int) -> bool:
    probe_host = host or "127.0.0.1"
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((probe_host, port))
        except OSError:
            return False
    return True


def build_serve_command(
    host: str,
    port: int,
    opencode_url: str | None = None,
    demo: bool = False,
) -> list[str]:
    command = [
        sys.executable,
        "-m",
        "agent_animation",
        "serve",
        "--host",
        host,
        "--port",
        str(port),
    ]
    if opencode_url:
        command.extend(["--opencode-url", opencode_url])
    if demo:
        command.append("--demo")
    return command


def wait_for_server(
    host: str,
    port: int,
    process: subprocess.Popen[bytes],
    timeout: float = STARTUP_TIMEOUT_SECONDS,
    poll_interval: float = 0.05,
) -> bool:
    probe_host = "127.0.0.1" if host in ("", "0.0.0.0", "::") else host
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False
        try:
            with socket.create_connection((probe_host, port), timeout=0.2):
                return True
        except OSError:
            time.sleep(poll_interval)
    return False


def start_server(
    host: str,
    port: int,
    opencode_url: str | None = None,
    opencode_password: str | None = None,
    demo: bool = False,
    pid_file: Path = DEFAULT_PID_FILE,
    log_file: Path = DEFAULT_LOG_FILE,
    startup_timeout: float = STARTUP_TIMEOUT_SECONDS,
) -> int:
    existing_pid = read_pid(pid_file)
    if existing_pid is not None:
        if is_process_running(existing_pid):
            raise ServerAlreadyRunningError(
                f"Agent animation server is already running (PID {existing_pid})"
            )
        remove_pid_file(pid_file)

    if not port_is_available(host, port):
        raise ServerStartError(f"Port {port} on {host} is already in use")

    command = build_serve_command(host, port, opencode_url, demo)
    env = os.environ.copy()
    if opencode_password is not None:
        env["OPENCODE_PASSWORD"] = opencode_password

    log_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(log_file, "ab") as log_handle:
            process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env=env,
            )
    except OSError as exc:
        raise ServerStartError(f"Could not start server process: {exc}") from exc

    if not wait_for_server(host, port, process, timeout=startup_timeout):
        try:
            process.terminate()
            process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            pass
        raise ServerStartError(
            f"Server did not start. Check the log at {log_file}"
        )

    write_pid(pid_file, process.pid)
    return process.pid


def stop_server(
    pid_file: Path = DEFAULT_PID_FILE,
    timeout: float = STOP_TIMEOUT_SECONDS,
    poll_interval: float = 0.05,
) -> int | None:
    pid = read_pid(pid_file)
    if pid is None:
        remove_pid_file(pid_file)
        return None

    if not is_process_running(pid):
        remove_pid_file(pid_file)
        return None

    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        remove_pid_file(pid_file)
        return None
    except OSError as exc:
        raise ServerStopError(f"Could not stop server (PID {pid}): {exc}") from exc

    if wait_for_process_exit(pid, timeout, poll_interval):
        remove_pid_file(pid_file)
        return pid

    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except OSError as exc:
        raise ServerStopError(
            f"Could not force-stop server (PID {pid}): {exc}"
        ) from exc

    wait_for_process_exit(pid, 1.0, poll_interval)
    remove_pid_file(pid_file)
    return pid

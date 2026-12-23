import json
import os
import signal
import socket
import tempfile
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import MagicMock, call, patch

from agent_animation.process import (
    ServerAlreadyRunningError,
    ServerStartError,
    ServerStopError,
    build_serve_command,
    is_process_running,
    port_is_available,
    read_pid,
    remove_pid_file,
    start_server,
    stop_server,
    wait_for_process_exit,
    wait_for_server,
    write_pid,
)


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class PidFileTests(unittest.TestCase):
    def test_write_read_and_remove_pid(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "nested" / "server.pid"
            write_pid(pid_file, 4321)
            self.assertEqual(read_pid(pid_file), 4321)
            remove_pid_file(pid_file)
            self.assertFalse(pid_file.exists())

    def test_read_pid_handles_missing_invalid_and_nonpositive_values(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            self.assertIsNone(read_pid(pid_file))

            pid_file.write_text("not-a-pid", encoding="utf-8")
            self.assertIsNone(read_pid(pid_file))

            pid_file.write_text("0", encoding="utf-8")
            self.assertIsNone(read_pid(pid_file))

    def test_remove_missing_pid_file_is_noop(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            remove_pid_file(Path(temp_dir) / "missing.pid")


class ProcessDetectionTests(unittest.TestCase):
    def test_current_process_is_running(self) -> None:
        self.assertTrue(is_process_running(os.getpid()))

    def test_nonpositive_pid_is_not_running(self) -> None:
        self.assertFalse(is_process_running(0))
        self.assertFalse(is_process_running(-1))

    def test_process_lookup_error_means_not_running(self) -> None:
        with patch(
            "agent_animation.process.os.kill",
            side_effect=ProcessLookupError,
        ):
            self.assertFalse(is_process_running(12345))

    def test_permission_error_means_running(self) -> None:
        with patch(
            "agent_animation.process.os.kill",
            side_effect=PermissionError,
        ):
            self.assertTrue(is_process_running(12345))

    def test_other_os_error_means_not_running(self) -> None:
        with patch(
            "agent_animation.process.os.kill",
            side_effect=OSError("boom"),
        ):
            self.assertFalse(is_process_running(12345))

    def test_zombie_process_is_not_running(self) -> None:
        with patch("agent_animation.process.os.kill"), patch(
            "agent_animation.process.Path.read_text",
            return_value="123 (python) Z 1 2 3",
        ):
            self.assertFalse(is_process_running(123))

    def test_non_zombie_process_is_running(self) -> None:
        with patch("agent_animation.process.os.kill"), patch(
            "agent_animation.process.Path.read_text",
            return_value="123 (python) S 1 2 3",
        ):
            self.assertTrue(is_process_running(123))

    def test_unreadable_proc_stat_keeps_process_running(self) -> None:
        with patch("agent_animation.process.os.kill"), patch(
            "agent_animation.process.Path.read_text",
            side_effect=OSError,
        ):
            self.assertTrue(is_process_running(123))

    def test_malformed_proc_stat_keeps_process_running(self) -> None:
        with patch("agent_animation.process.os.kill"), patch(
            "agent_animation.process.Path.read_text",
            return_value="garbage",
        ):
            self.assertTrue(is_process_running(123))


class WaitForProcessExitTests(unittest.TestCase):
    def test_returns_true_when_process_exits(self) -> None:
        with patch(
            "agent_animation.process.is_process_running",
            side_effect=[True, False],
        ):
            self.assertTrue(wait_for_process_exit(123, timeout=1.0, poll_interval=0.01))

    def test_returns_false_after_timeout(self) -> None:
        with patch(
            "agent_animation.process.is_process_running",
            return_value=True,
        ):
            self.assertFalse(
                wait_for_process_exit(123, timeout=0.01, poll_interval=0.01)
            )


class PortAvailabilityTests(unittest.TestCase):
    def test_free_port_is_available(self) -> None:
        port = find_free_port()
        self.assertTrue(port_is_available("127.0.0.1", port))

    def test_bound_port_is_not_available(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", 0))
            sock.listen(1)
            port = sock.getsockname()[1]
            self.assertFalse(port_is_available("127.0.0.1", port))


class BuildServeCommandTests(unittest.TestCase):
    def test_builds_basic_serve_command(self) -> None:
        command = build_serve_command("127.0.0.1", 8123)
        self.assertEqual(command[1:], [
            "-m",
            "agent_animation",
            "serve",
            "--host",
            "127.0.0.1",
            "--port",
            "8123",
        ])

    def test_includes_url_and_demo_options(self) -> None:
        command = build_serve_command(
            "0.0.0.0",
            9000,
            opencode_url="http://127.0.0.1:4096",
            demo=True,
        )
        self.assertIn("--opencode-url", command)
        self.assertIn("http://127.0.0.1:4096", command)
        self.assertIn("--demo", command)
        self.assertNotIn("--opencode-password", command)


class WaitForServerTests(unittest.TestCase):
    def test_returns_true_when_port_accepts_connections(self) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            port = listener.getsockname()[1]
            process = MagicMock()
            process.poll.return_value = None
            self.assertTrue(
                wait_for_server("127.0.0.1", port, process, timeout=1.0)
            )

    def test_returns_false_when_process_exits(self) -> None:
        process = MagicMock()
        process.poll.return_value = 1
        self.assertFalse(
            wait_for_server("127.0.0.1", find_free_port(), process, timeout=1.0)
        )

    def test_returns_false_on_timeout(self) -> None:
        process = MagicMock()
        process.poll.return_value = None
        self.assertFalse(
            wait_for_server(
                "127.0.0.1",
                find_free_port(),
                process,
                timeout=0.05,
                poll_interval=0.01,
            )
        )


class StartServerTests(unittest.TestCase):
    def test_rejects_when_already_running(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            write_pid(pid_file, os.getpid())
            with patch(
                "agent_animation.process.subprocess.Popen"
            ) as popen_mock:
                with self.assertRaises(ServerAlreadyRunningError):
                    start_server(
                        "127.0.0.1",
                        8123,
                        pid_file=pid_file,
                        log_file=Path(temp_dir) / "server.log",
                    )
            popen_mock.assert_not_called()

    def test_rejects_unavailable_port(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            with patch(
                "agent_animation.process.port_is_available",
                return_value=False,
            ), patch(
                "agent_animation.process.subprocess.Popen"
            ) as popen_mock:
                with self.assertRaisesRegex(ServerStartError, "already in use"):
                    start_server(
                        "127.0.0.1",
                        8123,
                        pid_file=pid_file,
                        log_file=Path(temp_dir) / "server.log",
                    )
            popen_mock.assert_not_called()

    def test_removes_stale_pid_file_and_starts_process(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            log_file = Path(temp_dir) / "server.log"
            write_pid(pid_file, 999999)
            fake_process = MagicMock()
            fake_process.pid = 4321
            with patch(
                "agent_animation.process.is_process_running",
                return_value=False,
            ), patch(
                "agent_animation.process.port_is_available",
                return_value=True,
            ), patch(
                "agent_animation.process.subprocess.Popen",
                return_value=fake_process,
            ) as popen_mock, patch(
                "agent_animation.process.wait_for_server",
                return_value=True,
            ):
                pid = start_server(
                    "127.0.0.1",
                    8123,
                    opencode_url="http://127.0.0.1:4096",
                    opencode_password="secret",
                    pid_file=pid_file,
                    log_file=log_file,
                )

            self.assertEqual(pid, 4321)
            self.assertEqual(read_pid(pid_file), 4321)
            self.assertTrue(log_file.exists())
            command = popen_mock.call_args.args[0]
            self.assertIn("--opencode-url", command)
            self.assertNotIn("secret", command)
            self.assertEqual(
                popen_mock.call_args.kwargs["env"]["OPENCODE_PASSWORD"],
                "secret",
            )
            self.assertTrue(popen_mock.call_args.kwargs["start_new_session"])

    def test_terminates_process_when_startup_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            log_file = Path(temp_dir) / "server.log"
            fake_process = MagicMock()
            fake_process.pid = 4321
            with patch(
                "agent_animation.process.port_is_available",
                return_value=True,
            ), patch(
                "agent_animation.process.subprocess.Popen",
                return_value=fake_process,
            ), patch(
                "agent_animation.process.wait_for_server",
                return_value=False,
            ):
                with self.assertRaisesRegex(ServerStartError, "did not start"):
                    start_server(
                        "127.0.0.1",
                        8123,
                        pid_file=pid_file,
                        log_file=log_file,
                    )

            fake_process.terminate.assert_called_once_with()
            fake_process.wait.assert_called_once()
            self.assertFalse(pid_file.exists())

    def test_popen_failure_raises_start_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            with patch(
                "agent_animation.process.port_is_available",
                return_value=True,
            ), patch(
                "agent_animation.process.subprocess.Popen",
                side_effect=OSError("boom"),
            ):
                with self.assertRaisesRegex(
                    ServerStartError, "Could not start server"
                ):
                    start_server(
                        "127.0.0.1",
                        8123,
                        pid_file=pid_file,
                        log_file=Path(temp_dir) / "server.log",
                    )
            self.assertFalse(pid_file.exists())


class StopServerTests(unittest.TestCase):
    def test_missing_pid_file_returns_none(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            self.assertIsNone(stop_server(Path(temp_dir) / "server.pid"))

    def test_invalid_pid_file_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            pid_file.write_text("bad", encoding="utf-8")
            self.assertIsNone(stop_server(pid_file))
            self.assertFalse(pid_file.exists())

    def test_stale_pid_file_is_removed(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            write_pid(pid_file, 4321)
            with patch(
                "agent_animation.process.is_process_running",
                return_value=False,
            ):
                self.assertIsNone(stop_server(pid_file))
            self.assertFalse(pid_file.exists())

    def test_stops_running_process_gracefully(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            write_pid(pid_file, 4321)
            with patch(
                "agent_animation.process.is_process_running",
                return_value=True,
            ), patch(
                "agent_animation.process.wait_for_process_exit",
                return_value=True,
            ), patch("agent_animation.process.os.kill") as kill_mock:
                stopped_pid = stop_server(pid_file)

            self.assertEqual(stopped_pid, 4321)
            kill_mock.assert_called_once_with(4321, signal.SIGTERM)
            self.assertFalse(pid_file.exists())

    def test_force_kills_process_after_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            write_pid(pid_file, 4321)
            with patch(
                "agent_animation.process.is_process_running",
                return_value=True,
            ), patch(
                "agent_animation.process.wait_for_process_exit",
                return_value=False,
            ), patch("agent_animation.process.os.kill") as kill_mock:
                stopped_pid = stop_server(pid_file)

            self.assertEqual(stopped_pid, 4321)
            self.assertEqual(
                kill_mock.call_args_list,
                [call(4321, signal.SIGTERM), call(4321, signal.SIGKILL)],
            )
            self.assertFalse(pid_file.exists())

    def test_handles_process_disappearing_before_sigterm(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            write_pid(pid_file, 4321)
            with patch(
                "agent_animation.process.is_process_running",
                return_value=True,
            ), patch(
                "agent_animation.process.os.kill",
                side_effect=ProcessLookupError,
            ):
                self.assertIsNone(stop_server(pid_file))
            self.assertFalse(pid_file.exists())

    def test_handles_process_disappearing_before_sigkill(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            write_pid(pid_file, 4321)
            with patch(
                "agent_animation.process.is_process_running",
                return_value=True,
            ), patch(
                "agent_animation.process.wait_for_process_exit",
                return_value=False,
            ), patch(
                "agent_animation.process.os.kill",
                side_effect=[None, ProcessLookupError],
            ):
                self.assertEqual(stop_server(pid_file), 4321)
            self.assertFalse(pid_file.exists())

    def test_os_error_while_stopping_raises_stop_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            write_pid(pid_file, 4321)
            with patch(
                "agent_animation.process.is_process_running",
                return_value=True,
            ), patch(
                "agent_animation.process.os.kill",
                side_effect=OSError("denied"),
            ):
                with self.assertRaisesRegex(ServerStopError, "Could not stop"):
                    stop_server(pid_file)

    def test_os_error_while_force_stopping_raises_stop_error(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            write_pid(pid_file, 4321)
            with patch(
                "agent_animation.process.is_process_running",
                return_value=True,
            ), patch(
                "agent_animation.process.wait_for_process_exit",
                return_value=False,
            ), patch(
                "agent_animation.process.os.kill",
                side_effect=[None, OSError("denied")],
            ):
                with self.assertRaisesRegex(ServerStopError, "force-stop"):
                    stop_server(pid_file)


class StartStopIntegrationTests(unittest.TestCase):
    def test_start_and_stop_demo_server(self) -> None:
        port = find_free_port()
        with tempfile.TemporaryDirectory() as temp_dir:
            pid_file = Path(temp_dir) / "server.pid"
            log_file = Path(temp_dir) / "server.log"
            pid = start_server(
                "127.0.0.1",
                port,
                demo=True,
                pid_file=pid_file,
                log_file=log_file,
            )
            try:
                self.assertEqual(read_pid(pid_file), pid)
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/api/state",
                    timeout=5,
                ) as response:
                    payload = json.load(response)
                self.assertGreater(len(payload["agents"]), 0)
            finally:
                stopped_pid = stop_server(pid_file)
                try:
                    os.waitpid(pid, os.WNOHANG)
                except ChildProcessError:
                    pass

            self.assertEqual(stopped_pid, pid)
            self.assertFalse(pid_file.exists())
            self.assertFalse(is_process_running(pid))
            self.assertGreater(len(log_file.read_text(encoding="utf-8")), 0)


if __name__ == "__main__":
    unittest.main()

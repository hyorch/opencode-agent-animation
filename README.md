# opencode-agent-animation

Animate the agents and subagents running on an OpenCode v2 server.

## Requirements

- Python 3.11+ (standard library only)
- A running OpenCode v2 server, or `--demo` mode

## Run

Start the web server in the background:

```bash
python -m agent_animation start
```

The command prints the URL (default <http://127.0.0.1:8000>) and a PID. The PID
and log are stored in the system temp directory as
`opencode-agent-animation.pid` and `opencode-agent-animation.log`.

Stop the background server:

```bash
python -m agent_animation stop
```

Run the server in the foreground instead:

```bash
python -m agent_animation serve
```

Stop it with `Ctrl+C`.

### Configuration

Server options work with both `start` and `serve`:

```bash
python -m agent_animation start --host 0.0.0.0 --port 8080
OPENCODE_PASSWORD=secret python -m agent_animation start
python -m agent_animation start --opencode-url http://127.0.0.1:4096 --opencode-password secret
```

By default the app reads the local OpenCode service registration at
`~/.local/state/opencode/service.json` (or `$XDG_STATE_HOME/opencode/service.json`)
for the server URL and password. If that file is unavailable it falls back to
`http://127.0.0.1:4096`.

Use `--demo` to run with simulated agents instead of connecting to OpenCode:

```bash
python -m agent_animation start --demo
```

## How it works

The app polls the OpenCode v2 HTTP API:

- `GET /api/session/active` identifies sessions whose agent is currently running.
- `GET /api/session?limit=50&archived=false` lists sessions; root sessions are
  shown as main agents and sessions with a `parentID` as subagents.
- Sessions that are not running are hidden once their last activity
  (`time.updated`) is older than one hour. Running sessions are always shown.
- Working subagents are drawn in the work room, idle subagents in the rest room.
  The main agent is drawn in the management room while working and in the rest
  room when idle.

If OpenCode is unreachable, the page stays available and reports that the
OpenCode server is unavailable.

## Tests

```bash
python -m unittest discover -s tests -v
```

Run a single test module or test:

```bash
python -m unittest tests.test_model -v
python -m unittest tests.test_model.RoomAssignmentTests.test_working_main_agent_is_in_management_room -v
```

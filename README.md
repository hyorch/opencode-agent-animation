# opencode-agent-animation

Animate the agents and subagents running on an OpenCode v2 server.

## Requirements

- Python 3.11+ (standard library only)
- A running OpenCode v2 server

## Run

```bash
python -m agent_animation serve
```

Open <http://127.0.0.1:8000>.

By default the app reads the local OpenCode service registration at
`~/.local/state/opencode/service.json` (or `$XDG_STATE_HOME/opencode/service.json`)
for the server URL and password. If that file is unavailable it falls back to
`http://127.0.0.1:4096`.

Configuration options:

```bash
python -m agent_animation serve --opencode-url http://127.0.0.1:4096
OPENCODE_PASSWORD=secret python -m agent_animation serve
python -m agent_animation serve --opencode-url http://127.0.0.1:4096 --opencode-password secret
```

Use `--demo` to run with simulated agents instead of connecting to OpenCode:

```bash
python -m agent_animation serve --demo
```

## How it works

The app polls the OpenCode v2 HTTP API:

- `GET /api/session/active` identifies sessions whose agent is currently running.
- `GET /api/session?limit=50&archived=false` lists sessions; root sessions are
  shown as main agents and sessions with a `parentID` as subagents.
- Sessions that are not running are hidden once their last activity
  (`time.updated`) is older than one hour. Running sessions are always shown.

If OpenCode is unreachable, the page stays available and reports that the
OpenCode server is unavailable.

## Tests

```bash
python -m unittest discover -s tests -v
```

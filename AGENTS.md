# AGENTS.md

## Project

`opencode-agent-animation`: as-simple-as-possible Python web app that animates the agents and subagents running on an OpenCode server.

## Requirements

- Use the OpenCode v2 API to get agent/subagent state.
- Show both working and idle agents/subagents.
- Serve the app from a web server started by the Python process itself.
- Idle agents/subagents are drawn in the rest room; working ones in the work room.
- The main agent is drawn in the management room while is working and in the rest room when idle.
- Provide one command to start the server and one to stop it; document both and how to run the app in `README.md`.

## Rules

- User-facing code and text must always be in English.
- Add tests for every function.
- Do not commit or push; a human commits after reviewing the result.

## Commands

- Start background server: `python -m agent_animation start`
- Stop background server: `python -m agent_animation stop`
- Run foreground server: `python -m agent_animation serve` (`--demo` for simulated data)
- Run tests: `python -m unittest discover -s tests -v`

## Structure

- `agent_animation/client.py`: OpenCode v2 client (`/api/session/active`, `/api/session`), service discovery from `~/.local/state/opencode/service.json`, Basic auth, one-hour recent-activity filter.
- `agent_animation/model.py`: `Agent` model and room assignment rules.
- `agent_animation/server.py`: stdlib `ThreadingHTTPServer`, JSON `/api/state`, static UI.
- `agent_animation/process.py`: background `start`/`stop`, PID/log files in temp directory, port checks.
- `agent_animation/__main__.py`: CLI for `serve`, `start`, and `stop`.
- `agent_animation/static/`: English HTML/CSS/JS UI polling `/api/state`.
- `tests/`: `unittest` suite for all modules.

## Notes

- Standard library only, Python 3.11+; no package manifest or third-party dependencies.
- Non-running sessions disappear from `/api/state` once `time.updated` is older than one hour.
- Keep new files at the repository root unless a project structure is introduced.

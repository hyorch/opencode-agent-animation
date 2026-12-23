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

## Repo status

- Scaffold only: `README.md` (title placeholder), `LICENSE` (MIT), `.gitignore` (standard Python template), and this file. No Python code, package manifest, tests, or tooling exist yet.
- `.gitignore` being Python-oriented does not mean Python tooling is configured.
- Keep new files at the repository root unless a project structure is introduced.

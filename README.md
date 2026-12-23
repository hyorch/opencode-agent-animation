# opencode-agent-animation

Animate the agents and subagents running on an OpenCode server.

## Run the demo

Requires Python 3.11+ and uses only the standard library.

```bash
python -m agent_animation serve
```

Open <http://127.0.0.1:8000>. The demo data alternates every five seconds so agents move between rooms.

## Tests

```bash
python -m unittest discover -s tests -v
```

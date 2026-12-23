from __future__ import annotations

import time

from .model import Agent, AgentStatus

DEMO_PHASE_SECONDS = 5.0


def demo_agents(phase: int) -> list[Agent]:
    active = phase % 2 == 0
    return [
        Agent(
            id="main",
            name="Manager",
            status=AgentStatus.WORKING if active else AgentStatus.IDLE,
            is_main=True,
        ),
        Agent(
            id="builder",
            name="Builder",
            status=AgentStatus.WORKING if active else AgentStatus.IDLE,
        ),
        Agent(
            id="reviewer",
            name="Reviewer",
            status=AgentStatus.IDLE if active else AgentStatus.WORKING,
        ),
        Agent(
            id="tester",
            name="Tester",
            status=AgentStatus.IDLE if active else AgentStatus.WORKING,
        ),
    ]


def current_demo_agents(now: float | None = None) -> list[Agent]:
    current_time = time.monotonic() if now is None else now
    phase = int(current_time // DEMO_PHASE_SECONDS)
    return demo_agents(phase)

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class AgentStatus(str, Enum):
    WORKING = "working"
    IDLE = "idle"


MANAGEMENT_ROOM = "management"
WORK_ROOM = "work"
REST_ROOM = "rest"


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    status: AgentStatus
    is_main: bool = False

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "status": self.status.value,
            "is_main": self.is_main,
            "rooms": list(room_names_for(self)),
        }


def room_names_for(agent: Agent) -> tuple[str, ...]:
    if agent.is_main:
        rooms = [MANAGEMENT_ROOM]
        if agent.status is AgentStatus.IDLE:
            rooms.append(REST_ROOM)
        return tuple(rooms)
    if agent.status is AgentStatus.WORKING:
        return (WORK_ROOM,)
    return (REST_ROOM,)


def build_state_payload(agents: list[Agent]) -> dict[str, object]:
    return {"agents": [agent.to_dict() for agent in agents]}

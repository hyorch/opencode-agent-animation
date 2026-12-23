import unittest

from agent_animation.model import (
    MANAGEMENT_ROOM,
    REST_ROOM,
    WORK_ROOM,
    Agent,
    AgentStatus,
    build_state_payload,
    room_names_for,
)


class RoomAssignmentTests(unittest.TestCase):
    def test_working_main_agent_is_in_management_room(self) -> None:
        agent = Agent(
            id="main",
            name="Manager",
            status=AgentStatus.WORKING,
            is_main=True,
        )
        self.assertEqual(room_names_for(agent), (MANAGEMENT_ROOM,))

    def test_idle_main_agent_is_in_management_and_rest_rooms(self) -> None:
        agent = Agent(
            id="main",
            name="Manager",
            status=AgentStatus.IDLE,
            is_main=True,
        )
        self.assertEqual(room_names_for(agent), (MANAGEMENT_ROOM, REST_ROOM))

    def test_working_subagent_is_in_work_room(self) -> None:
        agent = Agent(id="builder", name="Builder", status=AgentStatus.WORKING)
        self.assertEqual(room_names_for(agent), (WORK_ROOM,))

    def test_idle_subagent_is_in_rest_room(self) -> None:
        agent = Agent(id="builder", name="Builder", status=AgentStatus.IDLE)
        self.assertEqual(room_names_for(agent), (REST_ROOM,))


class SerializationTests(unittest.TestCase):
    def test_agent_to_dict_includes_rooms(self) -> None:
        agent = Agent(
            id="main",
            name="Manager",
            status=AgentStatus.IDLE,
            is_main=True,
        )
        self.assertEqual(
            agent.to_dict(),
            {
                "id": "main",
                "name": "Manager",
                "status": "idle",
                "is_main": True,
                "rooms": ["management", "rest"],
            },
        )

    def test_build_state_payload_serializes_all_agents(self) -> None:
        agents = [
            Agent(id="main", name="Manager", status=AgentStatus.WORKING, is_main=True),
            Agent(id="builder", name="Builder", status=AgentStatus.IDLE),
        ]
        payload = build_state_payload(agents)
        self.assertEqual(
            payload,
            {
                "agents": [
                    {
                        "id": "main",
                        "name": "Manager",
                        "status": "working",
                        "is_main": True,
                        "rooms": ["management"],
                    },
                    {
                        "id": "builder",
                        "name": "Builder",
                        "status": "idle",
                        "is_main": False,
                        "rooms": ["rest"],
                    },
                ]
            },
        )


if __name__ == "__main__":
    unittest.main()

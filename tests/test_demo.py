import unittest
from unittest.mock import patch

from agent_animation.demo import (
    DEMO_PHASE_SECONDS,
    current_demo_agents,
    demo_agents,
)
from agent_animation.model import AgentStatus


class DemoAgentsTests(unittest.TestCase):
    def test_even_phase_has_main_and_builder_working(self) -> None:
        agents = {agent.id: agent for agent in demo_agents(0)}
        self.assertEqual(agents["main"].status, AgentStatus.WORKING)
        self.assertEqual(agents["builder"].status, AgentStatus.WORKING)
        self.assertEqual(agents["reviewer"].status, AgentStatus.IDLE)
        self.assertEqual(agents["tester"].status, AgentStatus.IDLE)
        self.assertTrue(agents["main"].is_main)
        self.assertFalse(agents["builder"].is_main)

    def test_odd_phase_swaps_working_and_idle_agents(self) -> None:
        agents = {agent.id: agent for agent in demo_agents(1)}
        self.assertEqual(agents["main"].status, AgentStatus.IDLE)
        self.assertEqual(agents["builder"].status, AgentStatus.IDLE)
        self.assertEqual(agents["reviewer"].status, AgentStatus.WORKING)
        self.assertEqual(agents["tester"].status, AgentStatus.WORKING)

    def test_demo_phase_repeats_every_two_cycles(self) -> None:
        self.assertEqual(demo_agents(2), demo_agents(0))


class CurrentDemoAgentsTests(unittest.TestCase):
    def test_uses_monotonic_clock_when_now_is_omitted(self) -> None:
        with patch("agent_animation.demo.time.monotonic", return_value=0.0):
            agents = {agent.id: agent for agent in current_demo_agents()}
        self.assertEqual(agents["main"].status, AgentStatus.WORKING)

    def test_switches_phase_after_phase_duration(self) -> None:
        before_boundary = {agent.id: agent for agent in current_demo_agents(DEMO_PHASE_SECONDS - 0.01)}
        at_boundary = {agent.id: agent for agent in current_demo_agents(DEMO_PHASE_SECONDS)}
        self.assertEqual(before_boundary["main"].status, AgentStatus.WORKING)
        self.assertEqual(at_boundary["main"].status, AgentStatus.IDLE)


if __name__ == "__main__":
    unittest.main()

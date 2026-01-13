"""Agent module for Claude Workflows."""

from .runner import (
    AgentResult,
    run_agent,
    run_agents_parallel,
    run_agents_sequential,
)

__all__ = [
    "AgentResult",
    "run_agent",
    "run_agents_parallel",
    "run_agents_sequential",
]

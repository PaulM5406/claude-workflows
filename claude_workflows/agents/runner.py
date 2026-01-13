"""Agent runner using Claude Agent SDK."""

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, query
from claude_agent_sdk.types import (
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
)
from rich.console import Console

from ..config import AGENTS, get_project_root
from ..display import (
    AgentDisplayConfig,
    LiveProgress,
    is_verbose,
    print_agent_complete,
    print_agent_start,
    print_agent_text,
    print_error,
    print_status,
    print_tool_error,
    print_tool_use,
)

console = Console()


@dataclass
class AgentResult:
    """Result from an agent execution."""

    agent_name: str
    success: bool
    output: str
    error: str | None = None


async def run_agent(
    agent_name: str,
    prompt: str,
    cwd: Path | None = None,
    extra_tools: list[str] | None = None,
    verbose: bool = True,
) -> AgentResult:
    """Run a single agent with the given prompt.

    Args:
        agent_name: Name of the agent from config
        prompt: The task prompt for the agent
        cwd: Working directory (defaults to current)
        extra_tools: Additional tools to enable
        verbose: Whether to print progress (uses global verbosity setting)

    Returns:
        AgentResult with the agent's output
    """
    if agent_name not in AGENTS:
        return AgentResult(
            agent_name=agent_name,
            success=False,
            output="",
            error=f"Unknown agent: {agent_name}",
        )

    config = AGENTS[agent_name]
    working_dir = cwd or get_project_root()

    # Build tools list
    tools = list(config.tools)
    if extra_tools:
        tools.extend(extra_tools)

    # Build full prompt with system context
    full_prompt = f"{config.system_prompt}\n\n---\n\nTask:\n{prompt}"

    # Track timing
    start_time = time.time()

    # Display agent start (respects global verbosity)
    if verbose:
        print_agent_start(
            AgentDisplayConfig(
                name=config.name,
                model=config.model,
                tools=tools,
            )
        )

    output_parts: list[str] = []
    error: str | None = None
    last_tool: str = ""

    # Use live progress for concise mode
    progress: LiveProgress | None = None
    if verbose and not is_verbose():
        progress = LiveProgress(config.name)
        progress.__enter__()

    try:
        # Use the Claude Code SDK query function
        async for message in query(
            prompt=full_prompt,
            options=ClaudeAgentOptions(
                allowed_tools=tools,
                cwd=str(working_dir),
                permission_mode=config.permission_mode,
                model=config.model,
            ),
        ):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        output_parts.append(block.text)
                        if verbose:
                            print_agent_text(block.text)
                    elif isinstance(block, ToolUseBlock):
                        last_tool = block.name
                        if verbose:
                            print_tool_use(block.name, block.input)
                        if progress:
                            progress.update(status=f"→ {block.name}")
                    elif isinstance(block, ToolResultBlock):
                        # Tool results can appear in AssistantMessage
                        if block.is_error and verbose:
                            print_tool_error(last_tool, str(block.content))
            elif isinstance(message, ResultMessage):
                # Final result message - contains session summary
                if message.is_error and verbose:
                    print_error("Session error")
                if message.result:
                    output_parts.append(message.result)

        duration = time.time() - start_time

        if progress:
            progress.__exit__(None, None, None)

        if verbose:
            print_agent_complete(agent_name, success=True, duration=duration)

        return AgentResult(
            agent_name=agent_name,
            success=True,
            output="\n".join(output_parts),
        )

    except RuntimeError as e:
        error_str = str(e).lower()
        duration = time.time() - start_time

        if progress:
            progress.__exit__(None, None, None)

        # Handle known non-fatal errors that occur during cleanup
        if "cancel scope" in error_str or "message reader" in error_str:
            # Query may have completed but cleanup had issues
            if output_parts:
                if verbose:
                    print_status("Agent completed with cleanup warning", "info")
                    print_agent_complete(agent_name, success=True, duration=duration)
                return AgentResult(
                    agent_name=agent_name,
                    success=True,
                    output="\n".join(output_parts),
                )
        error = str(e)
        if verbose:
            print_error(f"Agent error: {error}")
            print_agent_complete(agent_name, success=False, duration=duration)
        return AgentResult(
            agent_name=agent_name,
            success=False,
            output="\n".join(output_parts),
            error=error,
        )
    except Exception as e:
        error_str = str(e).lower()
        duration = time.time() - start_time

        if progress:
            progress.__exit__(None, None, None)

        # Handle subprocess errors that don't prevent completion
        if ("exit code" in error_str or "command failed" in error_str) and output_parts:
            if verbose:
                print_status("Agent completed with subprocess warning", "info")
                print_agent_complete(agent_name, success=True, duration=duration)
            return AgentResult(
                agent_name=agent_name,
                success=True,
                output="\n".join(output_parts),
            )

        error = str(e)
        if verbose:
            print_error(f"Agent error: {error}")
            print_agent_complete(agent_name, success=False, duration=duration)

        return AgentResult(
            agent_name=agent_name,
            success=False,
            output="\n".join(output_parts),
            error=error,
        )


async def run_agents_sequential(
    agents_and_prompts: list[tuple[str, str]],
    cwd: Path | None = None,
    stop_on_failure: bool = True,
    verbose: bool = True,
) -> list[AgentResult]:
    """Run multiple agents sequentially, passing context between them.

    Args:
        agents_and_prompts: List of (agent_name, prompt) tuples
        cwd: Working directory
        stop_on_failure: Whether to stop if an agent fails
        verbose: Whether to print progress (uses global verbosity)

    Returns:
        List of AgentResults
    """
    results: list[AgentResult] = []
    accumulated_context = ""

    for agent_name, base_prompt in agents_and_prompts:
        # Include previous agent outputs in context
        if accumulated_context:
            prompt = (
                f"Previous agent outputs:\n{accumulated_context}\n\n"
                f"---\n\nYour task:\n{base_prompt}"
            )
        else:
            prompt = base_prompt

        result = await run_agent(
            agent_name=agent_name,
            prompt=prompt,
            cwd=cwd,
            verbose=verbose,
        )
        results.append(result)

        if result.success:
            accumulated_context += f"\n\n## {agent_name} output:\n{result.output}"
        elif stop_on_failure:
            if verbose:
                print_error(f"Stopping: {agent_name} failed")
            break

    return results


async def run_agents_parallel(
    agents_and_prompts: list[tuple[str, str]],
    cwd: Path | None = None,
    verbose: bool = True,
) -> list[AgentResult]:
    """Run multiple agents in parallel.

    Args:
        agents_and_prompts: List of (agent_name, prompt) tuples
        cwd: Working directory
        verbose: Whether to print progress (uses global verbosity)

    Returns:
        List of AgentResults
    """
    if verbose and is_verbose():
        agent_names = [name for name, _ in agents_and_prompts]
        print_status(f"Running in parallel: {', '.join(agent_names)}", "running")

    tasks = [
        run_agent(
            agent_name=agent_name,
            prompt=prompt,
            cwd=cwd,
            verbose=verbose,
        )
        for agent_name, prompt in agents_and_prompts
    ]

    return await asyncio.gather(*tasks)

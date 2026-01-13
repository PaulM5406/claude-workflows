"""Sentry integration tools for workflow orchestration."""

import json
from dataclasses import dataclass

from claude_agent_sdk import ClaudeAgentOptions, query
from claude_agent_sdk.types import (
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolResultBlock,
)
from rich.console import Console

from ..config import MCP_SERVERS

console = Console()


@dataclass
class SentryIssue:
    """Represents a Sentry issue."""

    id: str
    title: str
    url: str
    culprit: str
    count: int
    user_count: int
    first_seen: str
    last_seen: str
    status: str


@dataclass
class SentryAnalysis:
    """AI analysis of a Sentry issue."""

    root_cause: str
    affected_code: list[dict]  # [{"file": str, "line": int, "function": str}]
    suggested_fix: str
    stack_trace_summary: str


async def _run_sentry_query(prompt: str) -> tuple[str, list[dict]]:
    """Run a query using Claude with Sentry MCP tools.

    Returns:
        Tuple of (text_output, tool_results)
    """
    output_parts: list[str] = []
    tool_results: list[dict] = []

    try:
        async for message in query(
            prompt=prompt,
            options=ClaudeAgentOptions(
                allowed_tools=[
                    "mcp__sentry__get_issue_details",
                    "mcp__sentry__search_issues",
                    "mcp__sentry__analyze_issue_with_seer",
                ],
                permission_mode="default",
                mcp_servers={"sentry": MCP_SERVERS["sentry"]},
            ),
        ):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        output_parts.append(block.text)
                    elif isinstance(block, ToolResultBlock):
                        # Capture tool results - this is where the actual data is
                        try:
                            if isinstance(block.content, str):
                                result_data = json.loads(block.content)
                                tool_results.append(result_data)
                        except (json.JSONDecodeError, TypeError):
                            pass
            elif isinstance(message, ResultMessage):
                if message.result:
                    output_parts.append(message.result)
    except RuntimeError as e:
        # Handle anyio cancel scope errors during cleanup
        if "cancel scope" not in str(e).lower():
            raise

    return "\n".join(output_parts), tool_results


async def get_issue_details(issue_url_or_id: str) -> SentryIssue | None:
    """Get Sentry issue details.

    Args:
        issue_url_or_id: Sentry issue URL or ID

    Returns:
        SentryIssue or None
    """
    prompt = f"""Get Sentry issue details for: {issue_url_or_id}

Use mcp__sentry__get_issue_details to fetch the issue."""

    text_result, tool_results = await _run_sentry_query(prompt)

    # Try to extract from tool results first
    for result in tool_results:
        if isinstance(result, dict):
            issue_id = result.get("id", "")
            title = result.get("title", "")
            url = result.get("permalink", "") or result.get("url", "")
            culprit = result.get("culprit", "")
            count = result.get("count", 0)
            user_count = result.get("userCount", 0)
            first_seen = result.get("firstSeen", "")
            last_seen = result.get("lastSeen", "")
            status = result.get("status", "")

            if issue_id and title:
                console.print(f"[green]✓ Sentry issue loaded: {title[:50]}...[/green]")
                return SentryIssue(
                    id=str(issue_id),
                    title=title,
                    url=url,
                    culprit=culprit,
                    count=int(count) if count else 0,
                    user_count=int(user_count) if user_count else 0,
                    first_seen=first_seen,
                    last_seen=last_seen,
                    status=status,
                )

    # Fallback: Parse text result
    lines = text_result.split("\n")
    data: dict = {}

    for line in lines:
        for key in [
            "SENTRY_ID",
            "SENTRY_TITLE",
            "SENTRY_URL",
            "SENTRY_CULPRIT",
            "SENTRY_COUNT",
            "SENTRY_USER_COUNT",
            "SENTRY_FIRST_SEEN",
            "SENTRY_LAST_SEEN",
            "SENTRY_STATUS",
        ]:
            if f"{key}:" in line:
                data[key] = line.split(":", 1)[1].strip()

    if not data.get("SENTRY_ID"):
        console.print(
            f"[yellow]Could not find Sentry issue: {issue_url_or_id}[/yellow]"
        )
        return None

    return SentryIssue(
        id=data.get("SENTRY_ID", ""),
        title=data.get("SENTRY_TITLE", ""),
        url=data.get("SENTRY_URL", ""),
        culprit=data.get("SENTRY_CULPRIT", ""),
        count=int(data.get("SENTRY_COUNT", "0") or "0"),
        user_count=int(data.get("SENTRY_USER_COUNT", "0") or "0"),
        first_seen=data.get("SENTRY_FIRST_SEEN", ""),
        last_seen=data.get("SENTRY_LAST_SEEN", ""),
        status=data.get("SENTRY_STATUS", ""),
    )


async def analyze_with_seer(issue_url_or_id: str) -> SentryAnalysis:
    """Get AI root cause analysis from Sentry Seer.

    Args:
        issue_url_or_id: Sentry issue URL or ID

    Returns:
        SentryAnalysis with root cause and fix suggestions
    """
    prompt = f"""Analyze Sentry issue {issue_url_or_id} using Seer AI.

Use mcp__sentry__analyze_issue_with_seer to get AI analysis."""

    text_result, tool_results = await _run_sentry_query(prompt)

    # Try to extract from tool results first
    for result in tool_results:
        if isinstance(result, dict):
            # Seer analysis typically has rootCause, fixSuggestion, etc.
            root_cause = result.get("rootCause", "") or result.get("root_cause", "")
            suggested_fix = result.get("fixSuggestion", "") or result.get(
                "suggested_fix", ""
            )
            stack_summary = result.get("stackTraceSummary", "") or result.get(
                "summary", ""
            )

            # Extract affected code from analysis
            affected_code: list[dict] = []
            code_locations = result.get("codeLocations", []) or result.get(
                "affectedCode", []
            )
            for loc in code_locations[:2]:  # Max 2
                if isinstance(loc, dict):
                    affected_code.append(
                        {
                            "file": loc.get("file", "") or loc.get("filename", ""),
                            "line": int(loc.get("line", 0) or loc.get("lineNumber", 0)),
                            "function": loc.get("function", "")
                            or loc.get("functionName", ""),
                        }
                    )

            if root_cause:
                console.print("[green]✓ Seer analysis complete[/green]")
                return SentryAnalysis(
                    root_cause=root_cause,
                    affected_code=affected_code,
                    suggested_fix=suggested_fix,
                    stack_trace_summary=stack_summary,
                )

    # Fallback: Parse text result
    lines = text_result.split("\n")
    data: dict = {}

    for line in lines:
        for key in [
            "ROOT_CAUSE",
            "AFFECTED_FILE_1",
            "AFFECTED_LINE_1",
            "AFFECTED_FUNCTION_1",
            "AFFECTED_FILE_2",
            "AFFECTED_LINE_2",
            "AFFECTED_FUNCTION_2",
            "SUGGESTED_FIX",
            "STACK_TRACE_SUMMARY",
        ]:
            if f"{key}:" in line:
                data[key] = line.split(":", 1)[1].strip()

    affected_code = []
    for i in range(1, 3):
        file_key = f"AFFECTED_FILE_{i}"
        if data.get(file_key) and data.get(file_key) != "NONE":
            affected_code.append(
                {
                    "file": data.get(file_key, ""),
                    "line": int(data.get(f"AFFECTED_LINE_{i}", "0") or "0"),
                    "function": data.get(f"AFFECTED_FUNCTION_{i}", ""),
                }
            )

    return SentryAnalysis(
        root_cause=data.get("ROOT_CAUSE", "Unknown"),
        affected_code=affected_code,
        suggested_fix=data.get("SUGGESTED_FIX", ""),
        stack_trace_summary=data.get("STACK_TRACE_SUMMARY", ""),
    )


def extract_sentry_url(text: str) -> str | None:
    """Extract Sentry URL from text.

    Args:
        text: Text that may contain a Sentry URL

    Returns:
        Sentry URL or None
    """
    import re

    patterns = [
        r"https://ouihelp\.sentry\.io/issues/\d+",
        r"https://sentry\.io/organizations/ouihelp/issues/\d+",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(0)

    return None

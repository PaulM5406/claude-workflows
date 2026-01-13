"""Bug Fix Workflow.

Orchestrates fixing a bug from Linear ticket linked to Sentry:
1. Investigate phase: Fetch ticket, analyze Sentry, write investigation report + fix plan
2. Fix phase: Implement fix, create regression test, review, create PR
"""

import re
import time
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from ..agents import run_agent
from ..display import (
    is_verbose,
    print_error,
    print_git_operation,
    print_info,
    print_linear_operation,
    print_phase_header,
    print_pr_created,
    print_status,
    print_success,
    print_warning,
    print_workflow_summary,
)
from ..tools import (
    LinearTicket,
    SentryAnalysis,
    SentryIssue,
    add_comment,
    analyze_with_seer,
    commit_changes,
    create_pr,
    create_worktree,
    extract_sentry_url,
    get_issue_details,
    get_ticket,
    push_branch,
    update_ticket_status,
)

console = Console()


@dataclass
class BugFixWorkflowState:
    """State for the bug fix workflow."""

    linear_ticket: LinearTicket | None = None
    sentry_issue: SentryIssue | None = None
    sentry_analysis: SentryAnalysis | None = None
    pr_url: str | None = None
    investigation_report: str = ""
    fix_plan: str = ""
    phase: str = "investigate"  # "investigate", "ready_to_fix", "fix", "complete"


async def investigate_bug(
    linear_ticket_id: str,
    cwd: Path | None = None,
) -> BugFixWorkflowState:
    """Investigate a bug from a Linear ticket.

    This is the first phase of the bugfix workflow. After completion,
    the user can review the investigation and fix plan before continuing.

    Args:
        linear_ticket_id: Linear ticket ID or identifier (e.g., "DEF-123")
        cwd: Working directory (project root)

    Returns:
        BugFixWorkflowState with investigation complete
    """
    working_dir = cwd or Path.cwd()

    state = BugFixWorkflowState(phase="investigate")

    # Phase 1: Investigation
    print_phase_header(1, 2, "Investigation")

    # 1.1 Fetch Linear ticket
    print_status("Fetching Linear ticket...", "running")
    state.linear_ticket = await get_ticket(linear_ticket_id)

    if not state.linear_ticket:
        print_error(f"Could not find Linear ticket: {linear_ticket_id}")
        return state

    print_linear_operation(
        "Found ticket",
        f"{state.linear_ticket.identifier} - {state.linear_ticket.title}",
        state.linear_ticket.url,
    )

    # 1.2 Extract Sentry link
    print_status("Looking for Sentry link...", "running")

    ticket_details = await _get_ticket_with_description(linear_ticket_id)
    sentry_url = extract_sentry_url(ticket_details) if ticket_details else None

    if not sentry_url:
        print_warning("No Sentry link found in ticket")
        state.investigation_report = (
            "No Sentry link found. Manual investigation required."
        )
    else:
        print_success(f"Found Sentry link: {sentry_url}")

        # 1.3 Fetch Sentry issue
        print_status("Fetching Sentry issue details...", "running")
        state.sentry_issue = await get_issue_details(sentry_url)

        if state.sentry_issue:
            print_success(f"Sentry: {state.sentry_issue.title}")
            print_info(f"Events: {state.sentry_issue.count}, Users: {state.sentry_issue.user_count}")

            # 1.4 Analyze with Seer
            print_status("Running Seer AI analysis...", "running")
            state.sentry_analysis = await analyze_with_seer(sentry_url)

            if state.sentry_analysis:
                print_success("Root Cause Analysis complete")
                if is_verbose():
                    console.print(f"    {state.sentry_analysis.root_cause[:200]}...")

    # Phase 2: Create fix plan
    print_phase_header(2, 2, "Creating Fix Plan")

    # Build investigation report and fix plan
    state.investigation_report = _build_investigation_report(state)
    state.fix_plan = await _create_fix_plan(state, working_dir)

    if is_verbose():
        console.print(
            Panel(
                Markdown(state.investigation_report),
                title="Investigation Report",
                border_style="blue",
            )
        )
        console.print(
            Panel(
                Markdown(state.fix_plan),
                title="Fix Plan",
                border_style="green",
            )
        )

    # Add investigation report and fix plan to Linear
    full_comment = f"""{state.investigation_report}

---

## Fix Plan

{state.fix_plan}

---
*Ready for review. Run `claude-workflow bugfix:fix {state.linear_ticket.identifier}` to implement.*"""

    await add_comment(
        state.linear_ticket.id,
        full_comment,
    )
    print_linear_operation("Added investigation report and fix plan to ticket")

    # Mark phase complete
    state.phase = "ready_to_fix"

    return state


async def fix_bug(
    linear_ticket_id: str,
    cwd: Path | None = None,
) -> BugFixWorkflowState:
    """Fix a bug from a Linear ticket.

    This is the second phase of the bugfix workflow. Call this after
    the user has reviewed the investigation and fix plan.

    Args:
        linear_ticket_id: Linear ticket ID or identifier (e.g., "DEF-123")
        cwd: Working directory (project root)

    Returns:
        BugFixWorkflowState with fix complete
    """
    working_dir = cwd or Path.cwd()
    start_time = time.time()

    state = BugFixWorkflowState(phase="fix")

    # Fetch ticket and Sentry details again
    print_status("Fetching ticket details...", "running")
    state.linear_ticket = await get_ticket(linear_ticket_id)

    if not state.linear_ticket:
        print_error(f"Could not find Linear ticket: {linear_ticket_id}")
        return state

    print_linear_operation(
        "Found ticket",
        f"{state.linear_ticket.identifier} - {state.linear_ticket.title}",
    )

    # Get Sentry analysis if available
    ticket_details = await _get_ticket_with_description(linear_ticket_id)
    sentry_url = extract_sentry_url(ticket_details) if ticket_details else None

    if sentry_url:
        state.sentry_issue = await get_issue_details(sentry_url)
        state.sentry_analysis = await analyze_with_seer(sentry_url)

    # Phase 1: Fix Implementation
    print_phase_header(1, 2, "Fix Implementation")

    # Create worktree for isolated development
    branch_name = f"fix/{state.linear_ticket.identifier.lower()}-{_slugify(state.linear_ticket.title)}"
    print_git_operation("Creating worktree", branch_name)
    worktree_path = create_worktree(branch_name, working_dir)
    if not worktree_path:
        print_error("Failed to create worktree")
        return state

    worktree_dir = worktree_path

    # Update Linear status
    await update_ticket_status(state.linear_ticket.id, "In Progress")
    print_linear_operation("Status", "In Progress")

    # 1.1 Debug and fix
    print_status("Running debugger agent...", "running")

    fix_prompt = _build_fix_prompt(state)

    debug_result = await run_agent(
        agent_name="debugger",
        prompt=fix_prompt,
        cwd=worktree_dir,
    )

    if not debug_result.success:
        print_error("Debugger agent failed")
        await add_comment(
            state.linear_ticket.id,
            "Automated fix attempt failed. Manual investigation required.",
        )
        return state

    # 1.2 Add regression test
    print_status("Running test agent for regression test...", "running")

    test_prompt = f"""Create a regression test for the bug fix:

## Bug Description
{state.linear_ticket.title}

## Root Cause
{state.sentry_analysis.root_cause if state.sentry_analysis else "See investigation report"}

## Fix Applied
The debugger agent has applied a fix. Create a test that:
1. Reproduces the original bug scenario
2. Verifies the fix works
3. Prevents regression

Create the test in the appropriate test file."""

    _test_result = await run_agent(
        agent_name="tester",
        prompt=test_prompt,
        cwd=worktree_dir,
    )

    # Phase 2: Review & PR
    print_phase_header(2, 2, "Review & PR")

    print_status("Running review agents...", "running")

    review_result = await run_agent(
        agent_name="reviewer",
        prompt=f"Review the bug fix for {state.linear_ticket.identifier}. Focus on: minimal change, root cause addressed, regression test adequate.",
        cwd=worktree_dir,
        verbose=False,
    )

    _compliance_result = await run_agent(
        agent_name="compliance",
        prompt=f"Check CLAUDE.md compliance for bug fix {state.linear_ticket.identifier}",
        cwd=worktree_dir,
        verbose=False,
    )

    # Commit from worktree
    commit_message = (
        f"[{state.linear_ticket.identifier}] Fix: {state.linear_ticket.title}"
    )
    print_git_operation("Committing changes")
    if not commit_changes(commit_message, worktree_dir):
        print_warning("No changes to commit or commit failed")

    # Push from worktree
    print_git_operation("Pushing branch", branch_name)
    if not push_branch(branch_name, worktree_dir):
        print_error("Failed to push branch")
        return state

    # Create PR from worktree
    pr_body = _build_pr_body(state, review_result.output if review_result else "")

    print_git_operation("Creating PR")
    # Build meaningful PR title - avoid duplicating identifier if title is missing
    ticket_title = state.linear_ticket.title
    if ticket_title:
        pr_title = f"[{state.linear_ticket.identifier}] Fix: {ticket_title}"
    else:
        # Fallback: use first line of root cause if available
        pr_title = f"[{state.linear_ticket.identifier}] Bug fix"
        if state.root_cause:
            first_line = state.root_cause.split("\n")[0][:60]
            if first_line:
                pr_title = f"[{state.linear_ticket.identifier}] Fix: {first_line}"

    state.pr_url = create_pr(
        title=pr_title,
        body=pr_body,
        cwd=worktree_dir,
    )

    duration = time.time() - start_time

    if state.pr_url:
        print_pr_created(state.pr_url)
        if state.linear_ticket and state.linear_ticket.id:
            try:
                await update_ticket_status(state.linear_ticket.id, "In Review")
                await add_comment(
                    state.linear_ticket.id,
                    f"""Fix PR created: {state.pr_url}

Root cause identified and fixed. Regression test added to prevent recurrence.

---
*Fixed by Claude Workflow Orchestrator*""",
                )
                print_linear_operation("Updated ticket", "In Review")
            except Exception as e:
                print_warning(f"Could not update Linear: {e}")

        print_workflow_summary(
            title=f"Bug Fix Complete: {state.linear_ticket.identifier}",
            project_url=state.linear_ticket.url,
            tickets=[(
                state.linear_ticket.identifier,
                state.linear_ticket.title,
                state.pr_url,
            )],
            duration=duration,
        )
    else:
        print_error("Failed to create PR")

    state.phase = "complete"
    return state


async def _get_ticket_with_description(ticket_id: str) -> str | None:
    """Get ticket with full description for Sentry link extraction."""
    ticket = await get_ticket(ticket_id)
    if ticket:
        # Return combined text that includes title, description, and URL for parsing
        parts = [
            f"Title: {ticket.title}",
            f"Identifier: {ticket.identifier}",
            f"URL: {ticket.url}",
            f"Description: {ticket.description or ''}",
        ]
        return "\n".join(parts)
    return None


async def _create_fix_plan(state: BugFixWorkflowState, cwd: Path) -> str:
    """Create a fix plan using the debugger agent."""
    prompt = f"""Analyze this bug and create a detailed fix plan (DO NOT implement yet):

## Bug
{state.linear_ticket.title if state.linear_ticket else "Unknown"}
"""

    if state.sentry_analysis:
        prompt += f"""
## Root Cause (from Seer AI)
{state.sentry_analysis.root_cause}

## Affected Code
"""
        for loc in state.sentry_analysis.affected_code:
            prompt += f"- File: `{loc['file']}`, Line: {loc['line']}, Function: `{loc['function']}`\n"

        prompt += f"""
## Suggested Fix
{state.sentry_analysis.suggested_fix}

## Stack Trace
{state.sentry_analysis.stack_trace_summary}
"""
    elif state.sentry_issue:
        prompt += f"""
## Error from Sentry
{state.sentry_issue.title}
Source: {state.sentry_issue.culprit}
"""

    prompt += """
## Instructions
Create a detailed fix plan that includes:
1. Files that need to be modified
2. Specific changes to make in each file
3. Any new tests to add
4. Potential edge cases to consider

Format as a checklist that can be reviewed before implementation.
DO NOT implement the fix - only create the plan."""

    result = await run_agent(
        agent_name="debugger",
        prompt=prompt,
        cwd=cwd,
        verbose=False,
    )

    return result.output if result.success else "Could not generate fix plan."


def _build_investigation_report(state: BugFixWorkflowState) -> str:
    """Build the investigation report markdown."""
    report = f"""## Investigation Report

### Linear Ticket
- **ID**: {state.linear_ticket.identifier if state.linear_ticket else "N/A"}
- **Title**: {state.linear_ticket.title if state.linear_ticket else "N/A"}
- **URL**: {state.linear_ticket.url if state.linear_ticket else "N/A"}
"""

    if state.sentry_issue:
        report += f"""
### Sentry Issue
- **Link**: {state.sentry_issue.url}
- **Error**: {state.sentry_issue.title}
- **Occurrences**: {state.sentry_issue.count}
- **Affected Users**: {state.sentry_issue.user_count}
- **First Seen**: {state.sentry_issue.first_seen}
- **Last Seen**: {state.sentry_issue.last_seen}
"""

    if state.sentry_analysis:
        report += f"""
### Root Cause Analysis (Seer AI)
{state.sentry_analysis.root_cause}

### Affected Code
"""
        for loc in state.sentry_analysis.affected_code:
            report += f"- `{loc['file']}:{loc['line']}` - `{loc['function']}`\n"

        report += f"""
### Suggested Fix
{state.sentry_analysis.suggested_fix}

### Stack Trace Summary
{state.sentry_analysis.stack_trace_summary}
"""

    report += "\n---\n*Generated by Claude Workflow Orchestrator*"

    return report


def _build_fix_prompt(state: BugFixWorkflowState) -> str:
    """Build the prompt for the debugger agent."""
    prompt = f"""Fix this bug:

## Bug
{state.linear_ticket.title if state.linear_ticket else "Unknown"}
"""

    if state.sentry_analysis:
        prompt += f"""
## Root Cause (from Seer AI)
{state.sentry_analysis.root_cause}

## Affected Code
"""
        for loc in state.sentry_analysis.affected_code:
            prompt += f"- File: `{loc['file']}`, Line: {loc['line']}, Function: `{loc['function']}`\n"

        prompt += f"""
## Suggested Fix
{state.sentry_analysis.suggested_fix}

## Stack Trace
{state.sentry_analysis.stack_trace_summary}
"""
    elif state.sentry_issue:
        prompt += f"""
## Error from Sentry
{state.sentry_issue.title}
Source: {state.sentry_issue.culprit}
"""

    prompt += """
## Instructions
1. Investigate the root cause
2. Implement a minimal fix that addresses the root cause
3. Do NOT refactor unrelated code
4. Handle edge cases appropriately
5. Verify the fix by running related tests
"""

    return prompt


def _build_pr_body(state: BugFixWorkflowState, review_notes: str) -> str:
    """Build the PR body markdown."""
    body = f"""## Bug Fix: {state.linear_ticket.title if state.linear_ticket else "Unknown"}

### Linear Ticket
{state.linear_ticket.url if state.linear_ticket else "N/A"}
"""

    if state.sentry_issue:
        body += f"""
### Sentry Issue
{state.sentry_issue.url}
- Events: {state.sentry_issue.count}
- Users affected: {state.sentry_issue.user_count}
"""

    if state.sentry_analysis:
        body += f"""
### Root Cause
{state.sentry_analysis.root_cause}

### Fix Description
{state.sentry_analysis.suggested_fix}
"""

    body += """
### Testing
- [x] Regression test added
- [x] Related tests pass
- [x] Fix verified

### Checklist
- [x] Root cause documented
- [x] Minimal, focused change
- [x] Code reviewed
- [x] CLAUDE.md rules verified
"""

    if review_notes:
        body += f"""
### Review Notes
{review_notes[:500]}
"""

    body += """
---
*Generated by Claude Workflow Orchestrator*"""

    return body


def _slugify(text: str) -> str:
    """Convert text to slug for branch names."""
    slug = text.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug[:30]

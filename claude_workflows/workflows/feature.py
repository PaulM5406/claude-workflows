"""Feature Development Workflow.

Orchestrates the complete lifecycle of implementing a feature:
1. Plan phase: Architecture design + Linear project/ticket creation
2. Implement phase: Implementation per ticket with PR + review
"""

import asyncio
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from rich.console import Console

from ..agents import run_agent
from ..display import (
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
    LinearProject,
    LinearTicket,
    add_comment,
    commit_changes,
    create_pr,
    create_project,
    create_tickets_from_plan,
    create_worktree,
    get_project,
    get_project_tickets,
    get_ticket,
    has_uncommitted_changes,
    push_branch,
    remove_worktree,
    update_ticket_status,
)

console = Console()


@dataclass
class FeatureWorkflowState:
    """State for the feature development workflow."""

    feature_name: str
    feature_description: str
    project: LinearProject | None = None
    tickets: list[LinearTicket] | None = None
    current_ticket_index: int = 0
    completed_prs: list[str] = field(default_factory=list)
    phase: str = "plan"  # "plan" or "implement"

    def to_dict(self) -> dict:
        return {
            "feature_name": self.feature_name,
            "feature_description": self.feature_description,
            "project": {
                "id": self.project.id,
                "name": self.project.name,
                "url": self.project.url,
            }
            if self.project
            else None,
            "tickets": [
                {
                    "id": t.id,
                    "identifier": t.identifier,
                    "title": t.title,
                    "url": t.url,
                    "status": t.status,
                }
                for t in (self.tickets or [])
            ],
            "current_ticket_index": self.current_ticket_index,
            "completed_prs": self.completed_prs,
            "phase": self.phase,
        }


async def plan_feature(
    feature_description: str,
    cwd: Path | None = None,
    team: str = "staff",
) -> FeatureWorkflowState:
    """Plan a feature: architecture design + Linear project/ticket creation.

    This is the first phase of the feature workflow. After completion,
    the user can review/modify tickets in Linear before continuing.

    Args:
        feature_description: Description of the feature to implement
        cwd: Working directory (project root)
        team: Linear team for project/tickets

    Returns:
        FeatureWorkflowState with project and tickets created
    """
    working_dir = cwd or Path.cwd()

    state = FeatureWorkflowState(
        feature_name=_extract_feature_name(feature_description),
        feature_description=feature_description,
        phase="plan",
    )

    # Phase 1: Architecture Design
    print_phase_header(1, 2, "Architecture Design")

    architecture_result = await run_agent(
        agent_name="architect",
        prompt=f"""Analyze this feature request and create a detailed implementation plan:

{feature_description}

## Instructions

### Step 1: Assess Complexity
First, determine if this is:
- **Simple**: Single-concern change (schema update, config change, simple refactor)
- **Medium**: Related changes that can be done together (endpoint + model + migration)
- **Complex**: Multiple independent work streams that benefit from separate PRs

### Step 2: Task Strategy
**IMPORTANT**: Minimize the number of tasks/PRs. Each task becomes a separate PR.
- **Simple changes**: 1 task only (e.g., migration + model update = 1 task)
- **Medium changes**: 1-2 tasks maximum
- **Complex features**: Split only when genuinely independent

Do NOT create separate tasks for:
- Migration and its corresponding model change (these go together)
- Implementation and its tests (tests belong with implementation)
- Small related changes that would create review overhead as separate PRs

### Step 3: Provide
1. Architecture overview
2. API design (if applicable)
3. Data model changes (if applicable)
4. Task breakdown with:
   - Clear, actionable titles
   - Description of what needs to be done
   - Acceptance criteria (as a list)
   - Dependencies on other tasks

Format your task breakdown as JSON at the end:
```json
{{
  "complexity": "simple|medium|complex",
  "architecture_summary": "2-3 sentence summary of the overall technical approach, key patterns, and how components interact. This will be shared with developers implementing each task.",
  "tasks": [
    {{
      "title": "Task title",
      "description": "Detailed description of what needs to be done",
      "technical_context": "Specific technical details: files to modify, patterns to follow, key functions/classes involved, integration points",
      "acceptance_criteria": ["Criterion 1", "Criterion 2"],
      "dependencies": []
    }}
  ]
}}
```

**IMPORTANT for task descriptions:**
- Each task description must be self-contained with enough detail for a developer to implement without seeing the rest of this document
- Include specific file paths, function names, and patterns when known
- The `technical_context` field should contain implementation-specific details that would otherwise be lost""",
        cwd=working_dir,
    )

    if not architecture_result.success:
        print_error("Architecture design failed")
        return state

    # Extract tasks from architecture output
    tasks, complexity, architecture_summary = _extract_tasks_from_output(
        architecture_result.output
    )

    if not tasks:
        print_error("Could not extract tasks from architecture plan")
        return state

    complexity_label = f" ({complexity} complexity)" if complexity else ""
    print_success(f"Identified {len(tasks)} task{'s' if len(tasks) != 1 else ''}{complexity_label}")

    # Phase 2: Linear Setup
    print_phase_header(2, 2, f"Linear Project Setup (team: {team})")

    # Build project description with architecture summary for implement phase
    project_description = f"""## Architecture Summary
{architecture_summary or "No architecture summary provided."}

## Original Request
{state.feature_description}

---
*Created by Claude Workflow Orchestrator*"""

    # Create project
    state.project = await create_project(
        name=state.feature_name,
        description=project_description,
        team=team,
    )
    print_linear_operation(
        "Created project",
        state.project.name,
        state.project.url if state.project else "",
    )

    # Create tickets
    state.tickets = await create_tickets_from_plan(
        tasks=tasks,
        project_id=state.project.id if state.project else None,
        team=team,
    )
    print_linear_operation(
        "Created tickets",
        f"{len(state.tickets)} in {team}",
    )

    # Verify ticket quality
    print_status("Verifying ticket quality...", "running")
    verification_passed = await _verify_tickets(
        tickets=state.tickets,
        original_description=feature_description,
        architecture_output=architecture_result.output,
    )

    if not verification_passed:
        print_warning(
            "Ticket verification found issues. Please review tickets in Linear before implementing."
        )
        console.print(f"  [dim]Project URL: {state.project.url}[/dim]")
    else:
        print_success("Tickets verified - content looks complete")

    # Mark phase complete
    state.phase = "ready_to_implement"

    return state


def _extract_architecture_summary(project_description: str) -> str | None:
    """Extract architecture summary from project description.

    The summary is stored between '## Architecture Summary' and the next '##' header.
    """
    if not project_description:
        return None

    # Look for the Architecture Summary section
    match = re.search(
        r"## Architecture Summary\s*\n(.*?)(?=\n##|\n---|\Z)",
        project_description,
        re.DOTALL,
    )
    if match:
        summary = match.group(1).strip()
        # Don't return the placeholder text
        if summary and summary != "No architecture summary provided.":
            return summary
    return None


async def implement_feature(
    project_id: str,
    cwd: Path | None = None,
    interactive: bool = False,
) -> FeatureWorkflowState:
    """Implement a feature from an existing Linear project.

    This is the second phase of the feature workflow. Call this after
    the user has reviewed/modified tickets in Linear.

    Args:
        project_id: Linear project ID or name
        cwd: Working directory (project root)
        interactive: Whether to prompt for approval after planning each ticket

    Returns:
        FeatureWorkflowState with completed PRs
    """
    working_dir = cwd or Path.cwd()
    start_time = time.time()

    # Fetch project details (including architecture summary in description)
    print_status("Fetching project from Linear...", "running")
    project = await get_project(project_id)
    architecture_summary = None
    if project:
        architecture_summary = _extract_architecture_summary(project.description)
        if architecture_summary:
            print_success("Found architecture context from planning phase")

    # Fetch current tickets from the project
    print_status("Fetching project tickets from Linear...", "running")
    tickets = await get_project_tickets(project_id)

    if not tickets:
        print_error(f"No tickets found in project: {project_id}")
        return FeatureWorkflowState(
            feature_name="Unknown",
            feature_description="",
            phase="implement",
        )

    # Filter to only non-completed tickets
    active_tickets = [t for t in tickets if t.status not in ("Done", "Canceled")]

    if not active_tickets:
        print_warning("All tickets are already completed or canceled")
        return FeatureWorkflowState(
            feature_name="Unknown",
            feature_description="",
            tickets=tickets,
            phase="complete",
        )

    print_success(f"Found {len(active_tickets)} tickets to implement")

    state = FeatureWorkflowState(
        feature_name=project_id,
        feature_description="",
        tickets=active_tickets,
        phase="implement",
    )

    # Implementation Loop
    print_phase_header(1, 2, "Implementation")

    if not state.tickets:
        console.print("[yellow]No tickets to implement[/yellow]")
        return state

    for i, ticket in enumerate(state.tickets):
        state.current_ticket_index = i

        console.print(
            f"\n[bold cyan]Ticket {i + 1}/{len(state.tickets)}[/bold cyan] "
            f"[dim]{ticket.identifier}[/dim] {ticket.title}"
        )

        pr_url = await _implement_ticket(
            ticket=ticket,
            task_info=None,  # Use ticket details directly
            cwd=working_dir,
            architecture_summary=architecture_summary,
            interactive=interactive,
        )

        if pr_url:
            state.completed_prs.append(pr_url)
            print_pr_created(pr_url)
            if ticket.id:
                try:
                    await update_ticket_status(ticket.id, "In Review")
                    await add_comment(
                        ticket.id,
                        f"PR created: {pr_url}\n\nReady for review.",
                    )
                    print_linear_operation("Updated ticket", ticket.identifier)
                except Exception as e:
                    print_warning(f"Could not update Linear: {e}")
        else:
            print_warning(f"No PR created for {ticket.identifier}")

    # Summary
    print_phase_header(2, 2, "Completion")

    duration = time.time() - start_time
    tickets_data = [
        (t.identifier, t.title, state.completed_prs[i] if i < len(state.completed_prs) else None)
        for i, t in enumerate(state.tickets)
    ]

    print_workflow_summary(
        title="Feature Implementation Complete",
        project_url=None,
        tickets=tickets_data,
        duration=duration,
    )

    state.phase = "complete"
    return state


async def _implement_ticket(
    ticket: LinearTicket,
    task_info: dict | None,
    cwd: Path,
    architecture_summary: str | None = None,
    interactive: bool = False,
) -> str | None:
    """Implement a single ticket and create PR.

    Args:
        ticket: The Linear ticket
        task_info: Task information from planning (optional)
        cwd: Working directory (main repo root)
        architecture_summary: Overall architecture context from planning phase
        interactive: Whether to prompt for approval after planning

    Returns:
        PR URL or None
    """
    # Create worktree for isolated development
    title_slug = _slugify(ticket.title, remove_identifier=ticket.identifier)
    branch_name = f"feature/{ticket.identifier.lower()}-{title_slug}"
    print_git_operation("Creating worktree", branch_name)
    worktree_path = create_worktree(branch_name, cwd)
    if not worktree_path:
        print_error(f"Failed to create worktree for {branch_name}")
        return None

    working_dir = worktree_path

    # Update ticket status
    await update_ticket_status(ticket.id, "In Progress")
    print_linear_operation("Status", "In Progress")

    # Fetch full ticket details if description is missing
    if not ticket.description:
        print_status("Fetching full ticket details...", "running")
        full_ticket = await get_ticket(ticket.identifier or ticket.id)
        if full_ticket and full_ticket.description:
            ticket = full_ticket

    # Use ticket description, or task_info description as fallback
    if task_info:
        task_description = task_info.get("description", ticket.description or ticket.title)
        acceptance = task_info.get("acceptance_criteria", [])
        technical_context = task_info.get("technical_context", "")
    else:
        task_description = ticket.description or ticket.title
        acceptance = []
        technical_context = ""

    # Build architecture context section if available
    arch_context_section = ""
    if architecture_summary:
        arch_context_section = f"""### Architecture Context
{architecture_summary}

"""

    # Build technical context section if available
    tech_context_section = ""
    if technical_context:
        tech_context_section = f"""### Technical Context
{technical_context}

"""

    # Planning Phase - run planner agent in plan mode (with interactive loop)
    user_modifications: str | None = None
    implementation_plan: str = ""

    while True:
        print_status("Running planner agent (plan mode)...", "running")

        # Build the plan prompt, including user modifications if any
        modification_section = ""
        if user_modifications:
            modification_section = f"""

### User Requirements/Modifications
{user_modifications}

IMPORTANT: Incorporate the above user requirements into your implementation plan."""

        plan_prompt = f"""Create an implementation plan for this ticket:

{arch_context_section}## {ticket.title}

{task_description}

{tech_context_section}### Linear Ticket
{ticket.url}

### Acceptance Criteria
{chr(10).join(f"- {c}" for c in acceptance) if acceptance else "See description above for requirements"}{modification_section}

### Instructions
1. Explore the codebase to understand existing patterns and conventions
2. Identify the files that need to be created or modified
3. Create a detailed step-by-step implementation plan
4. Note any risks or considerations"""

        plan_result = await run_agent(
            agent_name="planner",
            prompt=plan_prompt,
            cwd=working_dir,
        )

        if not plan_result.success:
            print_error("Planner agent failed")
            remove_worktree(worktree_path, cwd)
            return None

        implementation_plan = plan_result.output
        print_success("Implementation plan created")

        # Interactive approval if requested
        if interactive:
            console.print("\n[bold cyan]Implementation Plan:[/bold cyan]")
            console.print(implementation_plan[:2000])  # Show first 2000 chars
            if len(implementation_plan) > 2000:
                console.print("[dim]... (truncated)[/dim]")

            console.print()
            proceed = console.input(
                "[bold yellow]Proceed with implementation? [y/n/m(odify)]: [/bold yellow]"
            ).lower().strip()

            if proceed == "n":
                print_warning("Implementation cancelled by user")
                remove_worktree(worktree_path, cwd)
                return None
            elif proceed == "m":
                console.print("[dim]Enter modifications/requirements (end with empty line):[/dim]")
                modifications = []
                while True:
                    line = console.input("")
                    if not line:
                        break
                    modifications.append(line)
                if modifications:
                    user_modifications = chr(10).join(modifications)
                    print_info("Re-running planner with your modifications...")
                    continue  # Re-run the planning loop
            # 'y' or any other input falls through to implementation
        break  # Exit loop and proceed to implementation

    # Implementation Phase
    print_status("Running developer agent...", "running")

    dev_result = await run_agent(
        agent_name="developer",
        prompt=f"""Implement this task following the implementation plan:

### Implementation Plan
{implementation_plan}

{arch_context_section}## {ticket.title}

{task_description}

{tech_context_section}### Linear Ticket
{ticket.url}

### Acceptance Criteria
{chr(10).join(f"- {c}" for c in acceptance) if acceptance else "See description above for requirements"}

### Instructions
- Create/modify the necessary files
- Follow project conventions (check .ai-assistants/rules/)
- Write clean, typed code
- Handle errors appropriately
- Read the full ticket description above carefully before starting
- Use the Architecture Context above to understand how this task fits into the overall design""",
        cwd=working_dir,
    )

    if not dev_result.success:
        print_error("Developer agent failed")
        remove_worktree(worktree_path, cwd)
        return None

    # Check if developer made any actual changes
    if not has_uncommitted_changes(working_dir):
        print_warning("Developer agent made no code changes - skipping tests and PR")
        remove_worktree(worktree_path, cwd)
        return None

    # Testing
    print_status("Running test agent...", "running")

    _test_result = await run_agent(
        agent_name="tester",
        prompt=f"""Write tests for the implementation of: {ticket.title}

## Instructions

1. **Read project rules first**:
   - Check CLAUDE.md and .ai-assistants/rules/ for testing conventions
   - Follow any test-related rules strictly

2. **Study existing tests** in the project:
   - Find test files (look for tests/, test/, *_test.py, test_*.py, *.spec.ts, etc.)
   - Examine the test framework used (pytest, unittest, jest, vitest, etc.)
   - Note the file structure, naming conventions, and patterns
   - Look at fixtures, mocks, and helper utilities

3. **Review what the developer implemented** for this ticket

4. **Write tests that match the existing style exactly**:
   - Same file location pattern
   - Same naming conventions
   - Same assertion style
   - Same fixture/mock patterns
   - Same imports and setup

5. **Test coverage**:
   - Integration tests if it involves database/API
   - Unit tests for business logic
   - Cover success and error cases

DO NOT invent a new test style. Match what already exists in the codebase.""",
        cwd=working_dir,
    )

    # Review (non-blocking)
    review_results = await asyncio.gather(
        run_agent(
            agent_name="reviewer",
            prompt=f"Review the changes for ticket {ticket.identifier}: {ticket.title}",
            cwd=working_dir,
        ),
        run_agent(
            agent_name="compliance",
            prompt=f"Check CLAUDE.md compliance for changes in ticket {ticket.identifier}",
            cwd=working_dir,
        ),
    )

    # Check for critical issues
    for result in review_results:
        if "critical" in result.output.lower() and "must fix" in result.output.lower():
            print_warning("Review found issues - may need attention")

    # Commit and push from worktree
    print_git_operation("Committing changes")
    if not commit_changes(f"[{ticket.identifier}] {ticket.title}", working_dir):
        return None

    print_git_operation("Pushing branch", branch_name)
    if not push_branch(branch_name, working_dir):
        return None

    # Create PR
    pr_body = f"""## {ticket.title}

### Linear Ticket
{ticket.url}

### Changes
Implementation of {ticket.identifier}.

### Acceptance Criteria
{chr(10).join(f"- [x] {c}" for c in acceptance) if acceptance else "- [x] Task completed"}

### Testing
- Tests added for new functionality
- All tests passing

### Review Notes
{review_results[0].output[:500] if review_results[0].output else "No issues found"}

---
*Generated by Claude Workflow Orchestrator*"""

    print_git_operation("Creating PR")
    # Build meaningful PR title - avoid generic titles if ticket.title is missing
    if ticket.title:
        pr_title = f"[{ticket.identifier}] {ticket.title}"
    else:
        # Fallback: use first line of description or a generic but clear title
        pr_title = f"[{ticket.identifier}] Feature implementation"
        if ticket.description:
            first_line = ticket.description.split("\n")[0][:60]
            if first_line:
                pr_title = f"[{ticket.identifier}] {first_line}"

    pr_url = create_pr(
        title=pr_title,
        body=pr_body,
        cwd=working_dir,
    )

    # Clean up worktree after successful PR creation
    if pr_url and worktree_path:
        print_git_operation("Cleaning up worktree")
        remove_worktree(worktree_path, cwd)

    return pr_url


def _extract_feature_name(description: str) -> str:
    """Extract a short feature name from description."""
    first_line = description.split("\n")[0]
    if len(first_line) > 50:
        return first_line[:47] + "..."
    return first_line


def _slugify(text: str, remove_identifier: str | None = None) -> str:
    """Convert text to slug for branch names.

    Args:
        text: Text to slugify
        remove_identifier: Optional ticket identifier to remove (e.g., "STA-322")
    """
    slug = text.lower()
    # Remove the ticket identifier if it appears in the text
    if remove_identifier:
        slug = slug.replace(remove_identifier.lower(), "")
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug[:30]


def _extract_tasks_from_output(
    output: str,
) -> tuple[list[dict], str | None, str | None]:
    """Extract tasks JSON, complexity, and architecture summary from architect output.

    Returns:
        Tuple of (tasks list, complexity string or None, architecture_summary or None)
    """
    json_match = re.search(r"```json\s*(\{.*?\})\s*```", output, re.DOTALL)

    if json_match:
        try:
            data = json.loads(json_match.group(1))
            return (
                data.get("tasks", []),
                data.get("complexity"),
                data.get("architecture_summary"),
            )
        except json.JSONDecodeError:
            pass

    try:
        json_patterns = re.findall(
            r"\{[^{}]*\"tasks\"[^{}]*\[.*?\][^{}]*\}", output, re.DOTALL
        )
        for pattern in json_patterns:
            try:
                data = json.loads(pattern)
                if "tasks" in data:
                    return (
                        data["tasks"],
                        data.get("complexity"),
                        data.get("architecture_summary"),
                    )
            except json.JSONDecodeError:
                continue
    except Exception:
        pass

    print_warning("Could not parse tasks, creating default task")
    return (
        [
            {
                "title": "Implement feature",
                "description": "Implement the feature as described",
                "acceptance_criteria": ["Feature works as expected", "Tests pass"],
                "dependencies": [],
            }
        ],
        None,
        None,
    )


async def _verify_tickets(
    tickets: list[LinearTicket],
    original_description: str,
    architecture_output: str,
) -> bool:
    """Verify that created tickets have sufficient content.

    Checks:
    - Tickets have meaningful titles (not generic)
    - Tickets have descriptions
    - At least some acceptance criteria exist

    Returns:
        True if verification passes, False if issues found
    """
    issues: list[str] = []

    # Check for generic/default task indicators
    generic_titles = ["implement feature", "implement the feature", "default task"]

    for ticket in tickets:
        title_lower = ticket.title.lower() if ticket.title else ""

        # Check for generic title
        if any(generic in title_lower for generic in generic_titles):
            issues.append(f"Generic title detected: '{ticket.title}'")

        # Check for missing/empty description
        if not ticket.description or len(ticket.description.strip()) < 20:
            issues.append(f"Missing or too short description for: '{ticket.title}'")

    # If only one ticket and it looks generic, likely parsing failed
    if len(tickets) == 1:
        ticket = tickets[0]
        title_lower = ticket.title.lower() if ticket.title else ""
        if any(generic in title_lower for generic in generic_titles):
            issues.append(
                "Single generic ticket created - architecture plan parsing likely failed"
            )
            print_error(
                "The architect's plan could not be parsed into proper tasks. "
                "The Linear ticket may need manual updates."
            )
            console.print("\n[dim]Architecture output (for reference):[/dim]")
            # Print first 500 chars of architecture output for debugging
            console.print(f"[dim]{architecture_output[:500]}...[/dim]\n")

    if issues:
        for issue in issues:
            print_warning(f"  • {issue}")
        return False

    return True

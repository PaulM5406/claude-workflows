"""Linear integration tools using direct GraphQL API.

This module provides direct access to Linear's GraphQL API using httpx,
replacing the slower MCP-based approach.
"""

import os
from dataclasses import dataclass

import httpx
from rich.console import Console

from ..config import LINEAR_TEAMS

console = Console()

# Linear API configuration
LINEAR_API_URL = "https://api.linear.app/graphql"


def _get_api_key() -> str:
    """Get Linear API key from environment."""
    api_key = os.environ.get("LINEAR_API_KEY")
    if not api_key:
        raise ValueError(
            "LINEAR_API_KEY environment variable is required. "
            "Get your API key from Linear Settings > API > Personal API keys"
        )
    return api_key


def _get_headers() -> dict[str, str]:
    """Get headers for Linear API requests."""
    return {
        "Content-Type": "application/json",
        "Authorization": _get_api_key(),
    }


@dataclass
class LinearProject:
    """Represents a Linear project."""

    id: str
    name: str
    url: str
    description: str = ""


@dataclass
class LinearTicket:
    """Represents a Linear ticket."""

    id: str
    identifier: str  # e.g., "STAFF-123"
    title: str
    url: str
    status: str
    description: str = ""


class LinearAPIError(Exception):
    """Error from Linear API."""

    pass


async def _execute_query(query: str, variables: dict | None = None) -> dict:
    """Execute a GraphQL query against Linear API.

    Args:
        query: GraphQL query or mutation
        variables: Optional variables for the query

    Returns:
        Response data

    Raises:
        LinearAPIError: If the API returns an error
    """
    payload = {"query": query}
    if variables:
        payload["variables"] = variables

    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(
            LINEAR_API_URL,
            json=payload,
            headers=_get_headers(),
        )

    if response.status_code != 200:
        raise LinearAPIError(f"API request failed: {response.status_code} - {response.text}")

    data = response.json()

    if "errors" in data:
        errors = data["errors"]
        error_messages = [e.get("message", str(e)) for e in errors]
        raise LinearAPIError(f"GraphQL errors: {', '.join(error_messages)}")

    return data.get("data", {})


# GraphQL Queries
ISSUE_FRAGMENT = """
fragment IssueFields on Issue {
    id
    identifier
    title
    description
    url
    state {
        id
        name
    }
}
"""

GET_ISSUE_QUERY = """
query GetIssue($id: String!) {
    issue(id: $id) {
        ...IssueFields
    }
}
""" + ISSUE_FRAGMENT

LIST_ISSUES_QUERY = """
query ListIssues($filter: IssueFilter) {
    issues(filter: $filter, first: 100) {
        nodes {
            ...IssueFields
        }
    }
}
""" + ISSUE_FRAGMENT

GET_PROJECT_QUERY = """
query GetProject($id: String!) {
    project(id: $id) {
        id
        name
        description
        url
    }
}
"""

LIST_PROJECT_ISSUES_QUERY = """
query ListProjectIssues($projectId: String!) {
    project(id: $projectId) {
        issues(first: 100) {
            nodes {
                ...IssueFields
            }
        }
    }
}
""" + ISSUE_FRAGMENT

SEARCH_PROJECTS_QUERY = """
query SearchProjects($query: String!) {
    projects(filter: { name: { containsIgnoreCase: $query } }, first: 10) {
        nodes {
            id
            name
            description
            url
        }
    }
}
"""

# GraphQL Mutations
CREATE_PROJECT_MUTATION = """
mutation CreateProject($input: ProjectCreateInput!) {
    projectCreate(input: $input) {
        success
        project {
            id
            name
            description
            url
        }
    }
}
"""

CREATE_ISSUE_MUTATION = """
mutation CreateIssue($input: IssueCreateInput!) {
    issueCreate(input: $input) {
        success
        issue {
            ...IssueFields
        }
    }
}
""" + ISSUE_FRAGMENT

UPDATE_ISSUE_MUTATION = """
mutation UpdateIssue($id: String!, $input: IssueUpdateInput!) {
    issueUpdate(id: $id, input: $input) {
        success
        issue {
            ...IssueFields
        }
    }
}
""" + ISSUE_FRAGMENT

CREATE_COMMENT_MUTATION = """
mutation CreateComment($input: CommentCreateInput!) {
    commentCreate(input: $input) {
        success
        comment {
            id
            body
        }
    }
}
"""

GET_WORKFLOW_STATES_QUERY = """
query GetWorkflowStates($teamId: String!) {
    team(id: $teamId) {
        states {
            nodes {
                id
                name
                type
            }
        }
    }
}
"""


async def create_project(
    name: str,
    description: str,
    team: str = "staff",
) -> LinearProject:
    """Create a Linear project.

    Args:
        name: Project name
        description: Project description
        team: Team key (staff, defects, etc.)

    Returns:
        LinearProject with id, name, and URL
    """
    team_id = LINEAR_TEAMS.get(team, LINEAR_TEAMS["staff"])

    # Get team IDs for the project (required field)
    variables = {
        "input": {
            "name": name,
            "description": description,
            "teamIds": [team_id],
        }
    }

    try:
        data = await _execute_query(CREATE_PROJECT_MUTATION, variables)
        result = data.get("projectCreate", {})

        if result.get("success"):
            project = result.get("project", {})
            console.print(f"[green]✓ Project created: {project.get('url', '')}[/green]")
            return LinearProject(
                id=project.get("id", ""),
                name=project.get("name", name),
                url=project.get("url", ""),
                description=project.get("description", ""),
            )
        else:
            console.print("[red]Failed to create project[/red]")
            return LinearProject(id="", name=name, url="")
    except LinearAPIError as e:
        console.print(f"[red]API Error: {e}[/red]")
        return LinearProject(id="", name=name, url="")


async def create_ticket(
    title: str,
    description: str,
    team: str = "staff",
    project_id: str | None = None,
    labels: list[str] | None = None,
    state: str | None = None,
) -> LinearTicket:
    """Create a Linear ticket.

    Args:
        title: Ticket title
        description: Ticket description (markdown)
        team: Team key
        project_id: Optional project to add ticket to
        labels: Optional label names to add
        state: Optional initial state name (e.g., "Todo", "In Progress")

    Returns:
        LinearTicket with id, identifier, title, url, status
    """
    team_id = LINEAR_TEAMS.get(team, LINEAR_TEAMS["staff"])

    input_data: dict = {
        "title": title,
        "description": description,
        "teamId": team_id,
    }

    if project_id:
        input_data["projectId"] = project_id

    if labels:
        input_data["labelIds"] = labels

    # If state is provided as a name, we need to find the state ID
    if state:
        state_id = await _get_state_id(team_id, state)
        if state_id:
            input_data["stateId"] = state_id

    try:
        data = await _execute_query(CREATE_ISSUE_MUTATION, {"input": input_data})
        result = data.get("issueCreate", {})

        if result.get("success"):
            issue = result.get("issue", {})
            state_info = issue.get("state", {})
            return LinearTicket(
                id=issue.get("id", ""),
                identifier=issue.get("identifier", ""),
                title=issue.get("title", title),
                url=issue.get("url", ""),
                status=state_info.get("name", "Backlog"),
                description=description,
            )
        else:
            console.print(f"[red]Failed to create ticket '{title}'[/red]")
            return LinearTicket(
                id="", identifier="", title=title, url="", status="Failed", description=""
            )
    except LinearAPIError as e:
        console.print(f"[red]API Error creating ticket: {e}[/red]")
        return LinearTicket(
            id="", identifier="", title=title, url="", status="Failed", description=""
        )


async def _get_state_id(team_id: str, state_name: str) -> str | None:
    """Get the state ID for a given state name.

    Args:
        team_id: The team ID
        state_name: The state name (e.g., "Todo", "In Progress")

    Returns:
        State ID or None if not found
    """
    try:
        data = await _execute_query(GET_WORKFLOW_STATES_QUERY, {"teamId": team_id})
        team = data.get("team", {})
        states = team.get("states", {}).get("nodes", [])

        for s in states:
            if s.get("name", "").lower() == state_name.lower():
                return s.get("id")
        return None
    except LinearAPIError:
        return None


async def update_ticket_status(
    ticket_id: str,
    status: str,
) -> bool:
    """Update a Linear ticket's status.

    Args:
        ticket_id: The ticket ID or identifier
        status: New status name (e.g., "In Progress", "In Review", "Done")

    Returns:
        True if update succeeded
    """
    # First, get the issue to find its team
    ticket = await get_ticket(ticket_id)
    if not ticket or not ticket.id:
        console.print(f"[yellow]Could not find ticket: {ticket_id}[/yellow]")
        return False

    # Try to find the state ID - we need to get the team ID from the issue first
    # For now, try all teams to find the matching state
    state_id = None
    for team_id in LINEAR_TEAMS.values():
        state_id = await _get_state_id(team_id, status)
        if state_id:
            break

    if not state_id:
        console.print(f"[yellow]Could not find state '{status}'[/yellow]")
        return False

    try:
        data = await _execute_query(
            UPDATE_ISSUE_MUTATION,
            {"id": ticket.id, "input": {"stateId": state_id}},
        )
        result = data.get("issueUpdate", {})

        if result.get("success"):
            console.print(f"  [dim]Updated {ticket_id} → {status}[/dim]")
            return True
        else:
            console.print(f"[yellow]Could not confirm status update for {ticket_id}[/yellow]")
            return False
    except LinearAPIError as e:
        console.print(f"[yellow]Error updating status: {e}[/yellow]")
        return False


async def add_comment(
    ticket_id: str,
    comment: str,
) -> bool:
    """Add a comment to a Linear ticket.

    Args:
        ticket_id: The ticket ID or identifier
        comment: Comment text (markdown)

    Returns:
        True if comment was added
    """
    # If ticket_id is an identifier (e.g., DEF-123), get the actual ID
    ticket = await get_ticket(ticket_id)
    if not ticket or not ticket.id:
        console.print(f"[yellow]Could not find ticket: {ticket_id}[/yellow]")
        return False

    try:
        data = await _execute_query(
            CREATE_COMMENT_MUTATION,
            {"input": {"issueId": ticket.id, "body": comment}},
        )
        result = data.get("commentCreate", {})

        if result.get("success"):
            return True
        else:
            console.print(f"[yellow]Could not confirm comment added to {ticket_id}[/yellow]")
            return False
    except LinearAPIError as e:
        console.print(f"[yellow]Error adding comment: {e}[/yellow]")
        return False


async def get_ticket(ticket_id: str) -> LinearTicket | None:
    """Get a Linear ticket by ID or identifier.

    Args:
        ticket_id: The ticket ID or identifier (e.g., "DEF-123")

    Returns:
        LinearTicket or None if not found
    """
    try:
        data = await _execute_query(GET_ISSUE_QUERY, {"id": ticket_id})
        issue = data.get("issue")

        if not issue:
            console.print(f"[yellow]Could not find ticket: {ticket_id}[/yellow]")
            return None

        state_info = issue.get("state", {})
        return LinearTicket(
            id=issue.get("id", ""),
            identifier=issue.get("identifier", ""),
            title=issue.get("title", ""),
            url=issue.get("url", ""),
            status=state_info.get("name", "Unknown"),
            description=issue.get("description", ""),
        )
    except LinearAPIError as e:
        console.print(f"[yellow]Error fetching ticket: {e}[/yellow]")
        return None


async def get_project(project_id: str) -> LinearProject | None:
    """Get a Linear project by ID or name.

    Args:
        project_id: The project ID (UUID), slug, or name

    Returns:
        LinearProject or None if not found
    """
    try:
        data = await _execute_query(GET_PROJECT_QUERY, {"id": project_id})
        project = data.get("project")

        if not project:
            console.print(f"[yellow]Could not find project: {project_id}[/yellow]")
            return None

        return LinearProject(
            id=project.get("id", ""),
            name=project.get("name", ""),
            url=project.get("url", ""),
            description=project.get("description", ""),
        )
    except LinearAPIError as e:
        console.print(f"[yellow]Error fetching project: {e}[/yellow]")
        return None


async def get_project_tickets(project_id: str) -> list[LinearTicket]:
    """Get all tickets for a Linear project.

    Args:
        project_id: The project ID (UUID), slug, or name

    Returns:
        List of LinearTickets in the project
    """
    tickets: list[LinearTicket] = []

    console.print(f"  [dim]Searching for project: {project_id}[/dim]")

    try:
        # First try direct project ID lookup
        data = await _execute_query(LIST_PROJECT_ISSUES_QUERY, {"projectId": project_id})
        project = data.get("project")

        if project:
            issues = project.get("issues", {}).get("nodes", [])
            for issue in issues:
                state_info = issue.get("state", {})
                tickets.append(
                    LinearTicket(
                        id=issue.get("id", ""),
                        identifier=issue.get("identifier", ""),
                        title=issue.get("title", ""),
                        url=issue.get("url", ""),
                        status=state_info.get("name", "Unknown"),
                        description=issue.get("description", ""),
                    )
                )
        else:
            # Try searching for project by name
            search_data = await _execute_query(SEARCH_PROJECTS_QUERY, {"query": project_id})
            projects = search_data.get("projects", {}).get("nodes", [])

            if projects:
                # Use the first matching project
                found_project = projects[0]
                found_id = found_project.get("id")
                console.print(
                    f"  [dim]Found project: {found_project.get('name')} ({found_id})[/dim]"
                )

                # Get issues for this project
                issues_data = await _execute_query(
                    LIST_PROJECT_ISSUES_QUERY, {"projectId": found_id}
                )
                project_data = issues_data.get("project", {})
                issues = project_data.get("issues", {}).get("nodes", [])

                for issue in issues:
                    state_info = issue.get("state", {})
                    tickets.append(
                        LinearTicket(
                            id=issue.get("id", ""),
                            identifier=issue.get("identifier", ""),
                            title=issue.get("title", ""),
                            url=issue.get("url", ""),
                            status=state_info.get("name", "Unknown"),
                            description=issue.get("description", ""),
                        )
                    )

        if tickets:
            console.print(f"  [dim]Found {len(tickets)} tickets in project[/dim]")
        else:
            console.print(f"  [dim]No tickets found for project: {project_id}[/dim]")

    except LinearAPIError as e:
        console.print(f"  [dim]Error fetching project tickets: {e}[/dim]")

    return tickets


async def create_tickets_from_plan(
    tasks: list[dict],
    project_id: str | None = None,
    team: str = "staff",
) -> list[LinearTicket]:
    """Create multiple tickets from a task plan.

    Args:
        tasks: List of task dicts with title, description, acceptance_criteria
        project_id: Optional project ID
        team: Team key

    Returns:
        List of created LinearTickets
    """
    tickets: list[LinearTicket] = []

    for task in tasks:
        description = f"""## Description
{task.get("description", "")}

## Acceptance Criteria
{chr(10).join(f"- [ ] {c}" for c in task.get("acceptance_criteria", []))}

## Dependencies
{", ".join(task.get("dependencies", [])) or "None"}

---
*Created by Claude Workflow Orchestrator*"""

        ticket = await create_ticket(
            title=task["title"],
            description=description,
            team=team,
            project_id=project_id,
            labels=task.get("labels"),
            state="Todo" if project_id else None,
        )
        tickets.append(ticket)

        console.print(f"  Created: [cyan]{ticket.identifier}[/cyan] - {ticket.title}")

    return tickets

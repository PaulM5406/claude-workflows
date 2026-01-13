"""CLI interface for Claude Workflows.

Stunning terminal experience inspired by Charm.sh libraries.
"""

import asyncio
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel

from .display import (
    COLORS,
    SYMBOLS,
    Verbosity,
    print_error,
    print_info,
    print_success,
    print_warning,
    print_workflow_header,
    set_verbosity,
)
from .workflows import (
    fix_all_failing_prs,
    fix_bug,
    fix_failing_pr,
    implement_feature,
    investigate_bug,
    plan_feature,
)

console = Console(force_terminal=True)


# ============================================================================
# Shared CLI options
# ============================================================================


def common_options(f):
    """Common options for all workflow commands."""
    f = click.option(
        "-c",
        "--concise",
        is_flag=True,
        default=False,
        help="Show compact progress indicators only",
    )(f)
    f = click.option(
        "-i",
        "--interactive",
        is_flag=True,
        default=False,
        help="Use interactive prompts for input",
    )(f)
    return f


def _print_banner():
    """Print stunning CLI banner."""
    from rich.text import Text

    banner = Text()
    banner.append(f"\n  {SYMBOLS['sparkle']} ", style=f"bold {COLORS['primary']}")
    banner.append("Claude Workflows", style="bold white")
    banner.append(f" {SYMBOLS['sparkle']}\n", style=f"bold {COLORS['primary']}")
    banner.append("  Multi-agent orchestration with Linear & Sentry\n", style="dim")
    console.print(banner)


@click.group()
@click.version_option(version="0.1.0")
@click.option(
    "--no-banner",
    is_flag=True,
    default=False,
    hidden=True,
    help="Hide the startup banner",
)
@click.pass_context
def main(ctx: click.Context, no_banner: bool):
    """Claude Workflows - Multi-agent workflow orchestration.

    \b
    Stunning terminal experience inspired by Charm.sh

    \b
    Feature Workflow (two phases):
        claude-workflow feature:plan "Add user notifications"
        claude-workflow feature:implement <project-id>

    \b
    Bugfix Workflow (two phases):
        claude-workflow bugfix:investigate DEF-123
        claude-workflow bugfix:fix DEF-123

    \b
    Interactive mode:
        claude-workflow feature:plan -i  # Beautiful interactive prompts
        claude-workflow dashboard        # Full TUI experience
    """
    ctx.ensure_object(dict)
    ctx.obj["no_banner"] = no_banner


@main.command()
def dashboard():
    """Launch the stunning TUI dashboard.

    Opens a full-screen terminal UI with beautiful animations,
    live progress tracking, and interactive workflows.

    \b
    Features:
    - Beautiful Charm-inspired design
    - Live agent activity monitoring
    - Interactive workflow selection
    - Keyboard-driven navigation

    \b
    Keyboard shortcuts:
        F - Start feature workflow
        B - Start bugfix workflow
        C - Open CI monitor
        Q - Quit
    """
    try:
        from .tui import WorkflowApp

        app = WorkflowApp()
        app.run()
    except ImportError as e:
        print_error(f"TUI dependencies not installed: {e}")
        console.print("[dim]Install with: uv add textual[/dim]")
        raise click.Abort()
    except Exception as e:
        print_error(f"Failed to start TUI: {e}")
        raise click.Abort() from e


# ============================================================================
# Feature Workflow Commands
# ============================================================================


@main.command("feature:plan")
@click.argument("description", required=False)
@click.option(
    "--team",
    default=None,
    help="Linear team for project/tickets (staff, defects, chapter-api, sre)",
)
@click.option(
    "--cwd",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Working directory (defaults to current)",
)
@click.option(
    "-c",
    "--concise",
    is_flag=True,
    default=False,
    help="Show compact progress indicators only (default: verbose)",
)
@click.option(
    "-i",
    "--interactive",
    is_flag=True,
    default=False,
    help="Use beautiful interactive prompts",
)
def feature_plan(
    description: str | None,
    team: str | None,
    cwd: Path | None,
    concise: bool,
    interactive: bool,
):
    """Plan a feature: design architecture and create Linear project/tickets.

    DESCRIPTION is the feature to implement. Can be a short description
    or a detailed requirements document. If omitted with -i, prompts interactively.

    \b
    This phase will:
    1. Design architecture with architect agent
    2. Create Linear project and tickets

    \b
    After completion, review the tickets in Linear, then run:
        claude-workflow feature:implement <project-id>

    \b
    Examples:
        claude-workflow feature:plan "Add user notification preferences"
        claude-workflow feature:plan -i  # Interactive mode
        claude-workflow feature:plan "Implement webhook retry" --team chapter-api
    """
    set_verbosity(Verbosity.CONCISE if concise else Verbosity.NORMAL)

    # Interactive mode - use beautiful forms
    if interactive or (description is None and team is None):
        try:
            from .tui.forms import get_feature_input

            feature_input = get_feature_input(
                description=description,
                team=team,
                interactive=True,
            )
            description = feature_input.description
            team = feature_input.team
        except ImportError:
            if description is None:
                print_error("Description is required. Use -i for interactive mode.")
                raise click.Abort()
            team = team or "staff"
        except KeyboardInterrupt:
            print_warning("Cancelled by user")
            raise click.Abort()

    # Ensure we have required values
    if not description:
        print_error("Description is required")
        raise click.Abort()
    team = team or "staff"

    print_workflow_header(
        title="Claude Feature Planning",
        description=f"Phase 1: Architecture {SYMBOLS['arrow']} Linear Project/Tickets",
        workflow_type="feature",
    )

    working_dir = cwd or Path.cwd()

    try:
        state = asyncio.run(
            plan_feature(
                feature_description=description,
                cwd=working_dir,
                team=team,
            )
        )

        if state.project and state.tickets:
            print_success(f"Created project with {len(state.tickets)} tickets")

            # Stunning result display
            console.print()
            console.print(f"  [{COLORS['linear']}]{SYMBOLS['linear']}[/{COLORS['linear']}] ", end="")
            console.print(f"[bold]Project:[/bold] [link={state.project.url}]{state.project.url}[/link]")
            console.print()
            console.print(f"  [{COLORS['secondary']}]{SYMBOLS['bullet']}[/{COLORS['secondary']}] [bold]Tickets:[/bold]")
            for ticket in state.tickets:
                console.print(f"    [{COLORS['success']}]{SYMBOLS['check']}[/{COLORS['success']}] ", end="")
                console.print(f"[{COLORS['secondary']}]{ticket.identifier}[/{COLORS['secondary']}] {ticket.title}")

            console.print(
                Panel(
                    f"[bold]Next steps:[/bold]\n\n"
                    f"1. Review and modify tickets in Linear\n"
                    f"2. Delete, merge, or create new tickets as needed\n"
                    f"3. When ready, run:\n\n"
                    f"   [{COLORS['secondary']}]claude-workflow feature:implement {state.project.id}[/{COLORS['secondary']}]",
                    border_style=COLORS["success"],
                )
            )
        else:
            print_warning("Planning completed but no project/tickets were created")

    except KeyboardInterrupt:
        print_warning("Workflow interrupted by user")
    except Exception as e:
        print_error(f"Workflow failed: {e}")
        raise click.Abort() from e


@main.command("feature:implement")
@click.argument("project_id")
@click.option(
    "--cwd",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Working directory (defaults to current)",
)
@click.option(
    "-c",
    "--concise",
    is_flag=True,
    default=False,
    help="Show compact progress indicators only (default: verbose)",
)
@click.option(
    "-i",
    "--interactive",
    is_flag=True,
    default=False,
    help="Prompt for approval after each ticket's implementation plan",
)
def feature_implement(project_id: str, cwd: Path | None, concise: bool, interactive: bool):
    """Implement a feature from an existing Linear project.

    PROJECT_ID is the Linear project ID or name from the planning phase.

    \b
    This phase will:
    1. Fetch current tickets from the project
    2. For each ticket:
       a. Run planner agent (plan mode) to create implementation plan
       b. With -i: prompt for approval/modification
       c. Run developer + tester agents
       d. Review with reviewer + compliance agents
    3. Create PRs linked to Linear tickets

    \b
    Examples:
        claude-workflow feature:implement abc123-def456
        claude-workflow feature:implement "My Feature Project"
        claude-workflow feature:implement abc123 -i  # Interactive approval
    """
    set_verbosity(Verbosity.CONCISE if concise else Verbosity.NORMAL)

    print_workflow_header(
        title="Claude Feature Implementation",
        description="Phase 2: Planning → Implementation → Testing → Review → PRs",
        workflow_type="feature",
    )

    working_dir = cwd or Path.cwd()

    try:
        state = asyncio.run(
            implement_feature(
                project_id=project_id,
                cwd=working_dir,
                interactive=interactive,
            )
        )

        if state.completed_prs:
            print_success(f"Created {len(state.completed_prs)} PRs")
            for pr in state.completed_prs:
                console.print(f"  [link={pr}]{pr}[/link]")
        else:
            print_warning("Implementation completed but no PRs were created")

    except KeyboardInterrupt:
        print_warning("Workflow interrupted by user")
    except Exception as e:
        print_error(f"Workflow failed: {e}")
        raise click.Abort() from e


# ============================================================================
# Bugfix Workflow Commands
# ============================================================================


@main.command("bugfix:investigate")
@click.argument("ticket_id")
@click.option(
    "--cwd",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Working directory (defaults to current)",
)
@click.option(
    "-c",
    "--concise",
    is_flag=True,
    default=False,
    help="Show compact progress indicators only (default: verbose)",
)
def bugfix_investigate(ticket_id: str, cwd: Path | None, concise: bool):
    """Investigate a bug from a Linear ticket.

    TICKET_ID is the Linear ticket identifier (e.g., DEF-123, STAFF-456)
    or the full Linear ticket URL.

    \b
    This phase will:
    1. Fetch Linear ticket details
    2. Extract and analyze Sentry issue with Seer AI
    3. Create detailed fix plan
    4. Add investigation report and fix plan to Linear ticket

    \b
    After completion, review the fix plan in Linear, then run:
        claude-workflow bugfix:fix <ticket-id>

    \b
    Examples:
        claude-workflow bugfix:investigate DEF-123
        claude-workflow bugfix:investigate STAFF-456
    """
    set_verbosity(Verbosity.CONCISE if concise else Verbosity.NORMAL)

    print_workflow_header(
        title="Claude Bug Investigation",
        description=f"Phase 1: Investigation → Analysis → Fix Plan\nTicket: {ticket_id}",
        workflow_type="bugfix",
    )

    working_dir = cwd or Path.cwd()

    try:
        state = asyncio.run(
            investigate_bug(
                linear_ticket_id=ticket_id,
                cwd=working_dir,
            )
        )

        if state.linear_ticket and state.phase == "ready_to_fix":
            print_success("Investigation complete")
            console.print(f"\n[bold]Ticket:[/bold] [link={state.linear_ticket.url}]{state.linear_ticket.url}[/link]")

            if state.fix_plan:
                print_info("Fix plan has been added to the Linear ticket")

            console.print(
                Panel(
                    f"[bold]Next steps:[/bold]\n\n"
                    f"1. Review the investigation report and fix plan in Linear\n"
                    f"2. Modify the plan if needed\n"
                    f"3. When ready, run:\n\n"
                    f"   [cyan]claude-workflow bugfix:fix {state.linear_ticket.identifier}[/cyan]",
                    border_style="green",
                )
            )
        else:
            print_warning("Investigation completed but may require manual review")

    except KeyboardInterrupt:
        print_warning("Workflow interrupted by user")
    except Exception as e:
        print_error(f"Workflow failed: {e}")
        raise click.Abort() from e


@main.command("bugfix:fix")
@click.argument("ticket_id")
@click.option(
    "--cwd",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Working directory (defaults to current)",
)
@click.option(
    "-c",
    "--concise",
    is_flag=True,
    default=False,
    help="Show compact progress indicators only (default: verbose)",
)
def bugfix_fix(ticket_id: str, cwd: Path | None, concise: bool):
    """Fix a bug from a Linear ticket.

    TICKET_ID is the Linear ticket identifier (e.g., DEF-123, STAFF-456).

    \b
    This phase will:
    1. Implement fix with debugger agent
    2. Create regression test with tester agent
    3. Review with reviewer + compliance agents
    4. Create PR and update Linear ticket

    \b
    Examples:
        claude-workflow bugfix:fix DEF-123
        claude-workflow bugfix:fix STAFF-456
    """
    set_verbosity(Verbosity.CONCISE if concise else Verbosity.NORMAL)

    print_workflow_header(
        title="Claude Bug Fix",
        description=f"Phase 2: Implementation → Testing → Review → PR\nTicket: {ticket_id}",
        workflow_type="bugfix",
    )

    working_dir = cwd or Path.cwd()

    try:
        state = asyncio.run(
            fix_bug(
                linear_ticket_id=ticket_id,
                cwd=working_dir,
            )
        )

        if state.pr_url:
            print_success(f"PR created: {state.pr_url}")
        else:
            print_warning("Fix completed but no PR was created")

    except KeyboardInterrupt:
        print_warning("Workflow interrupted by user")
    except Exception as e:
        print_error(f"Workflow failed: {e}")
        raise click.Abort() from e


# ============================================================================
# CI Monitor Commands
# ============================================================================


@main.command("ci:status")
@click.option(
    "--repo",
    default=None,
    help="Filter by GitHub repo (owner/repo format). If not set, shows all your PRs.",
)
def ci_status(repo: str | None):
    """Check CI status for all your open PRs.

    Lists all open pull requests authored by you across all repositories,
    or filtered to a specific repo with --repo.

    \b
    Examples:
        claude-workflow ci:status                    # All your PRs
        claude-workflow ci:status --repo owner/repo  # Specific repo only
    """
    desc = f"Checking CI status for {repo}" if repo else "Checking CI status for all your PRs"
    print_workflow_header(
        title="CI Status Check",
        description=desc,
        workflow_type="ci",
    )

    try:
        from .workflows import check_ci_status as _check_ci_status

        state = asyncio.run(_check_ci_status(repo=repo))

        if state.prs_failing > 0:
            console.print(
                "\n[dim]To auto-fix: [cyan]claude-workflow ci:fix[/cyan] or [cyan]claude-workflow ci:fix <PR#> --repo owner/repo[/cyan][/dim]"
            )

    except KeyboardInterrupt:
        print_warning("Check interrupted by user")
    except Exception as e:
        print_error(f"Failed to check CI status: {e}")
        raise click.Abort() from e


@main.command("ci:fix")
@click.argument("pr_number", required=False, type=int)
@click.option(
    "--repo",
    default=None,
    help="GitHub repo (owner/repo). Required when fixing a specific PR number.",
)
@click.option(
    "--max-attempts",
    default=3,
    type=int,
    help="Maximum fix attempts per PR (default: 3)",
)
@click.option(
    "-c",
    "--concise",
    is_flag=True,
    default=False,
    help="Show compact progress indicators only (default: verbose)",
)
def ci_fix(pr_number: int | None, repo: str | None, max_attempts: int, concise: bool):
    """Auto-fix CI failures for your PRs.

    If PR_NUMBER is provided, fixes that specific PR (requires --repo).
    Otherwise, scans all your open PRs and fixes any with failing CI.

    \b
    This will:
    1. Fetch CI failure logs
    2. Analyze errors with debugger agent
    3. Apply fixes automatically
    4. Commit and push changes

    \b
    Examples:
        claude-workflow ci:fix                           # Fix all failing PRs
        claude-workflow ci:fix 123 --repo owner/repo    # Fix specific PR
        claude-workflow ci:fix --max-attempts 5
    """
    set_verbosity(Verbosity.CONCISE if concise else Verbosity.NORMAL)

    if pr_number and not repo:
        print_error("--repo is required when fixing a specific PR number")
        console.print("[dim]Example: claude-workflow ci:fix 123 --repo owner/repo[/dim]")
        raise click.Abort()

    if pr_number:
        description = f"Auto-fixing CI failures for {repo}#{pr_number}"
    else:
        description = "Scanning and fixing CI failures for all your PRs"

    print_workflow_header(
        title="CI Auto-Fix",
        description=description,
        workflow_type="ci",
    )

    try:
        if pr_number:
            # Fix specific PR
            result = asyncio.run(
                fix_failing_pr(
                    pr_number=pr_number,
                    max_attempts=max_attempts,
                    repo=repo,
                )
            )

            if result.success and result.commit_pushed:
                print_success(f"Fix pushed for {repo}#{pr_number}")
                console.print("[dim]CI will re-run automatically[/dim]")
            elif result.success:
                print_info(result.message)
            else:
                print_error(f"Could not fix {repo}#{pr_number}: {result.message}")
        else:
            # Fix all failing PRs
            state = asyncio.run(fix_all_failing_prs())

            if state.fix_results:
                successful = sum(1 for r in state.fix_results if r.commit_pushed)
                if successful > 0:
                    console.print(
                        "\n[dim]Fixes pushed. CI will re-run automatically.[/dim]"
                    )
                    console.print(
                        "[dim]Run [cyan]claude-workflow ci:status[/cyan] to check progress.[/dim]"
                    )

    except KeyboardInterrupt:
        print_warning("Fix interrupted by user")
    except Exception as e:
        print_error(f"Fix workflow failed: {e}")
        raise click.Abort() from e


@main.command("ci:watch")
@click.argument("action", type=click.Choice(["enable", "disable", "status"]))
@click.option(
    "--interval",
    default=15,
    type=int,
    help="Check interval in minutes (default: 15)",
)
@click.option(
    "--cwd",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Repository to monitor (defaults to current)",
)
@click.option(
    "--cron",
    is_flag=True,
    default=False,
    help="Use cron instead of launchd (not recommended)",
)
def ci_watch(action: str, interval: int, cwd: Path | None, cron: bool):
    """Manage automatic CI monitoring for this repository.

    Sets up a background job that periodically checks your PRs and
    automatically fixes CI failures.

    \b
    Actions:
        enable   - Start automatic CI monitoring
        disable  - Stop automatic CI monitoring
        status   - Show current monitoring status

    \b
    By default, uses macOS launchd (recommended). Use --cron for cron instead.

    \b
    Examples:
        claude-workflow ci:watch enable                # Enable with 15min interval
        claude-workflow ci:watch enable --interval 5  # Check every 5 minutes
        claude-workflow ci:watch disable              # Stop monitoring
        claude-workflow ci:watch status               # Check if enabled
    """
    from .tools.scheduler import (
        disable_cron,
        disable_launchd,
        enable_cron,
        enable_launchd,
        get_scheduler_status,
    )

    working_dir = (cwd or Path.cwd()).resolve()

    if action == "status":
        status = get_scheduler_status(working_dir)

        if status.enabled:
            print_success(f"CI monitoring is ENABLED ({status.scheduler_type})")
            console.print(f"  Repository: {status.repo_path}")
            if status.interval_minutes:
                console.print(f"  Interval: every {status.interval_minutes} minutes")
            if status.log_path:
                console.print(f"  Log file: {status.log_path}")
            if status.details:
                console.print(f"  [dim]{status.details}[/dim]")
        else:
            print_info("CI monitoring is DISABLED")
            console.print(f"  Repository: {working_dir}")
            console.print(
                "\n[dim]Enable with: [cyan]claude-workflow ci:watch enable[/cyan][/dim]"
            )

    elif action == "enable":
        console.print(f"[bold]Enabling CI monitoring for:[/bold] {working_dir.name}")
        console.print()

        if cron:
            success = enable_cron(working_dir, interval)
        else:
            success = enable_launchd(working_dir, interval)

        if success:
            console.print()
            console.print(
                "[dim]Check status: [cyan]claude-workflow ci:watch status[/cyan][/dim]"
            )
            console.print(
                "[dim]View logs: [cyan]tail -f ~/.claude/logs/ci-monitor-*.log[/cyan][/dim]"
            )

    elif action == "disable":
        console.print(f"[bold]Disabling CI monitoring for:[/bold] {working_dir.name}")
        console.print()

        # Try both schedulers
        status = get_scheduler_status(working_dir)

        if status.scheduler_type == "launchd":
            disable_launchd(working_dir)
        elif status.scheduler_type == "cron":
            disable_cron(working_dir)
        else:
            print_info("CI monitoring was not enabled")


# ============================================================================
# Utility Commands
# ============================================================================


@main.command()
def agents():
    """List available agents and their capabilities."""
    from .config import AGENTS

    console.print(
        Panel(
            "[bold]Available Agents[/bold]",
            border_style="blue",
        )
    )

    for name, config in AGENTS.items():
        console.print(f"\n[cyan]{name}[/cyan] ({config.model})")
        console.print(f"  Tools: {', '.join(config.tools)}")
        console.print(f"  Mode: {config.permission_mode}")
        first_line = config.system_prompt.split("\n")[0]
        console.print(f"  Role: {first_line}")


@main.command()
def teams():
    """List Linear teams and their IDs."""
    from .config import LINEAR_TEAMS

    console.print(
        Panel(
            "[bold]Linear Teams[/bold]",
            border_style="blue",
        )
    )

    for name, team_id in LINEAR_TEAMS.items():
        console.print(f"  [cyan]{name}[/cyan]: {team_id}")


@main.command()
@click.option(
    "--cwd",
    type=click.Path(exists=True, path_type=Path),
    default=None,
    help="Repository directory (defaults to current)",
)
@click.option(
    "--clean",
    is_flag=True,
    help="Remove all workflow worktrees",
)
def worktrees(cwd: Path | None, clean: bool):
    """List or clean up git worktrees created by workflows.

    Worktrees are created in: repo_parent/.worktrees/repo_name/

    \b
    Examples:
        claude-workflow worktrees
        claude-workflow worktrees --clean
        claude-workflow worktrees --cwd /path/to/repo
    """
    from .tools import get_repo_name, get_repo_root, list_worktrees, remove_worktree

    working_dir = cwd or Path.cwd()
    repo_root = get_repo_root(working_dir)

    if not repo_root:
        console.print("[red]Not in a git repository[/red]")
        return

    worktree_list = list_worktrees(working_dir)

    workflow_worktrees = [
        wt for wt in worktree_list if ".worktrees" in wt.get("path", "")
    ]

    if not workflow_worktrees:
        console.print("[dim]No workflow worktrees found[/dim]")
        return

    console.print(
        Panel(
            f"[bold]Workflow Worktrees[/bold]\n\nRepository: {get_repo_name(working_dir)}",
            border_style="blue",
        )
    )

    for wt in workflow_worktrees:
        wt_path = Path(wt["path"])
        branch = wt.get("branch", "unknown")
        console.print(f"\n  [cyan]{branch}[/cyan]")
        console.print(f"    Path: {wt_path}")

        if clean:
            if remove_worktree(wt_path, working_dir):
                console.print("    [green]Removed[/green]")
            else:
                console.print("    [red]Failed to remove[/red]")

    if clean:
        console.print("\n[green]Cleanup complete[/green]")
    else:
        console.print(
            f"\n[dim]Use --clean to remove all {len(workflow_worktrees)} worktrees[/dim]"
        )


if __name__ == "__main__":
    main()

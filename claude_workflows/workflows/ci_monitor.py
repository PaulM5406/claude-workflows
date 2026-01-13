"""CI Monitor Workflow.

Monitors GitHub PRs and automatically fixes CI failures:
1. Check all open PRs for CI status
2. For failing PRs: fetch logs, analyze, fix, push
"""

import time
from dataclasses import dataclass, field
from pathlib import Path

from rich.console import Console
from rich.table import Table

from ..agents import run_agent
from ..display import (
    print_error,
    print_git_operation,
    print_info,
    print_phase_header,
    print_status,
    print_success,
    print_warning,
)
from ..tools import commit_changes, has_uncommitted_changes, push_branch
from ..tools.git import (
    create_worktree_for_existing_branch,
    find_repo_directory,
    get_github_repo,
    get_main_branch,
    remove_worktree,
    run_git,
)
from ..tools.github import (
    CICheck,
    PullRequest,
    get_all_prs_with_status,
    get_failed_checks,
    get_failed_ci_logs,
    get_pr_with_checks,
)

console = Console()


@dataclass
class CIFixResult:
    """Result of a CI fix attempt."""

    pr_number: int
    pr_title: str
    success: bool
    message: str
    commit_pushed: bool = False


@dataclass
class CIMonitorState:
    """State for the CI monitor workflow."""

    prs_checked: int = 0
    prs_passing: int = 0
    prs_failing: int = 0
    prs_pending: int = 0
    fix_results: list[CIFixResult] = field(default_factory=list)


async def check_ci_status(
    cwd: Path | None = None, repo: str | None = None
) -> CIMonitorState:
    """Check CI status for all open PRs authored by the current user.

    Args:
        cwd: Working directory (not used when searching globally)
        repo: Optional repo filter in 'owner/repo' format

    Returns:
        CIMonitorState with status of all PRs
    """
    state = CIMonitorState()

    print_phase_header(1, 1, "Checking CI Status")
    print_status("Fetching your open PRs...", "running")

    prs = get_all_prs_with_status(cwd, repo)
    state.prs_checked = len(prs)

    if not prs:
        print_info("No open PRs found")
        return state

    # Build status table
    table = Table(title="Your Open PRs", show_header=True, header_style="bold")
    table.add_column("Repository", style="dim")
    table.add_column("PR", style="cyan")
    table.add_column("Title", max_width=40)
    table.add_column("CI Status", justify="center")
    table.add_column("Failed Checks")

    for pr in prs:
        # Count by status
        if pr.ci_status == "passing":
            state.prs_passing += 1
            status_str = "[green]✓ Passing[/green]"
        elif pr.ci_status == "failing":
            state.prs_failing += 1
            status_str = "[red]✗ Failing[/red]"
        elif pr.ci_status == "pending":
            state.prs_pending += 1
            status_str = "[yellow]⧖ Pending[/yellow]"
        else:
            status_str = "[dim]? Unknown[/dim]"

        # List failed checks
        failed = get_failed_checks(pr)
        failed_str = ", ".join(c.name for c in failed[:2]) if failed else "-"
        if len(failed) > 2:
            failed_str += f" (+{len(failed) - 2})"

        # Short repo name
        repo_short = pr.repo.split("/")[-1] if pr.repo else "-"

        table.add_row(
            repo_short,
            f"#{pr.number}",
            pr.title[:37] + "..." if len(pr.title) > 40 else pr.title,
            status_str,
            failed_str,
        )

    console.print(table)

    # Summary
    console.print()
    if state.prs_failing > 0:
        print_warning(f"{state.prs_failing} PR(s) with failing CI")
        console.print(
            "[dim]Run [cyan]claude-workflow ci:fix[/cyan] to auto-fix failures[/dim]"
        )
    elif state.prs_pending > 0:
        print_info(f"{state.prs_pending} PR(s) with pending checks")
    else:
        print_success("All PRs passing!")

    return state


async def fix_failing_pr(
    pr_number: int,
    cwd: Path | None = None,
    max_attempts: int = 3,
    repo: str | None = None,
) -> CIFixResult:
    """Fix CI failures for a specific PR.

    Args:
        pr_number: The PR number to fix
        cwd: Working directory
        max_attempts: Maximum fix attempts
        repo: Repository in 'owner/repo' format

    Returns:
        CIFixResult with the outcome
    """
    working_dir = cwd or Path.cwd()
    start_time = time.time()

    print_phase_header(1, 2, f"Analyzing PR #{pr_number}")

    # Get PR with checks
    pr = get_pr_with_checks(pr_number, working_dir, repo)

    if not pr:
        return CIFixResult(
            pr_number=pr_number,
            pr_title="Unknown",
            success=False,
            message="PR not found",
        )

    if not pr.is_ci_failing:
        return CIFixResult(
            pr_number=pr.number,
            pr_title=pr.title,
            success=True,
            message=f"CI is not failing (status: {pr.ci_status})",
        )

    # Auto-switch to the correct repo if PR is from a different repo
    current_repo = get_github_repo(working_dir)
    pr_repo = pr.repo or repo

    # Need to switch repos if PR has a repo AND (current repo unknown OR different from PR repo)
    if pr_repo and (not current_repo or pr_repo.lower() != current_repo.lower()):
        print_info(f"PR is from {pr_repo}, searching for local repo...")
        found_repo_dir = find_repo_directory(pr_repo)
        if found_repo_dir:
            print_success(f"Found repo at {found_repo_dir}")
            working_dir = found_repo_dir
        else:
            return CIFixResult(
                pr_number=pr.number,
                pr_title=pr.title,
                success=False,
                message=f"Could not find local repo for {pr_repo}. Clone it to ~/repos or set CLAUDE_WORKFLOW_REPO_PATHS.",
            )

    failed_checks = get_failed_checks(pr)
    print_info(f"PR: {pr.title}")
    print_warning(f"Failed checks: {', '.join(c.name for c in failed_checks)}")

    # Get failure logs
    print_status("Fetching CI logs...", "running")
    logs = get_failed_ci_logs(pr.number, cwd=working_dir, repo=pr.repo or repo)

    if "Could not retrieve" in logs or len(logs) < 50:
        return CIFixResult(
            pr_number=pr.number,
            pr_title=pr.title,
            success=False,
            message="Could not retrieve CI failure logs",
        )

    print_success(f"Retrieved {len(logs)} characters of logs")

    # Create worktree for isolated development (won't affect user's working directory)
    print_phase_header(2, 2, "Fixing CI Failures")
    print_git_operation("Creating worktree for PR branch", pr.branch)

    worktree_path = create_worktree_for_existing_branch(pr.branch, working_dir)
    if not worktree_path:
        return CIFixResult(
            pr_number=pr.number,
            pr_title=pr.title,
            success=False,
            message="Failed to create worktree for PR branch",
        )

    worktree_dir = worktree_path

    # Merge main/master into our branch before attempting fixes (no force push needed)
    main_branch = get_main_branch(worktree_dir)
    print_git_operation(f"Merging origin/{main_branch} into branch")
    run_git(["fetch", "origin", main_branch], worktree_dir)
    success, merge_output = run_git(["merge", f"origin/{main_branch}", "--no-edit"], worktree_dir)

    if not success and "conflict" in merge_output.lower():
        # Use debugger agent to resolve conflicts
        print_warning("Merge conflicts detected, using AI to resolve...")
        await run_agent(
            agent_name="debugger",
            prompt=f"""Resolve the git merge conflicts in this repository.

The branch is merging origin/{main_branch} and there are conflicts.

## Instructions
1. Run `git status` to see which files have conflicts
2. For each conflicted file, open it and resolve the conflict markers (<<<<<<<, =======, >>>>>>>)
3. Choose the correct resolution based on the intent of both changes
4. After resolving each file, run `git add <file>`
5. Once all conflicts are resolved, run `git commit --no-edit` to complete the merge
6. Do NOT push - just complete the merge

If the conflicts are too complex to resolve automatically, run `git merge --abort` and report the issue.""",
            cwd=worktree_dir,
        )

        # Check if merge completed
        _, status_output = run_git(["status"], worktree_dir)
        if "you have unmerged paths" in status_output.lower():
            # Merge still in progress, abort it
            run_git(["merge", "--abort"], worktree_dir)
            remove_worktree(worktree_path, working_dir)
            return CIFixResult(
                pr_number=pr.number,
                pr_title=pr.title,
                success=False,
                message=f"Could not resolve merge conflicts with {main_branch}",
            )
        print_success("Merge conflicts resolved")
    elif not success:
        # Merge failed for other reason
        run_git(["merge", "--abort"], worktree_dir)
        remove_worktree(worktree_path, working_dir)
        return CIFixResult(
            pr_number=pr.number,
            pr_title=pr.title,
            success=False,
            message=f"Merge of {main_branch} failed: {merge_output}",
        )
    else:
        print_success(f"Merged origin/{main_branch}")

    # Attempt fixes
    for attempt in range(1, max_attempts + 1):
        print_status(f"Fix attempt {attempt}/{max_attempts}...", "running")

        # Build prompt with failure logs
        fix_prompt = _build_ci_fix_prompt(pr, failed_checks, logs)

        # Run debugger agent
        result = await run_agent(
            agent_name="debugger",
            prompt=fix_prompt,
            cwd=worktree_dir,
        )

        if not result.success:
            print_warning(f"Attempt {attempt} failed: agent error")
            continue

        # Check if changes were made
        if not has_uncommitted_changes(worktree_dir):
            print_warning(f"Attempt {attempt}: No changes made by debugger")
            continue

        # Commit and push
        commit_message = f"fix(ci): Fix CI failures for PR #{pr.number}\n\nAuto-fixed by Claude CI Monitor"
        print_git_operation("Committing fix")

        if not commit_changes(commit_message, worktree_dir):
            print_warning("Failed to commit changes")
            continue

        print_git_operation("Pushing fix", pr.branch)
        if not push_branch(pr.branch, worktree_dir):
            # Clean up worktree before failing
            print_git_operation("Cleaning up worktree")
            remove_worktree(worktree_path, working_dir)
            return CIFixResult(
                pr_number=pr.number,
                pr_title=pr.title,
                success=False,
                message="Failed to push fix",
            )

        duration = time.time() - start_time
        print_success(f"Fix pushed in {duration:.1f}s")

        # Clean up worktree after success
        print_git_operation("Cleaning up worktree")
        remove_worktree(worktree_path, working_dir)

        return CIFixResult(
            pr_number=pr.number,
            pr_title=pr.title,
            success=True,
            message=f"Fix pushed after {attempt} attempt(s)",
            commit_pushed=True,
        )

    # Clean up worktree after all attempts failed
    print_git_operation("Cleaning up worktree")
    remove_worktree(worktree_path, working_dir)

    return CIFixResult(
        pr_number=pr.number,
        pr_title=pr.title,
        success=False,
        message=f"Could not fix after {max_attempts} attempts",
    )


async def fix_all_failing_prs(cwd: Path | None = None) -> CIMonitorState:
    """Check all PRs and fix any with failing CI.

    Args:
        cwd: Working directory

    Returns:
        CIMonitorState with results of all fix attempts
    """
    working_dir = cwd or Path.cwd()
    state = CIMonitorState()

    print_phase_header(1, 2, "Scanning PRs")
    print_status("Fetching your open PRs...", "running")

    prs = get_all_prs_with_status(working_dir)
    state.prs_checked = len(prs)

    if not prs:
        print_info("No open PRs found")
        return state

    # Count and identify failing PRs
    failing_prs = [pr for pr in prs if pr.is_ci_failing]
    state.prs_failing = len(failing_prs)
    state.prs_passing = sum(1 for pr in prs if pr.is_ci_passing)
    state.prs_pending = sum(1 for pr in prs if pr.ci_status == "pending")

    if not failing_prs:
        print_success(f"All {len(prs)} PRs are passing or pending!")
        return state

    print_warning(f"Found {len(failing_prs)} PR(s) with failing CI")

    # Fix each failing PR
    print_phase_header(2, 2, "Fixing Failing PRs")

    for i, pr in enumerate(failing_prs, 1):
        console.print(f"\n[bold]({i}/{len(failing_prs)}) Fixing {pr.display_name}[/bold]")

        result = await fix_failing_pr(pr.number, working_dir, repo=pr.repo)
        state.fix_results.append(result)

        if result.success and result.commit_pushed:
            print_success(f"PR #{pr.number}: {result.message}")
        else:
            print_error(f"PR #{pr.number}: {result.message}")

    # Summary
    console.print()
    successful = sum(1 for r in state.fix_results if r.success and r.commit_pushed)
    failed = len(state.fix_results) - successful

    if successful > 0:
        print_success(f"Fixed {successful} PR(s)")
    if failed > 0:
        print_warning(f"Could not fix {failed} PR(s)")

    return state


def _build_ci_fix_prompt(
    pr: PullRequest, failed_checks: list[CICheck], logs: str
) -> str:
    """Build the prompt for the debugger agent to fix CI failures."""
    # Truncate logs if too long
    max_log_length = 15000
    if len(logs) > max_log_length:
        logs = logs[:max_log_length] + "\n\n... (logs truncated)"

    prompt = f"""Fix the CI failures for this pull request.

## Pull Request
- **Number**: #{pr.number}
- **Title**: {pr.title}
- **Branch**: {pr.branch}

## Failed CI Checks
"""

    for check in failed_checks:
        prompt += f"- {check.name}"
        if check.url:
            prompt += f" ({check.url})"
        prompt += "\n"

    prompt += f"""

## CI Failure Logs
```
{logs}
```

## Instructions
1. Analyze ALL the CI failure logs above
2. Identify the root cause of EACH failure
3. Fix ALL issues in this single run - do not stop after fixing one
4. Do NOT refactor unrelated code
5. Focus on making ALL CI checks pass

Common CI failures and how to fix them:
- **Type errors**: Fix type annotations or add type guards
- **Lint errors**: Fix formatting, imports, or style issues
- **Test failures**: Fix the failing test or the code it tests
- **Build errors**: Fix import issues, missing dependencies, or syntax errors

CRITICAL:
- Fix ALL issues, not just one - iterate through every error in the logs
- Only fix issues that are causing CI to fail
- Do not make unrelated changes
- If you're unsure about a fix, make the safest minimal change
- Do NOT commit or push changes - just make the code fixes and leave them uncommitted
- After making fixes, run the relevant commands (pytest, npm test, etc.) to verify ALL issues are resolved
"""

    return prompt

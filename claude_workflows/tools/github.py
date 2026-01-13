"""GitHub operations for PR and CI monitoring."""

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from rich.console import Console

console = Console()


@dataclass
class CICheck:
    """Represents a CI check status."""

    name: str
    status: str  # "success", "failure", "pending", "skipped"
    conclusion: str | None  # "success", "failure", "skipped", "cancelled", etc.
    url: str | None = None


@dataclass
class PullRequest:
    """Represents a GitHub pull request."""

    number: int
    title: str
    url: str
    branch: str
    base_branch: str
    state: str  # "open", "closed", "merged"
    repo: str = ""  # "owner/repo" format
    checks: list[CICheck] = field(default_factory=list)
    ci_status: str = "unknown"  # "passing", "failing", "pending"

    @property
    def is_ci_failing(self) -> bool:
        return self.ci_status == "failing"

    @property
    def is_ci_passing(self) -> bool:
        return self.ci_status == "passing"

    @property
    def display_name(self) -> str:
        """Short display name for the PR."""
        if self.repo:
            return f"{self.repo}#{self.number}"
        return f"#{self.number}"


def run_gh(args: list[str], cwd: Path | None = None) -> tuple[bool, str]:
    """Run a gh CLI command."""
    try:
        result = subprocess.run(
            ["gh", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
        )
        return True, result.stdout.strip()
    except subprocess.CalledProcessError as e:
        return False, e.stderr.strip()
    except FileNotFoundError:
        return False, "gh CLI not found. Install it from https://cli.github.com/"


def get_my_prs(cwd: Path | None = None, repo: str | None = None) -> list[PullRequest]:
    """Get all open PRs authored by the current user.

    If repo is specified, only lists PRs for that repo.
    Otherwise, searches all repos the user has access to.

    Args:
        cwd: Working directory (not used when searching globally)
        repo: Optional repo in 'owner/repo' format to filter

    Returns:
        List of PullRequest objects
    """
    if repo:
        # List PRs for a specific repo
        success, output = run_gh(
            [
                "pr",
                "list",
                "--repo",
                repo,
                "--author",
                "@me",
                "--state",
                "open",
                "--json",
                "number,title,url,headRefName,baseRefName,state",
            ],
            cwd,
        )
    else:
        # Search all repos for user's PRs
        # Note: gh search prs has different fields than gh pr list
        success, output = run_gh(
            [
                "search",
                "prs",
                "--author",
                "@me",
                "--state",
                "open",
                "--json",
                "number,title,repository",
            ],
            cwd,
        )

    if not success:
        if "gh auth" in output.lower() or "authentication" in output.lower():
            console.print("[red]GitHub CLI not authenticated.[/red]")
            console.print("[dim]Run: gh auth login[/dim]")
        else:
            console.print(f"[red]Failed to list PRs: {output}[/red]")
        return []

    try:
        prs_data = json.loads(output)
    except json.JSONDecodeError:
        console.print("[red]Failed to parse PR data[/red]")
        return []

    prs = []
    for pr_data in prs_data:
        # Handle both formats (pr list vs search prs)
        if "repository" in pr_data:
            # From search - extract repo info
            repo_info = pr_data.get("repository", {})
            repo_name = repo_info.get("nameWithOwner", "unknown/unknown")
            # Search doesn't return branch info, will be fetched later if needed
            branch = "unknown"
            base_branch = "main"
            # Build URL from repo and number
            url = f"https://github.com/{repo_name}/pull/{pr_data['number']}"
        else:
            # From pr list
            repo_name = repo or "unknown"
            branch = pr_data.get("headRefName", "unknown")
            base_branch = pr_data.get("baseRefName", "main")
            url = pr_data.get("url", "")

        pr = PullRequest(
            number=pr_data["number"],
            title=pr_data["title"],
            url=url,
            branch=branch,
            base_branch=base_branch,
            state=pr_data.get("state", "open"),
            repo=repo_name,
        )
        prs.append(pr)

    return prs


def get_pr_checks(
    pr_number: int, cwd: Path | None = None, repo: str | None = None
) -> list[CICheck]:
    """Get CI checks status for a PR.

    Args:
        pr_number: The PR number
        cwd: Working directory
        repo: Repository in 'owner/repo' format

    Returns:
        List of CICheck objects
    """
    # Available fields: bucket, completedAt, description, event, link, name, startedAt, state, workflow
    args = [
        "pr",
        "checks",
        str(pr_number),
        "--json",
        "name,state,link,workflow",
    ]
    if repo:
        args.extend(["--repo", repo])

    success, output = run_gh(args, cwd)

    if not success:
        # Don't print error for every PR, just return empty
        return []

    try:
        checks_data = json.loads(output)
    except json.JSONDecodeError:
        return []

    checks = []
    for check_data in checks_data:
        # Map state to conclusion:
        # state can be: PENDING, SUCCESS, FAILURE, ERROR, etc.
        state = check_data.get("state", "").upper()
        if state == "SUCCESS":
            conclusion = "success"
        elif state in ("FAILURE", "ERROR"):
            conclusion = "failure"
        elif state == "PENDING":
            conclusion = None  # Still running
        else:
            conclusion = state.lower() if state else None

        check = CICheck(
            name=check_data.get("name", "unknown"),
            status=state.lower() if state else "unknown",
            conclusion=conclusion,
            url=check_data.get("link"),
        )
        checks.append(check)

    return checks


def get_pr_with_checks(
    pr_number: int, cwd: Path | None = None, repo: str | None = None
) -> PullRequest | None:
    """Get a PR with its CI check status.

    Args:
        pr_number: The PR number
        cwd: Working directory
        repo: Repository in 'owner/repo' format

    Returns:
        PullRequest with checks populated, or None if not found
    """
    # Get PR details
    args = [
        "pr",
        "view",
        str(pr_number),
        "--json",
        "number,title,url,headRefName,baseRefName,state",
    ]
    if repo:
        args.extend(["--repo", repo])

    success, output = run_gh(args, cwd)

    if not success:
        console.print(f"[red]Failed to get PR #{pr_number}: {output}[/red]")
        return None

    try:
        pr_data = json.loads(output)
    except json.JSONDecodeError:
        console.print("[red]Failed to parse PR data[/red]")
        return None

    pr = PullRequest(
        number=pr_data["number"],
        title=pr_data["title"],
        url=pr_data["url"],
        branch=pr_data["headRefName"],
        base_branch=pr_data["baseRefName"],
        state=pr_data["state"],
        repo=repo or "",
    )

    # Get checks
    pr.checks = get_pr_checks(pr_number, cwd, repo)

    # Determine overall CI status
    if not pr.checks:
        pr.ci_status = "unknown"
    elif any(c.conclusion == "failure" for c in pr.checks):
        pr.ci_status = "failing"
    elif any(c.status == "pending" or c.status == "in_progress" for c in pr.checks):
        pr.ci_status = "pending"
    elif all(
        c.conclusion in ("success", "skipped", "neutral") for c in pr.checks if c.conclusion
    ):
        pr.ci_status = "passing"
    else:
        pr.ci_status = "unknown"

    return pr


def get_all_prs_with_status(
    cwd: Path | None = None, repo: str | None = None
) -> list[PullRequest]:
    """Get all open PRs with their CI status.

    Args:
        cwd: Working directory
        repo: Optional repo filter in 'owner/repo' format

    Returns:
        List of PullRequest objects with checks populated
    """
    prs = get_my_prs(cwd, repo)

    for pr in prs:
        # Use the PR's repo for getting checks
        pr.checks = get_pr_checks(pr.number, cwd, pr.repo or repo)

        # Determine overall CI status
        if not pr.checks:
            pr.ci_status = "unknown"
        elif any(c.conclusion == "failure" for c in pr.checks):
            pr.ci_status = "failing"
        elif any(c.status == "pending" or c.status == "in_progress" for c in pr.checks):
            pr.ci_status = "pending"
        elif all(
            c.conclusion in ("success", "skipped", "neutral")
            for c in pr.checks
            if c.conclusion
        ):
            pr.ci_status = "passing"
        else:
            pr.ci_status = "unknown"

    return prs


def get_failed_checks(pr: PullRequest) -> list[CICheck]:
    """Get only the failed checks for a PR."""
    return [c for c in pr.checks if c.conclusion == "failure"]


def get_failed_ci_logs(
    pr_number: int,
    check_name: str | None = None,
    cwd: Path | None = None,
    repo: str | None = None,
) -> str:
    """Get the CI failure logs for a PR.

    Uses `gh run view` to fetch the logs from failed workflow runs.

    Args:
        pr_number: The PR number
        check_name: Optional specific check name to get logs for
        cwd: Working directory
        repo: Repository in 'owner/repo' format

    Returns:
        The failure logs as a string
    """
    # First, get the workflow runs for this PR
    args = [
        "pr",
        "checks",
        str(pr_number),
        "--json",
        "name,conclusion,detailsUrl",
    ]
    if repo:
        args.extend(["--repo", repo])

    success, output = run_gh(args, cwd)

    if not success:
        return f"Failed to get checks: {output}"

    try:
        checks = json.loads(output)
    except json.JSONDecodeError:
        return "Failed to parse checks data"

    # Find failed checks
    failed_checks = [c for c in checks if c.get("conclusion") == "failure"]

    if not failed_checks:
        return "No failed checks found"

    # If specific check requested, filter
    if check_name:
        failed_checks = [c for c in failed_checks if c.get("name") == check_name]
        if not failed_checks:
            return f"Check '{check_name}' not found or not failing"

    logs = []
    for check in failed_checks:
        details_url = check.get("detailsUrl", "")
        check_name_str = check.get("name", "unknown")

        # Extract run ID from URL if it's a GitHub Actions run
        # URL format: https://github.com/owner/repo/actions/runs/123456789/job/...
        if "/actions/runs/" in details_url:
            try:
                run_id = details_url.split("/actions/runs/")[1].split("/")[0]

                # Get the failed jobs for this run
                run_args = ["run", "view", run_id, "--json", "jobs"]
                if repo:
                    run_args.extend(["--repo", repo])

                success, jobs_output = run_gh(run_args, cwd)

                if success:
                    jobs_data = json.loads(jobs_output)
                    failed_jobs = [
                        j
                        for j in jobs_data.get("jobs", [])
                        if j.get("conclusion") == "failure"
                    ]

                    for job in failed_jobs:
                        job_id = job.get("databaseId")
                        if job_id:
                            # Get logs for this specific job
                            log_args = ["run", "view", "--job", str(job_id), "--log-failed"]
                            if repo:
                                log_args.extend(["--repo", repo])

                            success, log_output = run_gh(log_args, cwd)
                            if success and log_output:
                                logs.append(f"=== {check_name_str} - {job.get('name', 'unknown job')} ===")
                                logs.append(log_output)
                                logs.append("")
            except (IndexError, json.JSONDecodeError):
                pass

        # Fallback: try to get logs using the run list
        if not logs:
            list_args = ["run", "list", "--branch", f"pr/{pr_number}", "--json", "databaseId,conclusion,name"]
            if repo:
                list_args.extend(["--repo", repo])

            success, runs_output = run_gh(list_args, cwd)

            if success:
                try:
                    runs = json.loads(runs_output)
                    failed_runs = [r for r in runs if r.get("conclusion") == "failure"]

                    for run in failed_runs[:3]:  # Limit to 3 most recent
                        run_id = run.get("databaseId")
                        if run_id:
                            view_args = ["run", "view", str(run_id), "--log-failed"]
                            if repo:
                                view_args.extend(["--repo", repo])

                            success, log_output = run_gh(view_args, cwd)
                            if success and log_output:
                                logs.append(f"=== {run.get('name', 'unknown')} ===")
                                logs.append(log_output)
                                logs.append("")
                except json.JSONDecodeError:
                    pass

    if not logs:
        return "Could not retrieve failure logs. Check the GitHub Actions UI directly."

    return "\n".join(logs)


def checkout_pr_branch(pr_number: int, cwd: Path | None = None) -> bool:
    """Checkout the branch for a PR.

    Args:
        pr_number: The PR number
        cwd: Working directory

    Returns:
        True if checkout succeeded
    """
    success, output = run_gh(["pr", "checkout", str(pr_number)], cwd)

    if not success:
        console.print(f"[red]Failed to checkout PR #{pr_number}: {output}[/red]")
        return False

    console.print(f"[green]Checked out PR #{pr_number}[/green]")
    return True


def get_pr_branch(pr_number: int, cwd: Path | None = None) -> str | None:
    """Get the branch name for a PR.

    Args:
        pr_number: The PR number
        cwd: Working directory

    Returns:
        Branch name or None if not found
    """
    success, output = run_gh(
        ["pr", "view", str(pr_number), "--json", "headRefName"],
        cwd,
    )

    if not success:
        return None

    try:
        data = json.loads(output)
        return data.get("headRefName")
    except json.JSONDecodeError:
        return None

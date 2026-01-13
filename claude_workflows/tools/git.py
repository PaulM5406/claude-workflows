"""Git operations for workflow orchestration using worktrees."""

import re
import subprocess
from pathlib import Path

from rich.console import Console

from ..config import get_repo_search_paths

console = Console()

# Default worktree location (sibling to repo)
WORKTREE_BASE = ".worktrees"


def run_git(args: list[str], cwd: Path | None = None) -> tuple[bool, str]:
    """Run a git command."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
        )
        return True, result.stdout.strip()
    except subprocess.CalledProcessError as e:
        return False, e.stderr.strip()


def get_repo_root(cwd: Path | None = None) -> Path | None:
    """Get the git repository root directory."""
    success, output = run_git(["rev-parse", "--show-toplevel"], cwd)
    if success:
        return Path(output)
    return None


def get_repo_name(cwd: Path | None = None) -> str:
    """Get the repository name."""
    repo_root = get_repo_root(cwd)
    return repo_root.name if repo_root else "unknown"


def get_github_repo(cwd: Path | None = None) -> str | None:
    """Get the GitHub repo identifier (owner/repo) from git remote.

    Returns:
        String like 'owner/repo' or None if not a GitHub repo
    """
    success, output = run_git(["remote", "get-url", "origin"], cwd)
    if not success:
        return None

    # Parse various GitHub URL formats:
    # - git@github.com:owner/repo.git
    # - https://github.com/owner/repo.git
    # - https://github.com/owner/repo
    match = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?$", output)
    if match:
        return match.group(1)

    return None


def find_repo_directory(github_repo: str) -> Path | None:
    """Find the local directory for a GitHub repo.

    Assumes local repo directory name matches the remote repo name.
    Searches configured repo paths (~/repos by default).

    Args:
        github_repo: GitHub repo in 'owner/repo' format

    Returns:
        Path to the repo directory, or None if not found
    """
    if not github_repo:
        return None

    # Extract just the repo name (without owner)
    repo_name = github_repo.split("/")[-1]

    for base_path in get_repo_search_paths():
        if not base_path.exists():
            continue

        # Direct match: ~/repos/repo-name
        candidate = base_path / repo_name
        if candidate.exists() and candidate.is_dir():
            # Verify it's a git repo
            if (candidate / ".git").exists():
                return candidate

    return None


def get_main_branch(cwd: Path | None = None) -> str:
    """Detect the main branch name (main or master)."""
    success, _ = run_git(["rev-parse", "--verify", "main"], cwd)
    return "main" if success else "master"


def create_worktree(branch_name: str, cwd: Path | None = None) -> Path | None:
    """Create a git worktree for the branch.

    Creates a worktree in a sibling directory to avoid polluting the main repo.
    Location: repo_parent/.worktrees/repo_name/branch_name

    Args:
        branch_name: Name for the new branch
        cwd: Working directory (main repo)

    Returns:
        Path to the worktree directory, or None if failed
    """
    repo_root = get_repo_root(cwd)
    if not repo_root:
        console.print("[red]Not in a git repository[/red]")
        return None

    main_branch = get_main_branch(cwd)

    # Fetch latest
    console.print(f"  [dim]Fetching latest from origin/{main_branch}...[/dim]")
    run_git(["fetch", "origin", main_branch], repo_root)

    # Worktree location
    worktree_base = repo_root.parent / WORKTREE_BASE / repo_root.name
    worktree_path = worktree_base / branch_name.replace("/", "-")

    # Clean up existing worktree
    if worktree_path.exists():
        console.print("  [yellow]Removing existing worktree...[/yellow]")
        run_git(["worktree", "remove", "--force", str(worktree_path)], repo_root)

    # Create worktree with new branch from origin/main
    console.print(
        f"  [dim]Creating worktree at {worktree_path.relative_to(repo_root.parent)}...[/dim]"
    )
    success, output = run_git(
        [
            "worktree",
            "add",
            "-b",
            branch_name,
            str(worktree_path),
            f"origin/{main_branch}",
        ],
        repo_root,
    )

    if not success:
        # Branch might exist, try without -b
        success, output = run_git(
            ["worktree", "add", str(worktree_path), branch_name],
            repo_root,
        )

    if not success:
        console.print(f"[red]Failed to create worktree: {output}[/red]")
        return None

    console.print(f"[green]Worktree: {worktree_path}[/green]")
    console.print(f"[green]Branch: {branch_name}[/green]")

    return worktree_path


def create_worktree_for_existing_branch(
    branch_name: str, cwd: Path | None = None, repo: str | None = None
) -> Path | None:
    """Create a git worktree for an existing remote branch.

    Unlike create_worktree() which creates a new branch from main,
    this checks out an existing branch (e.g., a PR branch) into a worktree.

    Args:
        branch_name: Name of the existing branch to checkout
        cwd: Working directory (main repo)
        repo: Optional repo in 'owner/repo' format (for cross-repo PRs)

    Returns:
        Path to the worktree directory, or None if failed
    """
    repo_root = get_repo_root(cwd)
    if not repo_root:
        console.print("[red]Not in a git repository[/red]")
        return None

    # Fetch the specific branch to ensure we have it
    console.print(f"  [dim]Fetching branch {branch_name} from origin...[/dim]")
    # Fetch with refspec to ensure we get the branch
    success, _ = run_git(
        ["fetch", "origin", f"{branch_name}:{branch_name}"],
        repo_root,
    )
    if not success:
        # Try fetching all and then the branch might be available
        run_git(["fetch", "origin"], repo_root)

    # Worktree location
    worktree_base = repo_root.parent / WORKTREE_BASE / repo_root.name
    worktree_path = worktree_base / f"ci-fix-{branch_name.replace('/', '-')}"

    # Clean up existing worktree
    if worktree_path.exists():
        console.print("  [yellow]Removing existing worktree...[/yellow]")
        run_git(["worktree", "remove", "--force", str(worktree_path)], repo_root)

    # Also prune any stale worktree entries
    run_git(["worktree", "prune"], repo_root)

    # Create worktree - try multiple approaches
    console.print(
        f"  [dim]Creating worktree at {worktree_path.relative_to(repo_root.parent)}...[/dim]"
    )

    # Approach 1: Use the local branch we just fetched
    success, output = run_git(
        ["worktree", "add", str(worktree_path), branch_name],
        repo_root,
    )

    if not success:
        # Approach 2: Create worktree tracking the remote branch
        success, output = run_git(
            [
                "worktree",
                "add",
                "--track",
                "-b",
                branch_name,
                str(worktree_path),
                f"origin/{branch_name}",
            ],
            repo_root,
        )

    if not success:
        # Approach 3: Create worktree in detached HEAD from remote
        success, output = run_git(
            ["worktree", "add", "--detach", str(worktree_path), f"origin/{branch_name}"],
            repo_root,
        )
        if success:
            # Create and checkout the branch in the worktree
            run_git(["checkout", "-B", branch_name], worktree_path)
            run_git(["branch", "--set-upstream-to", f"origin/{branch_name}"], worktree_path)

    if not success:
        console.print(f"[red]Failed to create worktree: {output}[/red]")
        return None

    console.print(f"[green]Worktree: {worktree_path}[/green]")
    console.print(f"[green]Branch: {branch_name}[/green]")

    return worktree_path


def remove_worktree(worktree_path: Path, cwd: Path | None = None) -> bool:
    """Remove a git worktree."""
    repo_root = get_repo_root(cwd) or cwd
    success, output = run_git(
        ["worktree", "remove", "--force", str(worktree_path)],
        repo_root,
    )
    if success:
        console.print(f"[green]Removed worktree: {worktree_path}[/green]")
    return success


def list_worktrees(cwd: Path | None = None) -> list[dict]:
    """List all worktrees for the repository."""
    success, output = run_git(["worktree", "list", "--porcelain"], cwd)
    if not success:
        return []

    worktrees = []
    current: dict = {}

    for line in output.split("\n"):
        if line.startswith("worktree "):
            if current:
                worktrees.append(current)
            current = {"path": line[9:]}
        elif line.startswith("branch "):
            current["branch"] = line[7:].replace("refs/heads/", "")

    if current:
        worktrees.append(current)

    return worktrees


def commit_changes(message: str, cwd: Path | None = None) -> bool:
    """Stage and commit all changes."""
    run_git(["add", "-A"], cwd)

    success, output = run_git(["status", "--porcelain"], cwd)
    if not output:
        console.print("[yellow]No changes to commit[/yellow]")
        return True

    full_message = f"""{message}

Generated with Claude Workflow Orchestrator

Co-Authored-By: Claude <noreply@anthropic.com>"""

    success, output = run_git(["commit", "-m", full_message], cwd)
    if not success:
        console.print(f"[red]Failed to commit: {output}[/red]")
        return False

    console.print("[green]Changes committed[/green]")
    return True


# Protected branches that cannot be pushed to directly
PROTECTED_BRANCHES = {"main", "master", "develop", "production", "staging"}


def push_branch(branch_name: str, cwd: Path | None = None) -> bool:
    """Push branch to remote.

    Args:
        branch_name: Name of the branch to push
        cwd: Working directory

    Returns:
        True if push succeeded, False otherwise
    """
    # Safety check: never push directly to protected branches
    if branch_name.lower() in PROTECTED_BRANCHES:
        console.print(
            f"[red]BLOCKED: Cannot push directly to protected branch '{branch_name}'[/red]"
        )
        console.print(
            "[yellow]Create a feature branch and submit a PR instead.[/yellow]"
        )
        return False

    success, output = run_git(["push", "-u", "origin", branch_name], cwd)
    if not success:
        console.print(f"[red]Failed to push: {output}[/red]")
        return False
    console.print(f"[green]Pushed branch: {branch_name}[/green]")
    return True


def create_pr(title: str, body: str, cwd: Path | None = None) -> str | None:
    """Create a pull request using gh CLI."""
    try:
        result = subprocess.run(
            ["gh", "pr", "create", "--title", title, "--body", body],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=True,
        )
        pr_url = result.stdout.strip()
        console.print(f"[green]Created PR: {pr_url}[/green]")
        return pr_url
    except subprocess.CalledProcessError as e:
        console.print(f"[red]Failed to create PR: {e.stderr}[/red]")
        return None


def get_changed_files(base: str = "main", cwd: Path | None = None) -> list[str]:
    """Get list of changed files compared to base."""
    success, output = run_git(["diff", "--name-only", f"origin/{base}...HEAD"], cwd)
    if not success:
        success, output = run_git(["diff", "--name-only", f"{base}...HEAD"], cwd)
    return [f for f in output.split("\n") if f] if success else []


def get_current_branch(cwd: Path | None = None) -> str:
    """Get the current branch name."""
    success, output = run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd)
    return output if success else ""


def has_uncommitted_changes(cwd: Path | None = None) -> bool:
    """Check if there are any uncommitted changes (staged or unstaged).

    Args:
        cwd: Working directory to check

    Returns:
        True if there are changes, False if working directory is clean
    """
    # Stage all changes first to catch new files
    run_git(["add", "-A"], cwd)
    success, output = run_git(["status", "--porcelain"], cwd)
    return bool(output.strip()) if success else False


# Legacy - use create_worktree instead
def create_branch(branch_name: str, cwd: Path | None = None) -> bool:
    """DEPRECATED: Use create_worktree() instead."""
    main_branch = get_main_branch(cwd)
    run_git(["checkout", main_branch], cwd)
    run_git(["pull"], cwd)
    success, output = run_git(["checkout", "-b", branch_name], cwd)
    if not success:
        console.print(f"[red]Failed to create branch: {output}[/red]")
        return False
    console.print(f"[green]Created branch: {branch_name}[/green]")
    return True

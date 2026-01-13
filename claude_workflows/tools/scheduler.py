"""Scheduler management for CI monitoring on macOS.

Supports both launchd (recommended) and cron.
"""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console

console = Console()

# launchd plist template
LAUNCHD_PLIST_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{label}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{python_path}</string>
        <string>-m</string>
        <string>claude_workflows.cli</string>
        <string>ci:fix</string>
        <string>--cwd</string>
        <string>{repo_path}</string>
    </array>
    <key>WorkingDirectory</key>
    <string>{repo_path}</string>
    <key>StartInterval</key>
    <integer>{interval_seconds}</integer>
    <key>StandardOutPath</key>
    <string>{log_path}</string>
    <key>StandardErrorPath</key>
    <string>{log_path}</string>
    <key>RunAtLoad</key>
    <true/>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>{path_env}</string>
        <key>HOME</key>
        <string>{home}</string>
    </dict>
</dict>
</plist>
"""

CRON_COMMENT = "# claude-workflow ci:fix for {repo_name}"


@dataclass
class SchedulerStatus:
    """Status of the CI monitor scheduler."""

    enabled: bool
    scheduler_type: str  # "launchd", "cron", or "none"
    interval_minutes: int | None
    repo_path: str | None
    log_path: str | None
    details: str = ""


def get_launchd_label(repo_path: Path) -> str:
    """Generate a unique launchd label for the repo."""
    repo_name = repo_path.name.replace(" ", "-").lower()
    return f"com.claude-workflow.ci-monitor.{repo_name}"


def get_launchd_plist_path(repo_path: Path) -> Path:
    """Get the path to the launchd plist file."""
    label = get_launchd_label(repo_path)
    return Path.home() / "Library" / "LaunchAgents" / f"{label}.plist"


def get_log_path(repo_path: Path) -> Path:
    """Get the path to the log file."""
    log_dir = Path.home() / ".claude" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    repo_name = repo_path.name.replace(" ", "-").lower()
    return log_dir / f"ci-monitor-{repo_name}.log"


def get_scheduler_status(repo_path: Path | None = None) -> SchedulerStatus:
    """Check if CI monitoring is enabled for a repo."""
    repo_path = repo_path or Path.cwd()

    # Check launchd first
    plist_path = get_launchd_plist_path(repo_path)
    if plist_path.exists():
        label = get_launchd_label(repo_path)

        # Check if loaded
        result = subprocess.run(
            ["launchctl", "list", label],
            capture_output=True,
            text=True,
        )
        is_loaded = result.returncode == 0

        # Parse interval from plist
        interval = _parse_plist_interval(plist_path)

        return SchedulerStatus(
            enabled=is_loaded,
            scheduler_type="launchd",
            interval_minutes=interval // 60 if interval else None,
            repo_path=str(repo_path),
            log_path=str(get_log_path(repo_path)),
            details=f"Loaded: {is_loaded}, Plist: {plist_path}",
        )

    # Check cron
    cron_entry = _find_cron_entry(repo_path)
    if cron_entry:
        interval = _parse_cron_interval(cron_entry)
        return SchedulerStatus(
            enabled=True,
            scheduler_type="cron",
            interval_minutes=interval,
            repo_path=str(repo_path),
            log_path=None,
            details=f"Cron: {cron_entry}",
        )

    return SchedulerStatus(
        enabled=False,
        scheduler_type="none",
        interval_minutes=None,
        repo_path=str(repo_path),
        log_path=None,
    )


def enable_launchd(
    repo_path: Path | None = None,
    interval_minutes: int = 15,
) -> bool:
    """Enable CI monitoring using launchd (recommended for macOS).

    Args:
        repo_path: Repository to monitor
        interval_minutes: Check interval in minutes

    Returns:
        True if successful
    """
    repo_path = (repo_path or Path.cwd()).resolve()
    plist_path = get_launchd_plist_path(repo_path)
    label = get_launchd_label(repo_path)
    log_path = get_log_path(repo_path)

    # Create plist directory if needed
    plist_path.parent.mkdir(parents=True, exist_ok=True)

    # Get Python path
    python_path = sys.executable

    # Get PATH environment
    path_env = os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin")

    # Generate plist content
    plist_content = LAUNCHD_PLIST_TEMPLATE.format(
        label=label,
        python_path=python_path,
        repo_path=str(repo_path),
        interval_seconds=interval_minutes * 60,
        log_path=str(log_path),
        path_env=path_env,
        home=str(Path.home()),
    )

    # Unload existing if present
    if plist_path.exists():
        subprocess.run(
            ["launchctl", "unload", str(plist_path)],
            capture_output=True,
        )

    # Write plist
    plist_path.write_text(plist_content)
    console.print(f"[dim]Created: {plist_path}[/dim]")

    # Load the agent
    result = subprocess.run(
        ["launchctl", "load", str(plist_path)],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        console.print(f"[red]Failed to load launchd agent: {result.stderr}[/red]")
        return False

    console.print(f"[green]CI monitoring enabled[/green]")
    console.print(f"  Interval: every {interval_minutes} minutes")
    console.print(f"  Log: {log_path}")
    return True


def disable_launchd(repo_path: Path | None = None) -> bool:
    """Disable CI monitoring launchd agent.

    Args:
        repo_path: Repository to disable monitoring for

    Returns:
        True if successful
    """
    repo_path = (repo_path or Path.cwd()).resolve()
    plist_path = get_launchd_plist_path(repo_path)
    label = get_launchd_label(repo_path)

    if not plist_path.exists():
        console.print("[yellow]No launchd agent found[/yellow]")
        return False

    # Unload the agent
    result = subprocess.run(
        ["launchctl", "unload", str(plist_path)],
        capture_output=True,
        text=True,
    )

    # Remove plist file
    plist_path.unlink(missing_ok=True)

    if result.returncode != 0:
        console.print(f"[yellow]Warning: {result.stderr}[/yellow]")

    console.print(f"[green]CI monitoring disabled[/green]")
    console.print(f"[dim]Removed: {plist_path}[/dim]")
    return True


def enable_cron(
    repo_path: Path | None = None,
    interval_minutes: int = 15,
) -> bool:
    """Enable CI monitoring using cron.

    Args:
        repo_path: Repository to monitor
        interval_minutes: Check interval in minutes (must divide 60 evenly for simple scheduling)

    Returns:
        True if successful
    """
    repo_path = (repo_path or Path.cwd()).resolve()
    repo_name = repo_path.name
    python_path = sys.executable

    # Build cron schedule
    if interval_minutes == 1:
        schedule = "* * * * *"
    elif 60 % interval_minutes == 0:
        schedule = f"*/{interval_minutes} * * * *"
    else:
        # Fallback for non-divisible intervals
        schedule = f"*/{interval_minutes} * * * *"

    # Build cron command
    cron_cmd = f'cd "{repo_path}" && "{python_path}" -m claude_workflows.cli ci:fix --concise'
    cron_line = f"{schedule} {cron_cmd}"
    comment = CRON_COMMENT.format(repo_name=repo_name)

    # Get existing crontab
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    existing = result.stdout if result.returncode == 0 else ""

    # Remove existing entry for this repo
    lines = [
        line
        for line in existing.split("\n")
        if repo_name not in line and "claude-workflow ci:fix" not in line
    ]

    # Add new entry
    lines.append(comment)
    lines.append(cron_line)

    # Write new crontab
    new_crontab = "\n".join(lines).strip() + "\n"
    result = subprocess.run(
        ["crontab", "-"],
        input=new_crontab,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        console.print(f"[red]Failed to update crontab: {result.stderr}[/red]")
        return False

    console.print(f"[green]CI monitoring enabled via cron[/green]")
    console.print(f"  Schedule: {schedule}")
    console.print(f"  Command: {cron_cmd[:60]}...")
    return True


def disable_cron(repo_path: Path | None = None) -> bool:
    """Disable CI monitoring cron entry.

    Args:
        repo_path: Repository to disable monitoring for

    Returns:
        True if successful
    """
    repo_path = (repo_path or Path.cwd()).resolve()
    repo_name = repo_path.name

    # Get existing crontab
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    if result.returncode != 0:
        console.print("[yellow]No crontab found[/yellow]")
        return False

    existing = result.stdout

    # Remove entries for this repo
    lines = [
        line
        for line in existing.split("\n")
        if repo_name not in line
        and not (line.strip().startswith("#") and "claude-workflow" in line)
    ]

    # Check if anything was removed
    if len(lines) == len(existing.split("\n")):
        console.print("[yellow]No cron entry found for this repo[/yellow]")
        return False

    # Write new crontab
    new_crontab = "\n".join(lines).strip() + "\n" if lines else ""
    result = subprocess.run(
        ["crontab", "-"],
        input=new_crontab,
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        console.print(f"[red]Failed to update crontab: {result.stderr}[/red]")
        return False

    console.print(f"[green]CI monitoring cron entry removed[/green]")
    return True


def _parse_plist_interval(plist_path: Path) -> int | None:
    """Parse StartInterval from a plist file."""
    try:
        content = plist_path.read_text()
        import re

        match = re.search(r"<key>StartInterval</key>\s*<integer>(\d+)</integer>", content)
        if match:
            return int(match.group(1))
    except Exception:
        pass
    return None


def _find_cron_entry(repo_path: Path) -> str | None:
    """Find cron entry for a repo."""
    try:
        result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        if result.returncode != 0:
            return None

        repo_name = repo_path.name
        for line in result.stdout.split("\n"):
            if repo_name in line and "claude-workflow" in line:
                return line
    except Exception:
        pass
    return None


def _parse_cron_interval(cron_entry: str) -> int | None:
    """Parse interval from a cron entry."""
    try:
        # Format: */15 * * * * command
        parts = cron_entry.split()
        if parts and "/" in parts[0]:
            return int(parts[0].split("/")[1])
        elif parts and parts[0] == "*":
            return 1
    except Exception:
        pass
    return None

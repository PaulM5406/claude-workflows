"""Display module with stunning progress monitoring.

Provides Claude CLI-style progress indicators with three verbosity levels:
- normal: Full output with agent details, tool usage, and streaming text
- concise: Compact single-line progress updates with spinners
- tui: Full Textual TUI experience (Charm-inspired)

Inspired by Charm.sh libraries for beautiful terminal UIs.
"""

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from rich.align import Align
from rich.box import DOUBLE, HEAVY, ROUNDED
from rich.console import Console, Group, RenderableType
from rich.live import Live
from rich.markdown import Markdown
from rich.padding import Padding
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskID,
    TextColumn,
    TimeElapsedColumn,
)
from rich.rule import Rule
from rich.style import Style
from rich.table import Table
from rich.text import Text
from rich.tree import Tree

console = Console(force_terminal=True)


class Verbosity(str, Enum):
    """Output verbosity levels."""

    NORMAL = "normal"  # Full Claude CLI-style output
    CONCISE = "concise"  # Compact progress indicators
    TUI = "tui"  # Full Textual TUI mode


# Global verbosity setting
_verbosity: Verbosity = Verbosity.NORMAL


def set_verbosity(level: Verbosity | str) -> None:
    """Set the global verbosity level."""
    global _verbosity
    if isinstance(level, str):
        level = Verbosity(level)
    _verbosity = level


def get_verbosity() -> Verbosity:
    """Get the current verbosity level."""
    return _verbosity


def is_verbose() -> bool:
    """Check if we're in normal (verbose) mode."""
    return _verbosity == Verbosity.NORMAL


def is_tui() -> bool:
    """Check if we're in TUI mode."""
    return _verbosity == Verbosity.TUI


# ============================================================================
# Color Palette - Charm-inspired with gradients
# ============================================================================

COLORS = {
    # Primary gradient (purple)
    "primary": "#7C3AED",
    "primary_light": "#A78BFA",
    "primary_dark": "#5B21B6",
    # Secondary (cyan)
    "secondary": "#06B6D4",
    "secondary_light": "#22D3EE",
    "secondary_dark": "#0891B2",
    # Accent (pink/magenta)
    "accent": "#EC4899",
    "accent_light": "#F472B6",
    "accent_dark": "#DB2777",
    # Status colors
    "success": "#10B981",
    "success_light": "#34D399",
    "warning": "#F59E0B",
    "warning_light": "#FBBF24",
    "error": "#EF4444",
    "error_light": "#F87171",
    # Neutrals
    "muted": "#6B7280",
    "surface": "#1E1E2E",
    "surface_light": "#313244",
    # Semantic
    "agent": "#8B5CF6",
    "tool": "#3B82F6",
    "phase": "#EC4899",
    "git": "#F97316",
    "linear": "#5E6AD2",
}


# ============================================================================
# Nerd Font Icons - Charm style
# ============================================================================

SYMBOLS = {
    # Status indicators
    "success": "",
    "error": "",
    "warning": "",
    "info": "",
    # Progress states
    "running": "",
    "pending": "",
    "completed": "",
    "spinner": "",
    # Navigation
    "arrow": "",
    "arrow_right": "",
    "bullet": "",
    "chevron": "",
    # Entities
    "agent": "",
    "tool": "",
    "code": "",
    "test": "",
    "review": "",
    "git": "",
    "branch": "",
    "commit": "",
    "pr": "",
    "linear": "",
    # Phases
    "phase": "",
    "architecture": "",
    "implement": "",
    "debug": "",
    # Decorative
    "sparkle": "",
    "rocket": "",
    "fire": "",
    "star": "",
    "check": "",
    "cross": "",
    "clock": "",
    "folder": "",
    "file": "",
}


# ============================================================================
# Progress Tracking State
# ============================================================================


@dataclass
class ProgressState:
    """Track overall workflow progress."""

    total_phases: int = 0
    current_phase: int = 0
    phase_name: str = ""
    total_tickets: int = 0
    current_ticket: int = 0
    ticket_name: str = ""
    current_agent: str = ""
    current_tool: str = ""
    start_time: float = field(default_factory=time.time)
    messages: list[str] = field(default_factory=list)


_state = ProgressState()


def reset_progress() -> None:
    """Reset progress tracking state."""
    global _state
    _state = ProgressState()


# ============================================================================
# Normal Mode Components - Charm-inspired
# ============================================================================


def _make_gradient_text(text: str, colors: list[str]) -> Text:
    """Create a gradient-colored text effect."""
    result = Text()
    if not colors or not text:
        return Text(text)

    chars_per_color = max(1, len(text) // len(colors))

    for i, char in enumerate(text):
        color_idx = min(i // chars_per_color, len(colors) - 1)
        result.append(char, style=f"bold {colors[color_idx]}")

    return result


def _make_box_border(width: int, style: str = "primary") -> tuple[str, str, str]:
    """Create styled box border components."""
    color = COLORS.get(style, COLORS["primary"])
    top = f"[{color}]╭{'─' * (width - 2)}╮[/{color}]"
    mid = f"[{color}]│[/{color}]"
    bot = f"[{color}]╰{'─' * (width - 2)}╯[/{color}]"
    return top, mid, bot


def print_workflow_header(title: str, description: str, workflow_type: str = "feature"):
    """Print a stunning workflow header with gradient effects."""
    # Select colors based on workflow type
    if workflow_type == "feature":
        colors = [COLORS["primary_dark"], COLORS["primary"], COLORS["primary_light"]]
        icon = SYMBOLS["rocket"]
        border_style = COLORS["primary"]
    elif workflow_type == "bugfix":
        colors = [COLORS["error"], COLORS["warning"], COLORS["warning_light"]]
        icon = SYMBOLS["debug"]
        border_style = COLORS["warning"]
    else:  # ci
        colors = [COLORS["secondary_dark"], COLORS["secondary"], COLORS["secondary_light"]]
        icon = SYMBOLS["git"]
        border_style = COLORS["secondary"]

    # Create gradient title
    title_text = _make_gradient_text(f" {title} ", colors)

    # Build header content
    header_content = Text()
    header_content.append(f"\n  {icon}  ", style=f"bold {colors[1]}")
    header_content.append_text(title_text)
    header_content.append("\n\n", style="")
    header_content.append(f"  {description}\n", style="dim italic")

    # Create panel with custom styling
    panel = Panel(
        header_content,
        box=DOUBLE,
        border_style=Style(color=border_style, bold=True),
        padding=(0, 2),
        title=f"[dim]{SYMBOLS['sparkle']} Claude Workflows {SYMBOLS['sparkle']}[/dim]",
        title_align="center",
    )

    console.print()
    console.print(panel)
    console.print()


def print_phase_header(phase_num: int, total_phases: int, name: str):
    """Print a stunning phase header with animated progress."""
    global _state
    _state.current_phase = phase_num
    _state.total_phases = total_phases
    _state.phase_name = name

    # Select phase icon based on name
    phase_icons = {
        "architecture": SYMBOLS["architecture"],
        "planning": SYMBOLS["architecture"],
        "design": SYMBOLS["architecture"],
        "implement": SYMBOLS["implement"],
        "development": SYMBOLS["implement"],
        "coding": SYMBOLS["code"],
        "test": SYMBOLS["test"],
        "testing": SYMBOLS["test"],
        "review": SYMBOLS["review"],
        "debug": SYMBOLS["debug"],
        "fix": SYMBOLS["debug"],
    }
    icon = next(
        (v for k, v in phase_icons.items() if k in name.lower()),
        SYMBOLS["phase"]
    )

    if is_verbose():
        # Stunning progress bar with gradient
        progress_bar = _make_fancy_progress_bar(phase_num, total_phases, width=30)

        # Create phase panel
        phase_content = Text()
        phase_content.append(f" {icon} ", style=f"bold {COLORS['accent']}")
        phase_content.append(f"Phase {phase_num}", style=f"bold {COLORS['accent']}")
        phase_content.append(f"/{total_phases}", style="dim")
        phase_content.append(f"  {SYMBOLS['arrow']}  ", style="dim")
        phase_content.append(name, style="bold white")

        console.print()
        console.print(phase_content)
        console.print(progress_bar)
        console.print(Rule(style=f"dim {COLORS['surface_light']}"))
    else:
        # Concise: styled single line
        filled = "█" * phase_num
        empty = "░" * (total_phases - phase_num)
        console.print(
            f"[{COLORS['accent']}]{icon}[/{COLORS['accent']}] "
            f"[bold]Phase {phase_num}[/bold] "
            f"[{COLORS['accent']}]{filled}[/{COLORS['accent']}]"
            f"[dim]{empty}[/dim] "
            f"[dim]{name}[/dim]"
        )


def print_ticket_header(ticket_num: int, total_tickets: int, identifier: str, title: str):
    """Print a ticket header with progress."""
    global _state
    _state.current_ticket = ticket_num
    _state.total_tickets = total_tickets
    _state.ticket_name = f"{identifier}: {title}"

    if is_verbose():
        progress_bar = _make_progress_bar(ticket_num, total_tickets, width=15)

        panel_content = Text()
        panel_content.append(f"{identifier}", style="bold cyan")
        panel_content.append(f"\n{title}", style="white")

        panel = Panel(
            panel_content,
            title=f"[bold]Ticket {ticket_num}/{total_tickets}[/bold] {progress_bar}",
            border_style="yellow",
            padding=(0, 1),
        )
        console.print(panel)
    else:
        console.print(
            f"  [{COLORS['muted']}]{ticket_num}/{total_tickets}[/{COLORS['muted']}] "
            f"[cyan]{identifier}[/cyan] {title}"
        )


def _make_progress_bar(current: int, total: int, width: int = 20) -> str:
    """Create a text-based progress bar."""
    if total == 0:
        return "[" + "░" * width + "]"

    filled = int((current / total) * width)
    empty = width - filled

    return f"[{'█' * filled}{'░' * empty}]"


def _make_fancy_progress_bar(current: int, total: int, width: int = 30) -> Text:
    """Create a stunning gradient progress bar."""
    if total == 0:
        return Text("░" * width, style="dim")

    progress = current / total
    filled = int(progress * width)
    empty = width - filled

    # Gradient colors for filled portion
    gradient = [
        COLORS["primary_dark"],
        COLORS["primary"],
        COLORS["primary_light"],
        COLORS["secondary"],
    ]

    result = Text()
    result.append("  ", style="")

    # Build gradient progress
    for i in range(filled):
        color_idx = int((i / max(1, filled - 1)) * (len(gradient) - 1)) if filled > 1 else 0
        result.append("█", style=f"bold {gradient[color_idx]}")

    # Empty portion
    result.append("░" * empty, style="dim")

    # Percentage
    pct = int(progress * 100)
    result.append(f"  {pct}%", style=f"bold {COLORS['secondary']}")

    return result


# ============================================================================
# Agent Display Components - Stunning cards
# ============================================================================


@dataclass
class AgentDisplayConfig:
    """Configuration for agent display."""

    name: str
    model: str
    tools: list[str]
    icon: str = ""  # Default to agent icon

    def __post_init__(self):
        if not self.icon:
            self.icon = SYMBOLS["agent"]


def print_agent_start(config: AgentDisplayConfig):
    """Print stunning agent start card."""
    global _state
    _state.current_agent = config.name

    if is_verbose():
        # Create stunning agent card
        tools_text = ", ".join(config.tools[:4])
        if len(config.tools) > 4:
            tools_text += f" [dim]+{len(config.tools) - 4}[/dim]"

        # Build agent card content
        content = Text()
        content.append(f"\n  {config.icon} ", style=f"bold {COLORS['agent']}")
        content.append(config.name, style="bold white")
        content.append(f"\n  ", style="")
        content.append(f"  {config.model}", style=f"italic {COLORS['muted']}")
        content.append(f"\n\n  {SYMBOLS['tool']} ", style=f"{COLORS['tool']}")
        content.append(tools_text, style="dim")
        content.append("\n", style="")

        panel = Panel(
            content,
            box=ROUNDED,
            border_style=Style(color=COLORS["agent"]),
            title=f"[bold {COLORS['secondary']}]{SYMBOLS['running']} Running[/bold {COLORS['secondary']}]",
            title_align="left",
            padding=(0, 1),
        )
        console.print(panel)
    else:
        # Concise: animated spinner style
        console.print(
            f"    [{COLORS['agent']}]{SYMBOLS['running']}[/{COLORS['agent']}] "
            f"[bold]{config.name}[/bold] "
            f"[dim]({config.model})[/dim]",
            end=" ",
        )


def print_agent_complete(agent_name: str, success: bool, duration: float | None = None):
    """Print stunning agent completion message."""
    if is_verbose():
        if success:
            status_icon = SYMBOLS["completed"]
            status_text = "Complete"
            status_color = COLORS["success"]
            sparkle = f" {SYMBOLS['sparkle']}"
        else:
            status_icon = SYMBOLS["error"]
            status_text = "Failed"
            status_color = COLORS["error"]
            sparkle = ""

        duration_text = ""
        if duration:
            duration_text = f"  [{COLORS['muted']}]{SYMBOLS['clock']} {duration:.1f}s[/{COLORS['muted']}]"

        console.print(
            f"\n  [{status_color}]{status_icon} {status_text}[/{status_color}]{sparkle}"
            f"  [bold]{agent_name}[/bold]{duration_text}"
        )
        console.print()
    else:
        status_icon = SYMBOLS["completed"] if success else SYMBOLS["error"]
        status_color = COLORS["success"] if success else COLORS["error"]
        console.print(f"[{status_color}]{status_icon}[/{status_color}]")


def _format_tool_input(tool_name: str, tool_input: dict) -> str:
    """Format tool input for display."""
    if not tool_input:
        return ""

    match tool_name:
        case "Glob":
            pattern = tool_input.get("pattern", "")
            path = tool_input.get("path", "")
            return f"{pattern}" + (f" in {path}" if path else "")
        case "Grep":
            pattern = tool_input.get("pattern", "")
            path = tool_input.get("path", ".")
            return f"'{pattern}' in {path}"
        case "Read":
            file_path = tool_input.get("file_path", "")
            return file_path
        case "Write" | "Edit":
            file_path = tool_input.get("file_path", "")
            return file_path
        case "Bash":
            cmd = tool_input.get("command", "")
            if len(cmd) > 80:
                cmd = cmd[:77] + "..."
            return cmd
        case "Task":
            desc = tool_input.get("description", "")
            agent = tool_input.get("subagent_type", "")
            return f"[{agent}] {desc}" if agent else desc
        case _:
            # For other tools, show first key-value if short enough
            for key, val in tool_input.items():
                if isinstance(val, str) and len(val) < 60:
                    return f"{key}={val}"
            return ""


def print_tool_use(tool_name: str, tool_input: dict | None = None):
    """Print stunning tool usage indicator."""
    global _state
    _state.current_tool = tool_name

    # Map tool names to icons
    tool_icons = {
        "Glob": SYMBOLS["folder"],
        "Grep": "",
        "Read": SYMBOLS["file"],
        "Write": "",
        "Edit": "",
        "Bash": "",
        "Task": SYMBOLS["agent"],
        "WebFetch": "",
        "WebSearch": "",
    }
    icon = tool_icons.get(tool_name, SYMBOLS["tool"])

    if is_verbose():
        detail = _format_tool_input(tool_name, tool_input or {})
        detail_str = f" [dim]{detail}[/dim]" if detail else ""
        console.print(
            f"  [{COLORS['tool']}]{icon}[/{COLORS['tool']}] "
            f"[{COLORS['tool']}]{tool_name}[/{COLORS['tool']}]{detail_str}"
        )


def print_tool_error(tool_name: str, error: str):
    """Print tool error message."""
    if is_verbose():
        console.print(
            f"  [{COLORS['error']}]{SYMBOLS['error']}[/{COLORS['error']}] "
            f"[bold]{tool_name}[/bold]: [red]{error}[/red]"
        )


def print_agent_text(text: str):
    """Print agent output text."""
    if is_verbose():
        # Render as markdown like Claude CLI
        console.print(Markdown(text))


# ============================================================================
# Status Messages
# ============================================================================


def print_status(message: str, status: str = "info"):
    """Print a status message."""
    icon_map = {
        "info": (SYMBOLS["bullet"], COLORS["muted"]),
        "success": (SYMBOLS["success"], COLORS["success"]),
        "warning": (SYMBOLS["warning"], COLORS["warning"]),
        "error": (SYMBOLS["error"], COLORS["error"]),
        "running": (SYMBOLS["running"], COLORS["secondary"]),
    }

    icon, color = icon_map.get(status, (SYMBOLS["bullet"], COLORS["muted"]))

    if is_verbose():
        console.print(f"  [{color}]{icon}[/{color}] {message}")
    else:
        # In concise mode, only show important statuses
        if status in ("success", "error", "warning"):
            console.print(f"    [{color}]{icon}[/{color}] {message}")


def print_success(message: str):
    """Print a success message."""
    print_status(message, "success")


def print_warning(message: str):
    """Print a warning message."""
    print_status(message, "warning")


def print_error(message: str):
    """Print an error message."""
    print_status(message, "error")


def print_info(message: str):
    """Print an info message."""
    print_status(message, "info")


# ============================================================================
# Git/PR Display
# ============================================================================


def print_git_operation(operation: str, details: str = ""):
    """Print a git operation status."""
    if is_verbose():
        console.print(
            f"  [{COLORS['tool']}]{SYMBOLS['git']}[/{COLORS['tool']}] "
            f"[bold]{operation}[/bold]"
            + (f" [dim]{details}[/dim]" if details else "")
        )
    else:
        # Concise shows git operations as they're important
        console.print(f"    {SYMBOLS['git']} {operation}", style="dim")


def print_pr_created(url: str):
    """Print PR creation success."""
    console.print(
        f"\n  [{COLORS['success']}]{SYMBOLS['success']}[/{COLORS['success']}] "
        f"[bold]PR Created[/bold]: [link={url}]{url}[/link]"
    )


# ============================================================================
# Linear Display
# ============================================================================


def print_linear_operation(operation: str, name: str = "", url: str = ""):
    """Print a Linear operation status."""
    if is_verbose():
        content = f"[bold]{operation}[/bold]"
        if name:
            content += f": [cyan]{name}[/cyan]"
        if url:
            content += f"\n    [dim]{url}[/dim]"

        console.print(
            f"  [{COLORS['secondary']}]{SYMBOLS['linear']}[/{COLORS['secondary']}] {content}"
        )
    else:
        console.print(f"    {SYMBOLS['linear']} {operation}: {name}", style="dim")


# ============================================================================
# Summary Display
# ============================================================================


def print_workflow_summary(
    title: str,
    project_url: str | None,
    tickets: list[tuple[str, str, str | None]],  # (identifier, title, pr_url)
    duration: float,
):
    """Print a stunning workflow summary with celebration."""
    # Calculate stats
    total_tickets = len(tickets)
    completed_prs = sum(1 for _, _, pr in tickets if pr)

    # Build stunning summary content
    content = Text()

    # Celebration header
    content.append(f"\n  {SYMBOLS['sparkle']} ", style=f"bold {COLORS['success']}")
    content.append(title, style=f"bold {COLORS['success']}")
    content.append(f" {SYMBOLS['sparkle']}\n\n", style=f"bold {COLORS['success']}")

    # Stats row
    content.append(f"  {SYMBOLS['check']} ", style=f"{COLORS['success']}")
    content.append("Completed: ", style="dim")
    content.append(f"{completed_prs}/{total_tickets} tickets", style="bold white")
    content.append(f"    {SYMBOLS['clock']} ", style=f"{COLORS['secondary']}")
    content.append("Duration: ", style="dim")
    content.append(f"{duration:.1f}s\n", style="bold white")

    # Project URL
    if project_url:
        content.append(f"\n  {SYMBOLS['linear']} ", style=f"{COLORS['linear']}")
        content.append("Project: ", style="dim")
        content.append(f"{project_url}\n", style=f"underline {COLORS['secondary']}")

    # Tickets tree
    content.append(f"\n  {SYMBOLS['git']} ", style=f"{COLORS['git']}")
    content.append("Pull Requests:\n", style="bold")

    for identifier, ticket_title, pr_url in tickets:
        if pr_url:
            icon = SYMBOLS["completed"]
            color = COLORS["success"]
        else:
            icon = SYMBOLS["pending"]
            color = COLORS["muted"]

        content.append(f"    {icon} ", style=color)
        content.append(f"{identifier}", style=f"bold {COLORS['secondary']}")
        content.append(f"  {ticket_title[:40]}", style="dim")
        if len(ticket_title) > 40:
            content.append("...", style="dim")
        content.append("\n", style="")

        if pr_url:
            content.append(f"      {SYMBOLS['pr']} ", style=f"dim {COLORS['git']}")
            content.append(f"{pr_url}\n", style=f"underline dim {COLORS['secondary']}")

    content.append("\n", style="")

    # Create stunning panel
    panel = Panel(
        content,
        box=DOUBLE,
        border_style=Style(color=COLORS["success"], bold=True),
        title=f"[bold white]{SYMBOLS['rocket']} Workflow Complete[/bold white]",
        title_align="center",
        subtitle=f"[dim]{SYMBOLS['sparkle']} Claude Workflows {SYMBOLS['sparkle']}[/dim]",
        subtitle_align="center",
        padding=(0, 2),
    )

    console.print()
    console.print(panel)
    console.print()


# ============================================================================
# Live Progress Context Manager - Stunning animations
# ============================================================================


# Charm-inspired spinner frames
SPINNER_FRAMES = {
    "dots": ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"],
    "arc": ["◜", "◠", "◝", "◞", "◡", "◟"],
    "bounce": ["⠁", "⠂", "⠄", "⠂"],
    "pulse": ["█", "▓", "▒", "░", "▒", "▓"],
    "grow": ["▁", "▂", "▃", "▄", "▅", "▆", "▇", "█", "▇", "▆", "▅", "▄", "▃", "▂"],
}


class LiveProgress:
    """Context manager for stunning live progress display."""

    def __init__(
        self,
        description: str = "Working",
        spinner: str = "dots",
        show_time: bool = True,
    ):
        self.description = description
        self.spinner = spinner
        self.show_time = show_time
        self.progress: Progress | None = None
        self.live: Live | None = None
        self.task_id: TaskID | None = None
        self._active = not is_verbose()

    def __enter__(self) -> "LiveProgress":
        if self._active:
            columns = [
                SpinnerColumn(
                    spinner_name=self.spinner,
                    style=Style(color=COLORS["primary"]),
                ),
                TextColumn(f"[bold {COLORS['primary']}]{{task.description}}[/]"),
                TextColumn(f"[{COLORS['muted']}]{{task.fields[status]}}[/]"),
            ]
            if self.show_time:
                columns.append(
                    TimeElapsedColumn(),
                )

            self.progress = Progress(
                *columns,
                console=console,
                transient=True,
            )
            self.live = Live(
                self.progress,
                console=console,
                refresh_per_second=12,
                transient=True,
            )
            self.live.__enter__()
            self.task_id = self.progress.add_task(
                self.description, total=None, status=""
            )
        return self

    def __exit__(self, *args):
        if self._active and self.live:
            self.live.__exit__(*args)

    def update(self, description: str = "", status: str = ""):
        """Update the progress display."""
        if self._active and self.progress and self.task_id is not None:
            updates = {}
            if description:
                updates["description"] = description
            if status:
                updates["status"] = status
            self.progress.update(self.task_id, **updates)

    def complete(self, message: str = "Done"):
        """Mark as complete with success indicator."""
        if self._active and self.progress and self.task_id is not None:
            self.progress.update(
                self.task_id,
                description=f"[{COLORS['success']}]{SYMBOLS['completed']}[/] {message}",
            )

    def fail(self, message: str = "Failed"):
        """Mark as failed with error indicator."""
        if self._active and self.progress and self.task_id is not None:
            self.progress.update(
                self.task_id,
                description=f"[{COLORS['error']}]{SYMBOLS['error']}[/] {message}",
            )


class MultiProgress:
    """Multi-task progress display with stunning visuals."""

    def __init__(self, title: str = "Progress"):
        self.title = title
        self.progress: Progress | None = None
        self.live: Live | None = None
        self.tasks: dict[str, TaskID] = {}

    def __enter__(self) -> "MultiProgress":
        self.progress = Progress(
            SpinnerColumn(style=Style(color=COLORS["primary"])),
            TextColumn(f"[bold]{{task.description}}[/]"),
            BarColumn(
                bar_width=20,
                style=Style(color=COLORS["surface_light"]),
                complete_style=Style(color=COLORS["primary"]),
                finished_style=Style(color=COLORS["success"]),
            ),
            TextColumn(f"[{COLORS['secondary']}]{{task.percentage:>3.0f}}%[/]"),
            TimeElapsedColumn(),
            console=console,
        )
        self.live = Live(
            self._make_panel(),
            console=console,
            refresh_per_second=10,
        )
        self.live.__enter__()
        return self

    def __exit__(self, *args):
        if self.live:
            self.live.__exit__(*args)

    def _make_panel(self) -> Panel:
        """Create the progress panel."""
        return Panel(
            self.progress,
            title=f"[bold {COLORS['primary']}]{self.title}[/]",
            border_style=Style(color=COLORS["primary"]),
            padding=(1, 2),
        )

    def add_task(self, name: str, total: int = 100) -> str:
        """Add a new task."""
        if self.progress:
            task_id = self.progress.add_task(name, total=total)
            self.tasks[name] = task_id
            self._refresh()
        return name

    def update_task(self, name: str, advance: int = 0, completed: int | None = None):
        """Update a task's progress."""
        if self.progress and name in self.tasks:
            if completed is not None:
                self.progress.update(self.tasks[name], completed=completed)
            else:
                self.progress.advance(self.tasks[name], advance)
            self._refresh()

    def complete_task(self, name: str):
        """Mark a task as complete."""
        if self.progress and name in self.tasks:
            task = self.progress.tasks[self.tasks[name]]
            self.progress.update(
                self.tasks[name],
                completed=task.total or 100,
                description=f"[{COLORS['success']}]{SYMBOLS['completed']}[/] {name}",
            )
            self._refresh()

    def _refresh(self):
        """Refresh the live display."""
        if self.live:
            self.live.update(self._make_panel())


# ============================================================================
# Convenience Functions for Common Patterns
# ============================================================================


def agent_running(name: str) -> str:
    """Get 'running agent' message for concise mode."""
    return f"{SYMBOLS['agent']} {name}"


def phase_status(phase: int, total: int, name: str) -> str:
    """Get phase status string."""
    return f"Phase {phase}/{total}: {name}"


def ticket_status(num: int, total: int, identifier: str) -> str:
    """Get ticket status string."""
    return f"Ticket {num}/{total}: {identifier}"

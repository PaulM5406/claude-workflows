"""Stunning Textual UI components for Claude Workflows.

Charm-inspired beautiful terminal components.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar

from rich.console import RenderableType
from rich.markdown import Markdown
from rich.panel import Panel
from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.reactive import reactive
from textual.widget import Widget
from textual.widgets import (
    Label,
    ProgressBar,
    RichLog,
    Sparkline,
    Static,
)


# ============================================================================
# Symbols and Colors - Charm-inspired
# ============================================================================

SYMBOLS = {
    "success": "",
    "error": "",
    "warning": "",
    "running": "",
    "pending": "",
    "completed": "",
    "agent": "",
    "tool": "",
    "git": "",
    "linear": "",
    "phase": "",
    "arrow": "",
    "bullet": "",
    "sparkle": "",
    "rocket": "",
    "check": "",
    "cross": "",
    "clock": "",
    "folder": "",
    "file": "",
}


@dataclass
class AgentInfo:
    """Information about an agent."""

    name: str
    model: str
    tools: list[str]
    status: str = "pending"  # pending, running, completed, failed
    start_time: datetime | None = None
    end_time: datetime | None = None
    error: str | None = None


@dataclass
class TicketInfo:
    """Information about a Linear ticket."""

    identifier: str
    title: str
    status: str = "pending"  # pending, running, completed, failed
    pr_url: str | None = None


# ============================================================================
# Workflow Header Component
# ============================================================================


class WorkflowHeader(Widget):
    """Beautiful animated workflow header."""

    DEFAULT_CSS = """
    WorkflowHeader {
        height: 5;
        padding: 1 2;
    }

    WorkflowHeader .title-container {
        width: 100%;
    }
    """

    title = reactive("Claude Workflow")
    subtitle = reactive("")
    workflow_type = reactive("feature")

    def __init__(
        self,
        title: str = "Claude Workflow",
        subtitle: str = "",
        workflow_type: str = "feature",
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.title = title
        self.subtitle = subtitle
        self.workflow_type = workflow_type

    def compose(self) -> ComposeResult:
        with Vertical(classes="title-container"):
            yield Static(id="header-title")
            yield Static(id="header-subtitle")

    def watch_title(self, title: str) -> None:
        """Update title display."""
        self._update_display()

    def watch_subtitle(self, subtitle: str) -> None:
        """Update subtitle display."""
        self._update_display()

    def on_mount(self) -> None:
        """Initialize display on mount."""
        self._update_display()

    def _update_display(self) -> None:
        """Update the header display."""
        icon = SYMBOLS["rocket"] if self.workflow_type == "feature" else SYMBOLS["tool"]
        title_widget = self.query_one("#header-title", Static)
        subtitle_widget = self.query_one("#header-subtitle", Static)

        title_text = Text()
        title_text.append(f" {icon} ", style="bold magenta")
        title_text.append(self.title, style="bold white")

        title_widget.update(title_text)

        if self.subtitle:
            subtitle_text = Text()
            subtitle_text.append(f"   {self.subtitle}", style="dim italic")
            subtitle_widget.update(subtitle_text)
        else:
            subtitle_widget.update("")


# ============================================================================
# Phase Progress Component
# ============================================================================


class PhaseProgress(Widget):
    """Animated phase progress indicator with sparkline."""

    DEFAULT_CSS = """
    PhaseProgress {
        height: 5;
        padding: 0 1;
        margin: 1 0;
    }

    PhaseProgress Horizontal {
        height: 1;
    }

    PhaseProgress ProgressBar {
        width: 1fr;
        padding-right: 1;
    }

    PhaseProgress Sparkline {
        width: 20;
    }
    """

    current_phase = reactive(0)
    total_phases = reactive(1)
    phase_name = reactive("")
    _history: list[float] = []

    def __init__(
        self,
        total_phases: int = 1,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.total_phases = total_phases
        self._history = [0.0]

    def compose(self) -> ComposeResult:
        yield Static(id="phase-label")
        with Horizontal():
            yield ProgressBar(total=100, show_eta=False, id="phase-bar")
            yield Sparkline([], id="phase-sparkline")

    def on_mount(self) -> None:
        """Initialize on mount."""
        self._update_display()

    def update_phase(self, phase: int, name: str) -> None:
        """Update the current phase."""
        self.current_phase = phase
        self.phase_name = name
        progress = (phase / self.total_phases) * 100 if self.total_phases > 0 else 0
        self._history.append(progress)
        if len(self._history) > 20:
            self._history = self._history[-20:]
        self._update_display()

    def _update_display(self) -> None:
        """Update the progress display."""
        label = self.query_one("#phase-label", Static)
        progress_bar = self.query_one("#phase-bar", ProgressBar)
        sparkline = self.query_one("#phase-sparkline", Sparkline)

        # Update label with beautiful formatting
        phase_text = Text()
        phase_text.append(f"{SYMBOLS['phase']} ", style="bold magenta")
        phase_text.append(f"Phase {self.current_phase}/{self.total_phases}", style="bold")
        if self.phase_name:
            phase_text.append(f"  {SYMBOLS['arrow']} ", style="dim")
            phase_text.append(self.phase_name, style="cyan")

        label.update(phase_text)

        # Update progress bar
        progress = (self.current_phase / self.total_phases) * 100 if self.total_phases > 0 else 0
        progress_bar.update(progress=progress)

        # Update sparkline
        sparkline.data = self._history


# ============================================================================
# Agent Card Component
# ============================================================================


class AgentCard(Widget):
    """Beautiful agent status card with animations."""

    DEFAULT_CSS = """
    AgentCard {
        height: auto;
        min-height: 4;
        padding: 1;
        margin: 0 1 1 1;
        border: round #8B5CF6;
        background: #1E1E2E;
    }

    AgentCard.running {
        border: round #06B6D4;
        background: #313244;
    }

    AgentCard.completed {
        border: round #10B981;
    }

    AgentCard.failed {
        border: round #EF4444;
    }

    AgentCard Horizontal {
        height: auto;
    }
    """

    agent_info: reactive[AgentInfo | None] = reactive(None)

    def __init__(self, agent_info: AgentInfo | None = None, **kwargs):
        super().__init__(**kwargs)
        self.agent_info = agent_info

    def compose(self) -> ComposeResult:
        yield Static(id="agent-content")

    def watch_agent_info(self, info: AgentInfo | None) -> None:
        """Update when agent info changes."""
        if info:
            self._update_display()

    def on_mount(self) -> None:
        """Initialize on mount."""
        self._update_display()

    def set_status(self, status: str) -> None:
        """Update agent status."""
        if self.agent_info:
            self.agent_info.status = status
            self.remove_class("pending", "running", "completed", "failed")
            self.add_class(status)
            self._update_display()

    def _update_display(self) -> None:
        """Update the card display."""
        content = self.query_one("#agent-content", Static)

        if not self.agent_info:
            content.update("[dim]No agent[/dim]")
            return

        info = self.agent_info
        text = Text()

        # Status icon
        status_icons = {
            "pending": (SYMBOLS["pending"], "dim"),
            "running": (SYMBOLS["running"], "cyan bold"),
            "completed": (SYMBOLS["completed"], "green"),
            "failed": (SYMBOLS["error"], "red"),
        }
        icon, style = status_icons.get(info.status, (SYMBOLS["pending"], "dim"))
        text.append(f"{icon} ", style=style)

        # Agent name and model
        text.append(f"{SYMBOLS['agent']} ", style="magenta")
        text.append(info.name, style="bold white")
        text.append(f"  ({info.model})", style="dim italic")

        # Duration if completed
        if info.start_time and info.end_time:
            duration = (info.end_time - info.start_time).total_seconds()
            text.append(f"\n  {SYMBOLS['clock']} ", style="dim")
            text.append(f"{duration:.1f}s", style="cyan")

        # Tools (abbreviated)
        if info.tools:
            tools_display = ", ".join(info.tools[:3])
            if len(info.tools) > 3:
                tools_display += f" +{len(info.tools) - 3}"
            text.append(f"\n  {SYMBOLS['tool']} ", style="yellow")
            text.append(tools_display, style="dim")

        # Error if failed
        if info.error:
            text.append(f"\n  {SYMBOLS['error']} ", style="red")
            text.append(info.error[:50], style="red dim")

        content.update(text)


# ============================================================================
# Agent Log Component
# ============================================================================


class AgentLog(Widget):
    """Rich log display for agent activity."""

    DEFAULT_CSS = """
    AgentLog {
        height: 100%;
        padding: 1;
        border: round #45475A;
    }

    AgentLog RichLog {
        height: 100%;
    }
    """

    def compose(self) -> ComposeResult:
        yield RichLog(highlight=True, markup=True, id="log")

    def log_tool_use(self, tool_name: str, detail: str = "") -> None:
        """Log a tool usage."""
        log = self.query_one("#log", RichLog)
        text = Text()
        text.append(f"{SYMBOLS['tool']} ", style="yellow")
        text.append(tool_name, style="bold")
        if detail:
            text.append(f"  {detail}", style="dim")
        log.write(text)

    def log_text(self, message: str, style: str = "") -> None:
        """Log a text message."""
        log = self.query_one("#log", RichLog)
        if style:
            log.write(Text(message, style=style))
        else:
            log.write(message)

    def log_markdown(self, content: str) -> None:
        """Log markdown content."""
        log = self.query_one("#log", RichLog)
        log.write(Markdown(content))

    def log_success(self, message: str) -> None:
        """Log a success message."""
        log = self.query_one("#log", RichLog)
        text = Text()
        text.append(f"{SYMBOLS['success']} ", style="green")
        text.append(message, style="green")
        log.write(text)

    def log_error(self, message: str) -> None:
        """Log an error message."""
        log = self.query_one("#log", RichLog)
        text = Text()
        text.append(f"{SYMBOLS['error']} ", style="red")
        text.append(message, style="red")
        log.write(text)

    def log_warning(self, message: str) -> None:
        """Log a warning message."""
        log = self.query_one("#log", RichLog)
        text = Text()
        text.append(f"{SYMBOLS['warning']} ", style="yellow")
        text.append(message, style="yellow")
        log.write(text)


# ============================================================================
# Ticket List Component
# ============================================================================


class TicketList(Widget):
    """Beautiful ticket list with status indicators."""

    DEFAULT_CSS = """
    TicketList {
        height: auto;
        padding: 1;
        margin: 1;
        border: round #EC4899;
    }
    """

    tickets: reactive[list[TicketInfo]] = reactive(list, init=False)
    current_index: reactive[int] = reactive(-1)

    def __init__(self, tickets: list[TicketInfo] | None = None, **kwargs):
        super().__init__(**kwargs)
        self._tickets = tickets or []

    def compose(self) -> ComposeResult:
        yield Static(id="ticket-content")

    def on_mount(self) -> None:
        """Initialize on mount."""
        self._update_display()

    def set_tickets(self, tickets: list[TicketInfo]) -> None:
        """Set the ticket list."""
        self._tickets = tickets
        self._update_display()

    def set_current(self, index: int) -> None:
        """Set the current ticket index."""
        self.current_index = index
        self._update_display()

    def update_ticket_status(self, index: int, status: str, pr_url: str | None = None) -> None:
        """Update a ticket's status."""
        if 0 <= index < len(self._tickets):
            self._tickets[index].status = status
            if pr_url:
                self._tickets[index].pr_url = pr_url
            self._update_display()

    def _update_display(self) -> None:
        """Update the ticket list display."""
        content = self.query_one("#ticket-content", Static)

        if not self._tickets:
            content.update(Text("No tickets", style="dim italic"))
            return

        text = Text()
        text.append(f"{SYMBOLS['linear']} Tickets\n", style="bold magenta")
        text.append("─" * 40 + "\n", style="dim")

        for i, ticket in enumerate(self._tickets):
            is_current = i == self.current_index

            # Status icon
            status_icons = {
                "pending": (SYMBOLS["pending"], "dim"),
                "running": (SYMBOLS["running"], "cyan"),
                "completed": (SYMBOLS["completed"], "green"),
                "failed": (SYMBOLS["error"], "red"),
            }
            icon, style = status_icons.get(ticket.status, (SYMBOLS["pending"], "dim"))

            # Highlight current
            if is_current:
                text.append(f" {SYMBOLS['arrow']} ", style="cyan bold")
            else:
                text.append("   ", style="dim")

            text.append(f"{icon} ", style=style)
            text.append(f"{ticket.identifier}", style="cyan bold")
            text.append(f"  {ticket.title}\n", style="white" if is_current else "dim")

            # PR link if completed
            if ticket.pr_url:
                text.append(f"      {SYMBOLS['git']} ", style="green dim")
                text.append(f"{ticket.pr_url}\n", style="underline blue dim")

        content.update(text)


# ============================================================================
# Workflow Summary Component
# ============================================================================


class WorkflowSummary(Widget):
    """Beautiful workflow completion summary."""

    DEFAULT_CSS = """
    WorkflowSummary {
        height: auto;
        padding: 2;
        margin: 2;
        border: double #10B981;
    }
    """

    def __init__(
        self,
        title: str = "Workflow Complete",
        project_url: str | None = None,
        tickets: list[TicketInfo] | None = None,
        duration: float = 0,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self._title = title
        self._project_url = project_url
        self._tickets = tickets or []
        self._duration = duration

    def compose(self) -> ComposeResult:
        yield Static(id="summary-content")

    def on_mount(self) -> None:
        """Initialize on mount."""
        self._update_display()

    def _update_display(self) -> None:
        """Update the summary display."""
        content = self.query_one("#summary-content", Static)

        text = Text()

        # Success header with sparkle
        text.append(f"\n  {SYMBOLS['sparkle']} ", style="green bold")
        text.append(self._title, style="green bold")
        text.append(f" {SYMBOLS['sparkle']}\n\n", style="green bold")

        # Stats
        completed = sum(1 for t in self._tickets if t.status == "completed")
        total = len(self._tickets)

        text.append(f"  {SYMBOLS['check']} ", style="green")
        text.append("Completed: ", style="dim")
        text.append(f"{completed}/{total} tickets\n", style="bold white")

        text.append(f"  {SYMBOLS['clock']} ", style="cyan")
        text.append("Duration: ", style="dim")
        text.append(f"{self._duration:.1f}s\n", style="bold white")

        if self._project_url:
            text.append(f"\n  {SYMBOLS['linear']} ", style="magenta")
            text.append("Project: ", style="dim")
            text.append(self._project_url, style="underline blue")
            text.append("\n")

        # PRs created
        prs = [t for t in self._tickets if t.pr_url]
        if prs:
            text.append(f"\n  {SYMBOLS['git']} Pull Requests:\n", style="bold cyan")
            for ticket in prs:
                text.append(f"    {SYMBOLS['bullet']} ", style="dim")
                text.append(f"{ticket.identifier}: ", style="cyan")
                text.append(f"{ticket.pr_url}\n", style="underline blue")

        content.update(text)


# ============================================================================
# Tool Indicator Component
# ============================================================================


class ToolIndicator(Widget):
    """Animated tool usage indicator."""

    DEFAULT_CSS = """
    ToolIndicator {
        height: 1;
        padding: 0 1;
    }
    """

    tool_name = reactive("")
    tool_detail = reactive("")

    def compose(self) -> ComposeResult:
        yield Static(id="tool-content")

    def update_tool(self, name: str, detail: str = "") -> None:
        """Update the current tool."""
        self.tool_name = name
        self.tool_detail = detail
        self._update_display()

    def clear(self) -> None:
        """Clear the tool indicator."""
        self.tool_name = ""
        self.tool_detail = ""
        self._update_display()

    def _update_display(self) -> None:
        """Update the display."""
        content = self.query_one("#tool-content", Static)

        if not self.tool_name:
            content.update("")
            return

        text = Text()
        text.append(f"{SYMBOLS['tool']} ", style="yellow")
        text.append(self.tool_name, style="bold")
        if self.tool_detail:
            text.append(f"  {self.tool_detail}", style="dim")

        content.update(text)

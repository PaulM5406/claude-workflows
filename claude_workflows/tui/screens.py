"""Stunning Textual screens for Claude Workflows.

Full-screen TUI experiences for different workflow phases.
"""

from datetime import datetime

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Container, Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import (
    Button,
    Footer,
    Header,
    LoadingIndicator,
    Static,
)

from .components import (
    AgentCard,
    AgentInfo,
    AgentLog,
    PhaseProgress,
    SYMBOLS,
    TicketInfo,
    TicketList,
    ToolIndicator,
    WorkflowHeader,
    WorkflowSummary,
)


# ============================================================================
# Dashboard Screen - Main menu and status
# ============================================================================


class DashboardScreen(Screen):
    """Beautiful dashboard screen showing available workflows."""

    BINDINGS = [
        ("f", "feature", "Feature Workflow"),
        ("b", "bugfix", "Bugfix Workflow"),
        ("c", "ci", "CI Monitor"),
        ("q", "quit", "Quit"),
    ]

    CSS = """
    DashboardScreen {
        background: #1E1E2E;
    }

    #dashboard-container {
        height: 100%;
        padding: 2;
    }

    #welcome-panel {
        height: auto;
        padding: 2;
        margin: 1;
        border: double #7C3AED;
        background: #313244;
    }

    #welcome-title {
        text-align: center;
        padding: 1;
    }

    #workflows-container {
        height: auto;
        padding: 1;
    }

    .workflow-card {
        height: 7;
        padding: 1;
        margin: 1;
        border: round #45475A;
        background: #1E1E2E;
    }

    .workflow-card:hover {
        border: round #8B5CF6;
        background: #313244;
    }

    .workflow-card:focus {
        border: round #06B6D4;
    }

    #footer-hint {
        dock: bottom;
        height: 1;
        padding: 0 2;
        background: #313244;
        color: #6C7086;
    }
    """

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)

        with Container(id="dashboard-container"):
            # Welcome panel
            with Container(id="welcome-panel"):
                yield Static(self._make_welcome(), id="welcome-title")

            # Workflow cards
            with Horizontal(id="workflows-container"):
                yield Button(
                    self._make_workflow_card(
                        "Feature",
                        "Plan and implement new features",
                        SYMBOLS["rocket"],
                    ),
                    id="feature-btn",
                    variant="primary",
                    classes="workflow-card",
                )
                yield Button(
                    self._make_workflow_card(
                        "Bugfix",
                        "Investigate and fix bugs",
                        SYMBOLS["tool"],
                    ),
                    id="bugfix-btn",
                    variant="warning",
                    classes="workflow-card",
                )
                yield Button(
                    self._make_workflow_card(
                        "CI Monitor",
                        "Monitor and fix CI failures",
                        SYMBOLS["git"],
                    ),
                    id="ci-btn",
                    variant="success",
                    classes="workflow-card",
                )

        yield Static("[dim]Press [bold]F[/bold] for Feature | [bold]B[/bold] for Bugfix | [bold]C[/bold] for CI | [bold]Q[/bold] to Quit[/dim]", id="footer-hint")
        yield Footer()

    def _make_welcome(self) -> Text:
        """Create the welcome message."""
        text = Text()
        text.append("\n", style="")
        text.append("  ", style="bold magenta")
        text.append("  Claude Workflows\n\n", style="bold white")
        text.append("  Multi-agent workflow orchestration with Linear & Sentry integration\n", style="dim")
        return text

    def _make_workflow_card(self, title: str, description: str, icon: str) -> str:
        """Create a workflow card content."""
        return f"{icon}  {title}\n\n{description}"

    def action_feature(self) -> None:
        """Start feature workflow."""
        self.app.push_screen("workflow", {"type": "feature"})

    def action_bugfix(self) -> None:
        """Start bugfix workflow."""
        self.app.push_screen("workflow", {"type": "bugfix"})

    def action_ci(self) -> None:
        """Start CI monitor."""
        self.app.push_screen("workflow", {"type": "ci"})

    def action_quit(self) -> None:
        """Quit the application."""
        self.app.exit()


# ============================================================================
# Workflow Screen - Active workflow display
# ============================================================================


class WorkflowScreen(Screen):
    """Beautiful workflow execution screen with live updates."""

    BINDINGS = [
        ("escape", "cancel", "Cancel"),
        ("q", "cancel", "Cancel"),
    ]

    CSS = """
    WorkflowScreen {
        background: #1E1E2E;
    }

    #workflow-container {
        height: 100%;
    }

    #main-content {
        height: 1fr;
    }

    #left-panel {
        width: 40;
        border-right: tall #45475A;
        padding: 1;
    }

    #right-panel {
        width: 1fr;
        padding: 1;
    }

    #status-bar {
        dock: bottom;
        height: 3;
        background: #313244;
        padding: 0 2;
    }

    #loading-container {
        height: auto;
        padding: 2;
        content-align: center middle;
    }
    """

    def __init__(
        self,
        workflow_type: str = "feature",
        title: str = "",
        subtitle: str = "",
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.workflow_type = workflow_type
        self._title = title or self._get_default_title()
        self._subtitle = subtitle or self._get_default_subtitle()
        self._agents: list[AgentInfo] = []
        self._tickets: list[TicketInfo] = []
        self._current_agent_index = -1
        self._start_time = datetime.now()

    def _get_default_title(self) -> str:
        """Get default title for workflow type."""
        titles = {
            "feature": "Feature Development",
            "bugfix": "Bug Investigation & Fix",
            "ci": "CI Monitor",
        }
        return titles.get(self.workflow_type, "Workflow")

    def _get_default_subtitle(self) -> str:
        """Get default subtitle for workflow type."""
        subtitles = {
            "feature": "Architecture -> Implementation -> Review -> PR",
            "bugfix": "Investigation -> Analysis -> Fix -> PR",
            "ci": "Monitor -> Detect -> Fix -> Push",
        }
        return subtitles.get(self.workflow_type, "")

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)

        with Container(id="workflow-container"):
            # Header
            yield WorkflowHeader(
                title=self._title,
                subtitle=self._subtitle,
                workflow_type=self.workflow_type,
            )

            # Phase progress
            yield PhaseProgress(total_phases=4, id="phase-progress")

            # Main content area
            with Horizontal(id="main-content"):
                # Left panel - Tickets and agents
                with Vertical(id="left-panel"):
                    yield TicketList(id="ticket-list")
                    yield Static("", id="agent-container")

                # Right panel - Log output
                with Vertical(id="right-panel"):
                    yield AgentLog(id="agent-log")

            # Status bar
            with Container(id="status-bar"):
                yield ToolIndicator(id="tool-indicator")
                yield Static("", id="status-text")

        yield Footer()

    def on_mount(self) -> None:
        """Initialize the screen."""
        self._start_time = datetime.now()

    def set_phase(self, phase: int, name: str) -> None:
        """Update the current phase."""
        progress = self.query_one("#phase-progress", PhaseProgress)
        progress.update_phase(phase, name)

    def set_tickets(self, tickets: list[TicketInfo]) -> None:
        """Set the ticket list."""
        self._tickets = tickets
        ticket_list = self.query_one("#ticket-list", TicketList)
        ticket_list.set_tickets(tickets)

    def set_current_ticket(self, index: int) -> None:
        """Set the current ticket."""
        ticket_list = self.query_one("#ticket-list", TicketList)
        ticket_list.set_current(index)

    def update_ticket(self, index: int, status: str, pr_url: str | None = None) -> None:
        """Update a ticket's status."""
        if 0 <= index < len(self._tickets):
            self._tickets[index].status = status
            if pr_url:
                self._tickets[index].pr_url = pr_url
        ticket_list = self.query_one("#ticket-list", TicketList)
        ticket_list.update_ticket_status(index, status, pr_url)

    def add_agent(self, info: AgentInfo) -> None:
        """Add an agent to display."""
        self._agents.append(info)
        self._current_agent_index = len(self._agents) - 1
        self._update_agent_display()

    def update_agent_status(self, status: str) -> None:
        """Update the current agent's status."""
        if self._current_agent_index >= 0:
            self._agents[self._current_agent_index].status = status
            if status == "completed":
                self._agents[self._current_agent_index].end_time = datetime.now()
            self._update_agent_display()

    def _update_agent_display(self) -> None:
        """Update the agent display area."""
        container = self.query_one("#agent-container", Static)

        if not self._agents:
            container.update("")
            return

        # Show current agent card
        current = self._agents[self._current_agent_index]
        card = AgentCard(current)
        # Just update the container with agent info text for now
        text = Text()
        status_icons = {
            "pending": (SYMBOLS["pending"], "dim"),
            "running": (SYMBOLS["running"], "cyan"),
            "completed": (SYMBOLS["completed"], "green"),
            "failed": (SYMBOLS["error"], "red"),
        }
        icon, style = status_icons.get(current.status, (SYMBOLS["pending"], "dim"))
        text.append(f"\n{icon} ", style=style)
        text.append(f"{SYMBOLS['agent']} ", style="magenta")
        text.append(current.name, style="bold")
        text.append(f"\n  ({current.model})", style="dim")

        container.update(text)

    def log_tool(self, name: str, detail: str = "") -> None:
        """Log tool usage."""
        log = self.query_one("#agent-log", AgentLog)
        log.log_tool_use(name, detail)

        indicator = self.query_one("#tool-indicator", ToolIndicator)
        indicator.update_tool(name, detail)

    def log_text(self, message: str, style: str = "") -> None:
        """Log text message."""
        log = self.query_one("#agent-log", AgentLog)
        log.log_text(message, style)

    def log_success(self, message: str) -> None:
        """Log success message."""
        log = self.query_one("#agent-log", AgentLog)
        log.log_success(message)

    def log_error(self, message: str) -> None:
        """Log error message."""
        log = self.query_one("#agent-log", AgentLog)
        log.log_error(message)

    def set_status(self, message: str) -> None:
        """Set status bar message."""
        status = self.query_one("#status-text", Static)
        status.update(Text(message, style="dim"))

    def action_cancel(self) -> None:
        """Cancel the workflow."""
        self.app.pop_screen()


# ============================================================================
# Summary Screen - Workflow completion
# ============================================================================


class SummaryScreen(Screen):
    """Beautiful workflow completion summary screen."""

    BINDINGS = [
        ("enter", "close", "Close"),
        ("q", "close", "Close"),
        ("escape", "close", "Close"),
    ]

    CSS = """
    SummaryScreen {
        background: #1E1E2E;
        align: center middle;
    }

    #summary-container {
        width: 80;
        height: auto;
        padding: 2;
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
        with Container(id="summary-container"):
            yield WorkflowSummary(
                title=self._title,
                project_url=self._project_url,
                tickets=self._tickets,
                duration=self._duration,
            )
            yield Button("Close", id="close-btn", variant="success")

        yield Footer()

    def action_close(self) -> None:
        """Close the summary and return."""
        self.app.pop_screen()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle button press."""
        if event.button.id == "close-btn":
            self.action_close()

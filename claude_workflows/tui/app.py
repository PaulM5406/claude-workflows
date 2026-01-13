"""Main Textual application for Claude Workflows.

Stunning terminal UI application that orchestrates all screens.
"""

from pathlib import Path

from textual.app import App

from .screens import DashboardScreen, SummaryScreen, WorkflowScreen
from .components import TicketInfo, AgentInfo


class WorkflowApp(App):
    """Beautiful Claude Workflows TUI application."""

    TITLE = "Claude Workflows"
    SUB_TITLE = "Multi-agent orchestration"

    CSS_PATH = "styles.tcss"

    BINDINGS = [
        ("d", "toggle_dark", "Toggle dark mode"),
        ("ctrl+c", "quit", "Quit"),
    ]

    SCREENS = {
        "dashboard": DashboardScreen,
        "workflow": WorkflowScreen,
        "summary": SummaryScreen,
    }

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._workflow_screen: WorkflowScreen | None = None

    def on_mount(self) -> None:
        """Show dashboard on startup."""
        self.push_screen("dashboard")

    def action_toggle_dark(self) -> None:
        """Toggle dark mode."""
        self.dark = not self.dark

    # ========================================================================
    # Workflow control methods
    # ========================================================================

    def start_workflow(
        self,
        workflow_type: str,
        title: str = "",
        subtitle: str = "",
    ) -> WorkflowScreen:
        """Start a new workflow and show the workflow screen.

        Args:
            workflow_type: Type of workflow (feature, bugfix, ci)
            title: Custom title for the workflow
            subtitle: Custom subtitle

        Returns:
            The WorkflowScreen instance for further updates
        """
        self._workflow_screen = WorkflowScreen(
            workflow_type=workflow_type,
            title=title,
            subtitle=subtitle,
        )
        self.push_screen(self._workflow_screen)
        return self._workflow_screen

    def get_workflow_screen(self) -> WorkflowScreen | None:
        """Get the current workflow screen if active."""
        return self._workflow_screen

    def show_summary(
        self,
        title: str = "Workflow Complete",
        project_url: str | None = None,
        tickets: list[TicketInfo] | None = None,
        duration: float = 0,
    ) -> None:
        """Show the workflow summary screen.

        Args:
            title: Summary title
            project_url: Optional project URL
            tickets: List of completed tickets
            duration: Total duration in seconds
        """
        summary = SummaryScreen(
            title=title,
            project_url=project_url,
            tickets=tickets,
            duration=duration,
        )
        self.push_screen(summary)

    # ========================================================================
    # Convenience methods for updating workflow screen
    # ========================================================================

    def set_phase(self, phase: int, name: str) -> None:
        """Update the current phase."""
        if self._workflow_screen:
            self._workflow_screen.set_phase(phase, name)

    def set_tickets(self, tickets: list[TicketInfo]) -> None:
        """Set the ticket list."""
        if self._workflow_screen:
            self._workflow_screen.set_tickets(tickets)

    def set_current_ticket(self, index: int) -> None:
        """Set the current ticket index."""
        if self._workflow_screen:
            self._workflow_screen.set_current_ticket(index)

    def update_ticket(self, index: int, status: str, pr_url: str | None = None) -> None:
        """Update a ticket's status."""
        if self._workflow_screen:
            self._workflow_screen.update_ticket(index, status, pr_url)

    def add_agent(self, info: AgentInfo) -> None:
        """Add an agent to display."""
        if self._workflow_screen:
            self._workflow_screen.add_agent(info)

    def update_agent_status(self, status: str) -> None:
        """Update the current agent's status."""
        if self._workflow_screen:
            self._workflow_screen.update_agent_status(status)

    def log_tool(self, name: str, detail: str = "") -> None:
        """Log tool usage."""
        if self._workflow_screen:
            self._workflow_screen.log_tool(name, detail)

    def log_text(self, message: str, style: str = "") -> None:
        """Log a text message."""
        if self._workflow_screen:
            self._workflow_screen.log_text(message, style)

    def log_success(self, message: str) -> None:
        """Log a success message."""
        if self._workflow_screen:
            self._workflow_screen.log_success(message)

    def log_error(self, message: str) -> None:
        """Log an error message."""
        if self._workflow_screen:
            self._workflow_screen.log_error(message)

    def set_status(self, message: str) -> None:
        """Set the status bar message."""
        if self._workflow_screen:
            self._workflow_screen.set_status(message)


def run_tui() -> None:
    """Run the TUI application."""
    app = WorkflowApp()
    app.run()


def run_workflow_tui(
    workflow_type: str,
    title: str = "",
    subtitle: str = "",
) -> WorkflowApp:
    """Create a TUI app configured for a specific workflow.

    This is useful for running a workflow directly without the dashboard.

    Args:
        workflow_type: Type of workflow (feature, bugfix, ci)
        title: Custom title
        subtitle: Custom subtitle

    Returns:
        The configured WorkflowApp (not yet running)
    """
    app = WorkflowApp()

    # Override on_mount to start workflow directly
    original_mount = app.on_mount

    def custom_mount() -> None:
        app.start_workflow(workflow_type, title, subtitle)

    app.on_mount = custom_mount  # type: ignore
    return app


if __name__ == "__main__":
    run_tui()

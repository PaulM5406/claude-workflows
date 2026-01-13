"""Beautiful interactive forms using questionary.

Charm Huh-inspired forms for gathering workflow inputs.
"""

from dataclasses import dataclass

import questionary
from questionary import Style
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

console = Console()

# Charm-inspired style for questionary
CHARM_STYLE = Style([
    ("qmark", "fg:#7C3AED bold"),           # Question mark
    ("question", "fg:white bold"),           # Question text
    ("answer", "fg:#06B6D4 bold"),           # User's answer
    ("pointer", "fg:#EC4899 bold"),          # Selection pointer
    ("highlighted", "fg:#8B5CF6 bold"),      # Highlighted option
    ("selected", "fg:#10B981"),              # Selected items
    ("separator", "fg:#6C7086"),             # Separators
    ("instruction", "fg:#6C7086 italic"),    # Instructions
    ("text", "fg:white"),                    # Plain text
    ("disabled", "fg:#45475A italic"),       # Disabled items
])


@dataclass
class FeatureInput:
    """Input data for feature workflow."""

    description: str
    team: str
    include_tests: bool = True
    include_docs: bool = False
    priority: str = "normal"


@dataclass
class BugfixInput:
    """Input data for bugfix workflow."""

    ticket_id: str
    run_investigation: bool = True
    auto_fix: bool = False


def print_form_header(title: str, subtitle: str = "") -> None:
    """Print a beautiful form header."""
    text = Text()
    text.append("", style="bold magenta")
    text.append(f" {title}", style="bold white")

    panel = Panel(
        text,
        subtitle=subtitle if subtitle else None,
        border_style="magenta",
        padding=(0, 1),
    )
    console.print(panel)
    console.print()


def get_feature_input(
    description: str | None = None,
    team: str | None = None,
    interactive: bool = True,
) -> FeatureInput:
    """Get feature workflow input with beautiful prompts.

    Args:
        description: Pre-filled description (skip prompt if provided)
        team: Pre-filled team (skip prompt if provided)
        interactive: Whether to show interactive prompts

    Returns:
        FeatureInput with all required data
    """
    if not interactive:
        return FeatureInput(
            description=description or "",
            team=team or "staff",
        )

    print_form_header(
        "Feature Planning",
        "Let's plan your new feature",
    )

    # Description
    if description:
        feature_desc = description
        console.print(f"[dim] Feature:[/dim] [cyan]{description}[/cyan]\n")
    else:
        feature_desc = questionary.text(
            "Describe the feature you want to implement:",
            instruction="(Be as detailed as possible)",
            style=CHARM_STYLE,
            multiline=True,
        ).ask()

        if not feature_desc:
            raise KeyboardInterrupt("User cancelled")

    console.print()

    # Team selection
    if team:
        selected_team = team
        console.print(f"[dim] Team:[/dim] [cyan]{team}[/cyan]\n")
    else:
        selected_team = questionary.select(
            "Which team should own this feature?",
            choices=[
                questionary.Choice("Staff Engineering", value="staff"),
                questionary.Choice("Defects", value="defects"),
                questionary.Choice("Chapter API", value="chapter-api"),
                questionary.Choice("SRE", value="sre"),
            ],
            style=CHARM_STYLE,
            instruction="(Use arrow keys to navigate)",
        ).ask()

        if not selected_team:
            raise KeyboardInterrupt("User cancelled")

    console.print()

    # Priority
    priority = questionary.select(
        "What's the priority?",
        choices=[
            questionary.Choice(" Urgent", value="urgent"),
            questionary.Choice(" High", value="high"),
            questionary.Choice(" Normal", value="normal"),
            questionary.Choice(" Low", value="low"),
        ],
        default=" Normal",
        style=CHARM_STYLE,
    ).ask()

    if not priority:
        priority = "normal"

    console.print()

    # Options with checkboxes
    options = questionary.checkbox(
        "Additional options:",
        choices=[
            questionary.Choice("Include unit tests", checked=True),
            questionary.Choice("Generate documentation", checked=False),
            questionary.Choice("Create Linear project", checked=True),
        ],
        style=CHARM_STYLE,
        instruction="(Space to toggle, Enter to confirm)",
    ).ask()

    if options is None:
        options = ["Include unit tests", "Create Linear project"]

    console.print()

    # Confirmation
    console.print(Panel(
        f"[bold]Feature:[/bold] {feature_desc[:80]}{'...' if len(feature_desc) > 80 else ''}\n"
        f"[bold]Team:[/bold] {selected_team}\n"
        f"[bold]Priority:[/bold] {priority}\n"
        f"[bold]Options:[/bold] {', '.join(options) if options else 'None'}",
        title="[bold green] Review[/bold green]",
        border_style="green",
    ))

    confirm = questionary.confirm(
        "Proceed with feature planning?",
        default=True,
        style=CHARM_STYLE,
    ).ask()

    if not confirm:
        raise KeyboardInterrupt("User cancelled")

    return FeatureInput(
        description=feature_desc,
        team=selected_team,
        include_tests="Include unit tests" in options,
        include_docs="Generate documentation" in options,
        priority=priority,
    )


def get_bugfix_input(
    ticket_id: str | None = None,
    interactive: bool = True,
) -> BugfixInput:
    """Get bugfix workflow input with beautiful prompts.

    Args:
        ticket_id: Pre-filled ticket ID (skip prompt if provided)
        interactive: Whether to show interactive prompts

    Returns:
        BugfixInput with all required data
    """
    if not interactive:
        return BugfixInput(
            ticket_id=ticket_id or "",
            run_investigation=True,
        )

    print_form_header(
        "Bug Investigation",
        "Let's fix that bug",
    )

    # Ticket ID
    if ticket_id:
        bug_ticket = ticket_id
        console.print(f"[dim] Ticket:[/dim] [cyan]{ticket_id}[/cyan]\n")
    else:
        bug_ticket = questionary.text(
            "Enter the Linear ticket ID:",
            instruction="(e.g., DEF-123, STAFF-456)",
            style=CHARM_STYLE,
            validate=lambda x: len(x) > 0 or "Ticket ID is required",
        ).ask()

        if not bug_ticket:
            raise KeyboardInterrupt("User cancelled")

    console.print()

    # Phase selection
    phase = questionary.select(
        "What would you like to do?",
        choices=[
            questionary.Choice(
                " Investigate first (recommended)",
                value="investigate",
            ),
            questionary.Choice(
                " Jump straight to fixing",
                value="fix",
            ),
            questionary.Choice(
                " Full auto-fix (investigate + fix)",
                value="auto",
            ),
        ],
        style=CHARM_STYLE,
    ).ask()

    if not phase:
        phase = "investigate"

    console.print()

    # Confirmation
    phase_desc = {
        "investigate": "Investigate and create fix plan",
        "fix": "Implement fix based on existing plan",
        "auto": "Full automated investigation and fix",
    }

    console.print(Panel(
        f"[bold]Ticket:[/bold] {bug_ticket}\n"
        f"[bold]Action:[/bold] {phase_desc[phase]}",
        title="[bold green] Review[/bold green]",
        border_style="green",
    ))

    confirm = questionary.confirm(
        "Proceed with bugfix workflow?",
        default=True,
        style=CHARM_STYLE,
    ).ask()

    if not confirm:
        raise KeyboardInterrupt("User cancelled")

    return BugfixInput(
        ticket_id=bug_ticket,
        run_investigation=phase in ("investigate", "auto"),
        auto_fix=phase == "auto",
    )


# ============================================================================
# Quick prompts for common use cases
# ============================================================================


def confirm_action(message: str, default: bool = True) -> bool:
    """Quick confirmation prompt."""
    return questionary.confirm(
        message,
        default=default,
        style=CHARM_STYLE,
    ).ask() or False


def select_team() -> str:
    """Quick team selection."""
    return questionary.select(
        "Select team:",
        choices=[
            questionary.Choice("Staff Engineering", value="staff"),
            questionary.Choice("Defects", value="defects"),
            questionary.Choice("Chapter API", value="chapter-api"),
            questionary.Choice("SRE", value="sre"),
        ],
        style=CHARM_STYLE,
    ).ask() or "staff"


def get_text_input(prompt: str, required: bool = True) -> str:
    """Quick text input."""
    validator = (lambda x: len(x) > 0 or "This field is required") if required else None
    return questionary.text(
        prompt,
        style=CHARM_STYLE,
        validate=validator,
    ).ask() or ""


def select_from_list(prompt: str, choices: list[str]) -> str:
    """Quick selection from list."""
    return questionary.select(
        prompt,
        choices=choices,
        style=CHARM_STYLE,
    ).ask() or choices[0] if choices else ""


class FeatureForm:
    """Legacy class for backwards compatibility."""

    @staticmethod
    def run(
        description: str | None = None,
        team: str | None = None,
        interactive: bool = True,
    ) -> FeatureInput:
        """Run the feature form."""
        return get_feature_input(description, team, interactive)


class BugfixForm:
    """Legacy class for backwards compatibility."""

    @staticmethod
    def run(
        ticket_id: str | None = None,
        interactive: bool = True,
    ) -> BugfixInput:
        """Run the bugfix form."""
        return get_bugfix_input(ticket_id, interactive)

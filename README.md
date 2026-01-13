# Claude Workflows

Multi-agent workflow orchestration using the Claude Agent SDK with human-in-the-loop control.

## Features

- **Human-in-the-Loop Workflows**: Stop after planning to review before implementation
- **Feature Development Workflow**: Complete lifecycle from requirements to merged PRs
- **Bug Fix Workflow**: From Linear ticket (with Sentry link) to fix PR
- **Linear Integration**: Automatic project/ticket creation and status sync
- **Sentry Integration**: AI-powered root cause analysis with Seer
- **Multi-Agent Orchestration**: Architect → Developer → Tester → Reviewer → Compliance

## Installation

```bash
cd ~/.claude/workflow-cli
pip install -e .
```

## Usage

### Feature Development (Two Phases)

```bash
# Phase 1: Plan - Creates architecture and Linear project/tickets
claude-workflow feature:plan "Add user notification preferences"
claude-workflow feature:plan "Implement webhook retry" --team chapter-api

# Review and modify tickets in Linear...

# Phase 2: Implement - Implements each ticket
claude-workflow feature:implement <project-id>
```

### Bug Fix (Two Phases)

```bash
# Phase 1: Investigate - Analyzes bug and creates fix plan
claude-workflow bugfix:investigate DEF-123

# Review fix plan in Linear...

# Phase 2: Fix - Implements the fix
claude-workflow bugfix:fix DEF-123
```

### Utilities

```bash
# List available agents
claude-workflow agents

# List Linear teams
claude-workflow teams

# Manage worktrees
claude-workflow worktrees
claude-workflow worktrees --clean
```

## Workflows

### Feature Development Workflow

```
PHASE 1: PLANNING (claude-workflow feature:plan)
├── Architect agent designs system and creates task breakdown
├── Create Linear project in specified team
└── Create tickets with acceptance criteria
    ↓
    STOP: Review and modify tickets in Linear
    ↓
PHASE 2: IMPLEMENTATION (claude-workflow feature:implement)
├── Fetch current tickets from project (respects user changes)
└── For each ticket:
    ├── Create git worktree: feature/[TICKET-ID]-description
    ├── Developer agent implements
    ├── Tester agent writes tests
    ├── Reviewer agent reviews
    ├── Compliance agent checks CLAUDE.md rules
    ├── Create PR
    └── Update Linear status
```

### Bug Fix Workflow

```
PHASE 1: INVESTIGATION (claude-workflow bugfix:investigate)
├── Fetch Linear ticket
├── Extract Sentry link
├── Analyze with Seer AI
├── Create detailed fix plan
└── Add investigation report + fix plan to Linear
    ↓
    STOP: Review fix plan in Linear
    ↓
PHASE 2: FIX (claude-workflow bugfix:fix)
├── Create worktree: fix/[TICKET-ID]-description
├── Debugger agent implements fix
├── Tester agent adds regression test
├── Reviewer agent checks fix
├── Compliance agent verifies rules
├── Create PR with root cause analysis
└── Update Linear status
```

## Agents

| Agent | Model | Role |
|-------|-------|------|
| architect | Opus | System design and task breakdown |
| developer | Sonnet | Code implementation |
| tester | Sonnet | Test automation |
| reviewer | Sonnet | Code review |
| compliance | Sonnet | CLAUDE.md rules verification |
| debugger | Sonnet | Bug investigation and fixing |

## Linear Teams

| Key | Description |
|-----|-------------|
| staff | General development team |
| defects | Bug tracking team |
| chapter-api | API development team |
| sre | Site reliability team |

## Requirements

- Python 3.11+
- Claude Code SDK (`claude-code-sdk`)
- `gh` CLI for PR creation
- Linear MCP server configured
- Sentry MCP server configured (for bug fix workflow)

## Configuration

The workflows use MCP tools for Linear and Sentry integration. Ensure your Claude Code configuration has these servers enabled:

```json
{
  "mcpServers": {
    "linear": { ... },
    "sentry": { ... }
  }
}
```

# Crosscheck Relay

[한국어](README.md) | **English**

Crosscheck Relay is a skill that guides several AI coding tools to split work by role and check each other's results. You install it in Claude Code and Codex, and GitHub Copilot writes the code. The name describes the idea: results are cross-checked, and work is relayed from one step to the next.

The skill grew out of personal use, so its model names and role assignments match the author's setup. After installing it, adjust the [model settings](#installation) to match your own.

> The skill's instructions and reference documents are written in Korean. Only this README is available in English.

## Why it exists

Giving one AI agent the research, the implementation and the review tends to cause these problems:

- It reviews its own work and misses its own mistakes.
- It uses large models and many steps on small tasks, wasting time and usage.
- When a usage limit interrupts it, it is hard to tell what was finished, and work may be repeated.
- It changes files beyond the approved scope, or reports unverified work as done.

This skill aims to reduce these problems by **separating the writer from the reviewers, running only the steps a task needs, and recording progress and evidence**.

## How it works

```mermaid
flowchart TD
    A[Request] --> B[Choose only the roles needed]
    B --> C[Research and planning<br/>research · plan · challenge]
    C --> D{User approval}
    D --> E[Writing by Copilot<br/>implement]
    E --> F[Testing and review<br/>test · verify]
    F --> G[Audits for high-risk work<br/>audit1 · audit2]
    G --> H[Report]
```

The diagram shows a task that uses every role. In practice, only the roles a task needs are used. For example, a simple lookup is answered directly, and a small edit that does not change behavior only goes through writing and testing.

1. **Classify the task.** The request type, the risk and whether behavior changes determine which roles are needed.
2. **Assign a model to each role.** Difficulty, uncertainty, risk and required capability are rated, and a model and reasoning effort that are actually available are chosen.
3. **Work within the approved scope.** Copilot is the only writer. If the requirements or files change, earlier review results become invalid.
4. **Keep review separate from writing.** When a task needs verification, Claude does it, separately from Copilot, the writer. High-risk work is audited in turn by two different models in new conversations, and the second audit is not told the first one's verdict.
5. **Record the state.** Interrupted work continues from the remaining steps after the saved records are checked.

## Modes

| Mode | When to use it | Example request |
|---|---|---|
| A. Concepts | To understand terms and how ideas differ | "What is the difference between a subagent and an agent team?" |
| B. System design | To plan an automation or a multi-agent structure | "Design an agent loop that writes a daily report" |
| C. Agent definitions | To create personal agents for Claude Code or Codex | "Create a read-only review agent" |
| D. Failure diagnosis | To find why work was repeated, delayed or went off plan | "Diagnose why this task ran twice" |
| E. Execution | To carry out approved work by role | "Implement this feature and have it independently verified" |

For system design, the skill considers a single prompt, a single agent, subagents, an agent team and a loop, in that order, and picks the simplest option that solves the problem.

## What's inside

| Part | Files | Contents |
|---|---|---|
| Entry point | [SKILL.md](SKILL.md) | Modes and which documents to read for each task |
| Knowledge | [CONCEPTS](CONCEPTS.md), [PATTERNS](PATTERNS.md), [FAILURES](FAILURES.md), [DECISION](DECISION.md), [SOURCES](SOURCES.md) | Concepts, design patterns, failure types and safeguards, decision criteria, differences between sources |
| Execution rules | [WORKFLOW](WORKFLOW.md), [ROUTING](ROUTING.md), [MODEL_ROUTING](MODEL_ROUTING.md), [OPERATIONS](OPERATIONS.md), [CHECKS](CHECKS.md) | Role selection, Superpowers integration, model assignment, approval and review procedures, record templates |
| Settings | [stages.json](stages.json) | Default model per role, repetition limits, required checks |
| Selection | `stage_planner.py`, `model_router.py` | Choose the roles and models to use |
| Limits and resuming | `local_advisory.py`, `handoff_runner.py`, `quota_status.py`, `stage_telemetry.py` | Check usage limits, switch to another tool, resume after interruption, log runs |
| Role files | [agents/codex](agents/codex), [agents/claude](agents/claude) | Five roles for Codex, two for Claude Code |

The local runner (`local_advisory.py`) switches tools and resumes automatically only for the research, plan and challenge steps. Steps that write files are never switched to another tool automatically.

## Installation

Python 3.10 or later is required. It has only been tested with Python 3.13 on Windows. Run the commands below in PowerShell from the folder where you downloaded this repository. They overwrite existing files with the same names, so back up the existing folder first if you already installed the skill.

**1. Copy the 18 skill files.** To install for Codex, change `.claude` to `.codex` in the first line.

```powershell
$dest = "$HOME\.claude\skills\crosscheck-relay"
New-Item -ItemType Directory -Force $dest | Out-Null
Get-ChildItem -File | Where-Object { ($_.Extension -in '.md', '.py' -or $_.Name -eq 'stages.json') -and $_.Name -notmatch '^(README.*|test_.*|smoke_handoff\.py)$' } | Copy-Item -Destination $dest
```

**2. Copy the role files if you need them.** Put `agents/claude/*.md` in `~/.claude/agents/` and `agents/codex/*.toml` in `~/.codex/agents/`.

**3. Check the model settings.** Make sure your accounts can use the models named in [stages.json](stages.json) and the role files. If some are unavailable, also adjust the assignment tables in [MODEL_ROUTING.md](MODEL_ROUTING.md) and `model_router.py`.

If you also install [Superpowers](https://github.com/obra/superpowers), [ROUTING.md](ROUTING.md) connects each type of task to a matching development procedure. Without it, steps that require one of those procedures stop until an approved substitute is available.

Checking Copilot usage limits requires `github-copilot-sdk==1.0.35` in a separate Python environment. [WORKFLOW.md](WORKFLOW.md) explains how to configure the limits.

## Safety principles

- Installing the skill does not start scheduled jobs, unattended loops, paid calls or GitHub changes.
- Builds, deployments, pushes, merges and external messages each need separate approval.
- If a specified model is unavailable, the skill says so and either stops or uses an approved alternative that it names.
- Models, usage and results that could not be confirmed are recorded as unconfirmed, not guessed.
- Unattended loops are off by default. Before using them, you need user approval, token and cost limits, and a way to measure usage and stop.

## Tests

```powershell
python -B -m unittest test_model_router test_quota_status test_workflow
```

The tests use simulated data and do not call AI models. `smoke_handoff.py` calls real AI tools and consumes usage, so run it only when you need it.

## Known limitations

- Most of the rules are instructions for an AI. They do not provide operating-system access control or file locking.
- The model assignment table is based on experience. It does not prove that one choice is more accurate or cheaper than another.
- Waiting for limits to reset and resuming were checked with simulated tests. Automatic resumption after a real account runs out of usage has not been confirmed yet.
- `--wait` works only while the program is running and the approval is valid. After restarting your PC, you have to run it again.

## Related projects

The workflow connects to [Superpowers](https://github.com/obra/superpowers), and the handoff and review methods draw on [OpenSpec](https://github.com/Fission-AI/OpenSpec), [GSD](https://github.com/open-gsd/gsd-core) and others. Concepts and sources are collected in [SOURCES.md](SOURCES.md).

## License

You may use, modify and distribute this project under the [MIT License](LICENSE). Linked documents and projects have their own licenses.

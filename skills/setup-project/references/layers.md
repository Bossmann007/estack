# Layers: global vs per-repo

Use this when deciding what to write. Prefer repair over duplicate.

## Global (`~/.claude/`), shared across projects

| Asset | Expected path | Role |
|-------|---------------|------|
| Instructions | `~/.claude/CLAUDE.md` | global rules, installed from the kit's `claude/CLAUDE.md` |
| Model rule | `~/.claude/rules/pstack-models.md` | which model each pstack role uses, written by `/setup-pstack` |
| MCP | `claude mcp list` | codebase-memory, context7, ai-memory |
| Hooks | `~/.claude/settings.json` + `~/.claude/hooks/` | kit hooks; companions (ai-memory, rtk) are kept by the merge |
| Skills | `~/.claude/skills/` | links to the kit's `skills/` |
| Plugins | `~/.claude/plugins/installed_plugins.json` | pstack |

Repair (step 1) only when something above is missing or broken. Do not copy global rules into the target repo.

## Per-repo, created or updated by this skill

| Asset | Path | Role |
|-------|------|------|
| Durable memory | `AGENTS.md` | `## Learned User Preferences`, `## Learned Workspace Facts` |
| Project brain | `PROJECT.md` | Stack, commands, architecture, decisions table |
| Health check | `scripts/verify` | The repo's real checks in one command; fails when no test passed |
| User-path proof | `.claude/skills/verify-<app>/` | Drives the app as a user does; only for a repo with an app, only if accepted |
| Ephemeral state | `.claude/state/` | checkpoint.json, session.json, failures.jsonl |
| Ignore noise | `.gitignore` | Ignore state files (kit snippet) |
| Eng. skills config | `docs/agents/*` | issue-tracker, domain, optional triage-labels |
| Domain docs | `CONTEXT.md` + `docs/adr/` | Created lazily by domain-modeling |

The long-horizon wiki (opt-in) lives in the **ai-memory** data dir / server, not under `.claude/state/`. See `../../setup-ai-memory/SKILL.md`.

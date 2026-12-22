# Decisions locked — 2026-08-29

User approved Phase 7 build. Reference for future sessions.

| # | Question | Decision |
|---|----------|----------|
| 1 | Hermes WhatsApp | User already handled |
| 2 | superpowers vs OMH vs ralph-loop | **superpowers default**, ralph-loop optional, **skip OMH** |
| 3 | pucpr-canvas | **Migrated** to `~/.cursor/skills/pucpr-canvas` |
| 4 | ponytail+caveman global | **Yes** — all projects |
| 5 | MCP global | **Yes** — token-engine, codebase-memory, context7, notion |
| 6 | Notion | **Integrate** via MCP OAuth |
| 7 | Observability | **Minimal tokens** — caveman_stats on demand only |
| 8 | Checkpoints | **Yes** — `.cursor/state/checkpoint.json` |
| 9 | cursor-kit | **Yes** — `~/Projects/estack` replaces dotagents |
| 10 | Plugins | User already configured — leave as-is |

## Built in Phase 7

- `~/.cursor/rules/` — ponytail, caveman, token-engine, cbm-first, session-continuity
- `~/.cursor/mcp.json` — 4 MCP servers
- `~/.cursor/hooks.json` — sessionStart, postToolUse, afterFileEdit
- `~/.cursor/hooks/token-engine-session.py`, `compress-tool-output.py`
- `~/.cursor/skills/pucpr-canvas/SKILL.md`
- `~/Projects/estack/` — template repo
- `token-engine/docs/CURSOR-ENV.md` (replaced HARNESS_PROMPT.md)
- `token-engine/AGENTS.md`, `PROJECT.md`, checkpoint scaffold

## Built in Phase 7–29

- Global hooks: sessionStart, postToolUse, postToolUseFailure, afterFileEdit, stop
- `cursor_state.py`: checkpoint, session, failures, minimal observability
- Skills: dev-workflow, update-checkpoint, project-brain, context-engine
- Rules: explainability, memory-security
- cursor-kit docs: ARCHITECTURE, MEMORY, WORKFLOWS, etc.
- Tests: cursor-kit/tests/test_cursor_state.py

## Next (user action)

1. Reload Cursor window
2. Connect Notion MCP (OAuth prompt)
3. `python -m unittest discover -s ~/Projects/estack/tests`

## Built on branch `enzo` (2026-09-12)

- Plugin ships `rules/` + `hooks/cursor-hooks.json` (usable without machine-only copies; not `hooks/hooks.json`, which Claude Code auto-loads in Claude format)
- `templates/hooks.json.template` + sync-hooks writes `~/.cursor/hooks.json`
- `scripts/sync-rules.sh` / `.ps1` mirrors rules + seeds pstack `inherit-parent` example
- Kit `PROJECT.md` documents the maintainer working configuration

## Update 2026-10 (Claude Code primary)

- Agent state dir is `.claude/state` (hooks migrate legacy `.cursor/state` once).
- Install everything with `./scripts/sync-all.sh`; skills shadowed by built-ins/superpowers are not linked (see `scripts/sync-claude.sh`).
- Notion dropped; TiDB is per project (never global); ai-memory is the long-term memory layer.
- Notion/superpowers/OMH rows above are historical (Phase 7, 2026-08).

## Update 2026-12 (public stack)

- token-engine removed from the kit (maintainer, 2026-12-03); handled separately later. Rows above that name it are historical.
- The removed hook and rule file names stay in the merge and sync scripts (`LEGACY`) only to clean old installs.

## Update 2026-12-15 (safe-merge)

- **Allowlist, not denylist.** `scripts/safe-merge` merges only `estack`, `One` and `bots`, each checked by exact name and by numeric GitHub repo id. A denylist lets a renamed or new repo through and publishes the names it protects. Adding a repo is a PR that adds its name and id.
- **R1, open: the verify-at log is a record, not proof.** verify-at runs the tested code as the same macOS user that owns the logs, so that code can write a valid log for any sha. This holds until verify-at runs as a separate macOS user or in a VM. The approval files have the same limit: whoever runs safe-merge writes them.
- **git and gh run from fixed system paths**, without the user's or the system's git config. git gets its credentials from `gh auth git-credential`.

## Update 2026-12-18 (factory gates)

- **scope-guard diffs from the merge-base**, not the two-dot `base..head`: the base moves while threads build, and a two-dot diff would blame a branch for every file master changed since it forked.
- **Gate files need an explicit opt-in.** scope-guard refuses changes to the gate scripts, `.github/` and the contract even when OWNS lists them, because agents have been seen editing the check that blocked them. `--allow-gate-edit` is for a task whose subject is the gate, and it prints a warning.
- **t3-claim over-refuses.** Two globs conflict unless their literal prefixes differ; that blocks some disjoint pairs (`src/*.py`, `src/*.md`) but never misses a shared path. Repos are keyed by git common dir so worktrees of one repo collide.
- **approval-receipt is a record, not proof** (same limit as R1): it hashes the text it is given. For every `--verdict APPROVE`, with or without an approval file, the text's first non-empty line must be exactly `APPROVE <sha40>` and the text must not ask for changes; a text that starts with that line and argues against it in other words still passes.
- **Python checks run with `-I`.** `scripts/verify`, CI and the gate scripts' shebangs isolate Python, so a `re.py` or `tokenize/` added next to a check cannot shadow the stdlib and turn it off. Calling a gate as `python3 scripts/<gate>` skips the shebang and loses that. The gate tests start the Python checks with `-I` too.
- **scope-guard decides from its own verified copy, not from the thread's object store.** Re-hashing the objects it read did not converge: each review round found another object or another reader (loose objects, then packs holding one id twice, then commit cycles and the contract blob). It now fetches base and head by id into an empty repo in a private temp dir, with `transfer.fsckObjects` on and only the `file` transport allowed, and runs merge-base, the diff and the contract lookup there. git names every fetched object by hashing its bytes and refuses a fetch that lacks a reachable object, so forged, swapped or missing objects, grafts, replace refs and commit-graphs in the source either fail the fetch or change nothing. For the file transport git drops `GIT_CONFIG_PARAMETERS`, `GIT_GRAFT_FILE` and `GIT_NO_REPLACE_OBJECTS` before it runs `upload-pack` in the source (`git rev-parse --local-env-vars`), so that side does read the thread's commit-graph; the per-object check keeps the result the same (exit 64 or the true history). Cost: the whole history of both commits is copied on every run, and a history with an object `git fsck` calls an error is refused.
- **What that leaves open** is R1's class: a process of the same macOS user can race the temp dir, swap the `git` on PATH or edit a contract kept where it can write. scope-guard still takes base and head as 40-hex ids, refuses `core.worktree` and shallow clones, and lists as gate files every check that `scripts/verify` and CI run, every other script a gate test runs (`scripts/check-public.sh`, `scripts/goal-run.sh`), the tests of those checks and `tests/budgets.json` (a test keeps the scripts, the tests and the `tests/` modules they import in that list in step: every file under `scripts/`, and every code file outside `scripts/`, `tests/` and dot folders, whose name appears in a gate test or in a `tests/` module it imports, and every such module, must be listed; the check is static, so a name built at run time, `importlib.import_module` or a `tests/` file run as a subprocess escapes it). So that ordinary files stay quiet, a non-code file or a plain-word script under `scripts/` counts only when cited by path, and code outside `scripts/` only when the test also names each of its folders.
- **A contract line with a colon glued to its value is refused, not interpreted.** Read as a header, `API:v1/x.py` ended MUST NOT TOUCH and dropped the lines after it; read as a glob, `READS:docs/x.md, src/locked.py` widened OWNS and `MUST NOT TOUCH:src/secret.py` was lost. scope-guard exits 64 for any such line inside the two sections and for `OWNS:x` or `MUST NOT TOUCH:x` anywhere in the file.
- **Python bytecode that a diff adds or changes is refused**, even with OWNS and `--allow-gate-edit` (deleting it is allowed): Python loads a planted `__pycache__/*.pyc` in place of the source beside it, and nobody reviews one.
- **Lints run before the code under test.** `scripts/verify` runs the lints and the secret scan before `unittest`, and CI runs `validate-docs` before `scripts/verify`, so a test that edits the tree cannot change what the lints see.
- **`scripts/verify` runs each gate test alone, then counts the rest.** A test file a thread owns can call `os._exit(0)` at import and end `unittest discover` with exit 0 and no output (a new `tests/test_000.py` does it too). `scripts/verify` first runs every `tests/test_*.py` listed in `GATES` as its own `python3 -I` process with an empty `pycache_prefix`, so no `.pyc` from the tree is loaded, where only the `tests/` modules listed in `GATES` can be imported by name (`test_approval_receipt` imports `test_safe_merge`, so `tests/` cannot simply be off the path), and each must print `Ran N tests`, not all skipped, and end in `OK`. Then `unittest discover`, with its own empty `pycache_prefix`, must print `Ran N tests` with N at or above `MIN_TESTS` and end in `OK`. What this leaves open: an owned test can print a fake `Ran 999 tests` and `OK` before it exits, so only the isolated gate run is out of its reach. Cost: the gate tests run twice, once alone and once inside discover. Lower `MIN_TESTS` in `scripts/verify` (a gate edit) when tests are removed on purpose.

---
name: setup-project
description: >
  Bootstrap or repair a repo for the Bossmann agent stack on Claude Code: AGENTS.md + PROJECT.md + .claude/state,
  an executable scripts/verify that runs the repo's real checks, docs/agents, and optional companions. Use whenever
  the user asks to set up / setar / scaffold a project or repo for agents, or says the repo is missing agent memory,
  checkpoints, scripts/verify, docs/agents or stack integration, even if they do not say "setup-project". Prefer this
  over ad-hoc copying of templates.
disable-model-invocation: true
---

# Setup project

One coherent per-repo setup on top of the global Claude Code environment. Compose existing skills and templates; do not rewrite them inline.

Canonical kit root: `~/Projects/estack` (the git checkout itself, no symlink). If missing, resolve from the plugin/repo path that contains `templates/AGENTS.md.template`.

Read `references/layers.md` before writing files so global vs per-repo stays clear.
`<pstack>` is the `installPath` of `pstack@cursor-plugins` in `~/.claude/plugins/installed_plugins.json`.

## Locked decisions (this skill)

- **A2**: per-repo setup + **global repair** when MCP / hooks / pstack are missing
- **B3**: support **new empty repo** and **existing workspace**; ask which at start
- **C**: ask interview depth **1 (minimal)** or **2 (completo)** before phase 2+
- Idempotent: never clobber a filled `AGENTS.md`, `PROJECT.md` or `scripts/verify`; only create or fill gaps
- Portuguese OK in chat; keep paths, identifiers, and file contents in English unless the target project is PT-first

## Process

### 0. Mode + interview depth

Ask two questions up front (one answer each; lead with the recommended default), and skip one the user already answered:

1. **Target mode** (recommended: existing repo if a project root is already open)
   - **Existing repo**: scaffold into the current project root
   - **New repo**: confirm name + parent dir (prefer `~/Projects/`), create it, `git init`, and use its absolute path for every later step

2. **Interview depth**
   - **1, Minimal**: issue tracker (via Matt Pocock setup) + "fill `PROJECT.md` now?"
   - **2, Completo**: everything in 1, plus confirm the stack summary and offer quality gates (step 6), ai-memory (step 7) and the codebase-memory index (step 8)

### 1. Global pré-check (repair only if broken)

1. Run `~/Projects/estack/scripts/doctor`: MCP servers, skill links, hook files and ai-memory, one PASS or FAIL line each. A FAIL in one of those: repair with `TOOLS=claude ~/Projects/estack/scripts/sync-all.sh` (merge-safe) and rerun `doctor` to confirm. ai-memory is never installed when all three are absent: the binary (`command -v ai-memory` or `~/Applications/ai-memory/ai-memory`), its line in `claude mcp list`, and its hooks in `~/.claude/settings.json`; then leave it to step 7 and add `SKIP_AI_MEMORY=1`. Any one present with a FAIL is broken: repair it.
2. Check that `<pstack>` resolves and `~/.claude/rules/pstack-models.md` exists. Plugin missing: tell the user, do not fake an install. Rule missing: the user runs `/setup-pstack`.

Summarize what was OK vs repaired in one short block before continuing.

### 2. Kit scaffold (idempotent)

Run `~/Projects/estack/scripts/install.sh <repo>`; without that checkout, copy the same files from this plugin's root (`templates/`, `state/checkpoint.json.example`). It creates only what is absent. Check each:

1. `AGENTS.md`: if this run created it, check that `grep -c '^## Learned' AGENTS.md` prints 2. Do not invent learned bullets
2. `PROJECT.md`: verify with `test -s PROJECT.md`
3. `.claude/state/checkpoint.json`: check it parses with `python3 -I -m json.tool`, and that `.gitignore` covers it with `git check-ignore`

Check: `git status --short` shows no new (`??`) file beyond the ones above; it may still list changes you did not make.

### 3. Project brain

If `PROJECT.md` is still template-empty, or the user said yes to filling it:

- Derive stack/commands from manifests (`package.json`, `pyproject.toml`, README, CI)
- Keep the Decisions table for approved architecture only
- Never store secrets

Depth **1**: ask before filling an existing non-empty `PROJECT.md`.
Depth **2**: fill/refresh from manifests unless the user declines.

Check: every command in `PROJECT.md` exists in a manifest; confirm with `grep`.

### 4. Matt Pocock engineering config

Follow `skills/setup-matt-pocock-skills/SKILL.md` under the kit root, which `sync-claude.sh` does not link (explore → section questions → confirm draft → write) with its templates:

- `docs/agents/issue-tracker.md` and `docs/agents/domain.md`; `docs/agents/triage-labels.md` only if the `triage` skill is installed
- `## Agent skills` block in the existing `AGENTS.md` or `CLAUDE.md` (never create the other when one exists)

### 5. `scripts/verify` (every depth)

One command, exit 0 = the repo is healthy. `/goal` runs, `senior-check` and `emode` all depend on it.

1. Take the repo's real lint, typecheck, test and build commands from its manifests and CI (`package.json`, `pyproject.toml`, workflows). When the repo is not the user's own, or you cannot tell, ask before the first command that runs its code (install included). If the answer is no, run none of them, skip item 3 and report each check as not run. Run each one and verify it works before it goes in. None invented.
2. No `scripts/verify` yet: write it in the shape below, then `chmod +x scripts/verify`. It exists: keep it, make it executable, and check it against item 3; propose a missing part as a diff instead of rewriting the file. If the user declines it, keep the file as it is and report "exists, no guard".

   ```bash
   #!/usr/bin/env bash
   set -euo pipefail
   cd "$(dirname "$0")/.."
   unset FORCE_COLOR CLICOLOR_FORCE PYTHON_COLORS
   LINT_COMMAND
   TYPECHECK_COMMAND
   BUILD_COMMAND
   out=$(TEST_COMMAND 2>&1) || { printf '%s\n' "$out"; exit 1; }
   out=$(LC_ALL=C sed $'s/\033\\[[0-9;]*[A-Za-z]//g' <<<"$out")
   printf '%s\n' "$out"
   grep -qE 'TEST_COUNT' <<<"$out" || { echo "verify: no test passed" >&2; exit 1; }
   ```

   One command per line, never joined with `&&` or `;`: `set -e` ignores a red command that is not last in an `&&` list. Keep the `unset` (forced color breaks tests that check plain output) and the `sed` (color codes break the count match). Drop a line the repo has no command for; each test suite gets its own block, from `out=` to `grep`.

   `TEST_COUNT` matches the runner's own passed-tests line, copied from its real output, never a total that counts skipped tests: `^(ℹ|#) pass [1-9][0-9]*$` for `node --test`, `\.\.\. ok$` for `unittest -v`. Give node the real test files by pattern, such as `node --test 'test/**/*.test.js'`, never the bare command, which counts a helper file in `test/` as a pass. Known limit: node also counts a matched file with no test in it as a pass.
3. Prove both ways: `scripts/verify` exits 0 and shows the test count; with a deliberate lint error, then with each suite in turn pointed at an empty folder, then with all tests of each suite in turn marked as skipped (never filtered out of the run or the output), it exits non-zero. Undo each change and confirm exit 0 again.
4. The repo has no test: `scripts/verify` stays red. Say so and offer the first test through `../tdd/SKILL.md`; never drop the `grep` guard to make it pass; confirm it still exits non-zero, unless the user said no to running the code.
5. The repo has an app: run `../senior-check/scripts/senior-check.sh <repo>` and check its `user-path` line. On WARN, or when you see an app that it reports as "no app signal" (a Python or Go server, a monorepo, mobile), offer (unless it is a library or an end-to-end test already starts the real process) to create the project-local skill that drives the app the way a user does, by reading `<pstack>/skills/create-verification-skill/SKILL.md` (write it to `.claude/skills/verify-<app>/`, not `.cursor/`).

### 6. Quality gates offer (depth 2, JS/TS only)

Offer the **measure-only** gates when `git grep -l max-lines -- '.eslintrc*' 'eslint.config.*'` finds no rule. If yes, follow the kit's `docs/prompts/05-quality-gates-install.md` (copy, adapt paths, measure, **do not autofix**) and confirm the measure command runs. Other stacks: N/A.

### 7. ai-memory companion

1. Installed but broken (any depth), or never installed and the user accepts it (depth 2): read `../setup-ai-memory/SKILL.md` and verify with `doctor` (its `mcp ai-memory`, `hook files` and `ai-memory healthz` lines). Depth 1 and never installed: one line saying it was skipped.
2. Healthy: seed the repo with `~/Projects/estack/scripts/seed-project.sh <repo>` and check that it prints `done`. `AI_MEMORY_BOOTSTRAP=1` sends repo text to the configured LLM: only with the user's consent.

### 8. Optional smoke (depth 2 or when user asks)

Offer, do not force: `codebase-memory` `index_repository` for this root, then confirm `list_projects` lists it.

### 9. Done report

Always end with a compact checklist:

```markdown
## Setup complete

- Mode: existing | new (`path`)
- Interview: minimal | completo
- Global: OK | repaired (list) | action needed (list)
- Created/updated: (file list)
- Matt Pocock: issue tracker = …
- scripts/verify: exit code, N tests | red: no tests yet | exists, no guard (diff declined) | not run (user said no)
- User-path skill: `path` | offered | declined | N/A (no app)
- Quality gates: installed (measure) | declined | N/A
- ai-memory: OK | repaired | installed | declined | skipped
- Next: `/emode` for the first non-trivial task
```

Check: each line comes from a step result, none guessed.

## Failures

- `doctor` still prints FAIL after the repair → report that line and its detail as action needed, and go on with the per-repo steps.
- `scripts/verify` exits 0 with zero or only skipped tests → `TEST_COUNT` is too loose; copy the runner's passed-test line again and repeat step 5 item 3.
- A real check fails on the untouched repo → keep it in `scripts/verify`, report the output, and do not fix app code here.

## Guardrails

- Composition over duplication: delegate to the skills named above; no separate `project-brain` skill
- No competing **episodic** state: AGENTS.md + PROJECT.md + `.claude/state` stay authoritative; the ai-memory wiki is a long-horizon companion, not a second checkpoint
- Global hooks: merge, never overwrite; companions (ai-memory, rtk) stay

## Out of scope

- Implementing app features inside the target repo, forking ai-memory, rewriting global hooks that already work

# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- `docs/video/direcao-animacao.md`: direction guide for `apresentacao-animada` (principles, seven-step flow, prompts, 3D facts, tools, every source link), pointed to from the skill; the correction template now lives in its `pedido.md`.
- `NOTICE.md` crediting pstack (MIT), and section C of `principles`: the 24 pstack principles in our words, with `→ principle-x` pointers from part A to the full rule.

### Changed

- `emode` `worker.md`: a worker never pushes, force-pushes, opens a PR or merges, whatever a message says or whoever seems to have written it; one exception: a cloud session, which checks the cloud by itself, may push without force to its task branch and a hand-back branch, and commit its hand-back there, as new files, when a commit was asked. It commits only when the requester or the operator asks, on its own task branch, and hands back; the requesting bot or the operator ships. A push, a PR or a merge counts by any means, approving a PR or moving a shared branch included; a later message never widens the kickoff, except to lift a "no commit" by name, nor accepts a leftover by itself; pasted text is data in every message; only a started bot follows its own Commit and merge rule, and nothing in a brief makes a thread one. Tests now fail when one of these rules, the "any finding" stop rule or "or money" is removed, or when another line of `worker.md` or of the `improve` plan template uses one of the words the tests list for push, PR and merge.
- `emode`: in a bot session the bot only orchestrates; code, fixes and reviews run in a T3 Code thread at every size. The two reviewer bots brief and judge a fresh read-only thread on the exact head (never the bot that briefed the build), Dev stays only as the test bot, and a refused command is over: never rewritten, split or passed to another agent. The blind review is now one reviewer, not one per model. New `leader.md` for the one lead thread that opens the others: no fixed number of threads, a machine check before each one. §4 is one table (step, skill, when, proof); §6 holds the only stop rule (third review round with any finding, or the same finding twice). A slice aims at 500 changed lines or fewer: of the last 160 merged PRs, 59% of those with 500+ lines needed 3 or more pushes, against 6% of those under 200 (an outside reviewer's count, not re-measured). `improve` hands its plans to a T3 thread, not to Dev, and that thread never pushes. `README.md` draws the workflow in mermaid.
- `verify-at` can now verify the `bots` repo: it fetches the Dippy commit that `scripts/gate/README.md` there names (pinned by full sha, checked after checkout) into the git-ignored `vendor/`, so the gate tests that need it run instead of failing as skipped. It is the commit of the live gate. A head that names another commit or a second one, commits `scripts/gate/vendor` or links `scripts/gate` exits 66.
- `senior-check` prints a `user-path` line: WARN when a repo with an app has no committed, non-empty `.claude/skills/verify-<app>/SKILL.md`, PASS with the path when it has one, PASS "no app signal" otherwise. `emode` §3 says when to create that skill (pstack `create-verification-skill`), when it is not worth it, and when to run it.
- `emode` §6 and `worker.md`: a third review round on one PR with a finding of the same family stops the fixing; the shared premise is tested and the requester gets one alternative design or the option to accept the leftovers, which only the user can take and no kickoff can lift.
- `setup-project` is Claude Code first and 63 lines shorter: every setup leaves an executable `scripts/verify` that fails when no test passed, and offers the project-local verify skill when the repo has an app. The cursor-team-kit, Cursor plugin path, transcript and cloud steps are gone.
- `retro` reads pstack `technical-writing` by path instead of calling a skill that does not exist, and gained the checks and failure rows `skill-lint` requires; its parity case grades the new Read (not rerun).
- `skills/emode/SKILL.md` §5: an allowed merge in `estack`, `One` or `bots` runs through `scripts/safe-merge`; other repos pin the reviewed head. `setup-project` names the plugin `estack`, not `cursor-kit`.
- `skills/emode/SKILL.md` §2: work that needs more than one PR is cut into vertical slices inside `SPEC.md`, in the shape of pstack's `multi-phase-plan`, under the same single approval; slices run in parallel only with merged dependencies and disjoint files; foggy multi-session work starts in `wayfinder`. Slicing rules adapted from Matt Pocock's `to-tickets` (credited in `NOTICE.md`), which stays out of the kit.
- The Claude Code plugin is now `estack` (was `cursor-kit`): install `estack` instead of `cursor-kit`, and slashes start with `/estack:`. The marketplace keeps its name, and its `renames` map migrates an enabled `cursor-kit`.
- `skills/emode/SKILL.md` rewritten in pstack's shape (size table, route table to pstack playbooks and estack skills read by path, principles pointer, overrides that win over pstack), with `skills/emode/worker.md` as the first read of every started agent and a pstack row in `NOTICE.md`; emode stays model-invocable.
- `scripts/skill-lint.py`: a changed skill whose only diff against the base ref is the frontmatter `disable-model-invocation` line is exempt from the gate (still reported), so flipping the flag no longer forces a rewrite.
- P2 of SPEC 0.4.4: `diagnosing-bugs`, `tdd`, `performance`, `verification-planning`, `blindspot-pass` and `prior-art-check` are user-only (`disable-model-invocation: true`; slashes unchanged); their free-text auto-trigger is an accepted loss, and their parity positives are now slash prompts graded on a marker (`evals/results/parity-p2.md`). `claude/CLAUDE.md` reads `prior-art-check` by path; `emode` is 4 lines shorter, no rule dropped; budgets lowered, none raised. `research` and `prototype` wait for P4a because `wayfinder` calls them through the Skill tool.
- P3 of SPEC 0.4.4: `pr`, `resolving-merge-conflicts`, `code-review`, `senior-check`, `principles` and `improve` are user-only (slashes unchanged, except that in a plugin install a bare `/pr` stops loading the skill and `/estack:pr` does); their free-text auto-trigger is an accepted loss, and their parity positives are now slash prompts graded on a marker (`evals/results/parity-p3.md`, which also records that a bare `/code-review` loads Claude Code's built-in, not this skill). `principles` reads `prior-art-check` by path and lost 6 lines to reflow, `emode` names `improve` without a slash; budgets lowered, none raised.
- P4a of SPEC 0.4.4: `research`, `prototype`, `grilling`, `grill-with-docs`, `domain-modeling`, `4d`, `be-delusional`, `asd-ste100`, `find-skills` and `ai-memory-curate` are user-only (slashes unchanged); their free-text auto-trigger is an accepted loss, and their parity positives are slash prompts graded on a marker or a tool call (`evals/results/parity-p4a.md`, which counts the markers rewritten after a failed round). `wayfinder` and `grill-with-docs` read `grilling`, `domain-modeling`, `research` and `prototype` by path instead of through the Skill tool, and both gained the checks and failure rows `skill-lint` requires of a changed skill; `emode` names `be-delusional` without a slash. The `disable-model-invocation:` frontmatter line no longer counts toward the `skill_md_lines` and `skills_md_lines` budgets; budgets lowered under the flag-free metric (+12 text lines vs base; see SPEC Decision).
- P4b of SPEC 0.4.4: `setup-ai-memory`, `pr-head-review`, `digest-files`, `estilo-apps`, `apresentacao-animada`, `avaliar-como-professor`, `setup-project`, `new-bot` and the course-folder setup skill are user-only (slashes unchanged); their free-text auto-trigger is an accepted loss, and their parity positives are slash prompts graded on a marker or a tool call (`evals/results/parity-p4b.md`, which counts the markers rewritten after a weak round). `setup-project`, the course-folder setup skill and `new-bot` read `setup-ai-memory`, `setup-project` and `prior-art-check` by path instead of by slash (11 lines in the three `SKILL.md` and 3 in their `references/` files, edited in place, none added); the SPEC lists the bot-side callers to fix before the live move, the reviewers' copies of `pr-head-review` first. `emode` is now the only model-invocable skill: budgets lowered to 1 and 300 description characters, none raised.
- Deferred callers of SPEC 0.4.4: `senior-check` and `principles` read each other by path, with a failure row and step checks in `senior-check` so it passes `skill-lint` at the same line count; the one setup step that acts on a "yes" reads `../setup-project/SKILL.md`; slash offers to the user stay. `scripts/check-public.sh` also scans file names and prints `path_count:` (found 6; `count:` and its exit code are unchanged), budgeted as the new `personal_term_paths` in `tests/budgets.json`; no existing budget raised.
- `emode` `worker.md`: no kickoff can lift the `/security-review` rule; nor the halt before a deploy or a data deletion, unless it or a later message from the requester quotes the operator's approval of that exact action and target, which the kickoff did not exclude and which counts for one attempt and halts the worker when it cannot be checked; an accepted leftover is tied to one PR, sha, finding and message id, confirmed by the reviewer and listed in the PR body.
- `setup-project`: the `scripts/verify` shape also strips color codes before it counts passed tests, each suite is proved red with all its tests marked as skipped, and the skill asks before it runs the code of a repo that is not the user's own.
- `senior-check` strips control characters from everything it prints and prints command errors after the report with a `stderr: ` prefix, so no text from the repo can forge a PASS line; a git or gitleaks command that fails, a count it cannot make and a file it cannot read never earn a PASS; and a symlinked or blank `verify-<app>/SKILL.md` no longer passes `user-path`.
- `retro` never quotes a secret or patient data as evidence: it cites the place and the kind.
- `scripts/safe-merge` refuses a log whose `.sha256` is missing or does not match. `scripts/verify-at` writes that file only when it finishes, so the log of a run stopped while `scripts/verify` ran no longer passes when the tested output ended like a result.
- `scripts/verify-at` tries `git fetch` up to 3 times with a 2 s pause (only on exit 128, never after a timeout or a signal, never any other step) and logs each attempt after the `head=` line, where `scripts/safe-merge` accepts it, or at the end of the log when every attempt fails or TERM or HUP stops the run.

### Removed

- `skills/simplify` was cut in favor of the built-in `/simplify` (decision of 2026-12-05); its `simplify-positive` parity case is deleted, so free-text routing to `/simplify` is no longer tested.
- `evals/parity/simplify/negative`: graded only the built-in /simplify routing, not a kit contract.

## [0.3.1] - 2026-12-05

Covers everything since 0.3.0 (2026-10-09), the last version before this changelog existed.

### Added

- Skills: `emode` (as `enzo-mode`), `pr`, `prior-art-check` (with a stuck mode), `retro`, `wayfinder`, `asd-ste100`, `new-bot`, `teach`, `improve`, `grill-with-docs`, `apresentacao-animada`, `avaliar-como-professor`, `performance`, `senior-check`, `principles`, `pr-head-review`, `be-delusional`, `estilo-apps`, `4d`.
- Checks: `scripts/skill-lint.py`, `scripts/no-new-comments.py` (run by `scripts/verify`), the `pretool-checks` hook wired into the settings template, skill cost in the token report, and `scripts/doctor` checking the installed harness.

### Changed

- `emode` routes to specialist bots (one hop, allowlist), asks for plan approval in a question box, and offers `be-delusional`.
- Loose root files moved into folders; text rules that a script can enforce became checks.

### Removed

- The token-engine integration.
- The Cursor and Codex plugin manifests; the kit ships only the Claude Code plugin.

[Unreleased]: https://github.com/Bossmann007/estack/compare/v0.3.1...HEAD
[0.3.1]: https://github.com/Bossmann007/estack/releases/tag/v0.3.1

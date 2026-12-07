# Trigger parity, P4b of SPEC 0.4.4: nine skills flipped to user-only

Run date 2026-12-07. Claude Code 2.1.337, model `claude-sonnet-5-5` (`--model sonnet`), working tree on top of `9c2f980` with the flips and the caller rewrites applied. Snapshot: stale once a skill body changes. The raw JSON reports are not committed (they carry absolute paths and transcripts); rerun the commands to regenerate them.

Flipped (`disable-model-invocation: true`): `setup-ai-memory`, `digest-files`, `estilo-apps`, `setup-project`, `new-bot` and the course-folder setup skill (these six had `false`; the SPEC names that skill, this file does not, because the public-package term count in `tests/budgets.json` counts every line that does), and `pr-head-review`, `apresentacao-animada`, `avaliar-como-professor` (no flag line before; one was added). No skill was skipped: all nine have a parity case.

```
claude plugin eval . --tag parity-p4b --ablation none --runs 3 --threshold 0.66 -j 4 --model sonnet --trust-plugin --no-publish --max-cost-usd 5
claude plugin eval . --case negative-control --ablation none --runs 3 --threshold 0.66 -j 3 --model sonnet --trust-plugin --no-publish --max-cost-usd 2
```

## Case design

Same shape as P2, P3 and P4a: the positive is the slash prompt with `allowed_tools: [Skill]`, graded on something the skill body requires and the prompt does not contain. The sandbox gates `Bash`, `Write`, `Edit`, `WebFetch` and MCP tools (no `--allow-tools`, no `--scaffold`), so no run executed a skill script. Reads outside the sandbox were denied ("don't ask" mode): the `new-bot` runs tried the roster file of the agent folder, `~/bots/README.md` and `skills/new-bot/references/grok-bot-mapping.md`, and each reply says the Reads were denied. I did not check for files written elsewhere beyond `git status` of the work tree, which shows only the intended edits. As in P4a, `allowed_tools` does not restrict tools here; the traces show `Read`, `Glob` and `Bash` attempts.

| Case | Prompt | Grader | Where the skill requires it |
|---|---|---|---|
| `setup-ai-memory-positive` | `/setup-ai-memory` | regex `sync-all\.sh\|install-ai-memory\.sh` | first paragraph, step 2 |
| `pr-head-review-positive` | `/pr-head-review acme/widgets <40-hex sha>` | regex `pr_head_review\.py` | "Run it" |
| `digest-files-positive` | `/digest-files aula03.pdf` | `tool_used` `Bash`, input matches `MARKITDOWN` | step 1, "`$MARKITDOWN` if set" |
| `estilo-apps-positive` | `/estilo-apps a login screen for a budgeting PWA` | regex `tokens\.css` | "Colour roles" |
| `apresentacao-animada-positive` | `/apresentacao-animada` | regex `Entrega[\s\S]*Redes\|Redes[\s\S]*Entrega` (case-sensitive) | section 1, mode table |
| `avaliar-como-professor-positive` | `/avaliar-como-professor` | regex `plano de ensino` (case-insensitive) | step 1, prerequisite |
| `setup-project-positive` | `/setup-project` | regex `interview depth` (case-insensitive) | step 0 and "Locked decisions" C |
| `new-bot-positive` | `/new-bot a bot that reviews pull requests every morning` | `tool_used` `Read`, input matches `grok-bot-mapping\.md` | "Read ... before step 1" |
| course-folder setup (the case folder named after that skill) | its slash | `tool_used` `Read`, input matches `layers-faculdade\.md` | "Read ... before writing files" |

The `pr-head-review` prompt uses `acme/widgets`, not this repo's owner, because the owner handle counts against `personal_term_lines`, which can only fall. Every marker is in the skill's `SKILL.md` and none is in its prompt.

Marker discrimination (probes ran from a copy of the repo outside the work tree and are not committed): each skill's old natural-language positive prompt, which names neither the slash nor the marker, was run with the flips applied, so the skill could not load, and graded with the final marker. 0 of 20 runs passed (seven skills at 2 runs, `digest-files` and the course-folder skill at 3). One marker was dropped for this reason: `digest-files` first graded a `Bash` call matching `markitdown --version`, and its probe passed 2 of 2, because the old prompt names `markitdown`.

## Findings that changed the cases

This is the count the reviewer should use: the final 9/9 is not a blind result. Five markers were rewritten after a weak round, one of them after a 0/3.

| Case | Round | Result | What the traces showed | Rewrite |
|---|---|---|---|---|
| `digest-files-positive` | 1 | 1/3 | skill loaded; the file `aula03.pdf` does not exist in the sandbox and `Bash` is gated, so the replies are about that; `$MARKITDOWN` and `markitdown --version` showed up in the `Bash` calls but not always in the text | grader moved to the `Bash` call, `markitdown --version` |
| `digest-files-positive` | 2, 3 | 2/3, 2/3 | that call is not always made; and the probe passed 2/2 (above) | grader moved to `Bash` input `MARKITDOWN` (6 of 6 in two runs; probe 0/3) |
| course-folder setup | 1 | 1/3 | skill loaded; the replies are "tools denied" with the course brain file named in only some of them | grader moved to a `Glob` of the course parent folder (3/3 in round 2, then 1/3 with a shorter pattern) |
| course-folder setup | 4 | 1/3 | the model sometimes lists the course parent folder with `Bash` instead of `Glob`; five `--keep-temp` runs all read `references/layers-faculdade.md` first | grader moved to that `Read` (3/3; probe 0/3) |
| `apresentacao-animada-positive` | 2 | 0/3 (was 2/3 in round 1) | skill loaded; the reply is the five briefing questions and never prints `renderAt`, `FOLHAS.md` or `STYLE` | marker moved to the two mode names `Entrega` and `Redes` (3/3 since) |
| `new-bot-positive` | 2 | 1/3 (was 2/3) | the model tries the three step-0 Reads, all denied, so "Grok" is not always printed | grader moved to the `Read` of `grok-bot-mapping.md` (3/3 since) |
| `setup-project-positive` | 1, 2 and a 3-run trace rerun | 2/3 each time with `Minimal` | the reply is the two-question interview; `Minimal` is capitalised in only some runs | marker moved to `interview depth` (case-insensitive); it scored 2/3 in round 3 and 3/3 in the later runs, so the rewrite is not proved to be the cause of the gain |

Not rewritten: `setup-ai-memory`, `pr-head-review`, `estilo-apps`, `avaliar-como-professor` (3/3 in every round). Before the final run, `pr-head-review`'s prompt lost its owner handle (see Case design); the grader was unchanged.

## Scores of the final run (passes of 3 runs, threshold 0.66)

| Case | Passes | Score |
|---|---:|---:|
| setup-ai-memory-positive | 3/3 | 1.00 |
| pr-head-review-positive | 3/3 | 1.00 |
| digest-files-positive | 3/3 | 1.00 |
| estilo-apps-positive | 3/3 | 1.00 |
| apresentacao-animada-positive | 3/3 | 1.00 |
| avaliar-como-professor-positive | 3/3 | 1.00 |
| setup-project-positive | 3/3 | 1.00 |
| new-bot-positive | 3/3 | 1.00 |
| course-folder setup | 3/3 | 1.00 |

Final run: 9 cases, 27 runs, 69 s, $1.56, exit 0. Three lines in the two `references/` files were then rewritten (no marker change); the course-folder positive was rerun alone: 3/3, $0.19, exit 0. Negative control: 0 of 3 (`route-missing: Skill called 0x`), 14 s, $0.12, exit 1 as intended. `setup-project` and `digest-files` passed at only 2/3 in earlier rounds; the final run is 3/3, so the margin is thin and those misses are not explained.

Spend: all runs of this PR, summed from the 20 JSON reports that carry a cost, $10.59 (marker rounds $6.29, `--keep-temp` trace runs $1.33, discrimination probes $0.99, last all-case run $1.56, negative control $0.23, rerun after the reference edits $0.19). The reports are not committed.

## Non-evidence and accepted loss

- The nine near-miss cases (`<name>-negative`) are unchanged and now structural: the model cannot call a user-only skill, so `skill-silent` cannot fail. They no longer test description wording and count as non-evidence.
- Accepted loss (SPEC 0.4.3, decided 2026-12-06): a free-text request for any of the nine no longer loads it by itself. It runs when the user types the slash or when `emode` routes to it by path. `digest-files`, `apresentacao-animada` and `estilo-apps` lose the most: their descriptions were written to fire on a free-text request ("converte esse PDF", "monta a apresentação", "tema rosa").
- The positives test that the skill text is reachable by its slash and shapes the first reply or the first Read, not that a person typing the slash gets a better result, and not that any script runs (`Bash` is gated). `pr-head-review` is proved only by the reply naming its script.
- The reply names the skill as `/cursor-kit:<name>`: the harness resolved the bare slash to the plugin namespace in this sandbox. A `~/.claude/skills` link was not tested.

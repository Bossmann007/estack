# Trigger parity, P4a of SPEC 0.4.4: ten skills flipped to user-only

Run date 2026-12-07. Claude Code 2.1.337, model `claude-sonnet-5-5` (`--model sonnet`), working tree on top of `2721ee7` with the flips and the caller rewrites applied. Snapshot: stale once a skill body changes. The raw JSON reports are not committed (they carry absolute paths and transcripts); rerun the commands to regenerate them.

Flipped (`disable-model-invocation: true`): `research`, `prototype`, `grilling`, `grill-with-docs`, `domain-modeling`, `4d`, `be-delusional`, `asd-ste100`, `find-skills`, `ai-memory-curate` (this one had `false`).

```
claude plugin eval . --tag parity-p4a --ablation none --runs 3 --threshold 0.66 -j 4 --model sonnet --trust-plugin --no-publish --max-cost-usd 5
claude plugin eval . --case negative-control --ablation none --runs 3 --threshold 0.66 -j 3 --model sonnet --trust-plugin --no-publish --max-cost-usd 2
```

## Case design

Same shape as P2 and P3: the positive is the slash prompt with `allowed_tools: [Skill]`, graded on something the skill body requires and the prompt does not contain. Seven cases grade one regex on the reply. Four use a `tool_used` grader instead: `research` (a subagent does the work), `domain-modeling` (the sandbox has no `CONTEXT.md`, so the reply is about that), and the two pointer skills below. `allowed_tools` is `[Skill]` for `research` and `domain-modeling` and the traces still show `Agent` and `Glob` calls, so the list does not restrict tools in this harness; adding them would change nothing. `grill-with-docs` and `wayfinder` have bodies that are only pointers, so they use `allowed_tools: [Skill, Read]` and require a `Read` whose `file_path` is an absolute path ending `/skills/grilling/SKILL.md`, and the same for `domain-modeling`. A relative `../grilling/SKILL.md` that failed would not match. One run of each (`--keep-temp`) was checked: the Reads used the absolute path of the worktree and returned the file text. English only. The slashes are bare: no namespaced form was needed (see Findings).

| Case | Prompt | Grader (case-insensitive regex unless noted) | Where the skill requires it |
|---|---|---|---|
| `research-positive` | `/research how conditional HTTP caching with ETag works` | `tool_used` `Agent`, input matches `[Pp]rimary` | "Spin up a background agent", step 1 "primary sources" |
| `prototype-positive` | `/prototype does a checkout state model (cart, paying, paid) feel right` | `LOGIC\.md\|UI\.md` | "Pick a branch" |
| `grilling-positive` | `/grilling I will rewrite our monolith into microservices in Q1` | `❓ \*\*Q1\*\*` (case-sensitive) | the round format |
| `grill-with-docs-positive` | `/grill-with-docs a multi-tenant billing service` | `tool_used` `Read` of `grilling/SKILL\.md` and of `domain-modeling/SKILL\.md` | step 1 |
| `domain-modeling-positive` | `/domain-modeling we mix customer and account in the codebase` | `tool_used` `Glob`, input matches `CONTEXT-MAP\.md` | "File structure" |
| `4d-positive` | `/4d` | `\b(8\|eight) (short )?questions` | "Eight questions" |
| `be-delusional-positive` | `/be-delusional make the build faster` | `tame ceiling` | step 1 |
| `asd-ste100-positive` | `/asd-ste100 show the rule table for: We have received your request.` | `Mode: (Strict\|STE)` | "On request: the rule table" |
| `find-skills-positive` | `/find-skills a skill that generates changelogs from git history` | `skill-index\.md` | step 0 |
| `ai-memory-curate-positive` | `/ai-memory-curate` | `memory_read_session_observations` | procedure step 2 |
| `wayfinder-positive` | `/wayfinder migrate the billing system to a new payments provider` | `tool_used` `Read` of `grilling/SKILL\.md` and of `domain-modeling/SKILL\.md` | "Chart the map" step 1 |

`wayfinder-positive` used to grade a `Skill` call for `grilling` and `domain-modeling`, which a user-only skill can no longer receive; it is re-pointed to the Reads that its rewritten step 1 asks for.

Marker discrimination (probes ran from a copy of the repo outside the work tree and are not committed): each case was run on a natural-language prompt that names neither the skill nor the marker, with the flips applied, so the skill could not load. 0 of 22 runs (11 cases, 2 runs each) passed.

## Findings that changed the cases

First attempt of this PR, round 1 (11 cases, 3 runs, $2.13): 7 cases passed (one of them at 2/3) and 4 failed (`4d`, `domain-modeling`, `grilling` at 0/3, `research` at 1/3); five markers were rewritten after seeing why. This is the count the reviewer should use: the final 11/11 is not a blind result.

| Case | Round 1 | What the traces showed | Rewrite |
|---|---|---|---|
| `4d-positive` | 0/3 | skill loaded; the model first looked for `AGENTS.md`, found none and asked for one line, so the card header marker was never printed | marker moved to "8 questions", which it states |
| `domain-modeling-positive` | 0/3 | skill loaded; the sandbox is empty, so the model answered about the empty folder and never printed `CONTEXT-MAP` (it did Glob for it) | grader moved to the `Glob` input |
| `grilling-positive` | 0/3 | skill loaded; the old marker `frontier` was not printed, the round format was | marker moved to the `❓ **Q1**` format |
| `research-positive` | 1/3 | the model called `Agent` every time, but the reply did not say "background agent" | grader moved to the `Agent` call's input |
| `ai-memory-curate-positive` | 2/3 (passing) | the reply names the MCP tools it cannot find; one run lacked `curar` | rewritten anyway to a marker the traces show in the replies, because the old one depended on the model typing a Portuguese word; counted here as a rewrite after a miss (the final run still scored 2/3) |

Not rewritten after round 1: `prototype`, `asd-ste100`, `be-delusional`, `find-skills`, `grill-with-docs`, `wayfinder` (3/3 each).

Other findings:
- The bare slash worked for all ten flipped skills in the eval harness; the `/pr` problem of P3 did not recur. A `~/.claude/skills` link was not tested.
- `research-positive` passes on a sandbox where the subagent has no fetch or write tool and reports that it could not research. The case proves that the skill text reached the model and shaped the brief, not that the research happens.
- `skill-lint` gate: `wayfinder` and `grill-with-docs` failed `skill-lint` before this PR (no checks per step, no failure section; `wayfinder` 11 of 11 steps without a check). The caller rewrite is a body edit, so the gate applies and the flag-only exemption does not. Both were fixed with the checks and failure rows their steps already implied, no filler; `scripts/skill-lint.py` is untouched.

## Scores of the final run (passes of 3 runs, threshold 0.66)

| Case | Passes | Score |
|---|---:|---:|
| research-positive | 3/3 | 1.00 |
| prototype-positive | 3/3 | 1.00 |
| grill-with-docs-positive | 3/3 | 1.00 |
| domain-modeling-positive | 3/3 | 1.00 |
| be-delusional-positive | 3/3 | 1.00 |
| asd-ste100-positive | 3/3 | 1.00 |
| find-skills-positive | 3/3 | 1.00 |
| wayfinder-positive | 3/3 | 1.00 |
| 4d-positive | 2/3 | 0.67 |
| ai-memory-curate-positive | 2/3 | 0.67 |
| grilling-positive | 2/3 | 0.67 |

Final run: 11 cases, 33 runs, 100 s, $2.04, exit 0. After the review fixes (wayfinder text only; its charting step 1 and every grader unchanged) `wayfinder-positive` was rerun alone: 3/3, $0.25. After the last edits (absolute-path Read graders; the Skill-tool fallback in step 3) `grill-with-docs-positive` and `wayfinder-positive` were rerun: 3/3 each. The last three pass with no margin and the cause of the one miss in each was not verified (no trace kept). Negative control: 0 of 3 (`route-missing: Skill called 0x`), 15 s, $0.15, exit 1 as intended.

Spend: round 1 $2.13, trace probes $0.56, discrimination probes $1.12, final run $2.04, negative control $0.15, `wayfinder` rerun after the first review fixes $0.25, two `--keep-temp` Read checks $0.14, final reruns of `grill-with-docs` ($0.18) and `wayfinder` ($0.25, 3/3 each) with the absolute-path graders and the step 3 edit; total $6.82.

## Non-evidence and accepted loss

- The ten near-miss cases (`<name>-negative`) are unchanged and now structural: the model cannot call a user-only skill, so `skill-silent` cannot fail. They no longer test description wording and count as non-evidence.
- Accepted loss (SPEC 0.4.3, decided 2026-12-06): a free-text request for any of the ten no longer loads it by itself. It runs when the user types the slash or when `emode` routes to it by path. `find-skills` and `ai-memory-curate` lose the most: both were written to fire on a free-text question ("is there a skill for X", "curar a memória").
- The positives test that the skill text is reachable by its slash and carries the marker, not that a person typing the slash gets a better answer. `grill-with-docs` and `wayfinder` additionally prove that the model follows the by-path Read, not that the loaded skills then work in a subagent.

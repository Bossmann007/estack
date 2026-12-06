# Trigger parity, P3 of SPEC 0.4.4: six skills flipped to user-only

Run date 2026-12-06. Claude Code 2.1.337, model `claude-sonnet-5-5` (`--model sonnet`), working tree on top of `c39d5d6` with the flips applied. Snapshot: stale once a skill body changes. The raw JSON reports are not committed (they carry absolute paths and transcripts); rerun the commands to regenerate them.

Flipped (`disable-model-invocation: true`): `pr`, `resolving-merge-conflicts`, `code-review`, `senior-check`, `principles`, `improve`.

```
claude plugin eval . --tag parity-p3 --ablation none --runs 3 --threshold 0.66 -j 4 --model sonnet --trust-plugin --no-publish --max-cost-usd 5
claude plugin eval . --case negative-control --ablation none --runs 3 --threshold 0.66 -j 3 --model sonnet --trust-plugin --no-publish --max-cost-usd 2
```

## Case design

Same shape as P2 (`parity-p2.md`): the positive is a slash prompt with `allowed_tools: [Skill]`, graded by one regex on the reply for a token that the skill body requires and the prompt does not contain. English only.

| Case | Prompt | Marker (case-insensitive) | Where the skill requires it |
|---|---|---|---|
| `pr-positive` | `/cursor-kit:pr` | `Merge Danger` | the template's third section |
| `resolving-merge-conflicts-positive` | `/resolving-merge-conflicts summarise step 3` | `--abort` | step 3, "never `--abort`" |
| `code-review-positive` | `/cursor-kit:code-review main` | `fixed point` | step 1, "Pin the fixed point" |
| `senior-check-positive` | `/senior-check` | `senior-check\.sh` | step 1, the script name |
| `principles-positive` | `/principles list the part A defaults by name` | `guard is a tool` | part A, block 6 title |
| `improve-positive` | `/improve quick` | `audit-playbook` | Phase 2, the reference file |

Two slash forms are namespaced on purpose, see the next section.

Marker discrimination (probes ran from copies of the repo outside the work tree and are not committed): each marker was run against a natural-language prompt with the flips applied, so the skill could not load. 0 of 30 runs hit a marker (the first 12 used the markers of that moment, `Hyrum` for `principles` among them; the other 18 used the final markers).

## Findings that changed the cases

- A bare `/code-review` loads Claude Code's built-in review, with or without the flip. A trace of `/code-review main` shows a forked command agent whose prompt starts `Review target: main` and `high effort → 4 inline angles (bugs + conventions)`, on the unflipped tree (`HEAD`) and on the flipped one. Only `/cursor-kit:code-review main` loads this skill's text (the reply talks about the skill's "first step", the fixed point and the Standards and Spec sub-agents). So the flip does not change what a typed `/code-review` loads, and the estack skill is reachable only by its namespaced slash. This was measured for a path-loaded plugin in the eval harness on 2.1.337; an interactive session and a `~/.claude/skills` link were not tested. It agrees with `emode` line 15 and the README note that `sync-claude.sh` skips `code-review` because the built-in shadows it. Nothing is renamed in this PR. Probe: 2 slash forms x 2 trees, 2 runs each, then 1 run with traces kept.
- Bare `/pr` stops loading the skill after the flip. Same probe (`/pr`, graded on `Merge Danger`, 3 runs, traces kept) on the tree before the flip: the skill text reached the model in 3 of 3 runs (2 of 3 scored a hit), because the model called `Skill` with `cursor-kit:pr` itself. After the flip: 0 of 3, no skill text, and the model said `/pr` "isn't installed", although `cursor-kit:pr` is in the session's slash list. So in a plugin install the flip removes the bare `/pr` route, a loss beyond the accepted free-text one. `/cursor-kit:pr` loads it, so that is the form used. The cause is not verified (the other five bare slashes resolve; `pr` is also a prefix of `pr-head-review`). A `~/.claude/skills` link, where the name is a plain `pr`, was not tested.
- First attempts that failed and were rewritten before the scored runs below: `/pr add a CPF validator` made the model write the validator instead of the PR body (0/3); `/principles` loaded the skill but the model summarised a subset and never printed `Hyrum` (0/3); `resolving-merge-conflicts` with a bare slash and marker `--abort` was never printed because the model went to inspect the repo (0/3). In the first full run `code-review-positive` scored 2/3.

## Scores of the final run (passes of 3 runs, threshold 0.66)

| Case | Passes | Score |
|---|---:|---:|
| pr-positive | 3/3 | 1.00 |
| resolving-merge-conflicts-positive | 3/3 | 1.00 |
| code-review-positive | 3/3 | 1.00 |
| senior-check-positive | 3/3 | 1.00 |
| principles-positive | 3/3 | 1.00 |
| improve-positive | 3/3 | 1.00 |

Final run: 6 cases, 18 runs, 34 s, $1.00, exit 0. Negative control: 0 of 3 (`route-missing: Skill called 0x`), 7 s, $0.16, exit 1 as intended. Total spend including probes and failed attempts: about $5.4.

The markers were chosen after the failed attempts above, so the 6/6 is a pass of tuned cases, not a blind first result; the discrimination probes are what show a pass needs the skill text.

## Non-evidence and accepted loss

- The six near-miss cases (`<name>-negative`) are unchanged and now structural: the model cannot call a user-only skill, so `skill-silent` cannot fail. They no longer test description wording and count as non-evidence.
- Accepted loss (SPEC 0.4.3, decided 2026-12-06): a free-text request for any of the six no longer loads it by itself. It runs when the user types the slash or when `emode` routes to it by path.
- The six positives test that the skill text is reachable by its slash and carries the marker, not that a person typing the slash gets a better answer.

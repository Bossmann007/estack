# Trigger parity, P2 of SPEC 0.4.4: six skills flipped to user-only

Run date 2026-12-06. Claude Code 2.1.337, model `claude-sonnet-5-5` (`--model sonnet`), working tree on top of `be7c8eb` with the flips applied (seven candidates; `prototype` was dropped afterwards, see below). Snapshot: stale once a skill body changes. The raw JSON report is not committed (it carries absolute paths and transcripts); rerun the commands to regenerate it.

Flipped (`disable-model-invocation: true`): `diagnosing-bugs`, `tdd`, `performance`, `verification-planning`, `blindspot-pass`, `prior-art-check`. `research` and `prototype` stay model-invocable until P4a: `wayfinder/SKILL.md:115` and `:78` call them through the Skill tool.

```
claude plugin eval . --tag parity-p2 --ablation none --runs 3 --threshold 0.66 -j 4 --model sonnet --trust-plugin --no-publish --max-cost-usd 5
claude plugin eval . --case negative-control --ablation none --runs 3 --threshold 0.66 -j 3 --model sonnet --trust-plugin --no-publish --max-cost-usd 2
```

## Case design

Same shape as `teach` and `handoff` (see `parity-3b.md`): the positive is the slash prompt `/<name> <short argument>` with `allowed_tools: [Skill]`, graded by one regex on the reply for a token that the skill body requires and the prompt does not contain. A typed slash is not a `Skill` call in the trace, so the old `tool_used: Skill` grader cannot pass. English only: the prompts are English, and a reply in another language could miss a marker.

| Case | Marker (case-insensitive) | Where the skill requires it |
|---|---|---|
| `diagnosing-bugs-positive` | `feedback loop` | Phase 1, "Build a feedback loop" |
| `tdd-positive` | `\bseams?\b` | "Seams: where tests go" |
| `performance-positive` | `scripts/verify` | "lock the win into scripts/verify" |
| `verification-planning-positive` | `checkpoint\.json` | stack defaults: record the plan in `.claude/state/checkpoint.json` |
| `blindspot-pass-positive` | `evidence path` | step 1 |
| `prior-art-check-positive` | `skill-index\.md` | layer 1, "Already installed" |

Marker discrimination (uncommitted probe, deleted after): each marker was run against a natural-language version of the old prompt, with the flips applied so the skill could not load. 0 of 14 runs (2 per candidate, seven candidates) hit the marker, so a pass needs the skill text.

## Scores (passes of 3 runs, threshold 0.66)

| Case | Passes | Score |
|---|---:|---:|
| diagnosing-bugs-positive | 3/3 | 1.00 |
| tdd-positive | 3/3 | 1.00 |
| verification-planning-positive | 3/3 | 1.00 |
| prior-art-check-positive | 3/3 | 1.00 |
| performance-positive | 2/3 | 0.67 |
| blindspot-pass-positive | 2/3 | 0.67 |

Full run: 7 cases, 21 runs, 61 s, $1.37, exit 0. The `prototype-positive` rewrite scored 3/3 in it but is not committed: the skill stays model-invocable and keeps its natural-language positive. The last two pass with no margin (a failed run did not print the marker; cause not verified, no trace kept). Negative control: 0 of 3 (`route-missing: Skill called 0x`), 7 s, $0.17, exit 1 as intended. Probe run: $0.82. Total spend for this note: $2.36.

## Non-evidence and accepted loss

- The six near-miss cases (`<name>-negative`) are unchanged and now structural: the model cannot call a user-only skill, so `skill-silent` cannot fail. They no longer test description wording and count as non-evidence.
- Accepted loss (SPEC 0.4.3, decided 2026-12-06): a free-text request for any of the six no longer loads it by itself. It runs when the user types the slash or when `emode` routes to it by path.
- The six positives test that the skill text is reachable by its slash and carries the marker, not that a person typing the slash gets a better answer.

---
name: handoff
description: Compact the current conversation into a handoff document for another agent to pick up.
argument-hint: "What will the next session be used for?"
disable-model-invocation: true
---

Write a handoff document summarising the current conversation so a fresh agent can continue the work. If the user passed arguments, treat them as what the next session will focus on and tailor the document to them.

1. Get the real state with `date`, `git status -sb` and `git log -5 --oneline`. Check: every branch, PR or file you name comes from an output, not from recall.
2. Before anything reaches the disk, take out any sensitive information, such as API keys, tokens, passwords, cookies, connection strings or personally identifiable information: say what it is and where it lives, never the value. Only then write it to the temporary directory of the user's OS (`$TMPDIR`, else `/tmp`; `%TEMP%` on Windows), not the current workspace. Start with the date and time, and tell the next agent that every claim was true then but may have moved on: verify any state (branches, PRs, issues) before acting on it. Include a "suggested skills" section naming the skills to call with the Skill tool. Reference specs, plans, ADRs, issues, commits and diffs by path or URL instead of copying them.
3. Read the whole saved file once more for anything step 2 names, and run `rg -in 'key|token|password|senha|cookie|bearer|://[^/ ]+:[^@ ]+@' <file>` as a help; no hit is not proof. Check: your own reading found no value left. Give the user the full path.

## Failures

- A state cannot be read (no git repo, `gh` offline) -> write "not checked" next to it.

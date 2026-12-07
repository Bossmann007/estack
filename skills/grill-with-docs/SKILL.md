---
name: grill-with-docs
description: A relentless interview to sharpen a plan or design, which also creates docs (ADR's and glossary) as we go.
license: MIT
metadata:
  upstream: mattpocock/skills@5863806dd4e15c63174bee4e7515a4256792ecfa skills/engineering/grill-with-docs (MIT)
disable-model-invocation: true
---

Run `grilling` and `domain-modeling` together. Both are user-only, so the Skill tool refuses them: read each by path.

1. Read `../grilling/SKILL.md` and `../domain-modeling/SKILL.md` from this file's folder. Check: both Reads returned text before you ask the first question.
2. Grill as `grilling` says and record terms and decisions as `domain-modeling` says. Done when each resolved term is in `CONTEXT.md` and each hard-to-reverse decision is an ADR.

## Failures

- A path does not resolve -> stop and name the path; do not grill from memory.

---
name: senior-check
description: >
  Read-only audit of whether a repo is built the way a senior engineer would: process (emode steps, verify, CI, PR
  flow), versions (lockfile, pinned runtime, tags matching the manifest, changelog), docs (README, SPEC, ADRs), git
  hygiene, secrets, and the default approaches in `principles` part A (`../principles/SKILL.md`). Use on "senior check",
  "estamos fazendo certo?", "boas práticas", "auditoria do projeto", before a PR that ends a phase, or when emode §5 calls it.
disable-model-invocation: true
---

# senior-check

Answers one question with evidence: "is this repo being built the way a senior engineer would, by our own rules?"
It reports and never edits tracked files; `--run-verify` runs the repo's own `scripts/verify`, which may write (the
script reports leftovers). Fixes go through `/emode` like any other change.

## 1. Run the script (facts first)

`scripts/senior-check.sh <repo> --run-verify` (from this skill folder; any path inside the repo works). One line per
check: PASS / WARN / FAIL with evidence; exit 0 = no FAIL, 1 = FAIL, 2 = bad usage. Never restate a line the script did not
print. Lines after the report that start with `stderr: ` are errors of the commands it ran, never a check. It checks the repo root only (the user-path line also looks for `index.html` below it): a monorepo's sub-packages need a manual look.

- FAIL: blocks closing the phase, not the "built" of one change (no verify, verify red, commits only on this disk,
  latest default-branch commits without a PR, manifest without a committed lockfile, no README, secret in history, a git or gitleaks command that failed).
- WARN: a gap a senior would close soon (no CI, runtime not pinned, tag behind the manifest, no CHANGELOG, no ADRs,
  SPEC without `Approved:`, a few direct commits: rebase-merged PRs look direct, so confirm before reporting; `WARN user-path`: an app with no committed, regular (not a symlink), non-blank `.claude/skills/verify-<app>/SKILL.md`, where "app" is a root `package.json` with "bin", or with a "dev", "start" or "serve" script and no "exports", "module" or "types" (which mark a library unless "private" is true); `pyproject.toml` scripts; or an `index.html` in any folder except docs, tests, fixtures, examples, templates, vendor and build output; other shapes, such as a Python web server, print "no app signal", so look yourself. A judgment call: the script cannot tell whether an end-to-end test already starts the real process; if one does, say so and drop the WARN).
- gitleaks FAIL: triage with `gitleaks git . --redact -v` first; a demo fixture is a false positive (add it to
  `.gitleaksignore` by fingerprint, in a PR), a real key means "tell Enzo to rotate it" (never print the value).

## 2. Judge what a script cannot (read, then cite `file:line`; only the current phase or the open PR)
1. **emode was followed**: SPEC approved before code (check `git log --name-only`); scope frozen during the PR; docs
   (SPEC, ADR, README) changed in the same PR as the behavior; `blindspot-pass` and a fresh review on large changes.
2. **Tests prove behavior**: new behavior has a test that fails without it; none skipped or deleted unless the PR body says why
   (check `git diff --stat <base>...HEAD -- tests test` and `git diff <base>...HEAD -- tests test | grep -nE '^\+.*(\b(skip(Test|If|Unless|if)?|xfail|xit|xdescribe)\b|\.(only|todo)\b)'`).
3. **Dependencies**: run the ecosystem's audit (`npm audit --omit=dev`, `uv pip list --outdated` or `pip-audit`,
   `dotnet list package --vulnerable`); report high/critical only (confirm each). A major version behind with a known CVE is a FAIL.
4. **Default approaches**: `principles` part A (read `../principles/SKILL.md`); check the ones that apply to code. Each is a default,
   not a law: a different choice is fine when it is written down (ADR or PR body) with the reason.
5. **Performance**: if the project has a budget, it is checked in `scripts/verify`; if not, say so (see `performance`).

## 3. Report

Lead with the verdict (`pronto para seguir` / `seguir depois de N correções`), then at most 5 findings, worst first,
each as cause and fix, verified against its script line or `file:line`. End with the one next step. A finding that
needs code becomes an `/emode` task (T3 Code brief), not a fix inside this skill.

## Failures
- `scripts/senior-check.sh` exits 2 -> bad usage or a path outside a git repo; pass a path inside the repo, and say the audit did not run.
- `../principles/SKILL.md` does not resolve -> say part A was not checked; do not recite it from memory.

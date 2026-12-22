#!/usr/bin/env bash
# Senior-engineering audit of one git repo. Prints one line per check: PASS / WARN / FAIL + evidence.
# Edits no tracked file. --run-verify runs the repo's own scripts/verify (which may write) after the git checks,
# and reports any file it leaves behind. Exit 0 = no FAIL, 1 = at least one FAIL, 2 = bad usage.
# Usage: senior-check.sh <repo-dir> [--run-verify]
set -uo pipefail
shopt -s nullglob
clean() { LC_ALL=C tr -d '\000-\011\013-\037\177' | LC_ALL=C sed -e $'s/\xc2[\x80-\x9f]/?/g' -e $'s/\xe2\x80[\xa8\xa9]/?/g'; }
audit() {
usage() { echo "usage: senior-check.sh <git-repo-dir> [--run-verify]" >&2; exit 2; }
[[ $# -ge 1 && $# -le 2 ]] || usage
repo="$1"; run_verify=0
if [[ $# -eq 2 ]]; then [[ "$2" == --run-verify ]] && run_verify=1 || usage; fi
[[ -d "$repo" ]] || usage
top=$(git -C "$repo" rev-parse --show-toplevel) && [[ -n "$top" ]] || usage
cd "$top" || usage
fails=0
out() { printf '%-4s %-22s %s\n' "$1" "$2" "$(printf '%s' "$3" | LC_ALL=C tr -d '\n' | clean)"; [[ "$1" == FAIL ]] && fails=$((fails+1)); return 0; }
tracked() { [[ -n "$(git --literal-pathspecs ls-files -- "$1")" ]]; }
listed() { [[ -f "$1" || -L "$1" ]]; }
readable() { [[ -f "$1" && -r "$1" ]]; }
keep_readable() { kept=(); local f; for f in "$@"; do readable "$f" && kept+=("$f"); done; return 0; }

def=$(git symbolic-ref -q --short refs/remotes/origin/HEAD | sed 's#^origin/##')
[[ -n "$def" ]] || def=$(git rev-parse -q --verify origin/main >/dev/null && echo main || echo master)
branch=$(git symbolic-ref -q HEAD); branch=${branch#refs/heads/}
has_origin=0; git rev-parse -q --verify "origin/$def" >/dev/null && has_origin=1

# 1. Git hygiene first, before anything (verify included) can touch the tree.
before=$(git status --porcelain); status_rc=$?
dirty=$(printf '%s' "$before" | grep -c .)
if [[ $status_rc -ne 0 ]]; then out FAIL worktree "git status failed (exit $status_rc)"
elif [[ -n "$before" ]]; then out WARN worktree "$dirty uncommitted paths on branch ${branch:-detached}"
elif [[ -n "$(git status --porcelain 2>&1)" ]]; then out WARN worktree "git status reports nothing to commit, but printed an error (see stderr)"
else out PASS worktree "clean"; fi
if unpushed=$(git rev-list --count '@{u}..HEAD' 2>/dev/null); then :
elif [[ $has_origin -eq 1 ]]; then unpushed=$(git rev-list --count "origin/$def..HEAD") || { out FAIL pushed "git rev-list failed (exit $?)"; unpushed=-1; }
else
  n=0; git rev-parse -q --verify HEAD >/dev/null && n=$(git rev-list --count HEAD)
  [[ "$n" -eq 0 ]] && out WARN pushed "no commits and no remote" || out FAIL pushed "no remote: $n commits only on this disk"
  unpushed=-1
fi
if ! [[ "$unpushed" =~ ^-?[0-9]+$ ]]; then out FAIL pushed "could not count the local-only commits"
elif [[ "$unpushed" -ge 0 ]]; then
  [[ "$unpushed" -eq 0 ]] && out PASS pushed "no local-only commits" || out FAIL pushed "$unpushed commits not on the remote"
fi
[[ "$branch" == "$def" && -n "$before" ]] && out FAIL on-default "editing directly on $def"
[[ "$branch" == "$def" && $status_rc -ne 0 ]] && out FAIL on-default "on $def, and git status cannot show whether it was edited"

# 2. Process: work ships by PR, CI runs, one command proves health.
if [[ $has_origin -eq 0 ]]; then out WARN pr-flow "no origin/$def to check (no remote or not fetched)"
elif ! recent=$(git log --first-parent --format='%P%x09%s' -20 "origin/$def"); then out FAIL pr-flow "git log failed on origin/$def"
else
  # First-parent history: a merge commit (2 parents) or a "(#N)" subject is a PR; anything else looks direct.
  # Rebase-merged PRs look direct too, so only a clear majority is a FAIL.
  direct=$(printf '%s\n' "$recent" | LC_ALL=C awk -F'\t' '{ if (split($1,p," ")<2 && $2 !~ /\(#[0-9]+\)$/) n++ } END { print n+0 }')
  total=$(printf '%s\n' "$recent" | grep -c .)
  if ! [[ "$direct/$total" =~ ^[0-9]+/[1-9][0-9]*$ ]]; then out FAIL pr-flow "could not count the commits of origin/$def"
  elif [[ "$direct" -le 2 ]]; then out PASS pr-flow "$direct/$total recent commits on $def outside a PR"
  elif [[ "$direct" -le 10 ]]; then out WARN pr-flow "$direct/$total recent commits on $def look direct (rebase-merged PRs count here)"
  else out FAIL pr-flow "$direct/$total recent commits pushed to $def without a PR"; fi
fi
keep_readable .github/workflows/*.yml .github/workflows/*.yaml
[[ ${#kept[@]} -gt 0 ]] && out PASS ci "${kept[*]}" || out WARN ci "no GitHub Actions workflow"
if [[ -x scripts/verify ]] && readable scripts/verify; then
  if [[ $run_verify -eq 1 ]]; then
    if log=$(mktemp "${TMPDIR:-/tmp}/senior-check.XXXXXX"); then
      scripts/verify >"$log" 2>&1; rc=$?
      [[ $rc -eq 0 ]] && out PASS verify "scripts/verify exit 0" || out FAIL verify "scripts/verify exit $rc (log: $log)"
      after=$(git status --porcelain); after_rc=$?
      if [[ $status_rc -ne 0 || $after_rc -ne 0 ]]; then out WARN verify-clean "git status failed (exit $status_rc before, $after_rc after scripts/verify)"
      elif [[ "$after" != "$before" ]]; then out WARN verify-clean "scripts/verify left changed or untracked files (git status)"; fi
    else out FAIL verify "could not create a log file; verify not run"; fi
  else out PASS verify "scripts/verify exists (pass --run-verify to run it)"; fi
else out FAIL verify "no readable, executable scripts/verify"; fi
unread=()
app=""; ! listed package.json || app=$(python3 -I -c '
import json
d = json.load(open("package.json"))
s = d.get("scripts") or {}
library = d.get("private") is not True and any(k in d for k in ("exports", "module", "types"))
print("package.json bin" if d.get("bin") else "" if library else next((f"package.json script {k}" for k in ("dev", "start", "serve") if s.get(k)), ""))') || unread+=(package.json)
if [[ -z "$app" ]] && listed pyproject.toml; then
  grep -qE '^\[project\.(gui-)?scripts\]|^\[tool\.poetry\.scripts\]' pyproject.toml; rc=$?
  [[ $rc -eq 0 ]] && app="pyproject.toml scripts"; [[ $rc -gt 1 ]] && unread+=(pyproject.toml)
fi
files=$(git -c core.quotePath=false ls-files) || unread+=("git ls-files")
[[ -n "$app" ]] || app=$(printf '%s\n' "$files" | LC_ALL=C awk '/(^|\/)index\.html$/ && !/(^|\/)(docs?|tests?|__tests__|fixtures|examples?|templates|vendor|dist|build|coverage)\// && !n++') || unread+=("the list of files")
driver=""; ! git rev-parse -q --verify HEAD >/dev/null || driver=$(LC_ALL=C git -c core.quotePath=false grep -lE --no-color '[[:graph:]]' HEAD -- ':(glob).claude/skills/verify-?*/SKILL.md' | sed -n '1s/^HEAD://p')
if [[ -n "$driver" ]]; then out PASS user-path "$driver"
elif [[ -n "$app" ]]; then out WARN user-path "app ($app) without a committed, regular, non-blank .claude/skills/verify-<app>/SKILL.md; judgment call: skip it for a library or if an end-to-end test already starts the real app, else create it with pstack create-verification-skill"
elif [[ ${#unread[@]} -gt 0 ]]; then out WARN user-path "cannot tell if this is an app: could not read ${unread[*]}"
else out PASS user-path "no app signal (package.json bin/dev/start/serve, pyproject scripts, index.html outside docs, tests and build output)"; fi

# 3. Versions: reproducible installs, a pinned runtime, releases that match the manifest. Root of the repo only.
manifest=(); lockreq=()
listed package.json && manifest+=(package.json)
listed pyproject.toml && { grep -qE '^dependencies *=|^\[tool\.poetry\.dependencies\]|^\[project\.optional-dependencies\]|^\[dependency-groups\]' pyproject.toml; [[ $? -ne 1 ]]; } && manifest+=(pyproject.toml)
for f in Cargo.toml go.mod requirements*.txt; do listed "$f" && manifest+=("$f"); done
have=(); for f in package-lock.json pnpm-lock.yaml yarn.lock bun.lock bun.lockb uv.lock poetry.lock Cargo.lock go.sum packages.lock.json; do readable "$f" && tracked "$f" && have+=("$f"); done
for f in requirements*.txt; do
  readable "$f" && tracked "$f" && LC_ALL=C awk '!/^[[:space:]]*(#|$|-)/ && !/==/ { exit 1 }' "./$f" && have+=("$f (all pinned)")
done
csproj=(*.csproj)
if [[ ${#manifest[@]} -eq 0 && ${#csproj[@]} -eq 0 ]]; then out PASS lockfile "no dependency manifest at the root"
elif [[ ${#have[@]} -gt 0 ]]; then out PASS lockfile "${have[*]}"
elif [[ ${#manifest[@]} -eq 0 ]]; then out WARN lockfile ".NET project without packages.lock.json (opt-in)"
else out FAIL lockfile "${manifest[*]} without a committed lockfile"; fi
pin=(); for f in .nvmrc .node-version .python-version .tool-versions global.json rust-toolchain.toml mise.toml; do readable "$f" && pin+=("$f"); done
[[ -f package.json ]] && grep -q '"engines"' package.json && pin+=("package.json engines")
[[ -f pyproject.toml ]] && grep -q 'requires-python' pyproject.toml && pin+=("requires-python")
[[ ${#pin[@]} -gt 0 ]] && out PASS runtime-pin "${pin[*]}" || out WARN runtime-pin "runtime version not pinned"
ver=""; [[ -f package.json ]] && ver=$(python3 -I -c 'import json;print(json.load(open("package.json")).get("version",""))')
[[ -z "$ver" && -f pyproject.toml ]] && ver=$(sed -n 's/^version *= *"\([^"]*\)".*/\1/p' pyproject.toml | head -1)
lasttag=$(git describe --tags --abbrev=0 2>/dev/null)
if [[ -n "$ver" ]]; then
  [[ "${lasttag#v}" == "$ver" ]] && out PASS release-tag "v$ver tagged" || out WARN release-tag "manifest $ver, last tag '${lasttag:-none}'"
  readable CHANGELOG.md && out PASS changelog "CHANGELOG.md" || out WARN changelog "versioned project without CHANGELOG.md"
fi

# 4. Docs a senior leaves behind: how to run it, what it is for, why it is built this way.
keep_readable README.* README
[[ ${#kept[@]} -gt 0 ]] && out PASS readme "${kept[0]}" || out FAIL readme "no README"
keep_readable SPEC.md PROJECT.md docs/SPEC.md
[[ ${#kept[@]} -gt 0 ]] && out PASS spec "${kept[*]}" || out WARN spec "no SPEC.md or PROJECT.md"
keep_readable docs/adr/*.md docs/decisions/*.md
[[ ${#kept[@]} -gt 0 ]] && out PASS adr "${#kept[@]} decision records" || out WARN adr "no ADRs (docs/adr/)"
if [[ -f SPEC.md ]]; then grep -q '^Approved: ' SPEC.md && out PASS spec-approved "$(grep -m1 '^Approved: ' SPEC.md)" || out WARN spec-approved "SPEC.md has no 'Approved:' line"; fi

# 5. Safety: no secret in the history (.gitleaksignore holds triaged false positives).
if command -v gitleaks >/dev/null; then
  errors=$(gitleaks git . --platform none --no-banner --no-color --redact --log-level error 2>&1 >/dev/null); rc=$?
  [[ -z "$errors" ]] || printf '%s\n' "$errors" >&2
  if [[ $rc -eq 0 && -z "$errors" ]]; then out PASS secrets "gitleaks: no leaks in history"
  elif [[ $rc -eq 0 ]]; then out FAIL secrets "gitleaks could not scan the whole history; see its errors on stderr"
  else out FAIL secrets "gitleaks flagged history; triage: gitleaks git . --redact -v (fixtures can be false positives)"; fi
else out WARN secrets "gitleaks not installed"; fi

echo "---"; echo "$fails FAIL"
[[ $fails -eq 0 ]]
}

{ errors=$( (audit "$@") 2>&1 >&3 3>&- ); rc=$?; } 3>&1
[[ -z "$errors" ]] || printf '%s\n' "$errors" | clean | LC_ALL=C sed 's/^/stderr: /' >&2
exit "$rc"

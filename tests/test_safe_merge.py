"""scripts/safe-merge: every refusal names its reason and never reaches gh pr merge; the one accepted case runs exactly
gh pr merge <N> --repo <owner/repo> --merge --match-head-commit <sha40>. gh and git are stubs found on the script's PATH."""
import hashlib, os, subprocess, tempfile, unittest
from pathlib import Path

import test_verify_at as va

SCRIPT = va.ROOT / "scripts/safe-merge"
SHA = "a1" * 20
OTHER = "b2" * 20
STAMP = "20261215T100000Z"
OLDER, NEWER = "20261215T095959Z", "20261215T100001Z"
REPO = "estack"
ALLOWED_IDS = {"estack": "1350840693", "One": "1477638909", "bots": "1444672835"}
HEADER_LINES = 15
TOOL_PATHS = {"git": "/usr/bin/git /opt/homebrew/bin/git /usr/local/bin/git",
              "gh": "/opt/homebrew/bin/gh /usr/local/bin/gh /usr/bin/gh"}


def log_text(sha=SHA, url=va.BASE + REPO + ".git", tail="\nrc=0\n"):
    return (f"sha={sha}\ndate=2026-12-15T10:00:00Z\nurl={url}\nhost=Darwin arm64\ntimeout=6h\n"
            "env HOME=/h\nenv PATH=/h/.cargo/bin:/usr/bin\nenv TMPDIR=/t\nenv LANG=en_US.UTF-8\n"
            "env GIT_CONFIG_GLOBAL=/dev/null\nenv GIT_TERMINAL_PROMPT=0\n"
            f"== verify-at: clone\n== verify-at: fetch {sha}\n== verify-at: checkout\nhead={sha}\n"
            f"== verify-at: scripts/verify\nok\n{tail}")


class Gate(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        self.logs = self.d / "logs"
        self.logs.mkdir()
        self.calls = self.d / "calls"
        self.bin = self.d / "tools"
        self.script = self.d / "safe-merge"
        text = SCRIPT.read_text()
        for name, paths in TOOL_PATHS.items():
            self.assertEqual(text.count(f"{name}_paths=({paths})\n"), 1)
            text = text.replace(f"{name}_paths=({paths})\n", f"{name}_paths=({self.bin}/{name})\n")
        self.script.write_text(text)
        self.script.chmod(0o755)
        for folder in ["home/.cargo/bin", "home/.local/bin", "path"]:
            for name in TOOL_PATHS:
                va.shim(self.d / folder / name, f'echo "decoy {folder}/{name}" >> {self.calls}\n')
        self.url, self.pr, self.sha = va.BASE + REPO + ".git", "7", SHA
        self.log = self.write_log()
        self.cr, self.sr = self.d / "cr.txt", self.d / "sr.txt"
        self.cr.write_text(f"CR APPROVE {SHA}\n")
        self.sr.write_text(f"SR APPROVE {SHA}\n")
        self.env = {**os.environ, "HOME": str(self.d / "home"), "PATH": f"{self.d}/path:{os.environ['PATH']}"}
        self.stub()

    def write_log(self, sha=SHA, stamp=STAMP, pid=1, **kw):
        path = self.logs / f"{sha}.{stamp}.{pid}.log"
        path.write_text(log_text(**kw))
        self.seal(path)
        return path

    def put(self, text):
        self.log.write_text(text)
        self.seal(self.log)

    def seal(self, path):
        Path(f"{path}.sha256").write_text(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")

    def stub(self, refs=None, view=None, merge_rc=0, git_rc=0, view_rc=0, repo_id=ALLOWED_IDS[REPO], id_rc=0):
        refs = f"{SHA}\trefs/pull/7/head" if refs is None else refs
        view = f"{va.BASE}{REPO}/pull/7 OPEN" if view is None else view
        names = f'{va.TOOL["env"]} | {va.TOOL["sed"]} "s/=.*//" | {va.TOOL["sort"]} | {va.TOOL["tr"]} "\\n" " "'
        record = f'printf "%s" "${{0##*/}}" >> {self.calls}; printf " <%s>" "$@" >> {self.calls}; echo " in $PWD host=$GH_HOST config=$GIT_CONFIG_GLOBAL nosystem=$GIT_CONFIG_NOSYSTEM prompt=$GIT_TERMINAL_PROMPT path=$PATH env $({names})" >> {self.calls}\n'
        (self.d / "refs").write_text(refs + "\n")
        (self.d / "view").write_text(view + "\n")
        va.shim(self.bin / "git", f'{record}{va.TOOL["cat"]} {self.d}/refs\nexit {git_rc}\n')
        va.shim(self.bin / "gh", f'{record}[ "$2" = merge ] && exit {merge_rc}\n[ "$1" = api ] && {{ echo "{repo_id}"; exit {id_rc}; }}\n{va.TOOL["cat"]} {self.d}/view\nexit {view_rc}\n')

    def args(self):
        return [self.url, self.pr, self.sha, str(self.log), str(self.cr), str(self.sr)]

    def gate(self, *extra, args=None, cwd=None):
        return subprocess.run([str(self.script), *(self.args() if args is None else args), *extra],
                              capture_output=True, text=True, env=self.env, cwd=cwd)

    def recorded(self):
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def merges(self):
        return [c for c in self.recorded() if c.startswith("gh <pr> <merge>")]

    def refuses(self, reason, rc=65, **kw):
        r = self.gate(**kw)
        self.assertIn(reason, r.stderr)
        self.assertEqual(r.returncode, rc, r.stderr)
        self.assertEqual(self.merges(), [])

    def accepts(self):
        r = self.gate()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.merges()), 1)
        return r


class Accepted(Gate):
    def test_runs_exactly_one_pinned_merge_command(self):
        self.env.update(va.LEAKS, GH_HOST="evil.example", GH_REPO="someone/else", GIT_DIR="/nonexistent")
        self.accepts()
        pinned = " in / host=github.com config=/dev/null nosystem=1 prompt=0 path=/usr/bin:/bin:/usr/sbin:/sbin"
        calls = [c.split(" env ") for c in self.recorded()]
        self.assertEqual([c[0] for c in calls], [
            f"gh <api> <repos/{va.OWNER}/{REPO}> <--jq> <.id>{pinned}",
            f"git <-c> <credential.helper=!{self.bin}/gh auth git-credential> <ls-remote> <--> <{va.BASE}{REPO}.git> <refs/pull/7/head>{pinned}",
            f'gh <pr> <view> <7> <--repo> <{va.OWNER}/{REPO}> <--json> <url,state> <--jq> <.url + " " + .state>{pinned}',
            f"gh <pr> <merge> <7> <--repo> <{va.OWNER}/{REPO}> <--merge> <--match-head-commit> <{SHA}>{pinned}"])
        for _, names in calls:
            self.assertLessEqual(set(names.split()), va.ALLOWED_ENV - {"TMPDIR"} | {"GH_HOST", "GIT_CONFIG_NOSYSTEM"})

    def test_relative_paths_and_url_without_git_suffix(self):
        self.url = va.BASE + REPO
        r = self.gate(args=[self.url, "7", SHA, f"logs/{self.log.name}", "cr.txt", "sr.txt"], cwd=self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(len(self.merges()), 1)

    def test_older_failing_log_does_not_block(self):
        self.write_log(stamp=OLDER, tail="\nrc=1\n")
        self.accepts()

    def test_merge_failure_is_passed_on(self):
        self.stub(merge_rc=4)
        self.assertEqual(self.gate().returncode, 4)

    def test_log_written_by_the_real_verify_at(self):
        repo = self.d / "repo"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        sha = va.commit(repo, "echo ok\nexit 0\n")
        va.shim(self.d / "home/.cargo/bin/git", f'args=(); for a in "$@"; do [ "$a" = {self.url} ] && a=file://{repo}; args+=("$a"); done\n'
                                  f'exec {va.shutil.which("git")} "${{args[@]}}"\n')
        v = va.run(self.url, sha, str(self.logs), env={**self.env, "TMPDIR": str(self.d)})
        self.assertEqual(v.returncode, 0, v.stderr)
        self.sha, self.log = sha, next(self.logs.glob(f"{sha}.*.log"))
        self.cr.write_text(f"CR APPROVE {sha}\n")
        self.sr.write_text(f"SR APPROVE {sha}\n")
        self.stub(refs=f"{sha}\trefs/pull/7/head")
        self.accepts()


class Arguments(Gate):
    def test_extra_or_missing_arguments(self):
        for extra in ["--squash", "--auto", "--admin", "--rebase", "--delete-branch", "--force", ""]:
            with self.subTest(extra):
                self.refuses("usage: safe-merge", rc=64, args=[*self.args(), extra])
        self.refuses("usage: safe-merge", rc=64, args=self.args()[:5])
        self.refuses("usage: safe-merge", rc=64, args=[])
        self.assertEqual(self.recorded(), [])

    def test_flag_in_place_of_an_argument(self):
        for i, reason in enumerate(["repo url must be", "PR must be a number", "sha must be 40", "log is not a regular file",
                                    "CR approval", "SR approval"]):
            with self.subTest(i):
                args = self.args()
                args[i] = "--admin"
                self.refuses(reason, rc=64 if i < 3 else 65, args=args)

    def test_url_outside_the_owner(self):
        for url in ["https://github.com/someone-else/r.git", "http" + va.BASE[5:] + "r.git", "origin", "", "file:///tmp/r.git",
                    f"git@github.com:{va.OWNER}/r.git", f"https://u:p@github.com/{va.OWNER}/r.git",
                    f"https://github.com.evil.example/{va.OWNER}/r.git", f"https://github.com/{va.OWNER}@evil.example/r.git",
                    f"https://github.com/{va.OWNER}x/r.git", f"https://githubxcom/{va.OWNER}/r.git",
                    va.BASE, va.BASE + "r/pull/7", va.BASE + "r?x=1", va.BASE + REPO + ".git\n", "x " + va.BASE + REPO + ".git"]:
            with self.subTest(url):
                self.url = url
                self.refuses("repo url must be", rc=64)

    def test_repo_outside_the_allowlist(self):
        for name in ["other", "other.git", "Estack", "ESTACK.git", "one", "Bots", "estack2", "xestack", "estack.git.git", "estack.", "es-tack"]:
            with self.subTest(name):
                self.url = va.BASE + name
                self.refuses("is not in the allowlist", rc=66)
                self.assertEqual(self.recorded(), [])

    def test_pr_is_only_a_number(self):
        for pr in ["", "0", "07", "-7", "7 ", "7\n", "#7", "main", "feat/7", va.BASE + "r/pull/7"]:
            with self.subTest(pr):
                self.pr = pr
                self.refuses("PR must be a number", rc=64)

    def test_sha_is_40_lowercase_hex(self):
        for sha in ["", SHA[:39], SHA + "a", SHA.upper(), "g" * 40, "main", SHA + "\n"]:
            with self.subTest(sha):
                self.sha = sha
                self.refuses("sha must be 40", rc=64)

    def test_without_bash_p(self):
        r = subprocess.run(["bash", str(self.script), *self.args()], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("bash -p", r.stderr)
        self.assertEqual(self.recorded(), [])

    def test_undecodable_owner_exits_69(self):
        self.script.write_text(self.script.read_text().replace("/usr/bin/base64", "/usr/bin/false"))
        self.refuses("cannot decode", rc=69)

    def test_missing_git_or_gh_exits_69_and_never_falls_back_to_path(self):
        for name in TOOL_PATHS:
            with self.subTest(name):
                (self.bin / name).unlink()
                self.refuses("git or gh not found", rc=69)
                self.assertEqual(self.recorded(), [])
                self.stub()

    def test_usage_says_the_log_is_not_proof(self):
        self.assertIn("a record, not proof", self.gate(args=[]).stderr)


class PullRequest(Gate):
    def test_allowed_repo_name_needs_its_own_id(self):
        for name, repo_id in ALLOWED_IDS.items():
            self.url = f"{va.BASE}{name}.git"
            self.put(log_text(url=self.url))
            for other in ["42", "", "null", f"{repo_id}0", f"{repo_id}\n42", *(i for n, i in ALLOWED_IDS.items() if n != name)]:
                with self.subTest(name=name, other=other):
                    self.stub(repo_id=other)
                    self.refuses("the allowlist has", rc=66)
            with self.subTest(name=name):
                self.calls.unlink()
                self.stub(repo_id=repo_id, view=f"{va.BASE}{name}/pull/7 OPEN")
                self.accepts()
                self.calls.unlink()

    def test_repo_id_call_fails(self):
        self.stub(id_rc=1)
        self.refuses("cannot read the repo id")

    def test_head_is_another_sha(self):
        self.stub(refs=f"{OTHER}\trefs/pull/7/head")
        self.refuses("PR head is not")

    def test_head_answer_is_not_exactly_one_line(self):
        good = f"{SHA}\trefs/pull/7/head"
        for refs in ["", SHA, f"{SHA}\trefs/pull/70/head", good + "\n" + good, f"{OTHER}\trefs/pull/7/head\n{good}"]:
            with self.subTest(refs):
                self.stub(refs=refs)
                self.refuses("PR head is not")

    def test_git_failure(self):
        self.stub(git_rc=128)
        self.refuses("cannot read the PR head")

    def test_pr_not_open_or_in_another_repo(self):
        for view in ["", f"{va.BASE}{REPO}/pull/7 MERGED", f"{va.BASE}{REPO}/pull/7 CLOSED", f"{va.BASE}renamed/pull/7 OPEN",
                     f"{va.BASE}{REPO}/pull/70 OPEN", "https://github.com/someone-else/r/pull/7 OPEN"]:
            with self.subTest(view):
                self.stub(view=view)
                self.refuses("must be open in")

    def test_gh_view_failure(self):
        self.stub(view_rc=1)
        self.refuses("cannot read the PR with gh")


class Documented(unittest.TestCase):
    def test_readme_and_decisions_say_allowlist_and_record_not_proof(self):
        for path in ["README.md", "docs/DECISIONS.md", "scripts/safe-merge"]:
            with self.subTest(path):
                text = " ".join((va.ROOT / path).read_text().split())
                self.assertIn("a record, not proof", text)
                self.assertIn("allowlist", text.lower())


class Approvals(Gate):
    def test_missing_or_not_exactly_the_verdict_line(self):
        for role, path in [("CR", self.cr), ("SR", self.sr)]:
            good = f"{role} APPROVE {SHA}"
            other_role = {"CR": "SR", "SR": "CR"}[role]
            for text in [None, "", SHA, f"{role} APPROVE {OTHER}", f"{role} APPROVE {SHA[:12]}", f"{role} APPROVE", good + "0",
                         f"{role} REQUEST CHANGES {SHA}", f"not {good}", f"{other_role} APPROVE {SHA}", good.lower(),
                         f"{good}\n{role} REQUEST CHANGES {SHA}", f"{role} APPROVE {OTHER}\n{good}", "\n" + good, good + "\r",
                         good + "\n", good + "\n\n", good + "\n ", good + " ", good.replace(" ", " \0", 1)]:
                with self.subTest(role=role, text=text):
                    path.unlink(missing_ok=True)
                    if text is not None:
                        path.write_text(text + "\n")
                    self.refuses(f"{role} approval")
            path.write_text(good + "\n")

    def test_missing_newline_or_stdin(self):
        self.cr.write_text(f"CR APPROVE {SHA}")
        self.refuses("CR approval")
        self.cr = "-"
        self.refuses("CR approval")

    def test_one_file_cannot_serve_both_roles(self):
        self.sr = self.cr
        self.refuses("SR approval")


class Log(Gate):
    def edit(self, old, new):
        text = log_text()
        self.assertIn(old, text)
        self.put(text.replace(old, new, 1))

    def test_missing_log(self):
        self.log.unlink()
        self.refuses("log is not a regular file")

    def test_directory_or_symlink(self):
        real = self.d / "real.log"
        self.log.rename(real)
        self.log.symlink_to(real)
        self.refuses("log is not a regular file")
        self.log.unlink()
        self.log.mkdir()
        self.refuses("log is not a regular file")

    def test_file_name(self):
        for name in [f"{OTHER}.{STAMP}.1.log", f"{SHA}.log", f"{SHA}.{STAMP}.log", f"{SHA}.{STAMP}.x.log", f"{SHA}.{STAMP}.1.log.sha256",
                     f"{SHA}.{STAMP}.1.txt", f"x{SHA}.{STAMP}.1.log", f"{SHA}x{STAMP}.1.log", f"{SHA}.2026.1.log",
                     f"{SHA.upper()}.{STAMP}.1.log"]:
            with self.subTest(name):
                self.log = self.logs / name
                self.put(log_text())
                self.refuses("log file name")
                self.log.unlink()

    def test_sha_line_names_another_sha(self):
        self.edit(f"sha={SHA}", f"sha={OTHER}")
        self.refuses("log line 1 ")

    def test_head_line_names_another_sha(self):
        self.edit(f"head={SHA}", f"head={OTHER}\nhead={SHA}")
        self.refuses("log line 15 ")

    def test_every_header_line_is_required_in_place(self):
        lines = log_text().splitlines(keepends=True)
        for n in range(HEADER_LINES):
            with self.subTest(n + 1):
                self.put("".join(lines[:n] + ["junk\n"] + lines[n + 1:]))
                self.refuses(f"log line {n + 1} ")
                self.put("".join(lines[:n] + [lines[n].rstrip("\n") + "\r\n"] + lines[n + 1:]))
                self.refuses(f"log line {n + 1} ")
        self.put("\n" + log_text())
        self.refuses("log line 1 ")
        self.put("\nrc=0\n")
        self.refuses("log line 1 ")

    def test_header_lines_match_whole(self):
        lines = log_text().splitlines()
        open_ended = {4, 6, 7, 8}
        for n in range(1, HEADER_LINES + 1):
            for changed in ["x" + lines[n - 1], lines[n - 1].swapcase()] + ([] if n in open_ended else [lines[n - 1] + "x"]):
                with self.subTest(changed):
                    self.put("\n".join([*lines[:n - 1], changed, *lines[n:]]) + "\n\nrc=0\n")
                    self.refuses(f"log line {n} ")

    def test_fetch_line_names_another_sha(self):
        self.edit(f"fetch {SHA}", f"fetch {OTHER}")
        self.refuses("log line 13 ")

    def test_empty_log(self):
        self.put("")
        self.refuses("log line 1 ")

    @unittest.skipIf(os.geteuid() == 0, "root reads any file")
    def test_unreadable_log(self):
        self.log.chmod(0)
        self.refuses("cannot read the log")

    def test_nul_byte_in_any_header_line(self):
        lines = log_text().splitlines()
        for n in range(1, HEADER_LINES + 1):
            with self.subTest(n):
                self.put("\n".join([*lines[:n - 1], lines[n - 1][:2] + "\0" + lines[n - 1][2:], *lines[n:]]) + "\n\nrc=0\n")
                self.refuses("log header has a NUL byte")

    def test_nul_byte_in_the_tested_output_is_allowed(self):
        self.put(log_text(tail="\0\n\nrc=0\n"))
        self.accepts()

    def test_header_pasted_after_a_wrong_header(self):
        self.put(log_text(sha=OTHER) + log_text())
        self.refuses("log line 1 ")

    def test_log_of_another_repo(self):
        self.put(log_text(url=va.BASE + "other.git"))
        self.refuses("log line 3 ")

    def test_only_a_final_rc_0_after_a_blank_line_counts(self):
        for tail in ["\nrc=1\n", "\nrc=124\n", "\nrc=00\n", "\nrc=0", "\nrc=0\n\n", "\nrc=0\r\n", "\nrc=0 \n", "rc=0\n", "x\nrc=0\n",
                     " \nrc=0\n", "\nxrc=0\n", "\nrc=0\nmore\n", "\nrc=0\n\nrc=1\n", "\nrc=1\nrc=0\n", "", "\nrc=\0000\n"]:
            with self.subTest(tail):
                self.put(log_text(tail=tail))
                self.refuses("does not end with a blank line and rc=0")

    def test_log_without_its_own_sha256_is_refused(self):
        newer = self.write_log(stamp=NEWER)
        for path, reason in [(self.log, "log does not end with a blank line and rc=0, or its .sha256"), (newer, "a newer verify-at log")]:
            side, good = Path(f"{path}.sha256"), Path(f"{path}.sha256").read_text()
            for text in [None, "", "garbage\n", good.replace(path.name, "other.log"), good[1:], good + good, good.split()[0] + "\n"]:
                with self.subTest(path=path.name, text=text):
                    side.unlink() if text is None else side.write_text(text)
                    self.refuses(reason)
                    side.write_text(good)
        self.accepts()

    def test_log_changed_after_the_end_is_refused(self):
        with open(self.log, "a") as f:
            f.write("late line\n\nrc=0\n")
        self.refuses("its .sha256 is missing or does not match")

    def test_newer_or_same_second_log_that_is_not_rc_0(self):
        for stamp, pid in [(NEWER, 1), (STAMP, 2)]:
            for tail in ["\nrc=1\n", "", "rc=0\n"]:
                with self.subTest(stamp=stamp, tail=tail):
                    newer = self.write_log(stamp=stamp, pid=pid, tail=tail)
                    self.refuses("a newer verify-at log")
                    newer.unlink()

    def test_newer_failing_log_wins_whatever_its_mtime(self):
        os.utime(self.write_log(stamp=NEWER, tail="\nrc=1\n"), (1, 1))
        self.refuses("a newer verify-at log")

    def test_newer_passing_log_and_other_sha_do_not_block(self):
        self.write_log(stamp=NEWER)
        self.write_log(sha=OTHER, stamp=NEWER, tail="\nrc=1\n")
        self.accepts()

    def test_sibling_with_an_unreadable_name_or_content(self):
        odd = self.logs / f"{SHA}.later.log"
        odd.write_text(log_text())
        self.refuses("unexpected log name")
        odd.unlink()
        (self.logs / f"{SHA}.{NEWER}.1.log").symlink_to("/nonexistent")
        self.refuses("a newer verify-at log")

    @unittest.skipIf(os.geteuid() == 0, "root reads any directory")
    def test_log_dir_that_cannot_be_listed(self):
        self.write_log(stamp=NEWER, tail="\nrc=1\n")
        self.logs.chmod(0o311)
        self.addCleanup(self.logs.chmod, 0o755)
        self.refuses("cannot list the log dir")


if __name__ == "__main__":
    unittest.main()

import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/senior-check/scripts/senior-check.sh"
ENV = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def run(repo, *args):
    r = subprocess.run(["/bin/bash", str(SCRIPT), str(repo), *args], capture_output=True, text=True)
    lines = {l.split()[1]: l.split()[0] for l in r.stdout.splitlines() if l[:4] in ("PASS", "WARN", "FAIL")}
    return r.returncode, lines


def git(d, *a):
    subprocess.run(["git", "-C", str(d), *a], check=True, capture_output=True, env=ENV)


def git_repo(files, commit=False):
    d = Path(tempfile.mkdtemp())
    git(d, "init", "-q", "-b", "main")
    for name, text in files.items():
        p = d / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    if commit:
        git(d, "add", "-A")
        git(d, "commit", "-qm", "init")
    return d


def with_remote(d):
    remote = Path(tempfile.mkdtemp()) / "remote.git"
    subprocess.run(["git", "clone", "-q", "--bare", str(d), str(remote)], check=True, capture_output=True)
    git(d, "remote", "add", "origin", str(remote))
    git(d, "fetch", "-q", "origin")
    git(d, "branch", "-q", "--set-upstream-to=origin/main")
    return d


class T(unittest.TestCase):
    def test_bad_usage_exits_2(self):
        d = git_repo({"README.md": "x"}, commit=True)
        for args in (["/nonexistent"], [str(d), "--run-verfy"], [str(d), "--run-verify", "extra"]):
            r = subprocess.run(["/bin/bash", str(SCRIPT), *args], capture_output=True, text=True)
            self.assertEqual(r.returncode, 2, args)

    def test_no_manifest_needs_no_lockfile(self):
        _, lines = run(git_repo({"README.md": "x"}))
        self.assertEqual(lines["lockfile"], "PASS")

    def test_manifest_without_lockfile_fails(self):
        code, lines = run(git_repo({"package.json": '{"version": "1.0.0"}'}))
        self.assertEqual(lines["lockfile"], "FAIL")
        self.assertEqual(code, 1)

    def test_ignored_lockfile_is_not_committed(self):
        d = git_repo({"package.json": "{}", ".gitignore": "package-lock.json\n", "package-lock.json": "{}"}, commit=True)
        _, lines = run(d)
        self.assertEqual(lines["lockfile"], "FAIL")

    def test_no_remote_is_not_a_pass(self):
        _, lines = run(git_repo({"README.md": "x"}, commit=True))
        self.assertEqual(lines["pr-flow"], "WARN")
        self.assertEqual(lines["pushed"], "FAIL")

    def test_merge_commit_prs_are_prs(self):
        d = git_repo({"README.md": "x"}, commit=True)
        for i in range(5):
            (d / f"d{i}").write_text("x"); git(d, "add", "-A"); git(d, "commit", "-qm", f"direct {i}")
        for i in range(8):
            git(d, "checkout", "-qb", f"f{i}"); (d / f"f{i}").write_text("x"); git(d, "add", "-A")
            git(d, "commit", "-qm", f"feat {i}"); git(d, "checkout", "-q", "main")
            git(d, "merge", "-q", "--no-ff", f"f{i}", "-m", f"Merge pull request #{i} from f{i}")
        _, lines = run(with_remote(d))
        self.assertNotEqual(lines["pr-flow"], "FAIL")
        self.assertEqual(lines["pushed"], "PASS")

    def test_no_readme_fails(self):
        _, lines = run(git_repo({"main.py": "x"}, commit=True))
        self.assertEqual(lines["readme"], "FAIL")

    def test_pipe_in_pr_subject_is_still_a_pr(self):
        d = git_repo({"README.md": "x"}, commit=True)
        for i in range(3):  # old "|" split counted these as direct: 1 + 3 = 4 -> WARN
            (d / f"a{i}").write_text("x"); git(d, "add", "-A"); git(d, "commit", "-qm", f"fix: a | b (#{i})")
        code, lines = run(with_remote(d))
        self.assertEqual(lines["pr-flow"], "PASS")

    def test_dotnet_lockfile_counts(self):
        d = git_repo({"README.md": "x", "App.csproj": "<Project/>", "packages.lock.json": "{}"}, commit=True)
        _, lines = run(d)
        self.assertEqual(lines["lockfile"], "PASS")

    def test_subfolder_audits_the_repo_root(self):
        d = git_repo({"README.md": "x", "src/a.py": "x"}, commit=True)
        _, lines = run(d / "src")
        self.assertEqual(lines["readme"], "PASS")

    def test_git_checks_run_before_verify(self):
        d = git_repo({"README.md": "x", "scripts/verify": "#!/bin/sh\ntouch build-output.txt\n"})
        os.chmod(d / "scripts/verify", 0o755)
        git(d, "add", "-A"); git(d, "commit", "-qm", "init")
        _, lines = run(d, "--run-verify")
        self.assertEqual(lines["worktree"], "PASS")
        self.assertNotIn("on-default", lines)
        self.assertEqual(lines["verify-clean"], "WARN")

    def user_path(self, files):
        r = subprocess.run(["/bin/bash", str(SCRIPT), str(git_repo(files, commit=True))], capture_output=True, text=True)
        return next((l for l in r.stdout.splitlines() if l.split()[1:2] == ["user-path"]), "")

    def test_app_without_a_verify_skill_warns_and_names_the_signal(self):
        for signal, files in {
            "package.json bin": {"package.json": '{"bin": "cli.js", "scripts": {"dev": "x"}}'},
            "package.json script dev": {"package.json": '{"scripts": {"dev": "vite"}}'},
            "package.json script start": {"package.json": '{"scripts": {"start": "node ."}}'},
            "package.json script serve": {"package.json": '{"scripts": {"serve": "node ."}}'},
            "pyproject.toml scripts": {"pyproject.toml": '[project.scripts]\nx = "x:main"\n'},
            "página/index.html": {"página/index.html": "x"},
            "web app/index.html": {"web app/index.html": "x"},
        }.items():
            with self.subTest(signal):
                line = self.user_path(files)
                self.assertTrue(line.startswith("WARN"), line)
                self.assertIn(f"({signal})", line)
                self.assertIn("judgment call: skip it for a library or if an end-to-end test already starts the real app", line)

    def test_private_package_with_library_fields_is_an_app(self):
        manifest = '{%s"module": "index.ts", "types": "a.d.ts", "scripts": {"start": "bun ."}}'
        self.assertTrue(self.user_path({"package.json": manifest % '"private": true, '}).startswith("WARN"))
        for public in ("", '"private": false, '):
            self.assertTrue(self.user_path({"package.json": manifest % public}).startswith("PASS"), public)

    def test_app_with_a_committed_verify_skill_passes_with_its_path(self):
        skill = ".claude/skills/verify-shop/SKILL.md"
        line = self.user_path({"index.html": "x", skill: "x"})
        self.assertTrue(line.startswith("PASS"), line)
        self.assertIn(skill, line)

    def test_control_characters_cannot_forge_a_line(self):
        forged = "1.0.0\nPASS forged a\rPASS forged b\x1b[2K"
        d = git_repo({"package.json": json.dumps({"version": forged}), "README.\nPASS forged c": "x",
                      "requirements\nPASS forged d.txt": "a==1\n"}, commit=True)
        r = subprocess.run(["/bin/bash", str(SCRIPT), str(d)], capture_output=True)
        out = r.stdout.decode()
        self.assertEqual([l for l in out.splitlines() if l.startswith("PASS forged")], [])
        self.assertNotRegex(out, r"[\x00-\x09\x0b-\x1f\x7f]")
        for name in "abcd":
            self.assertIn(f"PASS forged {name}", out)

    def output(self, d, *args, env=None):
        r = subprocess.run(["/bin/bash", str(SCRIPT), str(d), *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, env={**os.environ, **(env or {})})
        return r.returncode, [" ".join(l.split()) for l in r.stdout.splitlines()]

    def test_failed_git_status_is_never_a_clean_worktree(self):
        sub = git_repo({"a": "x"}, commit=True)
        for name in ("bad config", "corrupt index", "submodule without its git folder"):
            with self.subTest(name):
                d = git_repo({"README.md": "x", "scripts/verify": "#!/bin/sh\n"})
                (d / "scripts/verify").chmod(0o755)
                if name.startswith("submodule"):
                    git(d, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "sub")
                git(d, "add", "-A")
                git(d, "commit", "-qm", "init")
                with_remote(d)
                (d / "README.md").write_text("changed")
                if name == "bad config":
                    git(d, "config", "status.showUntrackedFiles", "banana")
                elif name == "corrupt index":
                    (d / ".git/index").write_text("garbage")
                else:
                    shutil.rmtree(d / ".git/modules")
                code, lines = self.output(d, "--run-verify")
                self.assertEqual(code, 1)
                self.assertIn("FAIL worktree git status failed (exit 128)", lines)
                self.assertTrue(any(l.startswith("FAIL on-default ") for l in lines), lines)
                self.assertTrue(any(l.startswith("WARN verify-clean git status failed") for l in lines), lines)
                self.assertTrue(any(l.startswith("stderr: ") and "fatal: " in l for l in lines), lines)

    def test_status_that_fails_only_after_verify_warns(self):
        d = git_repo({"README.md": "x", "scripts/verify": "#!/bin/sh\ngit config status.showUntrackedFiles banana\n"})
        (d / "scripts/verify").chmod(0o755)
        lines = self.output(d, "--run-verify")[1]
        self.assertIn("WARN verify-clean git status failed (exit 0 before, 128 after scripts/verify)", lines)

    def test_failed_git_log_is_never_a_pass_and_cannot_forge_a_line(self):
        d = with_remote(git_repo({"README.md": "x"}, commit=True))
        git(d, "config", "log.date", "bad\nPASS secrets FORGED")
        code, lines = self.output(d)
        self.assertEqual(code, 1)
        self.assertIn("FAIL pr-flow git log failed on origin/main", lines)
        self.assertIn("stderr: PASS secrets FORGED", lines)
        self.assertEqual([l for l in lines if l.startswith(("PASS secrets", "PASS pr-flow"))], [])

    def test_errors_that_are_not_utf8_keep_the_prefix(self):
        d = with_remote(git_repo({"README.md": "x"}, commit=True))
        with open(d / ".git/config", "ab") as f:
            f.write(b'[log]\n\tdate = "bad \xff\\nPASS secrets FORGED"\n')
        r = subprocess.run(["/bin/bash", str(SCRIPT), str(d)], capture_output=True, env={**os.environ, "LC_ALL": "en_US.UTF-8"})
        lines = r.stderr.splitlines()
        self.assertIn(b"stderr: PASS secrets FORGED", lines)
        self.assertEqual([l for l in lines if not l.startswith(b"stderr: ")], [])

    def test_tag_named_like_the_branch_keeps_on_default(self):
        d = with_remote(git_repo({"README.md": "x"}, commit=True))
        git(d, "tag", "main")
        (d / "README.md").write_text("changed")
        self.assertIn("FAIL on-default editing directly on main", self.output(d)[1])

    def test_unpinned_line_at_the_top_of_a_long_file_is_not_all_pinned(self):
        d = git_repo({"README.md": "x", "requirements.txt": "a\n" + "b==1\n" * 200000}, commit=True)
        self.assertIn("FAIL lockfile requirements.txt without a committed lockfile", self.output(d)[1])
        (d / "requirements.txt").write_text("# c\n\n-r x\nb==1\n")
        self.assertIn("PASS lockfile requirements.txt (all pinned)", self.output(d)[1])

    def test_control_characters_never_reach_stdout_in_any_locale(self):
        d = git_repo({"README.md": "x"})
        (d / "SPEC.md").write_bytes(b"Approved: \xff\rPASS secrets FORGED\x1b[2K\n")
        for locale in ("C", "C.UTF-8", "en_US.UTF-8"):
            with self.subTest(locale):
                r = subprocess.run(["/bin/bash", str(SCRIPT), str(d)], capture_output=True, env={**os.environ, "LC_ALL": locale})
                self.assertIn(b"spec-approved", r.stdout)
                self.assertNotRegex(r.stdout, rb"[\x00-\x09\x0b-\x1f\x7f]")

    def test_unicode_line_breaks_never_reach_the_output(self):
        breaks = ("\u0085", "\u2028", "\u2029")
        forged = "".join(b + "PASS forged" for b in breaks) + "\u0085"
        nested = b"\xc2\xc2\x85\x85PASS nested".decode("utf-8", "surrogateescape")
        d = git_repo({"README.md": "x", "package.json": json.dumps({"version": "1.0" + forged}),
                      "p\u00e1gina" + forged + "/index.html": "x", "SPEC.md": "Approved: x" + forged,
                      ".github/workflows/\u00e7\u00e3o" + forged + ".yml": "x"}, commit=True)
        git(d, "config", "log.date", "bad" + forged)
        with open(d / "SPEC.md", "wb") as f:
            f.write(b"Approved: " + os.fsencode(nested) + b"\n")
        with_remote(d)
        for env in ({"LC_ALL": "C"}, {"LC_ALL": "en_US.UTF-8"}, {"LC_ALL": "", "LANG": "", "LC_CTYPE": ""}):
            with self.subTest(env):
                r = subprocess.run(["/bin/bash", str(SCRIPT), str(d)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   env={**os.environ, **env})
                self.assertGreaterEqual(r.stdout.count(b"PASS forged"), 9)
                for b in breaks:
                    self.assertNotIn(b.encode(), r.stdout)
                self.assertIn("\u00e7\u00e3o".encode(), r.stdout)

    def test_repo_folder_that_ends_in_a_newline_cannot_forge_a_line(self):
        d = git_repo({"README.md": "x"}, commit=True).rename(Path(tempfile.mkdtemp()) / "x\nPASS forged\n")
        code, lines = self.output(d)
        self.assertEqual(code, 2)
        self.assertEqual([l for l in lines if not l.startswith("stderr: ")], [])
        self.assertTrue(any("PASS forged" in l for l in lines), lines)

    def test_failed_rev_list_is_never_pushed(self):
        d = with_remote(git_repo({"README.md": "x"}, commit=True))
        git(d, "checkout", "-q", "--orphan", "new")
        self.assertIn("FAIL pushed git rev-list failed (exit 128)", self.output(d)[1])

    def test_git_that_exits_0_and_prints_nothing_earns_no_pass(self):
        d = with_remote(git_repo({"README.md": "x"}, commit=True))
        for command, check in (("log", "pr-flow"), ("rev-list", "pushed"), ("rev-parse --show-toplevel", None)):
            with self.subTest(command):
                stub = Path(tempfile.mkdtemp()) / "git"
                stub.write_text(f'#!/bin/sh\ncase "$*" in "{command}"*|*" {command}"*) exit 0;; esac\nexec {shutil.which("git")} "$@"\n')
                stub.chmod(0o755)
                code, lines = self.output(d, env={"PATH": f"{stub.parent}:{os.environ['PATH']}"})
                self.assertEqual(code, 1 if check else 2, lines)
                if check:
                    self.assertEqual([l.split()[0] for l in lines if l.split()[1:2] == [check]], ["FAIL"], lines)

    def test_unreadable_files_are_not_a_pass(self):
        for name, files, broken, expected in (
            ("dangling requirements", {}, "requirements.txt", "FAIL lockfile requirements.txt without a committed lockfile"),
            ("unreadable requirements", {"requirements.txt": "a>1\n"}, None, "FAIL lockfile requirements.txt without a committed lockfile"),
            ("dangling next to a manifest", {"package.json": "{}"}, "requirements.txt",
             "FAIL lockfile package.json requirements.txt without a committed lockfile"),
            ("unreadable pyproject", {"pyproject.toml": "[project.scripts]\n"}, None,
             "WARN user-path cannot tell if this is an app: could not read pyproject.toml"),
            ("unreadable pyproject, lockfile", {"pyproject.toml": "dependencies = []\n"}, None,
             "FAIL lockfile pyproject.toml without a committed lockfile"),
            ("broken manifest", {"package.json": "{"}, "x", "WARN user-path cannot tell if this is an app: could not read package.json"),
        ):
            with self.subTest(name):
                d = git_repo({"README.md": "x", **files})
                if broken:
                    (d / broken).symlink_to("missing")
                git(d, "add", "-A")
                git(d, "commit", "-qm", "init")
                if not broken:
                    (d / next(iter(files))).chmod(0)
                self.assertIn(expected, self.output(d)[1])

    def test_unreadable_or_dangling_documents_earn_no_pass(self):
        files = {"README.md": "x", "SPEC.md": "x", "docs/adr/1.md": "x", ".github/workflows/ci.yml": "x", ".nvmrc": "22",
                 "package.json": '{"version": "1"}', "package-lock.json": "{}", "CHANGELOG.md": "x"}
        checks = ("readme", "spec", "adr", "ci", "runtime-pin", "lockfile", "changelog")
        names = [name for name in files if name != "package.json"]
        healthy = "\n".join(self.output(git_repo(files, commit=True))[1])
        for check in checks:
            self.assertIn(f"PASS {check} ", healthy)
        for breaks in ("mode", "link"):
            with self.subTest(breaks):
                d = git_repo(files, commit=True)
                for name in names:
                    if breaks == "mode":
                        (d / name).chmod(0)
                    else:
                        (d / name).unlink()
                        (d / name).symlink_to("missing")
                out = "\n".join(self.output(d)[1])
                for check in checks:
                    self.assertNotIn(f"PASS {check} ", out)

    def test_folder_that_git_cannot_open_is_not_a_clean_worktree(self):
        d = git_repo({"README.md": "x"}, commit=True)
        (d / "closed").mkdir()
        (d / "closed").chmod(0)
        self.addCleanup((d / "closed").chmod, 0o700)
        self.assertIn("WARN worktree git status reports nothing to commit, but printed an error (see stderr)", self.output(d)[1])

    def test_failed_helper_command_is_never_a_pass(self):
        d = git_repo({"README.md": "x", "web/index.html": "x"}, commit=True)
        git(d, "branch", "-M", "main")
        with_remote(d)
        (d / "new").write_text("x")
        for tool, checks in (("grep", ("worktree", "pr-flow")), ("awk", ("pr-flow", "user-path")), ("gitleaks", ("secrets",))):
            with self.subTest(tool), tempfile.TemporaryDirectory() as bin_dir:
                stub = Path(bin_dir) / tool
                stub.write_text("#!/bin/sh\necho broken >&2\nexit %d\n" % (0 if tool == "gitleaks" else 2))
                stub.chmod(0o755)
                out = "\n".join(self.output(d, env={"PATH": f"{bin_dir}:{os.environ['PATH']}"})[1])
                for check in checks:
                    self.assertNotIn(f"PASS {check} ", out)
                self.assertIn("FAIL on-default ", out)

    def test_a_subject_in_another_encoding_is_counted_in_every_locale(self):
        d = git_repo({"README.md": "x"}, commit=True)
        for i in range(14):
            git(d, "commit", "-q", "--allow-empty", "-m", f"direct {i}")
        raw = b"tree %s\nparent %s\nauthor t <t@t> 1700000000 +0000\ncommitter t <t@t> 1700000000 +0000\n\ncorre\xe7\xe3o\n" % tuple(
            subprocess.run(["git", "-C", str(d), "rev-parse", r], check=True, capture_output=True).stdout.strip() for r in ("HEAD^{tree}", "HEAD"))
        sha = subprocess.run(["git", "-C", str(d), "hash-object", "-t", "commit", "-w", "--stdin"], input=raw, check=True, capture_output=True).stdout
        git(d, "update-ref", "refs/heads/main", sha.decode().strip())
        with_remote(d)
        for locale in ("C", "C.UTF-8", "en_US.UTF-8"):
            with self.subTest(locale):
                self.assertIn("FAIL pr-flow 16/16 recent commits pushed to main without a PR", self.output(d, env={"LC_ALL": locale})[1])

    @unittest.skipUnless(shutil.which("gitleaks"), "gitleaks not installed")
    def test_a_remote_url_that_gitleaks_cannot_link_does_not_fail_secrets(self):
        d = git_repo({"README.md": "x"}, commit=True)
        git(d, "remote", "add", "origin", "org-1234@github.com:org/repo.git")
        for url in ("org-1234@github.com:org/repo.git", "me@nas.local:repos/a.git"):
            with self.subTest(url):
                git(d, "remote", "set-url", "origin", url)
                self.assertIn("PASS secrets gitleaks: no leaks in history", self.output(d)[1])

    def test_unlisted_files_cannot_hide_an_app(self):
        d = git_repo({"index.html": "x"}, commit=True)
        (d / ".git/index").write_text("garbage")
        self.assertIn("WARN user-path cannot tell if this is an app: could not read git ls-files", self.output(d)[1])

    def test_verify_cannot_write_to_the_report(self):
        d = git_repo({"README.md": "x", "scripts/verify": "#!/bin/bash\necho 'PASS forged'\n"
                      "for fd in {3..63}; do { echo 'PASS forged' >&$fd; } 2>/dev/null; done\nexit 0\n"})
        (d / "scripts/verify").chmod(0o755)
        lines = self.output(d, "--run-verify")[1]
        self.assertIn("PASS verify scripts/verify exit 0", lines)
        self.assertNotIn("forged", "\n".join(lines))

    def test_verify_that_cannot_be_read_is_not_a_pass(self):
        for name in ("mode", "folder"):
            with self.subTest(name):
                d = git_repo({"README.md": "x", "scripts/verify" if name == "mode" else "scripts/verify/a": "#!/bin/bash\n"})
                if name == "mode":
                    (d / "scripts/verify").chmod(0o111)
                self.assertIn("FAIL verify no readable, executable scripts/verify", self.output(d)[1])

    def test_errors_are_printed_whole_after_the_report(self):
        d = with_remote(git_repo({"README.md": "x"}, commit=True))
        git(d, "config", "log.date", "bad" + "\nPASS secrets FORGED" * 2000)
        lines = self.output(d)[1]
        end = lines.index("---")
        self.assertEqual([l for l in lines[end + 2:] if not l.startswith("stderr: ")], [])
        self.assertEqual([l for l in lines[:end] if "FORGED" in l], [])
        self.assertGreaterEqual(lines.count("stderr: PASS secrets FORGED"), 100)

    def test_bom_only_skill_warns_in_a_single_byte_locale(self):
        d = git_repo({"index.html": "x", ".claude/skills/verify-shop/SKILL.md": "\ufeff"}, commit=True)
        lines = self.output(d, env={"LC_ALL": "en_US.ISO8859-1"})[1]
        self.assertTrue(any(l.startswith("WARN user-path ") for l in lines), lines)

    def test_file_names_cannot_forge_a_line_through_stderr(self):
        for name in ("dangling symlink", "unreadable folder"):
            with self.subTest(name):
                d = git_repo({"README.md": "x", "scripts/verify": "#!/bin/sh\n"})
                (d / "scripts/verify").chmod(0o755)
                if name == "dangling symlink":
                    (d / "requirements\nPASS forged .txt").symlink_to("missing")
                git(d, "add", "-A")
                git(d, "commit", "-qm", "init")
                if name == "unreadable folder":
                    (d / "a\nPASS forged ").mkdir(mode=0)
                r = subprocess.run(["/bin/bash", str(SCRIPT), str(d), "--run-verify"], stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, text=True)
                self.assertIn("PASS readme", " ".join(r.stdout.split()))
                self.assertEqual([l for l in r.stdout.splitlines() if l.startswith("PASS forged")], [])

    def test_symlinked_or_blank_verify_skill_still_warns(self):
        skill = ".claude/skills/verify-shop/SKILL.md"
        for blank in (" \n\t\r\n", "\ufeff", "\ufeff\n"):
            line = self.user_path({"index.html": "x", skill: blank})
            self.assertTrue(line.startswith("WARN"), (blank, line))
        d = git_repo({"index.html": "x", "real.md": "x"})
        (d / skill).parent.mkdir(parents=True)
        (d / skill).symlink_to("../../../real.md")
        git(d, "add", "-A")
        git(d, "commit", "-qm", "link")
        self.assertEqual(run(d)[1]["user-path"], "WARN")

    def test_ignored_verify_skill_still_warns(self):
        line = self.user_path({"index.html": "x", ".gitignore": ".claude/\n", ".claude/skills/verify-shop/SKILL.md": "x"})
        self.assertTrue(line.startswith("WARN"), line)

    def test_staged_empty_or_nested_verify_skill_still_warns(self):
        for name, files in {
            "empty": {".claude/skills/verify-shop/SKILL.md": ""},
            "nested": {".claude/skills/verify-shop/old/SKILL.md": "x"},
            "no name": {".claude/skills/verify-/SKILL.md": "x"},
        }.items():
            with self.subTest(name):
                line = self.user_path({"index.html": "x", **files})
                self.assertTrue(line.startswith("WARN"), line)
        d = git_repo({"index.html": "x"}, commit=True)
        skill = d / ".claude/skills/verify-shop/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_text("x")
        git(d, "add", "-A")
        self.assertEqual(run(d)[1]["user-path"], "WARN")
        git(d, "commit", "-qm", "skill")
        self.assertEqual(run(d)[1]["user-path"], "PASS")

    def test_python_files_of_the_audited_repo_never_run(self):
        d = git_repo({"package.json": '{"version": "1.0.0", "bin": "a.js"}',
                      "json.py": "open('ran', 'w').close()\nraise SystemExit\n"}, commit=True)
        lines = run(d)[1]
        self.assertFalse((d / "ran").exists())
        self.assertEqual((lines["user-path"], lines["release-tag"]), ("WARN", "WARN"))

    def test_repo_without_an_app_does_not_warn(self):
        for name, files in {
            "skills kit": {"skills/a/exemplo.html": "x", "tests/fixtures/index.html": "x", "scripts/verify": "x"},
            "docs site": {"docs/index.html": "x"},
            "library": {"package.json": '{"main": "a.js", "scripts": {"test": "x", "build": "x"}}'},
            "python library": {"pyproject.toml": '[project]\nname = "x"\n'},
            "library with a watcher": {"package.json": '{"exports": "./a.js", "scripts": {"dev": "tsup --watch"}}'},
            "generated pages": {"coverage/index.html": "x", "build/index.html": "x", "__tests__/index.html": "x"},
        }.items():
            with self.subTest(name):
                line = self.user_path(files)
                self.assertTrue(line.startswith("PASS"), line)
                self.assertIn("no app signal", line)


if __name__ == "__main__":
    unittest.main()

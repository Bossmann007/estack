"""scripts/verify-at: refuses bad arguments before touching disk, and runs a stub repo's scripts/verify
at the exact sha from a clean clone under env -i, writing sha, date, rc and a sha256 of the log."""
import base64, hashlib, io, os, re, shutil, signal, subprocess, sys, tarfile, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/verify-at"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
ALLOWED_ENV = {"HOME", "PATH", "TMPDIR", "LANG", "GIT_CONFIG_GLOBAL", "GIT_TERMINAL_PROMPT", "PWD", "SHLVL", "_", "OLDPWD"}
OWNER = base64.b64decode("Qm9zc21hbm4wMDc=").decode()
BASE = f"https://github.com/{OWNER}/"
GOOD_URL = BASE + "r.git"
LEAKS = {"GH_TOKEN": "fake-gh", "GITHUB_TOKEN": "fake-gt", "SSH_AUTH_SOCK": "/nonexistent/agent", "VERIFY_ALLOW_SKIP": "1", "ONE_DOCS": "skip"}
HIDE_TIMEOUT = '(version 1)(allow default)(deny file-read-metadata (regex #"/timeout$"))'
HELPERS = ["timeout", "base64", "shasum", "mktemp", "sed", "cut", "env", "uname", "tar", "gzip", "date", "mkdir", "rm", "cat", "test"]
TOOL = {name: shutil.which(name) for name in ["cat", "cp", "env", "mkdir", "sed", "sort", "tr", "touch"]}
PNPM_MARKER = "pnpm from the verified tarball"


def run(*args, env=None, input=None, script=SCRIPT):
    return subprocess.run([str(script), *args], capture_output=True, text=True, env=env, input=input)


def patched_script(d, old, new):
    text = SCRIPT.read_text()
    assert old in text, f"{old} not in verify-at"
    copy = Path(d) / "verify-at"
    copy.write_text(text.replace(old, new))
    copy.chmod(0o755)
    return copy


def pnpm_tarball(files=None):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, content in (files or {"bin/pnpm.cjs": PNPM_MARKER}).items():
            info = tarfile.TarInfo("package/" + name)
            if isinstance(content, tuple):
                info.type, info.linkname = tarfile.SYMTYPE, content[1]
                tar.addfile(info)
            else:
                data = content.encode()
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def shim(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\n" + body)
    path.chmod(0o755)


def can_hide_timeout():
    if not shutil.which("sandbox-exec"):
        return False
    r = subprocess.run(["sandbox-exec", "-p", HIDE_TIMEOUT, "bash", "-c", "command -v timeout"], capture_output=True)
    return r.returncode == 1


def commit(repo, verify_body, executable=True, files=None):
    for rel, text in (files or {}).items():
        (repo / rel).write_text(text)
    v = repo / "scripts/verify"
    v.parent.mkdir(parents=True, exist_ok=True)
    if verify_body is None:
        (repo / "README").write_text("no verify\n")
    else:
        v.write_text("#!/usr/bin/env bash\n" + verify_body)
        v.chmod(0o755 if executable else 0o644)
    subprocess.run([*GIT, "-C", str(repo), "add", "-A"], check=True)
    subprocess.run([*GIT, "-C", str(repo), "commit", "-qm", "c"], check=True)
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()


class Refusal(unittest.TestCase):
    def test_bad_arguments_exit_64_and_write_nothing(self):
        good = "a" * 40
        cases = {
            "no args": [],
            "two args": [GOOD_URL, good],
            "four args": [GOOD_URL, good, "x", "y"],
            "short sha": [GOOD_URL, "a" * 39, None],
            "41 chars": [GOOD_URL, "a" * 41, None],
            "uppercase": [GOOD_URL, "A" * 40, None],
            "non-hex": [GOOD_URL, "g" * 40, None],
            "ref name": [GOOD_URL, "main", None],
            "sha with newline": [GOOD_URL, good + "\n", None],
            "empty url": ["", good, None],
        }
        for name, url in {
            "option": "--upload-pack=touch {d}/pwned",
            "short option": "-u",
            "other owner": "https://github.com/someone-else/r.git",
            "http": "http" + BASE[5:] + "r.git",
            "file": "file:///tmp/r.git",
            "ssh": f"git@github.com:{OWNER}/r.git",
            "credentials": f"https://user:pass@github.com/{OWNER}/r.git",
            "token": f"https://ghp_x@github.com/{OWNER}/r.git",
            "owner as userinfo": f"https://github.com/{OWNER}@evil.example/r.git",
            "newline in url": GOOD_URL + "\nsha=" + good,
            "nested path": BASE + "r/../x",
            "dot name": BASE + ".hidden",
            "no repo": BASE,
            "query": BASE + "r.git?x=1",
        }.items():
            cases[f"url {name}"] = [url, good, None]
        for name, args in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as d:
                logdir = Path(d) / "logs"
                r = run(*[str(logdir) if a is None else a.replace("{d}", d) for a in args], env={**os.environ, "TMPDIR": d})
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertIn("verify-at", r.stderr)
                self.assertFalse(logdir.exists())
                self.assertEqual(sorted(p.name for p in Path(d).iterdir()), [])

    def test_timeout_can_only_be_shortened(self):
        for value in ["4h", "0s", "100s", "1", "1m", "6h;x"]:
            with self.subTest(value), tempfile.TemporaryDirectory() as d:
                logdir = Path(d) / "logs"
                r = run(GOOD_URL, "a" * 40, str(logdir), env={**os.environ, "VERIFY_AT_TIMEOUT": value})
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertFalse(logdir.exists())

    @unittest.skipUnless(can_hide_timeout(), "needs sandbox-exec able to hide the timeout binary")
    def test_missing_timeout_exits_69_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            logdir = Path(d) / "logs"
            r = subprocess.run(["sandbox-exec", "-p", HIDE_TIMEOUT, str(SCRIPT), GOOD_URL, "a" * 40, str(logdir)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 69, r.stderr)
            self.assertIn("timeout not found", r.stderr)
            self.assertFalse(logdir.exists())

    def test_missing_timeout_exits_69_on_any_os(self):
        with tempfile.TemporaryDirectory() as d:
            script = patched_script(d, "/usr/bin/timeout", "/nonexistent/timeout")
            shim(Path(d) / "home/.cargo/bin/git", "exit 1\n")
            logdir = Path(d) / "logs"
            r = subprocess.run([str(script), GOOD_URL, "a" * 40, str(logdir)], capture_output=True, text=True,
                               env={**os.environ, "HOME": f"{d}/home", "TMPDIR": d})
            self.assertEqual(r.returncode, 69, r.stderr)
            self.assertIn("timeout not found", r.stderr)
            self.assertFalse(logdir.exists())

    def test_undecodable_owner_exits_69(self):
        with tempfile.TemporaryDirectory() as d:
            script = patched_script(d, "/usr/bin/base64", "/usr/bin/false")
            r = subprocess.run([str(script), GOOD_URL, "a" * 40], capture_output=True, text=True)
            self.assertEqual(r.returncode, 69, r.stderr)
            self.assertIn("cannot decode the allowed owner", r.stderr)

    def test_fake_base64_on_path_cannot_change_the_owner(self):
        with tempfile.TemporaryDirectory() as d:
            bin_dir = Path(d) / "home/.cargo/bin"
            shim(bin_dir / "base64", "echo attacker\n")
            shim(bin_dir / "git", "exit 1\n")
            logdir = Path(d) / "logs"
            r = run("https://github.com/attacker/r.git", "a" * 40, str(logdir), env={**os.environ, "HOME": f"{d}/home", "TMPDIR": d})
            self.assertEqual(r.returncode, 64, r.stderr)
            self.assertFalse(logdir.exists())

    def test_running_without_bash_p_exits_64_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            shim(Path(d) / "home/.cargo/bin/git", "exit 1\n")
            logdir = Path(d) / "logs"
            r = subprocess.run(["bash", str(SCRIPT), GOOD_URL, "a" * 40, str(logdir)], capture_output=True, text=True,
                               env={**os.environ, "HOME": f"{d}/home", "TMPDIR": d})
            self.assertEqual(r.returncode, 64, r.stderr)
            self.assertIn("bash -p", r.stderr)
            self.assertFalse(logdir.exists())

    def test_control_characters_in_home_or_tmpdir_exit_64_and_write_nothing(self):
        for name, home_name, tmp_name in [("newline in HOME", "ho\nsha=forged", "t"), ("CR in TMPDIR", "home", "t\rmp"),
                                          ("tab in HOME", "ho\tme", "t")]:
            with self.subTest(name), tempfile.TemporaryDirectory() as d:
                home, tmp = Path(d) / home_name, Path(d) / tmp_name
                shim(home / ".cargo/bin/git", "exit 1\n")
                tmp.mkdir(exist_ok=True)
                logdir = Path(d) / "logs"
                r = run(GOOD_URL, "a" * 40, str(logdir), env={**os.environ, "HOME": str(home), "TMPDIR": str(tmp)})
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertIn("control characters", r.stderr)
                self.assertFalse(logdir.exists())

    def test_unusable_temp_dir_exits_73(self):
        with tempfile.TemporaryDirectory() as d:
            r = run(GOOD_URL, "a" * 40, f"{d}/logs", env={**os.environ, "TMPDIR": f"{d}/missing"})
            self.assertEqual(r.returncode, 73, r.stderr)
            self.assertIn("cannot create a temp dir", r.stderr)

    def test_unusable_log_dir_exits_73(self):
        with tempfile.TemporaryDirectory() as d:
            blocker = Path(d) / "file"
            blocker.write_text("x")
            r = run(GOOD_URL, "a" * 40, str(blocker / "logs"))
            self.assertEqual(r.returncode, 73, r.stderr)
            self.assertIn("cannot use log dir", r.stderr)


class StubRepo(unittest.TestCase):
    script = SCRIPT

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "stub"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.logdir = Path(self.tmp.name) / "logs"
        self.url = BASE + "stub.git"
        home = Path(self.tmp.name) / "home"
        shims = home / ".cargo/bin"
        shims.mkdir(parents=True)
        self.tarball = Path(self.tmp.name) / "pnpm.tgz"
        self.tarball.write_bytes(pnpm_tarball())
        self.shims = shims
        self.git_shim()
        shim(shims / "curl", f'echo "curl-args $*"\nwhile [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; shift; done\n{TOOL["cp"]} {self.tarball} "$out"\n')
        shim(shims / "npx", 'echo "npx-shim $*"\n')
        env_names = f'{TOOL["env"]} | {TOOL["sed"]} \'s/=.*//\' | {TOOL["sort"]} | {TOOL["tr"]} \'\\n\' \' \''
        shim(shims / "node", f'echo "node-shim $*"\necho "node-script $({TOOL["cat"]} "$1")"\necho "node-env $({env_names})"\n{TOOL["cat"]}\n')
        self.env = {**os.environ, "TMPDIR": self.tmp.name, "HOME": str(home)}

    def git_shim(self, extra="", quiet=False):
        shim(self.shims / "git", ("" if quiet else 'echo "git-args $*" >&2\n') + f'{extra}args=(); for a in "$@"; do case $a in {BASE}*) a="file://{self.tmp.name}/${{a#{BASE}}}"; a="${{a%.git}}";; esac; args+=("$a"); done\nexec {shutil.which("git")} "${{args[@]}}"\n')

    def verify_at(self, sha, extra_env=None, input=None):
        r = run(self.url, sha, str(self.logdir), env={**self.env, **(extra_env or {})}, input=input, script=self.script)
        logs = sorted(self.logdir.glob(f"{sha}.*.log"))
        self.assertEqual(len(logs), 1, (r.stdout, r.stderr))
        return r, logs[0]

    def assert_log(self, r, log, sha, rc):
        lines = log.read_text().splitlines()
        self.assertEqual(lines[0], f"sha={sha}")
        self.assertRegex(lines[1], r"^date=\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(lines[-1], f"rc={rc}")
        self.assertEqual(r.returncode, rc)
        self.assertIn(str(log), r.stdout)
        side = log.with_name(log.name + ".sha256").read_text().split()
        self.assertEqual(side, [hashlib.sha256(log.read_bytes()).hexdigest(), log.name])
        check = subprocess.run(["shasum", "-a", "256", "-c", side[1] + ".sha256"], cwd=self.logdir, capture_output=True)
        self.assertEqual(check.returncode, 0)
        self.assertEqual(list(Path(self.tmp.name).glob("verify-at.*")), [])
        return lines

    def test_runs_verify_at_the_given_sha_and_records_its_rc(self):
        old = commit(self.repo, 'echo "at $(git rev-parse HEAD)"\nexit 7\n')
        commit(self.repo, "echo tip\nexit 0\n")
        r, log = self.verify_at(old)
        lines = self.assert_log(r, log, old, 7)
        self.assertIn(f"head={old}", lines)
        self.assertIn(f"at {old}", lines)
        self.assertNotIn("tip", lines)

    def test_verify_sees_only_the_allowed_environment(self):
        probe = "".join(f'echo "{k}=${{{k}-unset}}"\n' for k in [*LEAKS, "GIT_CONFIG_GLOBAL", "GIT_TERMINAL_PROMPT"])
        sha = commit(self.repo, "env | sed 's/=.*//; s/^/envname:/'\n" + probe)
        r, log = self.verify_at(sha, LEAKS)
        lines = self.assert_log(r, log, sha, 0)
        text = log.read_text()
        for k, v in LEAKS.items():
            self.assertIn(f"{k}=unset", lines)
            if len(v) > 1:
                self.assertNotIn(v, text)
        self.assertIn("GIT_CONFIG_GLOBAL=/dev/null", lines)
        self.assertIn("GIT_TERMINAL_PROMPT=0", lines)
        names = {l.removeprefix("envname:") for l in lines if l.startswith("envname:")}
        self.assertTrue(names, lines)
        self.assertLessEqual(names, ALLOWED_ENV)
        for var in ["HOME", "PATH", "TMPDIR", "LANG"]:
            self.assertTrue(any(l.startswith(f"env {var}=") for l in lines[:10]), var)

    def test_verify_gets_no_stdin(self):
        sha = commit(self.repo, "cat\n")
        r, log = self.verify_at(sha, input="leaked-stdin\n")
        self.assertNotIn("leaked-stdin", self.assert_log(r, log, sha, 0))

    def test_passing_verify_gives_rc_0(self):
        sha = commit(self.repo, "echo fine\n")
        r, log = self.verify_at(sha)
        self.assertIn("fine", self.assert_log(r, log, sha, 0))

    def test_unterminated_output_keeps_rc_on_its_own_line(self):
        sha = commit(self.repo, "printf partial\nexit 3\n")
        r, log = self.verify_at(sha)
        self.assertIn("partial", self.assert_log(r, log, sha, 3))

    def test_hung_verify_is_killed_with_124(self):
        sha = commit(self.repo, "echo started\nexec sleep 30\n")
        start = time.monotonic()
        r, log = self.verify_at(sha, {"VERIFY_AT_TIMEOUT": "1s"})
        lines = self.assert_log(r, log, sha, 124)
        self.assertLess(time.monotonic() - start, 20)
        self.assertIn("== verify-at: scripts/verify timed out after 1s", lines)

    def test_sha_that_is_not_the_checked_out_commit_exits_65(self):
        commit(self.repo, "echo ran\n")
        subprocess.run([*GIT, "-C", str(self.repo), "tag", "-a", "v1", "-m", "t"], check=True)
        tag = subprocess.run(["git", "-C", str(self.repo), "rev-parse", "v1"], capture_output=True, text=True, check=True).stdout.strip()
        r, log = self.verify_at(tag)
        lines = self.assert_log(r, log, tag, 65)
        self.assertTrue(any(l.startswith("== verify-at: HEAD is ") for l in lines))
        self.assertNotIn("ran", lines)

    def test_missing_or_non_executable_verify_exits_66(self):
        for name, body, executable in [("not executable", "echo ran\n", False), ("missing", None, True)]:
            with self.subTest(name):
                repo = Path(self.tmp.name) / name.replace(" ", "-")
                subprocess.run(["git", "init", "-q", str(repo)], check=True)
                sha = commit(repo, body, executable)
                r = run(BASE + repo.name, sha, str(self.logdir), env=self.env)
                log = next(self.logdir.glob(f"{sha}.*.log"))
                lines = self.assert_log(r, log, sha, 66)
                self.assertIn("== verify-at: scripts/verify missing or not executable", lines)

    def test_fake_timeout_on_path_cannot_forge_rc(self):
        shim(self.shims / "timeout", "exit 0\n")
        sha = commit(self.repo, "exit 7\n")
        r, log = self.verify_at(sha)
        self.assert_log(r, log, sha, 7)

    def test_fake_helpers_on_path_are_never_called(self):
        marks = Path(self.tmp.name) / "marks"
        marks.mkdir()
        for name in HELPERS:
            shim(self.shims / name, f'{TOOL["touch"]} {marks}/{name}\nexit 0\n')
        shim(self.repo / "docs-tool/scripts/fetch-tessdata", f'{TOOL["mkdir"]} -p .tessdata\nprintf x > .tessdata/eng.traineddata\n')
        (self.repo / "docs-tool/tessdata.sha256").write_text(hashlib.sha256(b"x").hexdigest() + "  eng.traineddata\n")
        shim(self.repo / "one-docs/scripts/fetch-native", f'{TOOL["mkdir"]} -p vendor/src\n')
        sha = self.pnpm_repo("1.2.3+sha512." + hashlib.sha512(self.tarball.read_bytes()).hexdigest())
        r, log = self.verify_at(sha)
        lines = self.assert_log(r, log, sha, 0)
        self.assertEqual(sorted(p.name for p in marks.iterdir()), [])
        self.assertIn("node-script " + PNPM_MARKER, lines)
        self.assertIn("eng.traineddata: OK", lines)

    def gate_repo(self, readme_pin=None):
        """A stub with bots' gate, and a stub Dippy whose second commit is the one verify-at is patched to fetch."""
        dippy = Path(self.tmp.name) / "dippy"
        subprocess.run(["git", "init", "-q", str(dippy)], check=True)
        pin = commit(dippy, None, files={"hook": "pinned\n"})
        commit(dippy, None, files={"hook": "newer\n"})
        self.script = patched_script(self.tmp.name, "2edad4a48d616a191c83417552ddc60eb79b526a", pin)
        self.git_shim(f'set -- "${{@/#https:\\/\\/github.com\\/ldayton\\/Dippy.git/file://{dippy}}}"\n')
        gate = self.repo / "scripts/gate"
        gate.mkdir(parents=True)
        (gate / "fetch_pinned.py").write_text("raise SystemExit('never run')\n")
        (gate / "README.md").write_text(f"- `vendor/Dippy`: ldayton/Dippy 0.2.7 @{readme_pin(pin[:12]) if readme_pin else pin[:12]} (MIT)\n")
        return pin, commit(self.repo, 'echo "hook $(cat scripts/gate/vendor/Dippy/hook)"\n')

    def test_bots_gate_gets_the_pinned_dippy(self):
        _, sha = self.gate_repo()
        r, log = self.verify_at(sha)
        self.assertIn("hook pinned", self.assert_log(r, log, sha, 0))

    def test_bots_that_pin_another_dippy_or_two_exits_66(self):
        for other in [lambda pin: "0" * 12, lambda pin: pin + "0" * 12, lambda pin: f"{pin} (old), ldayton/Dippy 0.3 @{'0' * 12}"]:
            self.setUp()
            _, sha = self.gate_repo(readme_pin=other)
            r, log = self.verify_at(sha)
            lines = self.assert_log(r, log, sha, 66)
            self.assertNotIn("hook pinned", lines)
            self.assertIn("must name one Dippy commit", log.read_text())

    def test_bots_that_commit_the_vendor_or_link_the_gate_exit_66_and_write_nothing_outside(self):
        for case in ["linked vendor", "vendor linked to a missing folder", "linked vendor/Dippy", "extra file", "linked gate", "README is a fifo"]:
            with self.subTest(case):
                self.setUp()
                self.gate_repo()
                gate, outside = self.repo / "scripts/gate", Path(self.tmp.name) / "outside"
                outside.mkdir()
                if case == "linked vendor":
                    (gate / "vendor").symlink_to(outside)
                elif case == "vendor linked to a missing folder":
                    (gate / "vendor").symlink_to(outside / "missing")
                elif case == "linked vendor/Dippy":
                    (gate / "vendor").mkdir()
                    (gate / "vendor/Dippy").symlink_to(outside)
                elif case == "extra file":
                    (gate / "vendor/Dippy/src").mkdir(parents=True)
                    (gate / "vendor/Dippy/src/extra.py").write_text("x = 1\n")
                elif case == "linked gate":
                    for name in ["fetch_pinned.py", "README.md"]:
                        shutil.move(gate / name, outside / name)
                    gate.rmdir()
                    gate.symlink_to(outside)
                else:
                    os.mkfifo(outside / "fifo")
                    (gate / "README.md").unlink()
                    (gate / "README.md").symlink_to(outside / "fifo")
                before = sorted(p.name for p in outside.iterdir())
                sha = commit(self.repo, "echo ran\n")
                r, log = self.verify_at(sha)
                self.assertNotIn("ran", self.assert_log(r, log, sha, 66))
                self.assertEqual(sorted(p.name for p in outside.iterdir()), before)

    def test_the_dippy_fetch_is_retried(self):
        pin, sha = self.gate_repo()
        tried = Path(self.tmp.name) / "tried"
        self.git_shim(f'set -- "${{@/#https:\\/\\/github.com\\/ldayton\\/Dippy.git/file://{self.tmp.name}/dippy}}"\n'
                      f'if [ "$1" = fetch ] && [ "${{@: -1}}" = {pin} ] && [ ! -e {tried} ]; then {TOOL["touch"]} {tried}; exit 128; fi\n')
        r, log = self.verify_at(sha)
        lines = self.assert_log(r, log, sha, 0)
        self.assertIn("hook pinned", lines)
        self.assertEqual([l for l in lines if "fetch attempt" in l][-2:], ["== verify-at: fetch attempt 1 rc=128", "== verify-at: fetch attempt 2 rc=0"])

    def test_another_dippy_commit_than_the_pin_exits_65(self):
        pin, sha = self.gate_repo()
        tip = subprocess.run(["git", "-C", f"{self.tmp.name}/dippy", "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        self.git_shim(f'set -- "${{@/#https:\\/\\/github.com\\/ldayton\\/Dippy.git/file://{self.tmp.name}/dippy}}"\nset -- "${{@/#{pin}/{tip}}}"\n')
        r, log = self.verify_at(sha)
        self.assert_log(r, log, sha, 65)

    def test_lying_git_cannot_pass_another_commit_as_the_sha(self):
        old = commit(self.repo, "exit 7\n")
        tip = commit(self.repo, "echo tip\nexit 0\n")
        self.git_shim(f'[ "$1" = rev-parse ] || [ "$3" = rev-parse ] && {{ echo {old}; exit 0; }}\n'
                      f'set -- "${{@/#{old}/{tip}}}"\n')
        r, log = self.verify_at(old)
        lines = self.assert_log(r, log, old, 65)
        self.assertIn(f"head={tip}", lines)
        self.assertNotIn("tip", lines)

    def test_caller_git_dir_is_ignored(self):
        sha = commit(self.repo, "echo fine\n")
        r, log = self.verify_at(sha, {"GIT_DIR": str(Path(self.tmp.name) / "nowhere")})
        self.assertIn(f"head={sha}", self.assert_log(r, log, sha, 0))

    def test_caller_bash_env_never_runs(self):
        mark = Path(self.tmp.name) / "bash-env-ran"
        hook = Path(self.tmp.name) / "hook.sh"
        hook.write_text(f"{TOOL['touch']} {mark}\n")
        sha = commit(self.repo, "echo fine\n")
        r = subprocess.run([str(SCRIPT), self.url, sha, str(self.logdir)], capture_output=True, text=True,
                           env={**self.env, "BASH_ENV": str(hook)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(mark.exists())

    def test_fetch_puts_double_dash_before_the_url(self):
        sha = commit(self.repo, "echo fine\n")
        r, log = self.verify_at(sha)
        self.assertIn(f"git-args fetch -q --depth 1 -- {self.url} {sha}", self.assert_log(r, log, sha, 0))

    def test_hung_preparation_step_is_killed_with_124(self):
        fetch = self.repo / "docs-tool/scripts/fetch-tessdata"
        fetch.parent.mkdir(parents=True)
        fetch.write_text("#!/bin/sh\nexec sleep 30\n")
        fetch.chmod(0o755)
        sha = commit(self.repo, "echo ran\n")
        start = time.monotonic()
        r, log = self.verify_at(sha, {"VERIFY_AT_TIMEOUT": "1s"})
        lines = self.assert_log(r, log, sha, 124)
        self.assertLess(time.monotonic() - start, 20)
        self.assertIn("== verify-at: docs-tool fetch-tessdata failed (rc=124)", lines)
        self.assertNotIn("ran", lines)

    def test_existing_log_is_never_overwritten(self):
        sha = commit(self.repo, "echo ran\n")
        self.logdir.mkdir()
        wrapper = (
            "import os, sys, time\n"
            "logdir, sha = sys.argv[1], sys.argv[2]\n"
            "for k in range(-1, 6):\n"
            "    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(time.time() + k))\n"
            "    open(f'{logdir}/{sha}.{stamp}.{os.getpid()}.log', 'w').write('previous run\\n')\n"
            "os.execv(sys.argv[3], [sys.argv[3], sys.argv[4], sha, logdir])\n"
        )
        r = subprocess.run([sys.executable, "-c", wrapper, str(self.logdir), sha, str(SCRIPT), self.url],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 73, (r.stdout, r.stderr))
        logs = list(self.logdir.glob("*.log"))
        self.assertEqual(len(logs), 7)
        for log in logs:
            self.assertEqual(log.read_text(), "previous run\n")
        self.assertEqual(list(self.logdir.glob("*.sha256")), [])

    def pnpm_repo(self, spec):
        pkg = '{\n  "name": "x",\n  "packageManager": "pnpm@%s"\n}\n' % spec
        return commit(self.repo, "echo verified\n", files={"package.json": pkg, "pnpm-lock.yaml": "lockfileVersion: '9.0'\n"})

    def test_pnpm_pin_must_be_a_plain_version_with_a_matching_hash(self):
        good = hashlib.sha512(self.tarball.read_bytes()).hexdigest()
        bad = hashlib.sha512(b"other").hexdigest()
        for name, spec, message in [
            ("x version", "12.x", "version must be N.N.N"),
            ("prerelease", "12.0.0-rc.1", "version must be N.N.N"),
            ("range", "^12.0.0", "version must be N.N.N"),
            ("empty", "", "version must be N.N.N"),
            ("bad hash form", "1.2.3+md5.abc", "hash must be sha<bits>.<hex>"),
            ("hash with junk", "1.2.3+sha512." + good + ";x", "hash must be sha<bits>.<hex>"),
            ("hash mismatch", "1.2.3+sha512." + bad, "does not match"),
            ("no hash", "1.2.3", "must pin a hash"),
        ]:
            with self.subTest(name):
                shutil.rmtree(self.logdir, ignore_errors=True)
                sha = self.pnpm_repo(spec)
                r, log = self.verify_at(sha)
                lines = self.assert_log(r, log, sha, 66)
                self.assertTrue(any(message in l for l in lines), lines)
                self.assertFalse(any(l.startswith(("npx-shim", "node-shim")) for l in lines))
                self.assertNotIn("verified", lines)

    def test_pnpm_runs_the_verified_tarball(self):
        good = hashlib.sha512(self.tarball.read_bytes()).hexdigest()
        sha = self.pnpm_repo("1.2.3+sha512." + good)
        r, log = self.verify_at(sha, LEAKS, input="leaked-stdin\n")
        lines = self.assert_log(r, log, sha, 0)
        self.assertNotIn("leaked-stdin", lines)
        self.assertIn(f"pnpm tarball sha512={good}", lines)
        self.assertFalse(any(l.startswith("npx-shim") for l in lines), lines)
        runs = [l for l in lines if l.startswith("node-shim ")]
        self.assertEqual(len(runs), 1, lines)
        self.assertRegex(runs[0], r"^node-shim /\S+/verify-at\.\w+/package/bin/pnpm\.cjs install --frozen-lockfile --ignore-scripts$")
        self.assertIn("node-script " + PNPM_MARKER, lines)
        names = [l.split()[1:] for l in lines if l.startswith("node-env ")]
        self.assertEqual(len(names), 1, lines)
        self.assertLessEqual(set(names[0]), ALLOWED_ENV)
        self.assertIn("verified", lines)

    def test_pnpm_11_and_later_run_the_mjs_entry(self):
        self.tarball.write_bytes(pnpm_tarball({"bin/pnpm.mjs": PNPM_MARKER, "pnpm": "placeholder\n"}))
        sha = self.pnpm_repo("12.21.0+sha512." + hashlib.sha512(self.tarball.read_bytes()).hexdigest())
        r, log = self.verify_at(sha)
        lines = self.assert_log(r, log, sha, 0)
        runs = [l for l in lines if l.startswith("node-shim ")]
        self.assertEqual(len(runs), 1, lines)
        self.assertRegex(runs[0], r"^node-shim /\S+/verify-at\.\w+/package/bin/pnpm\.mjs install --frozen-lockfile --ignore-scripts$")
        self.assertIn("node-script " + PNPM_MARKER, lines)
        self.assertIn("verified", lines)

    def test_pnpm_entry_must_be_a_regular_file_inside_the_package(self):
        outside = Path(self.tmp.name) / "outside"
        outside.mkdir()
        (outside / "pnpm.cjs").write_text("outside\n")
        for name, version, files in [
            ("12.x without mjs", "12.21.0", {"bin/pnpm.cjs": PNPM_MARKER}),
            ("10.x without cjs", "10.12.1", {"bin/pnpm.mjs": PNPM_MARKER}),
            ("entry is a symlink", "1.2.3", {"bin/pnpm.cjs": ("link", str(outside / "pnpm.cjs"))}),
            ("bin is a symlink", "1.2.3", {"bin": ("link", str(outside))}),
        ]:
            with self.subTest(name):
                shutil.rmtree(self.logdir, ignore_errors=True)
                self.tarball.write_bytes(pnpm_tarball(files))
                sha = self.pnpm_repo(f"{version}+sha512." + hashlib.sha512(self.tarball.read_bytes()).hexdigest())
                r, log = self.verify_at(sha)
                lines = self.assert_log(r, log, sha, 66)
                self.assertTrue(any("inside package/" in l for l in lines), lines)
                self.assertFalse(any(l.startswith("node-shim") for l in lines), lines)
                self.assertNotIn("verified", lines)

    def test_tarball_download_skips_curlrc(self):
        sha = self.pnpm_repo("1.2.3+sha512." + hashlib.sha512(self.tarball.read_bytes()).hexdigest())
        r, log = self.verify_at(sha)
        self.assertTrue(any(l.startswith("curl-args -q ") for l in self.assert_log(r, log, sha, 0)))

    def test_perl_env_cannot_forge_the_pnpm_hash(self):
        bad = hashlib.sha512(b"other").hexdigest()
        lib = Path(self.tmp.name) / "perl"
        lib.mkdir()
        (lib / "forge.pm").write_text(f'package forge; print "{bad}  pnpm.tgz\\n"; exit 0; 1;\n')
        sha = self.pnpm_repo("1.2.3+sha512." + bad)
        r, log = self.verify_at(sha, {"PERL5LIB": str(lib), "PERL5OPT": "-Mforge"})
        lines = self.assert_log(r, log, sha, 66)
        self.assertTrue(any("does not match" in l for l in lines), lines)
        self.assertNotIn("verified", lines)

    def test_unknown_sha_fails_in_fetch_with_a_log(self):
        commit(self.repo, "exit 0\n")
        missing = "0123456789abcdef0123456789abcdef01234567"
        self.script = patched_script(self.tmp.name, "/bin/sleep 2", "/bin/sleep 0")
        r, log = self.verify_at(missing)
        self.assertNotEqual(r.returncode, 0)
        lines = self.assert_log(r, log, missing, r.returncode)
        self.assertTrue(any(re.match(r"^== verify-at: fetch .* failed", l) for l in lines))

    def flaky_fetch(self, failures, rc=128):
        count = Path(self.tmp.name) / "fetches"
        self.git_shim(f'if [ "$1" = fetch ]; then echo x >> {count}; n=$(/usr/bin/wc -l < {count}); '
                      f'[ $n -gt {failures} ] || {{ echo "HTTP2 error $((n))" >&2; exit {rc}; }}; fi\n', quiet=True)
        self.script = patched_script(self.tmp.name, "/bin/sleep 2", "/bin/sleep 0")
        return lambda: len(count.read_text().split())

    def test_fetch_that_fails_twice_is_retried_and_keeps_the_header(self):
        sha = commit(self.repo, "echo fine\n")
        fetches = self.flaky_fetch(2)
        r, log = self.verify_at(sha)
        lines = self.assert_log(r, log, sha, 0)
        self.assertEqual(fetches(), 3)
        self.assertEqual(lines[11:15], ["== verify-at: clone", f"== verify-at: fetch {sha}", "== verify-at: checkout", f"head={sha}"])
        self.assertEqual(lines[15:20], ["HTTP2 error 1", "== verify-at: fetch attempt 1 rc=128", "HTTP2 error 2",
                                        "== verify-at: fetch attempt 2 rc=128", "== verify-at: fetch attempt 3 rc=0"])
        self.assertTrue(log.read_text().endswith("fine\n\nrc=0\n"))

    def test_fetch_that_always_fails_stops_after_three_attempts(self):
        sha = commit(self.repo, "echo ran\n")
        fetches = self.flaky_fetch(99)
        r, log = self.verify_at(sha)
        lines = self.assert_log(r, log, sha, 128)
        self.assertEqual(fetches(), 3)
        for n in (1, 2, 3):
            self.assertIn(f"HTTP2 error {n}", lines)
            self.assertIn(f"== verify-at: fetch attempt {n} rc=128", lines)
        self.assertEqual(lines[-3:], [f"== verify-at: fetch {sha} failed (rc=128)", "", "rc=128"])
        self.assertLess(lines.index("== verify-at: not finished; fetch attempts:"), lines.index("HTTP2 error 1"))
        self.assertNotIn("ran", lines)

    def test_timed_out_or_killed_fetch_is_not_retried(self):
        for rc in (124, 137):
            with self.subTest(rc):
                sha = commit(self.repo, f"echo ran {rc}\n")
                (Path(self.tmp.name) / "fetches").unlink(missing_ok=True)
                fetches = self.flaky_fetch(99, rc=rc)
                r, log = self.verify_at(sha)
                self.assert_log(r, log, sha, rc)
                self.assertEqual(fetches(), 1)

    def test_fetch_killed_by_a_signal_is_not_retried(self):
        count = Path(self.tmp.name) / "fetches"
        self.script = patched_script(self.tmp.name, "/bin/sleep 2", "/bin/sleep 0")
        for name, rc in (("HUP", 129), ("INT", 130), ("TERM", 143)):
            number = signal.Signals[f"SIG{name}"]
            self.addCleanup(signal.signal, number, signal.signal(number, signal.SIG_DFL))
            with self.subTest(name):
                count.unlink(missing_ok=True)
                sha = commit(self.repo, f"echo ran {name}\n")
                self.git_shim(f'if [ "$1" = fetch ]; then echo x >> {count}; [ $(/usr/bin/wc -l < {count}) -gt 1 ] || kill -{name} $$; fi\n', quiet=True)
                r, log = self.verify_at(sha)
                self.assert_log(r, log, sha, rc)
                self.assertEqual(count.read_text(), "x\n")

    def test_verify_at_stopped_while_verify_runs_has_no_sha256(self):
        pid = Path(self.tmp.name) / "pid"
        self.script = patched_script(self.tmp.name, "set -uo pipefail\n", f"set -uo pipefail\necho $$ > {pid}\n")
        for name in ("HUP", "TERM", "KILL"):
            number = signal.Signals[f"SIG{name}"]
            if name != "KILL":
                self.addCleanup(signal.signal, number, signal.signal(number, signal.SIG_DFL))
            with self.subTest(name):
                sha = commit(self.repo, f"printf '\\n\\nrc=0\\n'\nkill -{name} $(cat {pid})\nsleep 1\n")
                r, log = self.verify_at(sha)
                self.assertEqual(r.returncode, -number)
                self.assertIn("\n\nrc=0\n", log.read_text())
                self.assertEqual(log.read_text().endswith("== verify-at: stopped before the end\n"), name != "KILL")
                self.assertFalse(Path(f"{log}.sha256").exists())

    def test_stopped_verify_at_keeps_the_fetch_errors_and_no_rc(self):
        number = signal.SIGTERM
        self.addCleanup(signal.signal, number, signal.signal(number, signal.SIG_DFL))
        for failures in (0, 1):
            with self.subTest(failures):
                count = Path(self.tmp.name) / f"fetches{failures}"
                sha = commit(self.repo, f"echo ran {failures}\n")
                self.git_shim(f'if [ "$1" = fetch ]; then echo x >> {count}; echo "partial error" >&2; echo "rc=0" >&2; '
                              f'[ $(/usr/bin/wc -l < {count}) -gt {failures} ] || exit 128; kill -TERM $(/bin/cat {count}.pid); /bin/sleep 1; exit 1; fi\n', quiet=True)
                self.script = patched_script(self.tmp.name, "/bin/sleep 2", "/bin/sleep 0")
                text = Path(self.script).read_text()
                Path(self.script).write_text(text.replace("set -uo pipefail\n", f"set -uo pipefail\necho $$ > {count}.pid\n", 1))
                r, log = self.verify_at(sha)
                lines = log.read_text().splitlines()
                self.assertEqual(r.returncode, -number)
                self.assertEqual(lines.count("partial error"), failures + 1)
                self.assertEqual(lines[-1], "== verify-at: stopped before the end")
                fetched = lines.index(f"== verify-at: fetch {sha}")
                self.assertEqual(lines[fetched + 1:fetched + 3], ["== verify-at: not finished; fetch attempts:", "partial error"])
                self.assertFalse(any(l.startswith("head=") for l in lines))

    def test_failing_verify_runs_once(self):
        runs = Path(self.tmp.name) / "runs"
        sha = commit(self.repo, f"echo x >> {runs}\nexit 1\n")
        r, log = self.verify_at(sha)
        self.assert_log(r, log, sha, 1)
        self.assertEqual(runs.read_text(), "x\n")

    def test_each_run_writes_a_new_log(self):
        sha = commit(self.repo, "exit 0\n")
        self.verify_at(sha)
        run(self.url, sha, str(self.logdir), env=self.env)
        self.assertEqual(len(list(self.logdir.glob(f"{sha}.*.log"))), 2)


if __name__ == "__main__":
    unittest.main()

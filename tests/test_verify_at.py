"""scripts/verify-at: refuses bad arguments before touching disk, and runs a stub repo's scripts/verify
at the exact sha from a clean clone under env -i, writing sha, date, rc and a sha256 of the log."""
import hashlib, os, re, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/verify-at"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
ALLOWED_ENV = {"HOME", "PATH", "TMPDIR", "LANG", "PWD", "SHLVL", "_", "OLDPWD"}
HIDE_TIMEOUT = '(version 1)(allow default)(deny file-read-metadata (regex #"/timeout$"))'


def run(*args, env=None, input=None):
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env, input=input)


def can_hide_timeout():
    if not shutil.which("sandbox-exec"):
        return False
    r = subprocess.run(["sandbox-exec", "-p", HIDE_TIMEOUT, "bash", "-c", "command -v timeout"], capture_output=True)
    return r.returncode == 1


def commit(repo, verify_body, executable=True):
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
            "two args": ["https://example.invalid/r.git", good],
            "four args": ["https://example.invalid/r.git", good, "x", "y"],
            "short sha": ["https://example.invalid/r.git", "a" * 39, None],
            "41 chars": ["https://example.invalid/r.git", "a" * 41, None],
            "uppercase": ["https://example.invalid/r.git", "A" * 40, None],
            "non-hex": ["https://example.invalid/r.git", "g" * 40, None],
            "ref name": ["https://example.invalid/r.git", "main", None],
            "sha with newline": ["https://example.invalid/r.git", good + "\n", None],
            "empty url": ["", good, None],
        }
        for name, args in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as d:
                logdir = Path(d) / "logs"
                r = run(*[str(logdir) if a is None else a for a in args])
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertIn("verify-at", r.stderr)
                self.assertFalse(logdir.exists())

    def test_timeout_can_only_be_shortened(self):
        for value in ["4h", "0s", "100s", "1", "1m", "3h;x"]:
            with self.subTest(value), tempfile.TemporaryDirectory() as d:
                logdir = Path(d) / "logs"
                r = run("https://example.invalid/r.git", "a" * 40, str(logdir), env={**os.environ, "VERIFY_AT_TIMEOUT": value})
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertFalse(logdir.exists())

    @unittest.skipUnless(can_hide_timeout(), "needs sandbox-exec able to hide the timeout binary")
    def test_missing_timeout_exits_69_and_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            logdir = Path(d) / "logs"
            r = subprocess.run(["sandbox-exec", "-p", HIDE_TIMEOUT, "bash", str(SCRIPT), "https://example.invalid/r.git", "a" * 40, str(logdir)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 69, r.stderr)
            self.assertIn("timeout not found", r.stderr)
            self.assertFalse(logdir.exists())

    def test_unusable_log_dir_exits_73(self):
        with tempfile.TemporaryDirectory() as d:
            blocker = Path(d) / "file"
            blocker.write_text("x")
            r = run("https://example.invalid/r.git", "a" * 40, str(blocker / "logs"))
            self.assertEqual(r.returncode, 73, r.stderr)
            self.assertIn("cannot use log dir", r.stderr)


class StubRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "stub"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.logdir = Path(self.tmp.name) / "logs"
        self.url = self.repo.as_uri()
        self.env = {**os.environ, "TMPDIR": self.tmp.name}

    def verify_at(self, sha, extra_env=None, input=None):
        r = run(self.url, sha, str(self.logdir), env={**self.env, **(extra_env or {})}, input=input)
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
        sha = commit(self.repo, "env | sed 's/=.*//; s/^/envname:/'\necho \"skip=${VERIFY_ALLOW_SKIP-unset} one_docs=${ONE_DOCS-unset}\"\n")
        r, log = self.verify_at(sha, {"VERIFY_ALLOW_SKIP": "1", "ONE_DOCS": "skip"})
        lines = self.assert_log(r, log, sha, 0)
        self.assertIn("skip=unset one_docs=unset", lines)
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
                r = run(repo.as_uri(), sha, str(self.logdir), env=self.env)
                log = next(self.logdir.glob(f"{sha}.*.log"))
                lines = self.assert_log(r, log, sha, 66)
                self.assertIn("== verify-at: scripts/verify missing or not executable", lines)

    def test_existing_log_is_never_overwritten(self):
        sha = commit(self.repo, "echo ran\n")
        self.logdir.mkdir()
        wrapper = (
            "import os, sys, time\n"
            "logdir, sha = sys.argv[1], sys.argv[2]\n"
            "for k in range(-1, 6):\n"
            "    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(time.time() + k))\n"
            "    open(f'{logdir}/{sha}.{stamp}.{os.getpid()}.log', 'w').write('previous run\\n')\n"
            "os.execv(sys.argv[3], ['bash', sys.argv[4], sys.argv[5], sha, logdir])\n"
        )
        r = subprocess.run([sys.executable, "-c", wrapper, str(self.logdir), sha, shutil.which("bash"), str(SCRIPT), self.url],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 73, (r.stdout, r.stderr))
        logs = list(self.logdir.glob("*.log"))
        self.assertEqual(len(logs), 7)
        for log in logs:
            self.assertEqual(log.read_text(), "previous run\n")
        self.assertEqual(list(self.logdir.glob("*.sha256")), [])

    def test_unknown_sha_fails_in_fetch_with_a_log(self):
        commit(self.repo, "exit 0\n")
        missing = "0123456789abcdef0123456789abcdef01234567"
        r, log = self.verify_at(missing)
        self.assertNotEqual(r.returncode, 0)
        lines = self.assert_log(r, log, missing, r.returncode)
        self.assertTrue(any(re.match(r"^== verify-at: fetch .* failed", l) for l in lines))

    def test_each_run_writes_a_new_log(self):
        sha = commit(self.repo, "exit 0\n")
        self.verify_at(sha)
        run(self.url, sha, str(self.logdir), env=self.env)
        self.assertEqual(len(list(self.logdir.glob(f"{sha}.*.log"))), 2)


if __name__ == "__main__":
    unittest.main()

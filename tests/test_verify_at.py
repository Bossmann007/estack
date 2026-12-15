"""scripts/verify-at: refuses bad arguments before touching disk, and runs a stub repo's scripts/verify
at the exact sha from a clean clone, writing sha, date, rc and a sha256 of the log."""
import hashlib, os, re, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/verify-at"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]


def run(*args, env=None):
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=env)


def commit(repo, verify_body):
    v = repo / "scripts/verify"
    v.parent.mkdir(parents=True, exist_ok=True)
    v.write_text("#!/usr/bin/env bash\n" + verify_body)
    v.chmod(0o755)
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


class StubRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "stub"
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        self.logdir = Path(self.tmp.name) / "logs"
        self.url = self.repo.as_uri()

    def verify_at(self, sha):
        env = {**os.environ, "ONE_DOCS": "skip", "TMPDIR": self.tmp.name}
        r = run(self.url, sha, str(self.logdir), env=env)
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
        old = commit(self.repo, 'echo "at $(git rev-parse HEAD)"\necho "one_docs=${ONE_DOCS-unset}"\nexit 7\n')
        commit(self.repo, "echo tip\nexit 0\n")
        r, log = self.verify_at(old)
        lines = self.assert_log(r, log, old, 7)
        self.assertIn(f"head={old}", lines)
        self.assertIn(f"at {old}", lines)
        self.assertIn("one_docs=unset", lines)
        self.assertNotIn("tip", lines)

    def test_passing_verify_gives_rc_0(self):
        sha = commit(self.repo, "echo fine\n")
        r, log = self.verify_at(sha)
        self.assertIn("fine", self.assert_log(r, log, sha, 0))

    def test_unterminated_output_keeps_rc_on_its_own_line(self):
        sha = commit(self.repo, "printf partial\nexit 3\n")
        r, log = self.verify_at(sha)
        self.assertIn("partial", self.assert_log(r, log, sha, 3))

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
        run(self.url, sha, str(self.logdir), env={**os.environ, "TMPDIR": self.tmp.name})
        self.assertEqual(len(list(self.logdir.glob(f"{sha}.*.log"))), 2)


if __name__ == "__main__":
    unittest.main()

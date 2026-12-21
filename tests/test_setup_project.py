import os, re, subprocess, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills/setup-project/SKILL.md"
UNITTEST = "python3 -m unittest discover -s tests"


def template():
    return re.search(r"```bash\n(.*?)```", SKILL.read_text(), re.S).group(1).replace("\n   ", "\n").removeprefix("   ")


class T(unittest.TestCase):
    def verify(self, test_command, count, check="true", tests=None):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            (repo / "scripts").mkdir()
            (repo / "tests").mkdir()
            for name, text in (tests or {}).items():
                (repo / "tests" / name).write_text(text)
            script = repo / "scripts/verify"
            script.write_text(template().replace("LINT_TYPECHECK_BUILD", check).replace("TEST_COMMAND", test_command)
                              .replace("TEST_COUNT", count))
            script.chmod(0o755)
            r = subprocess.run([str(script)], cwd="/", capture_output=True, text=True, env=os.environ)
            return r.returncode, r.stdout + r.stderr

    def test_green_suite_passes_and_shows_the_count(self):
        body = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n"
        code, out = self.verify(UNITTEST, "^Ran [1-9]", tests={"test_a.py": body})
        self.assertEqual(code, 0, out)
        self.assertIn("Ran 1 test", out)

    def test_failing_test_or_check_fails(self):
        body = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): self.fail('boom')\n"
        code, out = self.verify(UNITTEST, "^Ran [1-9]", tests={"test_a.py": body})
        self.assertNotEqual(code, 0)
        self.assertIn("boom", out)
        self.assertNotEqual(self.verify("echo tests 3", "tests [1-9]", check="false")[0], 0)

    def test_runner_that_exits_0_with_no_test_fails(self):
        code, out = self.verify("echo 'ℹ tests 0'", "tests [1-9]")
        self.assertEqual(code, 1)
        self.assertIn("verify: no test ran", out)
        self.assertEqual(self.verify("echo 'ℹ tests 12'", "tests [1-9]")[0], 0)


if __name__ == "__main__":
    unittest.main()

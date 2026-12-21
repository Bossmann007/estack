import os, re, subprocess, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills/setup-project/SKILL.md"
UNITTEST = "python3 -m unittest discover -v -s tests"


def pattern(runner):
    return re.search(rf"`([^`]+)` for `{re.escape(runner)}`", SKILL.read_text()).group(1)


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
        code, out = self.verify(UNITTEST, pattern("unittest -v"), tests={"test_a.py": body})
        self.assertEqual(code, 0, out)
        self.assertIn("Ran 1 test", out)

    def test_failing_test_or_check_fails(self):
        body = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self): self.fail('boom')\n"
        code, out = self.verify(UNITTEST, pattern("unittest -v"), tests={"test_a.py": body})
        self.assertNotEqual(code, 0)
        self.assertIn("boom", out)
        self.assertNotEqual(self.verify("echo pass 3", "pass [1-9]", check="false")[0], 0)

    def test_no_test_or_only_skipped_tests_fails(self):
        skipped = "import unittest\nclass T(unittest.TestCase):\n    @unittest.skip('x')\n    def test_a(self): pass\n"
        node = pattern("node --test")
        for name, args in {
            "node none": ("printf 'ℹ tests 0\\nℹ pass 0\\n'", node),
            "node skipped": ("printf 'ℹ tests 1\\nℹ pass 0\\nℹ skipped 1\\n'", node),
            "node skipped with a matching title": ("printf '﹣ parser pass 2 # SKIP\\nℹ pass 0\\n'", node),
            "unittest skipped": (UNITTEST, pattern("unittest -v"), "true", {"test_a.py": skipped}),
        }.items():
            with self.subTest(name):
                code, out = self.verify(*args)
                self.assertEqual(code, 1, out)
                self.assertIn("verify: no test passed", out)
        self.assertEqual(self.verify("printf 'ℹ tests 12\\nℹ pass 12\\n'", node)[0], 0)


if __name__ == "__main__":
    unittest.main()

import os, re, shutil, subprocess, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "skills/setup-project/SKILL.md"
UNITTEST = "python3 -m unittest discover -v -s tests"
CHECKS = ("LINT_COMMAND", "TYPECHECK_COMMAND", "BUILD_COMMAND")
NODE_GLOB = "node --test 'test/**/*.test.js'"
NODE_MAJOR = int(subprocess.run(["node", "-p", "process.versions.node.split('.')[0]"], capture_output=True, text=True)
                 .stdout.strip() or 0) if shutil.which("node") else 0


def pattern(runner):
    return re.search(rf"`([^`]+)` for `{re.escape(runner)}`", SKILL.read_text()).group(1)


def template():
    return re.search(r"```bash\n(.*?)```", SKILL.read_text(), re.S).group(1).replace("\n   ", "\n").removeprefix("   ")


def suite_test(body, decorator=""):
    return f"import unittest\nclass T(unittest.TestCase):\n    {decorator}\n    def test_a(self): {body}\n"


class T(unittest.TestCase):
    def verify(self, *suites, checks=("true", "true", "true"), files=None, env=None):
        text = template()
        for name, command in zip(CHECKS, checks):
            self.assertIn(f"\n{name}\n", text)
            text = text.replace(name, command)
        block = text[text.index("out=$("):]
        text = text.replace(block, "".join(
            block.replace("TEST_COMMAND", command).replace("TEST_COUNT", count) for command, count in suites))
        with tempfile.TemporaryDirectory() as d:
            script = Path(d) / "scripts/verify"
            for name, content in {"scripts/verify": text, "tests/.keep": "", **(files or {})}.items():
                (Path(d) / name).parent.mkdir(parents=True, exist_ok=True)
                (Path(d) / name).write_text(content)
            script.chmod(0o755)
            r = subprocess.run([str(script)], cwd="/", capture_output=True, text=True, errors="replace",
                               env={**os.environ, **(env or {})})
            return r.returncode, r.stdout + r.stderr

    def test_green_suite_passes_and_shows_the_count(self):
        code, out = self.verify((UNITTEST, pattern("unittest -v")), files={"tests/test_a.py": suite_test("pass")})
        self.assertEqual(code, 0, out)
        self.assertIn("Ran 1 test", out)

    def test_one_passing_and_one_failing_test_is_red(self):
        body = suite_test("pass") + "    def test_b(self): self.fail('boom')\n"
        code, out = self.verify((UNITTEST, pattern("unittest -v")), files={"tests/test_a.py": body})
        self.assertRegex(out, r"(?m)\.\.\. ok$")
        self.assertNotEqual(code, 0, out)

    def test_forced_color_does_not_turn_a_good_suite_red(self):
        for runner, line in {
            "unittest -v": r"test_a ... \033[32mok\033[0m",
            "node --test": r"\033[34m# pass 1\033[39m",
            "unittest -v, bytes that are not UTF-8": r"\377\ntest_a ... \033[1;32mok\033[0m",
        }.items():
            with self.subTest(runner):
                code, out = self.verify((f"printf '{line}\\n'", pattern(runner.split(",")[0])))
                self.assertEqual(code, 0, out)

    def test_suite_that_checks_plain_output_is_green_when_the_caller_forces_color(self):
        child = "import os; print('red' if {'FORCE_COLOR', 'CLICOLOR_FORCE', 'PYTHON_COLORS'} & set(os.environ) else 'plain')"
        body = ("import subprocess, sys; "
                f"self.assertEqual(subprocess.check_output([sys.executable, '-c', {child!r}], text=True), 'plain\\n')")
        for name in ("FORCE_COLOR", "CLICOLOR_FORCE", "PYTHON_COLORS"):
            with self.subTest(name):
                code, out = self.verify((UNITTEST, pattern("unittest -v")), files={"tests/test_a.py": suite_test(body)},
                                        env={name: "1"})
                self.assertEqual(code, 0, out)

    def test_real_runner_with_forced_color_is_green(self):
        for command, runner, files in (
            (UNITTEST, "unittest -v", {"tests/test_a.py": suite_test("pass")}),
            (NODE_GLOB, "node --test", {"test/a.test.js": "require('node:test').test('a', () => {})\n"}),
        ):
            with self.subTest(runner):
                if runner == "node --test" and NODE_MAJOR < 21:
                    self.skipTest("needs node 21+ for test file patterns")
                probe = f"FORCE_COLOR=1 PYTHON_COLORS=1 {command} > raw 2>&1; rc=$?; cat raw; grep -q $'\\033' raw && echo COLORED; exit $rc"
                code, out = self.verify((probe, pattern(runner)), files=files)
                if "COLORED" not in out:
                    self.skipTest(f"this {runner} prints no color even when forced")
                self.assertEqual(code, 0, out)

    def test_long_output_after_the_count_stays_green(self):
        code, out = self.verify(("echo '# pass 3'; seq 1 200000", pattern("node --test")))
        self.assertEqual(code, 0, out[-300:])

    def test_any_red_check_fails_even_when_later_ones_pass(self):
        green = ("echo '# pass 3'", pattern("node --test"))
        self.assertEqual(self.verify(green)[0], 0)
        for i, name in enumerate(CHECKS):
            with self.subTest(name):
                checks = ["true"] * 3
                checks[i] = "false"
                self.assertNotEqual(self.verify(green, checks=checks)[0], 0)

    def test_red_or_empty_first_suite_fails_when_the_second_is_green(self):
        green = ("echo '# pass 3'", pattern("node --test"))
        first = (UNITTEST, pattern("unittest -v"))
        self.assertEqual(self.verify(first, green, files={"tests/test_a.py": suite_test("pass")})[0], 0)
        code, out = self.verify(first, green, files={"tests/test_a.py": suite_test("self.fail('boom')")})
        self.assertNotEqual(code, 0)
        self.assertIn("boom", out)
        skipped = {"tests/test_a.py": suite_test("pass", "@unittest.skip('x')")}
        for suites in ((first, green), (green, first)):
            code, out = self.verify(*suites, files=skipped)
            self.assertEqual(code, 1, out)
            self.assertIn("verify: no test passed", out)

    def test_text_forbids_joining_and_proves_a_red_lint(self):
        text = SKILL.read_text()
        self.assertIn("One command per line, never joined with `&&` or `;`", text)
        self.assertIn("each test suite gets its own block, from `out=` to `grep`", text)
        self.assertRegex(text, r"Prove both ways: .*lint error.*exits non-zero")
        self.assertIn("then with all tests of each suite in turn marked as skipped (never filtered out of the run or the "
                      "output), it exits non-zero", text)

    def test_asks_before_running_a_repo_that_is_not_the_users(self):
        item = next(line for line in SKILL.read_text().splitlines() if line.startswith("1. Take the repo's real lint"))
        ask = "When the repo is not the user's own, or you cannot tell, ask before the first command that runs its code"
        self.assertIn(ask, item)
        self.assertLess(item.index(ask), item.index("Run each one"))
        self.assertIn("If the answer is no, run none of them, skip item 3 and report each check as not run.", item)
        self.assertIn("| not run (user said no)", SKILL.read_text())

    def test_declined_guard_keeps_the_file_and_is_reported(self):
        text = SKILL.read_text()
        self.assertIn('If the user declines it, keep the file as it is and report "exists, no guard"', text)
        report = next(line for line in text.splitlines() if line.startswith("- scripts/verify: "))
        self.assertIn("| exists, no guard", report)

    @unittest.skipIf(NODE_MAJOR < 21, "needs node 21+ for test file patterns")
    def test_real_node_output(self):
        self.assertIn(f"`{NODE_GLOB}`", SKILL.read_text())
        node = (NODE_GLOB, pattern("node --test"))
        skipped = {"test/a.test.js": "require('node:test').test.skip('pass 2 args to parser', () => {})\n"}
        for name, files in {
            "no test file": {},
            "skipped, title looks like a count": skipped,
            "helper next to a skipped test": {"test/helpers.js": "module.exports = {}\n", **skipped},
        }.items():
            with self.subTest(name):
                code, out = self.verify(node, files=files)
                self.assertEqual(code, 1, out)
                self.assertIn("verify: no test passed", out)
        code, out = self.verify(node, files={"test/a.test.js": "require('node:test').test('a', () => {})\n"})
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()

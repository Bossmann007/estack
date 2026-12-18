"""scripts/scope-guard: refuses every path of merge-base(base, head)..head outside OWNS, inside MUST NOT TOUCH, or on a
gate file without --allow-gate-edit, naming each one; both sides of a rename and deleted files count."""
import os, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/scope-guard"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
CONTRACT = "OWNS: src/**, docs/guide.md\nMUST NOT TOUCH: src/locked/, scripts/safe-merge\n"


class ScopeGuard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        self.repo = self.d / "repo"
        self.git("init", "-q", "-b", "main", str(self.repo), cwd=self.d)
        self.write({"src/a.py": "a\n", "src/locked/k.py": "k\n", "docs/guide.md": "g\n", "docs/other.md": "o\n",
                    "scripts/verify": "v\n", "scripts/safe-merge": "s\n", "README.md": "r\n"})
        self.base = self.commit("base")
        self.git("checkout", "-q", "-b", "work")
        self.contract = self.d / "contract.txt"
        self.contract.write_text(CONTRACT)

    def git(self, *args, cwd=None):
        r = subprocess.run([*GIT, *args], cwd=cwd or self.repo, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def write(self, files):
        for name, text in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def stage_raw(self, name, text):
        blob = subprocess.run([*GIT, "hash-object", "-w", "--stdin"], cwd=self.repo, input=text, capture_output=True,
                              text=True).stdout.strip()
        self.git("update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", msg)
        return self.git("rev-parse", "HEAD")

    def guard(self, *extra, contract=None, base="main", head="HEAD"):
        return subprocess.run([str(SCRIPT), *extra, str(self.repo), base, head, str(contract or self.contract)],
                              capture_output=True, text=True, env={k: v for k, v in os.environ.items()
                                                                   if not k.startswith("GIT_")})

    def refused(self, r, *needles):
        self.assertEqual(r.returncode, 65, r.stdout + r.stderr)
        for needle in needles:
            self.assertIn(needle, r.stderr)

    def test_in_scope_change_passes(self):
        self.write({"src/a.py": "a2\n", "src/new/b.py": "b\n", "docs/guide.md": "g2\n"})
        self.commit("ok")
        r = self.guard()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok, 3 paths in scope", r.stdout)

    def test_path_outside_owns_is_refused(self):
        self.write({"src/a.py": "a2\n", "docs/other.md": "o2\n", "README.md": "r2\n"})
        self.commit("out")
        r = self.guard()
        self.refused(r, "refused: docs/other.md: outside OWNS", "refused: README.md: outside OWNS", "2 of 3 paths")
        self.assertNotIn("src/a.py", r.stderr.replace(" in ", " "))

    def test_path_in_must_not_touch_is_refused_even_when_owned(self):
        self.write({"src/locked/k.py": "k2\n"})
        self.commit("locked")
        self.refused(self.guard(), "refused: src/locked/k.py: in MUST NOT TOUCH (src/locked/)")

    def test_must_not_touch_ignores_case(self):
        self.contract.write_text("OWNS: **\nMUST NOT TOUCH: src/locked/\n")
        self.stage_raw("Src/Locked/k.py", "k\n")
        self.git("commit", "-q", "-m", "case")
        self.refused(self.guard(), "refused: Src/Locked/k.py: in MUST NOT TOUCH (src/locked/)")

    def test_rename_out_of_scope_is_refused_on_both_sides(self):
        (self.repo / "lib").mkdir()
        self.git("mv", "src/a.py", "lib/a.py")
        self.commit("rename out")
        r = self.guard()
        self.refused(r, "refused: lib/a.py: outside OWNS")
        self.assertNotIn("refused: src/a.py", r.stderr)

    def test_rename_out_of_must_not_touch_is_refused(self):
        self.git("mv", "src/locked/k.py", "src/k.py")
        self.commit("rename from locked")
        self.refused(self.guard(), "refused: src/locked/k.py: in MUST NOT TOUCH")

    def test_deleted_file_counts(self):
        self.git("rm", "-q", "docs/other.md")
        self.commit("delete")
        self.refused(self.guard(), "refused: docs/other.md: outside OWNS")

    def test_gate_file_in_owns_is_refused_without_the_flag(self):
        self.contract.write_text("OWNS: scripts/verify, src/**\nMUST NOT TOUCH: nothing/here\n")
        self.write({"scripts/verify": "v2\n"})
        self.commit("gate")
        self.refused(self.guard(), "refused: scripts/verify: gate file (scripts/verify)")

    def test_gate_file_with_the_flag_passes_with_a_warning(self):
        self.contract.write_text("OWNS: scripts/verify, src/**\nMUST NOT TOUCH: nothing/here\n")
        self.write({"scripts/verify": "v2\n"})
        self.commit("gate")
        r = self.guard("--allow-gate-edit")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("WARNING --allow-gate-edit", r.stderr)
        self.assertIn("this diff touches: scripts/verify", r.stderr)

    def test_flag_does_not_lift_must_not_touch(self):
        self.contract.write_text("OWNS: scripts/**\nMUST NOT TOUCH: scripts/safe-merge\n")
        self.write({"scripts/safe-merge": "s2\n"})
        self.commit("gate")
        self.refused(self.guard("--allow-gate-edit"), "refused: scripts/safe-merge: in MUST NOT TOUCH")

    def test_gate_case_variant_and_github_dir_are_refused(self):
        self.contract.write_text("OWNS: **\nMUST NOT TOUCH: nothing/here\n")
        self.stage_raw("Scripts/Verify", "x\n")
        self.stage_raw(".github/workflows/ci.yml", "y\n")
        self.git("commit", "-q", "-m", "gates")
        self.refused(self.guard(), "refused: Scripts/Verify: gate file", "refused: .github/workflows/ci.yml: gate file")

    def test_contract_inside_the_repo_is_a_gate_file(self):
        contract = self.repo / "CONTRACT.md"
        contract.write_text("OWNS: **\nMUST NOT TOUCH: nothing/here\n")
        self.commit("contract")
        self.refused(self.guard(contract=contract), "refused: CONTRACT.md: gate file (CONTRACT.md)")

    def test_uncommitted_edit_of_a_tracked_contract_is_refused(self):
        contract = self.repo / "CONTRACT.md"
        contract.write_text("OWNS: src/**\nMUST NOT TOUCH: nothing/here\n")
        self.git("checkout", "-q", "main")
        self.commit("contract on base")
        self.git("checkout", "-q", "work")
        self.git("merge", "-q", "main")
        self.write({"README.md": "r2\n"})
        self.commit("readme")
        self.refused(self.guard(contract=contract), "refused: README.md: outside OWNS")
        contract.write_text("OWNS: src/**, README.md\nMUST NOT TOUCH: nothing/here\n")
        self.refused(self.guard(contract=contract), "refused: CONTRACT.md: contract differs from its copy")
        r = self.guard("--allow-gate-edit", contract=contract)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("CONTRACT.md (working copy differs", r.stderr)

    def test_unrelated_histories_have_no_merge_base(self):
        self.git("checkout", "-q", "--orphan", "lone")
        self.commit("lone")
        r = self.guard(head="lone")
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("no merge base", r.stderr)

    def test_base_that_moved_ahead_does_not_blame_this_branch(self):
        self.write({"src/a.py": "a2\n"})
        self.commit("mine")
        self.git("checkout", "-q", "main")
        self.write({"README.md": "other thread\n"})
        self.commit("someone else")
        self.git("checkout", "-q", "work")
        r = self.guard()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ok, 1 paths", r.stdout)

    def test_multi_line_sections_stop_at_the_next_header(self):
        self.contract.write_text("OWNS:\n- `src/**`\n- docs/guide.md\nMUST NOT TOUCH:\n- src/locked/\n"
                                 "DONE WHEN: the tests pass, and README.md is fine\n")
        self.write({"README.md": "r2\n"})
        self.commit("readme")
        self.refused(self.guard(), "refused: README.md: outside OWNS")

    def test_bold_markdown_headers_keep_double_star_globs(self):
        self.contract.write_text("**OWNS:** src/**\n**MUST NOT TOUCH:** src/locked/\n")
        self.write({"src/x/y.py": "y\n", "README.md": "r2\n"})
        self.commit("bold")
        r = self.guard()
        self.refused(r, "refused: README.md: outside OWNS", "1 of 2 paths")

    def test_repo_config_cannot_hide_a_submodule_or_narrow_the_diff(self):
        sub = self.d / "sub"
        self.git("init", "-q", str(sub), cwd=self.d)
        self.git("-C", str(sub), "commit", "-q", "--allow-empty", "-m", "s1", cwd=self.d)
        self.git("-c", "protocol.file.allow=always", "submodule", "add", "-q", str(sub), "vendor/sub")
        self.commit("add sub")
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "work")
        self.git("checkout", "-q", "work")
        self.git("-C", str(sub), "commit", "-q", "--allow-empty", "-m", "s2", cwd=self.d)
        self.git("-C", "vendor/sub", "pull", "-q", "origin", "HEAD")
        self.write({"src/a.py": "a2\n"})
        self.commit("move gitlink")
        self.git("config", "diff.ignoreSubmodules", "all")
        self.git("config", "submodule.vendor/sub.ignore", "all")
        self.git("config", "diff.relative", "true")
        r = self.guard()
        self.refused(r, "refused: vendor/sub: outside OWNS")
        r = subprocess.run([str(SCRIPT), str(self.repo / "src"), "main", "HEAD", str(self.contract)],
                           capture_output=True, text=True)
        self.refused(r, "refused: vendor/sub: outside OWNS")

    def test_character_classes_never_match_a_slash(self):
        self.contract.write_text("OWNS: src[!x]a.py, src/[+-0]b.py\nMUST NOT TOUCH: nothing/here\n")
        self.write({"src/a.py": "a2\n"})
        self.commit("class")
        self.refused(self.guard(), "refused: src/a.py: outside OWNS")
        for bad in ["x[!]y", "x[a/b]y"]:
            with self.subTest(bad):
                self.contract.write_text(f"OWNS: {bad}\nMUST NOT TOUCH: n\n")
                r = self.guard()
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertNotIn("Traceback", r.stderr)

    def test_bad_contracts_fail_closed(self):
        cases = {"no owns": "MUST NOT TOUCH: x\n", "no deny": "OWNS: src/**\n",
                 "empty owns": "OWNS:\n\nsrc/**\nMUST NOT TOUCH: x\n",
                 "prose": "OWNS: their tests under the test folder\nMUST NOT TOUCH: x\n",
                 "absolute": "OWNS: /etc/passwd\nMUST NOT TOUCH: x\n", "dotdot": "OWNS: ../other\nMUST NOT TOUCH: x\n",
                 "double slash": "OWNS: src/**\nMUST NOT TOUCH: src//locked\n",
                 "dot segment": "OWNS: src/**\nMUST NOT TOUCH: src/./locked\n"}
        for name, text in cases.items():
            with self.subTest(name):
                self.contract.write_text(text)
                r = self.guard()
                self.assertEqual(r.returncode, 64, r.stdout + r.stderr)
                self.assertIn("contract", r.stderr)

    def test_bad_arguments(self):
        r = subprocess.run([str(SCRIPT), str(self.repo), "main"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 64)
        self.assertIn("usage: scope-guard", r.stderr)
        r = self.guard(head="--output=/tmp/x")
        self.assertEqual(r.returncode, 64)
        for head in ["no-such-ref", "HEAD:src", "a" * 40]:
            with self.subTest(head):
                r = self.guard(head=head)
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertIn(f"{head!r} is not a commit", r.stderr)

    def test_star_does_not_cross_a_slash(self):
        self.contract.write_text("OWNS: src/*.py\nMUST NOT TOUCH: nothing/here\n")
        self.write({"src/a.py": "a2\n", "src/deep/b.py": "b\n"})
        self.commit("deep")
        r = self.guard()
        self.refused(r, "refused: src/deep/b.py: outside OWNS")
        self.assertNotIn("refused: src/a.py", r.stderr)


if __name__ == "__main__":
    unittest.main()

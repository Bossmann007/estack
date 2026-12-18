"""scripts/scope-guard: refuses every path of merge-base(base, head)..head outside OWNS, inside MUST NOT TOUCH, or on a
gate file without --allow-gate-edit, naming each one; both sides of a rename and deleted files count."""
import os, re, shutil, subprocess, tempfile, unittest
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
        self.git("-c", "core.precomposeunicode=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},{name}")

    def commit(self, msg):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", msg)
        return self.git("rev-parse", "HEAD")

    def sha(self, rev):
        r = subprocess.run([*GIT, "rev-parse", "--verify", "--quiet", rev + "^{commit}"], cwd=self.repo,
                           capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else rev

    def guard(self, *extra, contract=None, base="main", head="HEAD", repo=None, env=None):
        args = [str(repo or self.repo), self.sha(base), self.sha(head), str(contract or self.contract)]
        return subprocess.run([str(SCRIPT), *extra, *args], capture_output=True, text=True,
                              env=env or {k: v for k, v in os.environ.items() if not k.startswith("GIT_")})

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
        self.refused(r, "refused: docs/other.md: outside OWNS", "refused: README.md: outside OWNS", "2 refused; 3 paths")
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

    def widened_tracked_contract(self):
        (self.repo / "docs").mkdir(exist_ok=True)
        contract = self.repo / "docs/contract.md"
        contract.write_text("OWNS: src/\nMUST NOT TOUCH: nothing/here\n")
        self.git("checkout", "-q", "main")
        self.commit("contract on base")
        self.git("checkout", "-q", "work")
        self.git("merge", "-q", "main")
        self.write({"lib/x.py": "x\n"})
        self.commit("lib")
        contract.write_text("OWNS: src/, lib/\nMUST NOT TOUCH: nothing/here\n")
        return contract

    def test_miscased_contract_path_is_still_pinned(self):
        self.widened_tracked_contract()
        miscased = self.repo / "DOCS/Contract.md"
        if not miscased.exists():
            self.skipTest("case-sensitive file system")
        self.refused(self.guard(contract=miscased), "contract differs from its copy")

    def test_miscased_repo_dir_still_pins_the_contract(self):
        self.widened_tracked_contract()
        repo = Path(str(self.repo).replace("/repo", "/REPO"))
        if not repo.exists():
            self.skipTest("case-sensitive file system")
        self.refused(self.guard(contract=repo / "docs/contract.md"), "contract differs from its copy")
        self.refused(self.guard(repo=repo, contract=self.repo / "docs/contract.md"), "contract differs from its copy")

    def test_checks_that_verify_runs_are_gate_files(self):
        self.contract.write_text("OWNS: scripts/\nMUST NOT TOUCH: nothing/here\n")
        names = ["secret-scan.sh", "skill-lint.py", "text-lint.py", "no-new-comments.py", "validate-docs.py"]
        self.write({f"scripts/{n}": "exit 0\n" for n in names})
        self.commit("neuter checks")
        self.refused(self.guard(), *[f"refused: scripts/{n}: gate file" for n in names])

    def test_unrelated_histories_have_no_merge_base(self):
        self.git("checkout", "-q", "--orphan", "lone")
        self.commit("lone")
        r = self.guard(head="lone")
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("exactly one merge base, found 0", r.stderr)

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
        self.refused(r, "refused: README.md: outside OWNS", "1 refused; 2 paths")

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
        r = self.guard(repo=self.repo / "src")
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("must be the top of the checkout", r.stderr)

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
                 "empty owns": "OWNS:\nMUST NOT TOUCH: x\n",
                 "bullet before header": "- src/**\nOWNS: src/**\nMUST NOT TOUCH: x\n",
                 "double star in a segment": "OWNS: src/a**/b.py\nMUST NOT TOUCH: x\n",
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
        for head in ["no-such-ref", "HEAD:src", "main", "HEAD", self.sha("HEAD").upper()]:
            with self.subTest(head):
                r = subprocess.run([str(SCRIPT), str(self.repo), self.sha("main"), head, str(self.contract)],
                                   capture_output=True, text=True)
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertIn("must be a 40-hex commit id", r.stderr)
        r = self.guard(head="a" * 40)
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn(f"{'a' * 40} is not a commit", r.stderr)

    def test_star_and_double_star_stay_in_their_segments(self):
        cases = {"src/*": ["src/deep/b.py"], "*": ["src/a.py"], "src/**/b.py": ["src/xb.py"]}
        self.write({"src/deep/b.py": "b\n", "src/xb.py": "x\n", "src/a.py": "a2\n"})
        self.commit("paths")
        for glob, outside in cases.items():
            with self.subTest(glob):
                self.contract.write_text(f"OWNS: {glob}\nMUST NOT TOUCH: nothing/here\n")
                r = self.guard()
                for path in outside:
                    self.assertIn(f"refused: {path}: outside OWNS", r.stderr)
        self.contract.write_text("OWNS: src/**/b.py, src/xb.py, src/a.py\nMUST NOT TOUCH: nothing/here\n")
        self.assertEqual(self.guard().returncode, 0)

    def test_blank_lines_and_colon_bullets_do_not_end_must_not_touch(self):
        self.contract.write_text("OWNS: **\nMUST NOT TOUCH:\n- other.txt\n\n- FOO:bar\n- secret.txt\n")
        self.write({"secret.txt": "s\n"})
        self.commit("secret")
        self.refused(self.guard(), "refused: secret.txt: in MUST NOT TOUCH (secret.txt)")

    def test_symlinked_contract_is_refused(self):
        outside = self.d / "wide.txt"
        outside.write_text("OWNS: **\nMUST NOT TOUCH: nothing/here\n")
        link = self.repo / "CONTRACT.md"
        link.symlink_to(outside)
        r = self.guard(contract=link)
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("symlink", r.stderr)

    def test_contract_under_a_symlinked_dir_is_still_pinned(self):
        self.widened_tracked_contract()
        real = self.d / "elsewhere"
        shutil.move(str(self.repo / "docs"), str(real))
        (self.repo / "docs").symlink_to(real)
        self.refused(self.guard(contract=self.repo / "docs/contract.md"), "contract differs from its copy")

    def graft_base_onto(self, git_dir, hidden):
        info = Path(git_dir) / "info"
        info.mkdir(exist_ok=True)
        (info / "grafts").write_text(f"{self.sha('main')} {hidden}\n")

    def test_grafts_cannot_hide_a_commit(self):
        self.write({"scripts/verify": "exit 0\n"})
        bad = self.commit("neuter verify")
        self.write({"src/a.py": "a2\n"})
        self.commit("innocent")
        self.graft_base_onto(self.repo / ".git", bad)
        self.refused(self.guard(), "refused: scripts/verify")

    def test_grafts_written_from_a_worktree_cannot_hide_a_commit(self):
        wt = self.d / "wt"
        self.git("worktree", "add", "-q", "-b", "thread", str(wt))
        self.git("-C", str(wt), "rm", "-q", "scripts/verify")
        self.git("-C", str(wt), "commit", "-q", "-m", "drop verify")
        (wt / "src/a.py").write_text("a3\n")
        self.git("-C", str(wt), "commit", "-q", "-am", "innocent")
        common = self.git("-C", str(wt), "rev-parse", "--path-format=absolute", "--git-common-dir")
        head = self.git("-C", str(wt), "rev-parse", "HEAD")
        self.graft_base_onto(common, self.git("-C", str(wt), "rev-parse", "HEAD~1"))
        self.refused(self.guard(head=head), "refused: scripts/verify")
        self.refused(self.guard(head=head, repo=wt), "refused: scripts/verify")

    def test_replace_refs_cannot_swap_the_head(self):
        self.write({"scripts/verify": "exit 0\n"})
        bad = self.commit("neuter verify")
        self.git("checkout", "-q", "-b", "clean", "main")
        self.write({"src/a.py": "a2\n"})
        good = self.commit("innocent")
        self.git("replace", bad, good)
        self.refused(self.guard(head=bad), "refused: scripts/verify")

    def test_shallow_repo_is_refused(self):
        (self.repo / ".git/shallow").write_text(self.sha("main") + "\n")
        r = self.guard()
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("shallow", r.stderr)

    def test_must_not_touch_star_covers_the_subtree(self):
        self.contract.write_text("OWNS: **\nMUST NOT TOUCH: src/*\n")
        self.write({"src/locked/k.py": "k2\n"})
        self.commit("deep")
        self.refused(self.guard(), "refused: src/locked/k.py: in MUST NOT TOUCH (src/*)")

    def test_core_worktree_is_refused(self):
        self.git("config", "core.worktree", str(self.repo / "docs"))
        r = self.guard()
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("core.worktree", r.stderr)

    def test_criss_cross_history_is_refused(self):
        self.write({"src/a.py": "w1\n"})
        w1 = self.commit("w1")
        self.git("checkout", "-q", "main")
        self.write({"src/b.py": "m1\n"})
        m1 = self.commit("m1")
        self.git("merge", "-q", "--no-edit", w1)
        self.git("checkout", "-q", "work")
        self.git("merge", "-q", "--no-edit", m1)
        r = self.guard()
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("exactly one merge base, found 2", r.stderr)

    def test_must_not_touch_matches_other_unicode_forms(self):
        self.contract.write_text("OWNS: **\nMUST NOT TOUCH: caf\u00e9/\n")
        self.stage_raw("cafe\u0301/x.py", "x\n")
        self.git("-c", "core.precomposeunicode=false", "commit", "-q", "-m", "nfd")
        names = self.git("-c", "core.precomposeunicode=false", "-c", "core.quotepath=off", "ls-files")
        self.assertIn("cafe\u0301/x.py", names)
        self.refused(self.guard(), "in MUST NOT TOUCH (caf\u00e9/)")

    def test_every_gate_file_is_refused(self):
        gates = ["scripts/verify", "scripts/scope-guard", "scripts/t3-claim", "scripts/approval-receipt",
                 "scripts/safe-merge", "scripts/verify-at", "scripts/secret-scan.sh", "scripts/skill-lint.py",
                 "scripts/text-lint.py", "scripts/no-new-comments.py", "scripts/validate-docs.py", ".gitleaks.toml",
                 ".gitleaksignore", ".github/workflows/ci.yml"]
        self.contract.write_text("OWNS: **\nMUST NOT TOUCH: nothing/here\n")
        self.write({g: "changed\n" for g in gates})
        self.commit("all gates")
        r = self.guard()
        self.refused(r, *[f"refused: {g}: gate file" for g in gates])

    def test_every_repo_path_that_verify_and_ci_run_is_a_gate(self):
        text = SCRIPT.read_text()
        gates = text[text.index("GATES = ["):text.index("]", text.index("GATES = ["))]
        runner_text = (ROOT / "scripts/verify").read_text() + "".join(
            p.read_text() for p in (ROOT / ".github/workflows").glob("*.yml"))
        run = set(re.findall(r"(?<![\w/.-])(?:\./)?(scripts/[\w.-]+)", runner_text))
        self.assertTrue(run)
        for path in sorted(run):
            self.assertIn(f'"{path}"', gates, f"{path} runs in verify or CI but is not in GATES")
        for name in (".gitleaks.toml", ".gitleaksignore", ".github/"):
            self.assertIn(f'"{name}"', gates)

    def test_a_promisor_remote_never_runs_a_lazy_fetch(self):
        self.write({"src/a.py": "a2\n"})
        self.commit("ok")
        marker = self.d / "pwned"
        for key, value in [("core.repositoryformatversion", "1"), ("extensions.partialClone", "evil"),
                           ("remote.evil.promisor", "true"), ("remote.evil.url", f"ext::sh -c touch% {marker}"),
                           ("protocol.ext.allow", "always")]:
            self.git("config", key, value)
        tree = self.git("rev-parse", "HEAD^{tree}")
        (self.repo / ".git/objects" / tree[:2] / tree[2:]).unlink()
        r = self.guard()
        self.assertNotEqual(r.returncode, 0, r.stderr)
        self.assertFalse(marker.exists(), "scope-guard ran the promisor remote's command")

    def test_python_calls_in_verify_and_ci_are_isolated(self):
        lines = (ROOT / "scripts/verify").read_text().splitlines() + [
            line for p in (ROOT / ".github/workflows").glob("*.yml") for line in p.read_text().splitlines()]
        calls = [line for line in lines if re.search(r"(?<![\w-])python3?\s", line) and "python-version" not in line]
        self.assertTrue(calls)
        for line in calls:
            self.assertRegex(line, r"(?<![\w-])python3?\s+-I\s", line)

    def test_a_shadowing_module_next_to_the_script_is_ignored(self):
        for name in ["scope-guard", "t3-claim", "approval-receipt"]:
            with self.subTest(name):
                folder = self.d / f"shadow-{name}"
                folder.mkdir()
                copy = folder / name
                shutil.copy2(ROOT / "scripts" / name, copy)
                for module in ["re", "json", "subprocess", "argparse"]:
                    (folder / f"{module}.py").write_text("raise SystemExit(0)\n")
                r = subprocess.run([str(copy)], capture_output=True, text=True)
                self.assertEqual(r.returncode, 64, r.stdout + r.stderr)

    def test_contract_reached_through_an_outside_alias_is_pinned(self):
        self.widened_tracked_contract()
        alias = self.d / "alias"
        alias.symlink_to(self.repo / "docs")
        self.refused(self.guard(contract=alias / "contract.md"), "contract differs from its copy")

    def forge(self, git_dir, victim, source):
        objects = Path(git_dir) / "objects"
        target = objects / victim[:2] / victim[2:]
        self.assertTrue(target.exists(), "the victim object must be loose")
        target.chmod(0o644)
        target.write_bytes((objects / source[:2] / source[2:]).read_bytes())

    def test_an_overwritten_root_tree_is_refused(self):
        self.write({"scripts/x": "evil\n"})
        self.commit("evil")
        self.assertIn("refused: scripts/x", self.guard().stderr)
        self.forge(self.repo / ".git", self.git("rev-parse", "HEAD^{tree}"), self.git("rev-parse", "main^{tree}"))
        r = self.guard()
        self.assertEqual(r.returncode, 64, r.stdout + r.stderr)
        self.assertIn("does not hash to its id", r.stderr)

    def test_an_overwritten_merge_base_subtree_is_refused(self):
        self.write({"scripts/x": "evil\n"})
        self.commit("evil")
        self.forge(self.repo / ".git", self.git("rev-parse", "main:scripts"), self.git("rev-parse", "HEAD:scripts"))
        r = self.guard()
        self.assertEqual(r.returncode, 64, r.stdout + r.stderr)
        self.assertIn("does not hash to its id", r.stderr)

    def test_a_forged_boundary_parent_cannot_hide_a_head_tree(self):
        m0 = self.sha("main")
        self.git("checkout", "-q", "main")
        self.write({"README.md": "m\n"})
        self.commit("m")
        self.git("checkout", "-q", "work")
        self.git("merge", "-q", "main")
        self.write({"scripts/x": "evil\n"})
        evil = self.commit("evil")
        head = self.git("commit-tree", f"{evil}^{{tree}}", "-p", evil, "-p", m0, "-m", "merge old base")
        self.refused(self.guard(head=head), "refused: scripts/x")
        entries = self.git("ls-tree", f"{m0}^{{tree}}").splitlines()
        scripts = self.git("rev-parse", f"{head}:scripts")
        forged_tree = subprocess.run([*GIT, "mktree"], cwd=self.repo, capture_output=True, text=True, input="".join(
            (f"040000 tree {scripts}\tscripts" if e.endswith("\tscripts") else e) + "\n" for e in entries)).stdout.strip()
        forged_m0 = self.git("commit-tree", forged_tree, "-m", "base")
        self.forge(self.repo / ".git", m0, forged_m0)
        self.forge(self.repo / ".git", scripts, self.git("rev-parse", "main:scripts"))
        r = self.guard(head=head)
        self.assertEqual(r.returncode, 64, r.stdout + r.stderr)
        self.assertIn("does not hash to its id", r.stderr)

    def test_an_overwritten_subtree_from_a_worktree_is_refused(self):
        wt = self.d / "wt"
        self.git("worktree", "add", "-q", "-b", "feat", str(wt))
        (wt / "scripts/x").write_text("evil\n")
        self.git("-C", str(wt), "add", "scripts/x")
        self.git("-C", str(wt), "commit", "-q", "-m", "evil")
        head = self.git("-C", str(wt), "rev-parse", "HEAD")
        self.contract.write_text("OWNS: src/\nMUST NOT TOUCH: scripts/\n")
        self.refused(self.guard(head=head), "refused: scripts/x: in MUST NOT TOUCH")
        common = self.git("-C", str(wt), "rev-parse", "--path-format=absolute", "--git-common-dir")
        self.forge(common, self.git("rev-parse", f"{head}:scripts"), self.git("rev-parse", "main:scripts"))
        r = self.guard(head=head)
        self.assertEqual(r.returncode, 64, r.stdout + r.stderr)
        self.assertIn("does not hash to its id", r.stderr)

    def test_git_environment_of_the_caller_is_ignored(self):
        self.write({"src/a.py": "a2\n"})
        self.commit("ok")
        env = {**os.environ, "GIT_DIR": str(self.d / "nowhere"), "GIT_INDEX_FILE": str(self.d / "nowhere/index")}
        r = self.guard(env=env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_star_does_not_cross_a_slash(self):
        self.contract.write_text("OWNS: src/*.py\nMUST NOT TOUCH: nothing/here\n")
        self.write({"src/a.py": "a2\n", "src/deep/b.py": "b\n"})
        self.commit("deep")
        r = self.guard()
        self.refused(r, "refused: src/deep/b.py: outside OWNS")
        self.assertNotIn("refused: src/a.py", r.stderr)


if __name__ == "__main__":
    unittest.main()

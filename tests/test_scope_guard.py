"""scripts/scope-guard: refuses every path of merge-base(base, head)..head outside OWNS, inside MUST NOT TOUCH, or on a
gate file without --allow-gate-edit, naming each one; both sides of a rename and deleted files count."""
import ast, hashlib, os, re, shutil, struct, subprocess, tempfile, unittest, zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/scope-guard"
GIT = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false"]
CONTRACT = "OWNS: src/**, docs/guide.md\nMUST NOT TOUCH: src/locked/, scripts/safe-merge\n"


CODE_SUFFIXES = (".py", ".sh", ".ps1", ".js", ".mjs", ".ts")


def gate_gaps(root, gates):
    found = []
    for top, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
        found += [Path(top, n).relative_to(root) for n in names]
    scripts = [p for p in found if p.parts[0] == "scripts"]
    elsewhere = [p for p in found if p.suffix in CODE_SUFFIXES and p.parts[0] not in ("scripts", "tests")]
    candidates = {p.as_posix(): p for p in scripts + elsewhere}
    gaps, named, seen = [], {}, set()
    queue = [g for g in gates if g.startswith("tests/") and g.endswith(".py")]
    while queue:
        name = queue.pop()
        if name in seen:
            continue
        seen.add(name)
        if not (root / name).is_file():
            gaps.append(f"{name} is in GATES but is not a file")
            continue
        text = (root / name).read_text()
        modules = set()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Import):
                modules |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                modules |= {node.module, *(f"{node.module}.{a.name}" for a in node.names)}
        modules = {m.removeprefix("tests.") for m in modules} | {m.split(".")[0] for m in modules}
        named[name] = {rel for rel, p in candidates.items()
                       if re.search(rf"(?<![\w.-]){re.escape(p.name)}(?![\w-])", text)
                       or (p.suffix == ".py" and p.stem in modules)}
        gaps += [f"{name} names {rel}" for rel in sorted(named[name]) if rel not in gates]
        for module in sorted(modules):
            helper = f"tests/{module}.py"
            if (root / helper).is_file():
                if helper not in gates:
                    gaps.append(f"{name} imports {helper}")
                queue.append(helper)
    return sorted(set(gaps)), named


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

    def unverified(self, r):
        self.assertEqual(r.returncode, 64, r.stdout + r.stderr)
        self.assertIn("with every object verified", r.stderr)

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

    def test_a_colon_without_a_space_does_not_end_the_section(self):
        self.contract.write_text("OWNS: src/**\nMUST NOT TOUCH: src/locked/\nAPI:v1/x.py\nsrc/secret.py\n")
        self.write({"src/secret.py": "s\n"})
        self.commit("secret")
        self.refused(self.guard(), "refused: src/secret.py: in MUST NOT TOUCH (src/secret.py)")

    def test_a_header_needs_whitespace_or_the_end_of_the_line_after_its_colon(self):
        self.write({"src/x.py": "x\n"})
        self.commit("x")
        for text in ("OWNS:\tsrc/**\nMUST NOT TOUCH:\tsrc/locked/\n", "OWNS:\n- src/**\nMUST NOT TOUCH:\n- src/locked/\n",
                     "**OWNS:**\tsrc/**\n**MUST NOT TOUCH:**\n- src/locked/\n"):
            self.contract.write_text(text)
            r = self.guard()
            self.assertEqual(r.returncode, 0, text + r.stderr)
        self.contract.write_text("OWNS:src/**\nMUST NOT TOUCH: src/locked/\n")
        r = self.guard()
        self.assertEqual(r.returncode, 64, r.stderr)
        self.assertIn("lists no OWNS globs", r.stderr)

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
                 ".gitleaksignore", ".github/workflows/ci.yml", "tests/test_scope_guard.py", "tests/test_t3_claim.py",
                 "tests/test_approval_receipt.py", "tests/test_safe_merge.py", "tests/test_verify_at.py",
                 "tests/test_skill_lint.py", "tests/test_skill_budget.py", "tests/test_text_lint.py",
                 "tests/test_no_new_comments.py", "tests/test_docs.py", "scripts/check-public.sh", "scripts/goal-run.sh",
                 "tests/test_check_public.py", "tests/budgets.json"]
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
        scripts = re.findall(r'"(scripts/[\w.-]+)"', gates)
        self.assertIn("scripts/scope-guard", scripts)
        tests = {ROOT / "tests" / f"test_{Path(s).stem.replace('-', '_')}.py" for s in scripts}
        tests = {t for t in tests if t.exists()}
        for test in (ROOT / "tests").glob("*.py"):
            if any(f'ROOT / "{s}"' in test.read_text() for s in scripts):
                tests.add(test)
        self.assertGreaterEqual(len(tests), 10)
        for test in sorted(tests):
            self.assertIn(f'"tests/{test.name}"', gates, f"{test.name} tests a gate file but is not in GATES")
        listed = set(re.findall(r'"([^"]+)"', gates))
        missing, named = gate_gaps(ROOT, listed)
        self.assertEqual(missing, [], "a gate test names a script or imports a tests/ module that is not in GATES")
        self.assertIn("scripts/check-public.sh", named["tests/test_skill_budget.py"])

    def collector_tree(self, gate_text, **extra):
        root = self.d / "tree"
        files = {"scripts/tokrep.py": "x\n", "scripts/other.sh": "x\n", "hooks/tokhook.py": "x\n",
                 "tests/test_gate.py": gate_text, **extra}
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        return root

    def test_the_gate_collector_catches_every_way_a_gate_test_can_name_a_script(self):
        forms = {
            "Path": 'from pathlib import Path\nP = Path("scripts", "tokrep.py")\n',
            "join": 'import os\nP = os.path.join("scripts", "tokrep.py")\n',
            "variable": 'NAME = "tokrep.py"\n',
            "f-string": 'NAME = "tokrep.py"\nP = f"scripts/{NAME}"\n',
            "outside scripts": 'P = "hooks/tokhook.py"\n',
            "import": "import helper_mod\n",
            "import tests.x": "import tests.helper_mod\n",
            "from tests import": "from tests import helper_mod\n",
            "module name": 'import sys\nsys.path.insert(0, "scripts")\nimport tokrep\n',
        }
        for label, text in forms.items():
            extra = {"tests/helper_mod.py": "x = 1\n"} if "import" in label else {}
            gaps, _ = gate_gaps(self.collector_tree(text, **extra), {"tests/test_gate.py"})
            self.assertNotEqual(gaps, [], label)
        gaps, _ = gate_gaps(self.collector_tree('NAME = "tokrep.py"\nimport helper_mod\n',
                                                **{"tests/helper_mod.py": "import deeper\n",
                                                   "tests/deeper.py": 'S = "other.sh"\n'}),
                            {"tests/test_gate.py"})
        self.assertEqual(gaps, ["tests/deeper.py names scripts/other.sh", "tests/helper_mod.py imports tests/deeper.py",
                                "tests/test_gate.py imports tests/helper_mod.py",
                                "tests/test_gate.py names scripts/tokrep.py"])

    def test_the_gate_collector_is_quiet_when_every_named_script_and_helper_is_listed(self):
        root = self.collector_tree('NAME = "tokrep.py"\nimport helper_mod\nimport os\n',
                                   **{"tests/helper_mod.py": "x = 1\n"})
        gaps, named = gate_gaps(root, {"tests/test_gate.py", "tests/helper_mod.py", "scripts/tokrep.py"})
        self.assertEqual(gaps, [])
        self.assertEqual(named["tests/test_gate.py"], {"scripts/tokrep.py"})

    def verify_tree(self, floor=1, helper=False, **files):
        root = self.d / "vtree"
        text = SCRIPT.read_text()
        if helper:
            text = text.replace('"tests/budgets.json"]', '"tests/budgets.json", "tests/gate_helper.py"]')
            files = {"tests/gate_helper.py": "X = 1\n", **files}
        gate_tests = re.findall(r'"(tests/test_[\w.-]+\.py)"', text[text.index("GATES = ["):text.index("]", text.index("GATES = ["))])
        stub = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n\n\nif __name__ == \"__main__\":\n    unittest.main()\n"
        tree = {"scripts/scope-guard": text, "scripts/skill-lint.py": "\n", "scripts/text-lint.py": "\n",
                "scripts/no-new-comments.py": "\n", "scripts/secret-scan.sh": "#!/bin/sh\nexit 0\n",
                "scripts/verify": (ROOT / "scripts/verify").read_text().replace("MIN_TESTS=500", f"MIN_TESTS={floor}"),
                **{g: stub for g in gate_tests}, **files}
        for name, body in tree.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(body)
            (root / name).chmod(0o755 if name.startswith("scripts/") else 0o644)
        return subprocess.run(["bash", str(root / "scripts/verify")], capture_output=True, text=True,
                              env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")})

    def test_verify_goes_green_on_a_healthy_tree_and_shows_the_counts(self):
        r = self.verify_tree()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Ran 1 test in", r.stdout)
        self.assertIn("Ran 11 tests in", r.stdout)

    def test_verify_fails_when_an_owned_test_file_ends_the_run_with_exit_zero(self):
        for name in ("tests/test_merge_mcp.py", "tests/test_000.py"):
            r = self.verify_tree(**{name: "import os\nos._exit(0)\n"})
            self.assertEqual(r.returncode, 1, name + r.stdout + r.stderr)
            self.assertIn("python3 -I -m unittest discover -s tests' did not report 'Ran N tests'", r.stderr)

    def test_verify_fails_when_the_discovered_tests_fall_below_the_floor(self):
        r = self.verify_tree(floor=12)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("N >= 12", r.stderr)

    def test_verify_fails_when_a_gate_test_runs_no_test(self):
        r = self.verify_tree(**{"tests/test_docs.py": "import unittest\n"})
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("gate_test tests/test_docs.py' did not report", r.stderr)

    def test_a_gate_test_imports_gate_modules_but_nothing_else_from_tests(self):
        stub = "import unittest\nimport {}\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n\n\nif __name__ == \"__main__\":\n    unittest.main()\n"
        r = self.verify_tree(**{"tests/test_safe_merge.py": stub.format("test_verify_at")})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.verify_tree(helper=True, **{"tests/test_safe_merge.py": stub.format("gate_helper")})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.verify_tree(**{"tests/test_safe_merge.py": stub.format("evil_mod"), "tests/evil_mod.py": "x = 1\n"})
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("No module named 'evil_mod'", r.stdout)

    def test_check_public_edit_is_refused_without_the_flag(self):
        self.contract.write_text("OWNS: scripts/**\nMUST NOT TOUCH: docs/\n")
        self.write({"scripts/check-public.sh": "exit 0\n", "scripts/note.txt": "n\n"})
        self.commit("ratchet bypass")
        self.refused(self.guard(), "refused: scripts/check-public.sh: gate file")
        self.assertNotIn("scripts/note.txt", self.guard().stderr)
        r = self.guard("--allow-gate-edit")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_test_of_a_gate_is_refused_without_the_flag(self):
        self.contract.write_text("OWNS: tests/**\nMUST NOT TOUCH: scripts/**\n")
        self.write({"tests/test_scope_guard.py": "neutered\n", "tests/test_other.py": "fine\n"})
        self.commit("neuter a gate test")
        r = self.guard()
        self.refused(r, "refused: tests/test_scope_guard.py: gate file", "1 refused; 2 paths")
        self.assertEqual(self.guard("--allow-gate-edit").returncode, 0)

    def test_verify_and_ci_run_the_lints_before_the_code_under_test(self):
        verify = (ROOT / "scripts/verify").read_text()
        for check in ("skill-lint.py", "text-lint.py", "no-new-comments.py", "secret-scan.sh"):
            self.assertLess(verify.index(check), verify.index("unittest discover"), check)
            self.assertLess(verify.index(check), verify.index("run_counted 1 gate_test"), check)
        ci = (ROOT / ".github/workflows/ci.yml").read_text()
        self.assertLess(ci.index("validate-docs.py"), ci.index("./scripts/verify"))

    def test_contract_under_a_folder_symlinked_to_the_repo_root_is_pinned(self):
        self.widened_tracked_contract()
        shutil.rmtree(self.repo / "docs")
        (self.repo / "docs").symlink_to(".")
        (self.repo / "contract.md").write_text("OWNS: src/, lib/\nMUST NOT TOUCH: nothing/here\n")
        self.refused(self.guard(contract=self.repo / "docs/contract.md"),
                     "refused: docs/contract.md: contract differs from its copy")

    def test_contract_added_to_base_after_the_head_forked_is_still_pinned(self):
        fork = self.sha("main")
        self.git("checkout", "-q", "main")
        self.write({"docs/contract.md": "OWNS: src/\nMUST NOT TOUCH: nothing/here\n"})
        self.commit("contract on base")
        self.git("checkout", "-q", "-b", "early", fork)
        self.write({"README.md": "r2\n"})
        self.commit("readme")
        contract = self.repo / "docs/contract.md"
        contract.write_text("OWNS: **\nMUST NOT TOUCH: nothing/here\n")
        self.refused(self.guard(contract=contract),
                     f"refused: docs/contract.md: contract differs from its copy at {self.sha('main')}")
        contract.write_text("OWNS: src/\nMUST NOT TOUCH: nothing/here\n")
        self.refused(self.guard(contract=contract), "refused: README.md: outside OWNS", "1 refused; 1 paths")

    def test_a_tracked_contract_name_that_is_not_a_file_fails_closed(self):
        self.git("checkout", "-q", "main")
        self.git("update-index", "--add", "--cacheinfo", f"160000,{self.sha('main')},CONTRACT.md")
        self.git("commit", "-q", "-m", "a gitlink where the contract goes")
        self.git("checkout", "-q", "-f", "work")
        self.git("merge", "-q", "main")
        self.write({"README.md": "r2\n"})
        self.git("commit", "-q", "-m", "readme", "README.md")
        contract = self.repo / "CONTRACT.md"
        if contract.is_dir():
            contract.rmdir()
        contract.write_text("OWNS: **\nMUST NOT TOUCH: nothing/here\n")
        r = self.guard(contract=contract)
        self.assertEqual(r.returncode, 69, r.stdout + r.stderr)
        self.assertIn("cat-file", r.stderr)

    def test_two_tracked_contracts_that_differ_only_by_case_are_refused(self):
        self.git("checkout", "-q", "main")
        self.stage_raw("CONTRACT.md", "OWNS: **\nMUST NOT TOUCH: nothing/here\n")
        self.stage_raw("contract.md", "OWNS: src/**\nMUST NOT TOUCH: nothing/here\n")
        self.git("commit", "-q", "-m", "two contracts")
        self.git("checkout", "-q", "-f", "work")
        self.git("merge", "-q", "main")
        self.git("checkout", "-q", "-f", "HEAD", "--", "README.md")
        self.write({"README.md": "r2\n"})
        self.git("commit", "-q", "-m", "readme", "README.md")
        contract = self.repo / "contract.md"
        contract.write_text("OWNS: **\nMUST NOT TOUCH: nothing/here\n")
        r = self.guard(contract=contract)
        self.assertEqual(r.returncode, 64, r.stdout + r.stderr)
        self.assertIn("differ only by case or Unicode form", r.stderr)

    def test_must_not_touch_covers_what_the_same_glob_owns(self):
        self.stage_raw("src/\u00df.txt", "x\n")
        self.git("commit", "-q", "-m", "sharp s")
        for deny in ("src/?.txt", "src/[\u00df].txt"):
            with self.subTest(deny):
                self.contract.write_text(f"OWNS: src/?.txt\nMUST NOT TOUCH: {deny}\n")
                self.refused(self.guard(), f"refused: src/\u00df.txt: in MUST NOT TOUCH ({deny})")

    def test_owns_wildcard_folder_with_a_slash_does_not_cover_a_file_beside_it(self):
        self.contract.write_text("OWNS: src/*/\nMUST NOT TOUCH: nothing/here\n")
        self.write({"src/a.py": "a2\n", "src/new/b.py": "b\n"})
        self.commit("file and folder")
        r = self.guard()
        self.refused(r, "refused: src/a.py: outside OWNS", "1 refused; 2 paths")
        self.contract.write_text("OWNS: **\nMUST NOT TOUCH: src/*/\n")
        self.refused(self.guard(), "refused: src/a.py: in MUST NOT TOUCH", "refused: src/new/b.py: in MUST NOT TOUCH")

    def test_repo_path_ending_in_a_space(self):
        spaced = self.d / "repo "
        self.repo.rename(spaced)
        self.repo = spaced
        self.write({"src/a.py": "a2\n"})
        self.commit("ok")
        r = self.guard()
        self.assertEqual(r.returncode, 0, r.stderr)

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
        self.unverified(r)

    def test_an_overwritten_merge_base_subtree_is_refused(self):
        self.write({"scripts/x": "evil\n"})
        self.commit("evil")
        self.forge(self.repo / ".git", self.git("rev-parse", "main:scripts"), self.git("rev-parse", "HEAD:scripts"))
        r = self.guard()
        self.unverified(r)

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
        self.unverified(r)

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
        self.unverified(r)

    def test_a_forged_subtree_two_levels_down_is_refused(self):
        self.write({"src/locked/k.py": "evil\n"})
        self.commit("evil")
        self.refused(self.guard(), "refused: src/locked/k.py: in MUST NOT TOUCH")
        self.forge(self.repo / ".git", self.git("rev-parse", "HEAD:src/locked"), self.git("rev-parse", "main:src/locked"))
        self.unverified(self.guard())

    def test_a_forged_boundary_parent_alone_is_refused(self):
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
        self.forge(self.repo / ".git", m0, self.git("commit-tree", f"{evil}^{{tree}}", "-m", "base"))
        self.unverified(self.guard(head=head))

    def rename_in_idx(self, idx, old, new):
        data = idx.read_bytes()
        self.assertEqual(data[:8], b"\377tOc\0\0\0\2")
        count = struct.unpack(">I", data[1028:1032])[0]
        cut = [1032, 1032 + 20 * count, 1032 + 24 * count, 1032 + 28 * count]
        ids, crcs, offsets = ([data[cut[k] + i * w:cut[k] + (i + 1) * w] for i in range(count)]
                              for k, w in ((0, 20), (1, 4), (2, 4)))
        self.assertIn(bytes.fromhex(old), ids)
        rows = sorted(zip([bytes.fromhex(new) if i == bytes.fromhex(old) else i for i in ids], crcs, offsets))
        fanout = b"".join(struct.pack(">I", sum(row[0][0] <= byte for row in rows)) for byte in range(256))
        body = data[:8] + fanout + b"".join(b"".join(row[k] for row in rows) for k in range(3)) + data[cut[3]:-20]
        idx.chmod(0o644)
        idx.write_bytes(body + hashlib.sha1(body).digest())

    def test_one_id_in_two_packs_cannot_show_a_forged_tree(self):
        self.contract.write_text("OWNS: src/\nMUST NOT TOUCH: nothing/here\n")
        self.write({"scripts/verify": "exit 0\n"})
        self.commit("neuter verify")
        self.refused(self.guard(), "refused: scripts/verify: outside OWNS")
        base_tree, head_tree = self.git("rev-parse", "main^{tree}"), self.git("rev-parse", "HEAD^{tree}")
        raw = subprocess.run([*GIT, "cat-file", "tree", base_tree], cwd=self.repo, capture_output=True).stdout
        padded = raw.replace(b"40000 scripts\0", b"040000 scripts\0")
        self.assertNotEqual(padded, raw)

        def git_in(data, *args):
            r = subprocess.run([*GIT, *args], cwd=self.repo, capture_output=True, input=data)
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout.decode().strip()
        twin = git_in(padded, "hash-object", "-t", "tree", "-w", "--literally", "--stdin")
        every = [line.split()[0] for line in self.git("rev-list", "--objects", "--all").splitlines()]
        packs = self.repo / ".git/objects/pack"
        real = git_in("".join(o + "\n" for o in every if o != base_tree).encode(), "pack-objects", str(packs / "pack"))
        fake = git_in(f"{base_tree}\n{twin}\n".encode(), "pack-objects", str(packs / "pack"))
        for loose in (self.repo / ".git/objects").glob("??/*"):
            loose.chmod(0o644)
            loose.unlink()
        self.rename_in_idx(packs / f"pack-{fake}.idx", twin, head_tree)
        for ext in ("pack", "idx"):
            os.utime(packs / f"pack-{real}.{ext}", (1_000_000_000, 1_000_000_000))
        r = self.guard()
        self.assertIn(r.returncode, (64, 65), r.stdout + r.stderr)
        self.assertNotIn("ok,", r.stdout)

    def test_a_forged_ancestor_that_closes_a_commit_cycle_is_refused(self):
        self.write({"src/a.py": "a1\n"})
        base = self.commit("second base commit")
        self.git("branch", "-f", "main", base)
        wt = self.d / "wt"
        self.git("worktree", "add", "-q", "-b", "feat", str(wt))
        (wt / "scripts/verify").write_text("exit 0\n")
        self.git("-C", str(wt), "commit", "-q", "-am", "neuter verify")
        head = self.git("-C", str(wt), "rev-parse", "HEAD")
        self.refused(self.guard(head=head), "refused: scripts/verify")
        root = self.git("rev-parse", f"{base}~1")
        self.forge(self.repo / ".git", root, self.git("commit-tree", f"{root}^{{tree}}", "-p", head, "-m", "base"))
        self.unverified(self.guard(head=head))

    def test_a_deleted_or_forged_contract_blob_at_the_merge_base_is_refused(self):
        contract = self.widened_tracked_contract()
        self.refused(self.guard(contract=contract), "contract differs from its copy")
        blob = self.git("rev-parse", "main:docs/contract.md")
        loose = self.repo / ".git/objects" / blob[:2] / blob[2:]
        loose.chmod(0o644)
        data = contract.read_bytes()
        loose.write_bytes(zlib.compress(b"blob " + str(len(data)).encode() + b"\0" + data))
        self.unverified(self.guard(contract=contract))
        loose.unlink()
        self.unverified(self.guard(contract=contract))

    def test_a_head_tree_that_git_fsck_refuses_is_refused(self):
        blob = bytes.fromhex(self.git("rev-parse", "HEAD:README.md"))
        r = subprocess.run([*GIT, "hash-object", "-t", "tree", "-w", "--literally", "--stdin"], cwd=self.repo,
                           capture_output=True, input=b"100644 a.txt\0" + blob + b"100644 a.txt\0" + blob)
        head = self.git("commit-tree", r.stdout.decode().strip(), "-p", "HEAD", "-m", "duplicate entries")
        self.unverified(self.guard(head=head))

    def test_every_git_call_is_isolated_and_reads_come_from_the_verified_copy(self):
        self.write({"src/a.py": "a2\n"})
        self.commit("ok")
        contract = self.repo / "docs/guide.md"
        contract.write_text(CONTRACT)
        shim, log = self.d / "bin", self.d / "git.log"
        shim.mkdir()
        (shim / "git").write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$GIT_ALLOW_PROTOCOL|$GIT_NO_LAZY_FETCH|$GIT_NO_REPLACE_OBJECTS|$GIT_GRAFT_FILE|"
            f"$GIT_CONFIG_GLOBAL|$GIT_CONFIG_NOSYSTEM|$*\" >> '{log}'\nPATH='{os.environ['PATH']}' exec git \"$@\"\n")
        (shim / "git").chmod(0o755)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        r = self.guard("--allow-gate-edit", contract=contract, env={**env, "PATH": f"{shim}:{env['PATH']}"})
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = log.read_text().splitlines()
        for call in calls:
            self.assertTrue(call.startswith("file|1|1|/nonexistent/scope-guard-grafts|/dev/null|1|-C "), call)
            for flag in ("core.fsmonitor=false", "core.quotepath=off", "core.commitGraph=false"):
                self.assertIn(f"-c {flag} ", call)
        [fetch] = [c for c in calls if " fetch " in c]
        for flag in ("-c transfer.fsckObjects=true fetch", " --no-tags ", " --no-recurse-submodules ", f" -- {self.repo} "):
            self.assertIn(flag, fetch)
        self.assertNotIn("--depth", fetch)
        reads = {word: [c for c in calls if f" {word} " in c] for word in ("merge-base", "diff", "ls-tree", "cat-file")}
        for word, found in reads.items():
            self.assertTrue(found, word)
            for call in found:
                self.assertIn("/copy.git -c ", call)
        for flag in ("--no-renames", "--no-ext-diff", "--no-textconv", "--no-relative", "--ignore-submodules=none"):
            self.assertIn(f" {flag} ", reads["diff"][0])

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

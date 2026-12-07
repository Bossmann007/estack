"""Text budgets as a ratchet (SPEC D4 / section 8, first slice): each measured size must stay at or under
tests/budgets.json, and a PR may lower a budget but never raise it above the base branch's value.
Only skill text, root instructions, personal-term lines and file paths (scripts/check-public.sh) and the descriptions of
model-invocable skills are budgeted; new docs (SPEC, guide, CHANGELOG) are not. A skill is model-invocable
when its frontmatter lacks `disable-model-invocation: true`. User-only descriptions are not budgeted: SPEC 1.2
measured that they add no first-request tokens.
The `disable-model-invocation:` frontmatter line is not counted in the two line sums; every other line is.
A key that the base branch does not have yet starts at whatever value its PR sets."""
import importlib.util, json, os, re, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUDGETS = ROOT / "tests/budgets.json"
spec = importlib.util.spec_from_file_location("text_lint", ROOT / "scripts/text-lint.py")
tl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tl)
lint_spec = importlib.util.spec_from_file_location("skill_lint", ROOT / "scripts/skill-lint.py")
skill_lint = importlib.util.module_from_spec(lint_spec)
lint_spec.loader.exec_module(skill_lint)
ROOT_INSTRUCTIONS = ("AGENTS.md", "PROJECT.md", "claude/CLAUDE.md")


def model_invocable_descriptions(root):
    out = []
    for p in tl.tracked(root, "skills/*/SKILL.md"):
        if (root / p).is_file():
            fields = skill_lint.split_frontmatter((root / p).read_text(encoding="utf-8"))[0] or {}
            flag = re.sub(r"\s+#.*$", "", fields.get("disable-model-invocation", "")).strip("\"' ").lower()
            if flag != "true":
                out.append(fields.get("description", ""))
    return out


def personal_term_counts(root):
    r = subprocess.run(["bash", str(ROOT / "scripts/check-public.sh")], cwd=root, capture_output=True, text=True, errors="replace")
    m = re.search(r"^count: (\d+)$", r.stdout, re.M)
    n = re.search(r"^path_count: (\d+)$", r.stdout, re.M)
    assert m and n and r.returncode in (0, 1), f"check-public failed: rc={r.returncode} out={r.stdout!r} err={r.stderr!r}"
    return int(m.group(1)), int(n.group(1))


def counted_line_count(root, p):
    return len(skill_lint.without_flag((root / p).read_text(encoding="utf-8"))[0])


def measure(root=ROOT):
    descriptions = model_invocable_descriptions(root)
    term_lines, term_paths = personal_term_counts(root)
    return {
        "skill_md_lines": sum(counted_line_count(root, p)
                              for p in tl.tracked(root, "skills/*/SKILL.md") if (root / p).is_file()),
        "skills_md_lines": sum(counted_line_count(root, p)
                               for p in tl.tracked(root, "skills/**/*.md") if (root / p).is_file()),
        # A missing file counts 0 (SPEC PR 7b moves claude/ to the overlay).
        "root_instruction_bytes": sum((root / p).stat().st_size for p in ROOT_INSTRUCTIONS if (root / p).is_file()),
        "model_invocable_skills": len(descriptions),
        "always_loaded_description_chars": sum(len(d) for d in descriptions),
        "personal_term_lines": term_lines,
        "personal_term_paths": term_paths,
    }


def over(measured, budgets):
    return {k: (measured[k], budgets[k]) for k in budgets if measured[k] > budgets[k]}


def raised(budgets, base):
    return {k: (budgets[k], base[k]) for k in budgets if k in base and budgets[k] > base[k]}


def base_budgets(ref=None):
    ref = ref or os.environ.get("BUDGET_BASE_REF", "origin/master")
    r = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:tests/budgets.json"], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


class T(unittest.TestCase):
    def test_over_budget_fails_and_at_budget_passes(self):
        self.assertEqual(over({"a": 11}, {"a": 10}), {"a": (11, 10)})
        self.assertEqual(over({"a": 10}, {"a": 10}), {})

    def test_raising_a_budget_fails_and_lowering_passes(self):
        self.assertEqual(raised({"a": 11}, {"a": 10}), {"a": (11, 10)})
        self.assertEqual(raised({"a": 9}, {"a": 10}), {})

    def test_every_budget_key_is_ratcheted(self):
        budgets = json.loads(BUDGETS.read_text())
        measured = measure()
        for k in budgets:
            with self.subTest(k):
                self.assertEqual(raised({**budgets, k: budgets[k] + 1}, budgets), {k: (budgets[k] + 1, budgets[k])})
                self.assertEqual(over(measured, {**budgets, k: measured[k] - 1}), {k: (measured[k], measured[k] - 1)})

    def test_model_invocable_method_ignores_user_only_skills(self):
        import shutil, tempfile
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        skills = {
            "a": "---\nname: a\ndescription: >\n  one two\n  three\ndisable-model-invocation: false\n---\n",
            "b": "---\nname: b\ndescription: \"quoted\"\n---\n",
            "c": "---\nname: c\ndescription: user only text\ndisable-model-invocation: true\n---\n",
            "d": "no frontmatter\n",
            "e": "---\nname: e\ndescription: commented flag\ndisable-model-invocation: true  # internal\n---\n",
        }
        for name, text in skills.items():
            (d / f"skills/{name}").mkdir(parents=True)
            (d / f"skills/{name}/SKILL.md").write_text(text)
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        self.assertEqual(model_invocable_descriptions(d), ["one two three", "quoted", ""])

    def test_unresolvable_base_ref_fails_instead_of_skipping(self):
        from unittest import mock
        result = unittest.TestResult()
        with mock.patch.dict(os.environ, {"BUDGET_BASE_REF": "no-such-ref-xyz", "GITHUB_ACTIONS": ""}):
            T("test_budgets_never_raised_against_base").run(result)
        self.assertEqual((len(result.failures), len(result.skipped)), (1, 0))

    def _repo(self, skills):
        import shutil, tempfile
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        for name, text in skills.items():
            (d / f"skills/{name}").mkdir(parents=True, exist_ok=True)
            (d / f"skills/{name}/SKILL.md").write_text(text)
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        return d

    def test_flag_only_flip_leaves_line_counts_unchanged(self):
        head, body = "---\nname: a\ndescription: x\n", "---\n\nline one\nline two\n"
        counts = {}
        for flag in ("", "disable-model-invocation: false\n", "disable-model-invocation: true\n"):
            m = measure(self._repo({"a": head + flag + body}))
            counts[flag] = (m["skill_md_lines"], m["skills_md_lines"])
        self.assertEqual(len(set(counts.values())), 1, counts)
        self.assertEqual(counts[""], (7, 7))

    def test_a_body_line_named_like_the_flag_still_counts(self):
        head = "---\nname: a\ndescription: x\ndisable-model-invocation: true\n---\n"
        plain = measure(self._repo({"a": head + "line one\n"}))
        extra = measure(self._repo({"a": head + "line one\ndisable-model-invocation: true\n"}))
        self.assertEqual(extra["skill_md_lines"] - plain["skill_md_lines"], 1)
        self.assertEqual(extra["skills_md_lines"] - plain["skills_md_lines"], 1)

    def test_new_doc_outside_skills_is_not_budgeted(self):
        import shutil, tempfile
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        for p, text in {"skills/x/SKILL.md": "a\nb\n", "AGENTS.md": "a", "PROJECT.md": "", "claude/CLAUDE.md": ""}.items():
            (d / p).parent.mkdir(parents=True, exist_ok=True)
            (d / p).write_text(text)
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        before = measure(d)
        (d / "docs").mkdir()
        (d / "docs/SPEC.md").write_text("x" * 80000)
        subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
        self.assertEqual(measure(d), before)

    def test_kit_is_within_budget(self):
        budgets = json.loads(BUDGETS.read_text())
        measured = measure()
        self.assertEqual(set(budgets), set(measured))
        self.assertEqual(over(measured, budgets), {}, f"measured {measured}")

    def test_budgets_never_raised_against_base(self):
        base = base_budgets()
        if base is None and os.environ.get("BUDGET_BASE_REF"):
            self.fail(f"BUDGET_BASE_REF={os.environ['BUDGET_BASE_REF']} has no tests/budgets.json")
        if base is None:
            if os.environ.get("GITHUB_ACTIONS") and subprocess.run(
                ["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", "origin/master"], capture_output=True
            ).returncode != 0:
                self.fail("origin/master is missing: check out with fetch-depth 0")
            self.skipTest("origin/master has no tests/budgets.json yet")
        self.assertEqual(raised(json.loads(BUDGETS.read_text()), base), {})


if __name__ == "__main__":
    unittest.main()

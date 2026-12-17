import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def step(number):
    text = (ROOT / "skills/emode/SKILL.md").read_text()
    section = text.split("## 2. Large task", 1)[1].split("## 3. Verify", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith(f"{number}. ")]
    assert len(lines) == 1, lines
    return lines[0]


class T(unittest.TestCase):
    def test_foggy_work_starts_in_wayfinder_and_ends_in_the_spec(self):
        self.assertRegex(step(1), r"`wayfinder`[^.]*`SPEC\.md`")
        self.assertRegex(step(1), r"local-markdown")

    def test_spec_is_cut_into_vertical_slices_in_the_pstack_shape(self):
        spec = step(2)
        self.assertIn("playbooks/multi-phase-plan.md", spec)
        self.assertIn("Work that needs more than one PR: `SPEC.md`", spec)
        for rule in (r"depends on", r"vertical", r"one fresh context", r"[Pp]refactoring", r"no tracker issues"):
            self.assertRegex(spec, rule)

    def test_slices_are_written_before_the_single_approval(self):
        spec = step(2)
        self.assertIn("slices", spec)
        self.assertLess(spec.index("slices"), spec.index("Approve once"))
        self.assertRegex(spec, r"one Aprovar covers the spec and its slices")

    def test_parallel_slices_need_merged_blockers_and_disjoint_files(self):
        build = step(3)
        self.assertRegex(build, r"one slice = one worktree = one PR")
        self.assertRegex(build, r"depends on are merged")
        self.assertRegex(build, r"file lists do not overlap")

    def test_phase_row_points_to_the_slices(self):
        text = (ROOT / "skills/emode/SKILL.md").read_text()
        rows = [line for line in text.splitlines() if line.startswith("| Work across phases |")]
        self.assertEqual(len(rows), 1)
        self.assertRegex(rows[0], r"multi-phase-plan\.md.*§2.*slices")


if __name__ == "__main__":
    unittest.main()

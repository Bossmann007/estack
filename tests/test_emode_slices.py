import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def emode():
    return (ROOT / "skills/emode/SKILL.md").read_text()


def step(number):
    section = emode().split("## 2. Large task", 1)[1].split("## 3. Verify", 1)[0]
    lines = [line for line in section.splitlines() if line.startswith(f"{number}. ")]
    assert len(lines) == 1, lines
    return lines[0]


class T(unittest.TestCase):
    def test_foggy_work_starts_in_wayfinder_without_publishing(self):
        self.assertRegex(
            step(1),
            r"Goal still foggy and more than one session of decisions: `wayfinder` \(local-markdown tracker and nothing "
            r"pushed, unless \w+ approves issues and its `research/` branches\), whose \"Decisions so far\" feed step "
            r"2's `SPEC\.md`\.")

    def test_spec_lists_the_slices_in_the_pstack_shape(self):
        self.assertIn(
            "Work that needs more than one PR: `SPEC.md` also lists its slices in the shape of "
            "`playbooks/multi-phase-plan.md` (one section per PR: depends on, files, the one change, its check; no "
            "second plan file, no tracker issues).", step(2))

    def test_slice_is_vertical_and_fits_one_context(self):
        self.assertIn(
            " A slice is vertical (a thin, complete path through every layer it touches, verifiable alone) and fits "
            "one fresh context. Prefactoring is the first slice; a mechanical change too wide to land green at once "
            "goes expand, migrate in batches, contract.", step(2))

    def test_each_implementer_builds_one_slice(self):
        self.assertIn("a new session whose brief is `SPEC.md` and, when sliced, the one slice it builds", step(2))

    def test_slices_are_written_before_the_single_approval(self):
        spec = step(2)
        approval = "Approve once (one Aprovar covers the spec and its slices):"
        self.assertIn(approval, spec)
        self.assertLess(spec.index("also lists its slices"), spec.index(approval))

    def test_parallel_slices_need_merged_blockers_and_disjoint_files(self):
        self.assertIn(
            "Sliced work: one slice = one worktree = one PR; a slice starts when the slices it depends on are merged, "
            "and slices run in parallel only when their file lists do not overlap.", step(3))

    def test_new_scope_in_a_slice_needs_a_new_approval(self):
        self.assertIn(
            "not into this PR nor into an approved slice: adding or widening a slice after the Aprovar removes the "
            "`Approved:` line and asks again (step 2).", step(3))

    def test_phase_row_maps_the_playbook_go_to_the_single_approval(self):
        self.assertIn(
            "| Work across phases | `playbooks/multi-phase-plan.md`, written as the §2 slices in `SPEC.md`; its "
            "\"explicit go\" is the Aprovar |", emode().splitlines())


if __name__ == "__main__":
    unittest.main()

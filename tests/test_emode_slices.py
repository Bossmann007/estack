import re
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

    def test_third_round_of_one_family_stops_fixing_in_emode_and_worker(self):
        context = emode().split("## 6. Context", 1)[1].split("## Principles", 1)[0]
        for text in (context, (ROOT / "skills/emode/worker.md").read_text()):
            self.assertRegex(text, r"third review round on one PR .{0,20}a finding of the same family as earlier rounds")
            self.assertRegex(text, r"stop fixing, .*premise.*one alternative design.*accept and record the leftovers")

    def test_failures_section_sends_a_third_round_of_one_family_to_section_6(self):
        failures = emode().split("## Failures", 1)[1]
        self.assertIn("after two failed corrections, or a third review round in the same family, §6.", failures)

    def test_only_the_user_accepts_leftovers_and_risky_findings_keep_blocking(self):
        rule = ("Only the user accepts a leftover, never the requesting bot, and a relayed acceptance counts only with the "
                "user's own words quoted and what they were told; a security, data-loss or patient-data finding keeps "
                "blocking until it is fixed, redesigned so that it no longer reproduces, or accepted by the user after "
                "being told plainly that it is that kind of finding.")
        self.assertIn(rule, emode())
        self.assertIn(rule, " ".join((ROOT / "skills/emode/worker.md").read_text().split()))
        self.assertIn("brief of a fix round carries the round number and the earlier findings", emode())

    def test_no_kickoff_lifts_the_leftover_rule(self):
        worker = " ".join((ROOT / "skills/emode/worker.md").read_text().split())
        never = re.search(r"A kickoff can never lift (.*?) rules, and merge", worker).group(1)
        for name in ("data", "secrets", "drafts", "leftover"):
            self.assertRegex(never, rf"\b{name}\b")

    def test_built_includes_the_verify_skill_run(self):
        intro = emode().split("## 1. Size it", 1)[0]
        self.assertIn("plus the §3 verify skill run when one applies", intro)
        self.assertNotIn('report "built" when the check passes', emode())

    def test_verify_section_says_when_to_create_and_run_the_user_path_skill(self):
        section = emode().split("## 3. Verify", 1)[1].split("## 4. Route table", 1)[0]
        for rule in ("touches a process, command or screen that no test starts",
                     "not for a library, nor where an end-to-end test already starts the real process",
                     "before the first \"built\" of a user-visible change, create `.claude/skills/verify-<app>/`",
                     "every later user-visible change runs that skill",
                     "input typed the way the user writes it", "do not repeat what tests already cover"):
            self.assertIn(rule, section)


if __name__ == "__main__":
    unittest.main()

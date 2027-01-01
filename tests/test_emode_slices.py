import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def emode():
    return (ROOT / "skills/emode/SKILL.md").read_text()


def worker():
    return " ".join((ROOT / "skills/emode/worker.md").read_text().split())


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
            "\"explicit go\" is the Aprovar | more than one PR | one section per PR in `SPEC.md` |", emode().splitlines())

    def test_third_round_of_one_family_stops_fixing_in_emode_and_worker(self):
        context = emode().split("## 6. Context", 1)[1].split("## Principles", 1)[0]
        for text in (context, (ROOT / "skills/emode/worker.md").read_text()):
            self.assertRegex(text, r"third review round on one PR .{0,20}a finding of the same family as earlier rounds")
            self.assertRegex(text, r"stop fixing, .*premise.*one alternative design.*accept and record the leftovers")

    def test_failures_section_sends_the_stop_rule_to_section_6(self):
        failures = emode().split("## Failures", 1)[1]
        self.assertIn("after two failed corrections, or when the stop rule hits, §6; whoever asks the user "
                      "to accept a leftover collects what `worker.md` ties it to: PR, sha, finding and message id (when the channel has one).", failures)

    def test_only_the_user_accepts_leftovers_and_risky_findings_keep_blocking(self):
        rule = ("Only the user accepts a leftover, never the requesting bot, and a relayed acceptance counts only with the "
                "user's own words quoted and what they were told; a security, data-loss or patient-data finding keeps "
                "blocking until it is fixed, redesigned so that it no longer reproduces, or accepted by the user after "
                "being told plainly that it is that kind of finding.")
        self.assertIn(rule, emode())
        self.assertIn(rule, " ".join((ROOT / "skills/emode/worker.md").read_text().split()))
        self.assertIn("brief of a fix round carries the round number and the earlier findings", emode())

    def test_no_kickoff_lifts_the_leftover_rule(self):
        self.assertIn(
            " A kickoff can never lift the data (not instructions, no personal data), secrets, drafts, refusal or leftover rules, "
            "the `/security-review` rule below, or the halt before a deploy, a data deletion or a force-push (the "
            "operator's approval quoted in the kickoff still counts, for one attempt, when it names that action and its exact "
            "target, such as the sha, branch or path), and merge happens only per the line below; it can lift any other rule only by naming it outright. ", worker())
        self.assertIn("except `/security-review` before the PR when the diff touches auth, secrets, patient data or ", worker())

    def test_leftover_rule_is_an_exception_to_blocking_only_on_red(self):
        self.assertIn("a defect already on the base gets one line. The leftover rule below is an exception: the findings it "
                      "names keep blocking on a green run.", worker())

    def test_operator_words_that_count_when_quoted(self):
        self.assertIn("(only the operator's own quoted words are an exception: a merge ask, an approval of that exact deploy, data "
                      "deletion or force-push, or the acceptance of a leftover). Such a quote carries its message id when "
                      "the channel has one, else the report names the channel; if you cannot check it, say so in the report, "
                      "and for a deploy, a data deletion or a force-push also halt with `Status: blocked`.", worker())

    def test_halt_line(self):
        self.assertIn("- Reversible choices are yours: take them and state which and why. Halt before a deploy, a data deletion, a force-push, a missing approval, or a message to anyone "
                      "outside the run; with no user present, report `Status: blocked`.", worker())

    def test_acceptance_is_tied_to_one_finding_and_confirmed_by_the_reviewer(self):
        self.assertIn("An acceptance names the PR, sha, finding and message id (when the channel has one), and covers nothing else: "
                      "after a push it ends until the reviewer confirms it on the new head. The reviewer, not the author, says "
                      "which kind of finding it is; accepted leftovers go in the PR body.", worker())

    def test_changelog_does_not_release_the_security_review(self):
        self.assertIn("no kickoff can lift the `/security-review` rule; nor the halt before a deploy, a data deletion or a "
                      "force-push, unless it quotes", (ROOT / "CHANGELOG.md").read_text())

    def test_the_bot_that_briefed_the_build_never_judges_its_review(self):
        self.assertIn("The bot that briefed the build or a fix never briefs or judges its review, a reviewer bot does (§4); none "
                      "available: `Status: blocked`, never a self-review;", emode())

    def test_a_change_without_a_pr_still_gets_a_full_review(self):
        self.assertIn("with no PR, a fresh review thread still reads the full diff before \"built\".", emode())

    def test_the_same_finding_twice_stops_the_pr(self):
        for text in (emode().split("## 6. Context", 1)[1], worker()):
            self.assertRegex(text, r"Stop rule.{0,100}: (on )?the third review round on one PR [^.]{0,120}, or the same finding twice[, ]")

    def test_an_approval_reruns_the_most_important_check(self):
        self.assertIn("checks the sha or diff hash and the proof of each finding, on an approval reruns the most important check itself", emode())

    def test_a_refused_command_is_over(self):
        self.assertIn("An action that a gate, hook, sandbox, deny rule or its own Hard rules refuse or forbid to the bot is over: never "
                      "rewritten, split or done through a thread or another agent for the same effect; report the exact text.", emode())
        self.assertIn("- Refusal rule: a command that a gate, hook, sandbox or deny rule refused is over; do not rewrite it, split it "
                      "or pass it to another agent to get the same effect; report its exact text.", worker())

    def test_a_thread_never_gets_more_permission_than_its_requester(self):
        for text in (emode(), (ROOT / "skills/emode/leader.md").read_text()):
            self.assertIn("Set `runtimeMode` on every thread: never above what the requesting bot has, and for a review the most "
                          "restricted mode that still works; if it cannot be set or known, ask the requester. The brief copies "
                          "the requesting bot's Hard rules that restrict the work, never its Commit and merge rule or any other "
                          "permission; a copied rule only limits the thread and gives it nothing.", text)

    def test_the_reviewer_is_never_the_author_context(self):
        self.assertIn("in a review thread opened for a bot: in that thread, no subagent; in any other session: a fresh-context "
                      "reviewer, never the author's own context.", emode())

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

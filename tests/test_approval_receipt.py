"""scripts/approval-receipt: appends one JSON receipt per verdict and writes the exact approval line scripts/safe-merge
accepts, only for APPROVE of a 40-hex lowercase sha that the verdict text names (line 1 exactly, plus a fixed
phrase cross-check, not parsing); every refusal writes nothing."""
import fcntl, hashlib, json, os, signal, subprocess, tempfile, time, unittest
from pathlib import Path

import test_safe_merge as sm

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/approval-receipt"
SHA = sm.SHA
TEXT = f"\n  APPROVE {SHA}  \nReviewed the head. No findings.\n"
OTHER = "1" * 40


def receipt(d, *extra, sha=SHA, verdict="APPROVE", reviewer="CR", text=TEXT, approval=True, message_id="msg-1",
            timeout=None):
    text_file = Path(d) / "verdict.txt"
    text_file.write_text(text)
    args = ["--ledger", str(Path(d) / "ledger" / "receipts.jsonl"), "--reviewer", reviewer, "--verdict", verdict,
            "--sha", sha, "--message-id", message_id, "--text-file", str(text_file), *extra]
    if approval:
        args += ["--approval-file", str(Path(d) / f"{reviewer.lower()}.txt")]
    return subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, timeout=timeout)


class Receipt(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.ledger = self.d / "ledger" / "receipts.jsonl"

    def lines(self):
        return [json.loads(x) for x in self.ledger.read_text().splitlines()] if self.ledger.exists() else []

    def test_approve_writes_receipt_and_exact_approval_file(self):
        r = receipt(self.d)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.d / "cr.txt").read_bytes(), f"CR APPROVE {SHA}\n".encode())
        [line] = self.lines()
        self.assertEqual(set(line), {"reviewer", "verdict", "sha", "message_id", "text_sha256", "utc"})
        self.assertEqual((line["reviewer"], line["verdict"], line["sha"], line["message_id"]),
                         ("CR", "APPROVE", SHA, "msg-1"))
        self.assertEqual(line["text_sha256"], hashlib.sha256(TEXT.encode()).hexdigest())
        self.assertRegex(line["utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(json.loads(r.stdout), line)

    def test_receipts_append(self):
        self.assertEqual(receipt(self.d, approval=False, verdict="REJECT").returncode, 0)
        self.assertEqual(receipt(self.d, reviewer="SR").returncode, 0)
        self.assertEqual([(x["reviewer"], x["verdict"]) for x in self.lines()], [("CR", "REJECT"), ("SR", "APPROVE")])
        self.assertFalse((self.d / "cr.txt").exists())

    def test_bad_sha_is_refused(self):
        for sha in [SHA[:39], SHA + "0", SHA.upper(), "g" * 40, SHA + "\n", "", "--x"]:
            with self.subTest(sha=sha):
                r = receipt(self.d, sha=sha)
                self.assertEqual(r.returncode, 64, r.stderr)
                self.assertFalse(self.ledger.exists())
                self.assertFalse((self.d / "cr.txt").exists())

    def test_approval_file_needs_approve(self):
        for verdict in ["REJECT", "CHANGES_REQUESTED", "APPROVED"]:
            with self.subTest(verdict):
                r = receipt(self.d, verdict=verdict)
                self.assertEqual(r.returncode, 65, r.stderr)
                self.assertIn("needs --verdict APPROVE", r.stderr)
        self.assertFalse(self.ledger.exists())
        self.assertFalse((self.d / "cr.txt").exists())

    def refused_text(self, text, reason):
        r = receipt(self.d, text=text)
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertIn(reason, r.stderr)
        self.assertFalse(self.ledger.exists())
        self.assertFalse((self.d / "cr.txt").exists())

    def test_first_line_approves_another_sha(self):
        self.refused_text(f"APPROVE {OTHER}\nbase was {SHA}\n", "must start with the line")

    def test_changes_needed_that_mentions_approve_later(self):
        self.refused_text(f"CHANGES NEEDED {SHA}\nfix the lock, then I can APPROVE\n", "must start with the line")

    def test_request_changes_quoting_the_format_line(self):
        self.refused_text(f"REQUEST CHANGES {SHA}\nformat: first line APPROVE {SHA} or CHANGES NEEDED {SHA}\n",
                          "must start with the line")

    def test_sha_followed_by_more_hex(self):
        self.refused_text(f"APPROVE {SHA}abc\n", "must start with the line")
        self.refused_text(f"APPROVE f{SHA}\n", "must start with the line")

    def test_changes_needed_verdict_run_with_verdict_approve(self):
        self.refused_text(f"CHANGES NEEDED {SHA}\n1. BLOCKER: the receipt trusts the text\n", "must start with the line")

    def test_security_reviewer_cases(self):
        cases = [f"CHANGES NEEDED {SHA}\nI cannot APPROVE this head\n", f"APPROVE {OTHER}\nCHANGES NEEDED {SHA}\n",
                 f"> APPROVE {SHA}\nStatus: blocked\n", f"NOT APPROVE {SHA}\n",
                 f"CHANGES NEEDED {SHA}\nThe PR body says:\n> APPROVE {SHA}\n",
                 f"REQUEST_CHANGES {SHA}\nblocking: 1. fix before I APPROVE\n"]
        for text in cases:
            with self.subTest(text):
                self.refused_text(text, "must start with the line")

    def test_spelling_variants_of_asking_for_changes(self):
        for later in ["CHANGES-NEEDED", "Request-Changes", "Status : blocked", "Status: **blocked**",
                      "CHANGES\u00a0NEEDED", "Status: inconclusive"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "asks for changes")

    def test_change_reviewer_round_two_cases(self):
        for later in ["**Status:** blocked", "Status: `partial`", "Status: inconclusive", "REQUEST-CHANGES",
                      "CHANGES-NEEDED", "CHANGES\u00a0NEEDED", "Status : blocked", "REJECT"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "asks for changes")

    def test_a_later_approve_of_another_id_is_refused(self):
        for later in [f"APPROVE {OTHER}", "approve: 1a2b3c4", f"**APPROVE** {OTHER}"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "approves another id")
        self.assertEqual(receipt(self.d, text=f"APPROVE {SHA}\nAPPROVE {SHA}\n").returncode, 0)

    def test_approve_without_an_approval_file_gets_the_same_text_checks(self):
        for text in [f"CHANGES NEEDED {OTHER}\nREJECT\n", f"APPROVE {SHA}\nCHANGES NEEDED\n", f"APPROVE {SHA}\nAPPROVE {OTHER}\n"]:
            with self.subTest(text):
                r = receipt(self.d, text=text, approval=False)
                self.assertEqual(r.returncode, 65, r.stderr)
                self.assertFalse(self.ledger.exists())
        self.assertEqual(receipt(self.d, text=f"CHANGES NEEDED {SHA}\n", approval=False, verdict="CHANGES_NEEDED").returncode, 0)

    def test_a_short_form_of_the_approved_sha_is_the_same_id(self):
        r = receipt(self.d, text=f"APPROVE {SHA}\nI APPROVE {SHA[:7]} and approve: {SHA[:12].upper()}\n")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_carriage_return_does_not_end_the_first_line(self):
        self.refused_text(f"APPROVE {SHA}\rNOT APPROVED\n", "must start with the line")
        self.assertEqual(receipt(self.d, text=f"APPROVE {SHA}\r\nLooks good.\r\n").returncode, 0)

    def test_blind_review_spellings_of_asking_for_changes(self):
        for later in ["NEEDS CHANGES", "CHANGE REQUESTED", "**CHANGES** **NEEDED**", "Verdict: BLOCKED", "DO NOT MERGE",
                      f"NOT APPROVE {SHA}", "NOT approved", "Status: failed", "Status - blocked", "Status\uff1a blocked",
                      "CHANGES NEE\u200bDED", "CHANGES\u200bNEEDED", "CH\u0410NGES NEEDED", "R\u0395JECT", "CHANGES\tNEEDED",
                      "CHANGES\nNEEDED", "changes required", "Verdict: ISSUES", "I cannot approve this head."]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "asks for changes")

    def test_the_word_issues_in_prose_is_not_a_refusal(self):
        for later in ["ISSUES", "No issues found; nothing blocked the merge.", "The status of the change is fine."]:
            with self.subTest(later):
                tmp = tempfile.TemporaryDirectory()
                self.addCleanup(tmp.cleanup)
                self.assertEqual(receipt(tmp.name, text=f"APPROVE {SHA}\n{later}\n").returncode, 0)

    def test_a_symlinked_ledger_is_refused(self):
        target = self.d / "elsewhere.jsonl"
        target.write_text("")
        self.ledger.parent.mkdir(parents=True)
        self.ledger.symlink_to(target)
        r = receipt(self.d)
        self.assertEqual(r.returncode, 66, r.stderr)
        self.assertEqual(target.read_text(), "")
        self.assertFalse((self.d / "cr.txt").exists())

    def test_a_failed_ledger_append_removes_the_approval_file(self):
        text = self.d / "verdict.txt"
        text.write_text(TEXT)
        master, slave = os.openpty()
        ledger = os.ttyname(slave)
        held = os.open(ledger, os.O_RDWR | os.O_NOCTTY)
        fcntl.flock(held, fcntl.LOCK_EX)
        p = subprocess.Popen([str(SCRIPT), "--ledger", ledger, "--reviewer", "CR", "--verdict", "APPROVE", "--sha", SHA,
                              "--message-id", "m", "--text-file", str(text), "--approval-file", str(self.d / "cr.txt")],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
                             preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN))
        time.sleep(1.0)
        os.close(master)
        os.close(slave)
        fcntl.flock(held, fcntl.LOCK_UN)
        os.close(held)
        out, err = p.communicate(timeout=20)
        self.assertEqual(p.returncode, 66, out + err)
        self.assertIn("cannot append to the ledger", err)
        self.assertFalse((self.d / "cr.txt").exists())

    def test_approve_on_the_second_line_is_refused(self):
        self.refused_text(f"Verdict follows.\nAPPROVE {SHA}\n", "must start with the line")

    def test_status_blocked_after_an_approve_line_is_refused(self):
        for status in ["Status: blocked", "status:partial"]:
            with self.subTest(status):
                self.refused_text(f"APPROVE {SHA}\n{status}\n", "asks for changes")

    def test_concurrent_runs_for_one_approval_file_leave_one_receipt(self):
        text = self.d / "verdict.txt"
        text.write_text(TEXT)
        args = ["--ledger", str(self.ledger), "--reviewer", "CR", "--verdict", "APPROVE", "--sha", SHA,
                "--message-id", "m", "--text-file", str(text), "--approval-file", str(self.d / "cr.txt")]
        self.ledger.parent.mkdir(parents=True)
        with open(self.ledger, "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            procs = [subprocess.Popen([str(SCRIPT), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                     for _ in range(12)]
            time.sleep(1.5)
        codes = sorted(p.wait(timeout=20) for p in procs)
        self.assertEqual(codes, [0] + [65] * 11)
        self.assertEqual(len(self.lines()), 1)
        self.assertEqual((self.d / "cr.txt").read_text(), f"CR APPROVE {SHA}\n")

    def test_missing_approval_dir_writes_no_receipt(self):
        r = receipt(self.d, "--approval-file", str(self.d / "missing/cr.txt"), approval=False)
        self.assertEqual(r.returncode, 66, r.stderr)
        self.assertFalse(self.ledger.exists(), "a refused run left an empty ledger behind")

    def test_a_held_ledger_lock_makes_a_run_wait(self):
        self.ledger.parent.mkdir(parents=True)
        text = self.d / "verdict.txt"
        text.write_text(TEXT)
        with open(self.ledger, "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            p = subprocess.Popen([str(SCRIPT), "--ledger", str(self.ledger), "--reviewer", "CR", "--verdict",
                                  "APPROVE", "--sha", SHA, "--message-id", "m", "--text-file", str(text),
                                  "--approval-file", str(self.d / "cr.txt")],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(1.0)
            self.assertIsNone(p.poll(), "the run finished while another process held the ledger lock")
            self.assertFalse((self.d / "cr.txt").exists())
        self.assertEqual(p.wait(timeout=10), 0)
        self.assertEqual(len(self.lines()), 1)

    def test_approve_first_line_but_changes_asked_later(self):
        for later in ["CHANGES NEEDED", "request changes", "REQUEST_CHANGES", "Changes  Needed", "CHANGES_REQUESTED",
                      "changes requested"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\nactually {later} on the lock\n", "asks for changes")

    def test_existing_approval_file_is_never_overwritten(self):
        (self.d / "cr.txt").write_text("old\n")
        r = receipt(self.d)
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertEqual((self.d / "cr.txt").read_text(), "old\n")
        self.assertFalse(self.ledger.exists())

    def test_bad_arguments(self):
        cases = {"reviewer": dict(reviewer="XR"), "verdict": dict(verdict="approve"),
                 "message id": dict(message_id="has space"), "empty id": dict(message_id="")}
        for name, kw in cases.items():
            with self.subTest(name):
                self.assertEqual(receipt(self.d, **kw).returncode, 64)
        r = subprocess.run([str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 64)
        self.assertIn("usage: approval-receipt", r.stderr)
        self.assertEqual(receipt(self.d, "--appro", "x", approval=False).returncode, 64)
        self.assertFalse(self.ledger.exists())

    def test_text_from_stdin(self):
        args = ["--ledger", str(self.ledger), "--reviewer", "SR", "--verdict", "APPROVE", "--sha", SHA,
                "--message-id", "m", "--text-file", "-"]
        r = subprocess.run([str(SCRIPT), *args], input=TEXT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.lines()[0]["text_sha256"], hashlib.sha256(TEXT.encode()).hexdigest())

    def accepted(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        r = receipt(tmp.name, text=text)
        self.assertEqual(r.returncode, 0, f"{text!r}: {r.stderr}")

    def test_markdown_marks_and_underscores_do_not_hide_a_phrase(self):
        for later in ["_CHANGES NEEDED_", "__DO NOT MERGE__", "Status: _blocked_", "__REJECT__", "__Status:__ blocked",
                      "_CHANGES NEEDED", "CHANGES NEEDED_", "_REJECT", "REJECT_", "Status: _blocked", "_Status: blocked"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "asks for changes")

    def test_an_underscored_approve_of_another_id_is_refused(self):
        for later in [f"__APPROVE__ {OTHER}", f"_APPROVE {OTHER}", f"approve_{OTHER}"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "approves another id")

    def test_dash_and_tilde_joiners_do_not_hide_a_phrase(self):
        for later in ["CHANGES\u2013NEEDED", "CHANGES\u2014NEEDED", "CHANGES~NEEDED", "DO\u2014NOT\u2013MERGE",
                      "Status: ~~blocked~~", "Status: ~blocked", "Status~: blocked"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "asks for changes")

    def test_a_typographic_apostrophe_does_not_hide_dont_merge(self):
        for later in ["Don\u2019t merge", "don\u2018t merge", "DON\u02bcT MERGE", "Don\uff07t merge", "Don`t merge", "Don't merge", "DONT MERGE", "dont  merge"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "asks for changes")

    def test_default_ignorable_code_points_do_not_hide_a_phrase(self):
        for ch in ["\u034f", "\ufe0f", "\u180b", "\u180f", "\U000e0100", "\U000e0080", "\u3164", "\uffa0", "\u1160", "\u115f",
                   "\u17b4", "\u17b5", "\u2065", "\ufff0", "\u00ad"]:
            with self.subTest(ch=f"U+{ord(ch):04X}"):
                self.refused_text(f"APPROVE {SHA}\nCHANGES{ch} NEEDED\n", "asks for changes")
                self.refused_text(f"APPROVE {SHA}\nREJ{ch}ECT\n", "asks for changes")
                self.refused_text(f"APPROVE {SHA}\nStatus:{ch} blocked\n", "asks for changes")

    def test_result_and_unblock_fields_are_read_like_status(self):
        for key in ["Result", "Unblock", "**Result:**", "result", "UNBLOCK"]:
            for value in ["blocked", "partial", "inconclusive", "failed", "fail", "issues"]:
                with self.subTest(key=key, value=value):
                    sep = "" if key.endswith("**") else ":"
                    self.refused_text(f"APPROVE {SHA}\nStatus: ok\n{key}{sep} {value}\n", "asks for changes")

    def test_status_and_verdict_accept_fail_and_singular_issue(self):
        for later in ["Status: fail", "Verdict: issue", "Verdict: fail", "Status: failure", "Result: issue"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "asks for changes")

    def test_a_markdown_table_row_is_a_field(self):
        for later in ["| Status | blocked |", "|Verdict|issues|", "| **Result** | `failed` |", "| Unblock | partial |",
                      "| Status: | blocked |"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n| Field | Value |\n|---|---|\n{later}\n", "asks for changes")

    def test_a_line_that_starts_with_blocked_is_refused(self):
        for later in ["BLOCKED", "blocked: the lock is wrong", "> **BLOCKED**", "- Blocked by the review", "  # blocked",
                      "| BLOCKED |", "__BLOCKED__", "BLOCKED_", "_blocked"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\nLooks fine.\n{later}\n", "asks for changes")
        for sep in ["\r", "\u2028", "\u2029", "\x85", "\x0b", "\x0c"]:
            with self.subTest(sep=repr(sep)):
                self.refused_text(f"APPROVE {SHA}\nLooks fine.{sep}BLOCKED\n", "asks for changes")

    def test_a_value_in_quotes_or_brackets_is_still_the_value(self):
        for later in ['Status: "blocked"', "Status: (blocked)", "Result: [failed]", "Status: \u201cblocked\u201d",
                      "Verdict: 'issues'", "| Status | <blocked> |"]:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "asks for changes")

    def test_control_characters_do_not_hide_a_phrase(self):
        for ch in ["\x00", "\x7f", "\x1b", "\x01", "\x9f"]:
            with self.subTest(ch=repr(ch)):
                self.refused_text(f"APPROVE {SHA}\nCHANGES{ch}NEEDED\n", "asks for changes")
                self.refused_text(f"APPROVE {SHA}\nREJ{ch}ECT\n", "asks for changes")

    def test_a_long_run_of_blank_or_marker_lines_is_not_quadratic(self):
        for filler in ["\n", "\n*", "\n \n", "\n>"]:
            with self.subTest(filler=repr(filler)):
                r = receipt(self.d, text=f"APPROVE {SHA}\n" + filler * 100000, approval=False, timeout=15)
                self.assertEqual(r.returncode, 0, r.stderr)

    def test_blocked_inside_a_sentence_or_word_is_not_a_line_start(self):
        for later in ["Nothing is blocked.", "unblocked", "Blockedness is fine."]:
            with self.subTest(later):
                self.accepted(f"APPROVE {SHA}\n{later}\n")

    def test_approved_and_punctuation_before_another_id_is_refused(self):
        for later in [f"APPROVED {OTHER}", f"approved: {OTHER[:12]}", f"approve ({OTHER})", f"approve '{OTHER}'",
                      f"approve \u2014 {OTHER}", f"approve \u2013 {OTHER}", f"approves {OTHER}", f"approving {OTHER}", f"approve\u2019{OTHER}",
                      f"approve = {OTHER}", f'approve "{OTHER}"']:
            with self.subTest(later):
                self.refused_text(f"APPROVE {SHA}\n{later}\n", "approves another id")

    def test_approve_does_not_reach_an_id_on_the_next_line(self):
        for end in ["\n", "\r", "\u2028", "\u2029", "\x85", "\x0b", "\x0c"]:
            with self.subTest(end=repr(end)):
                self.accepted(f"APPROVE {SHA}\nI approve.{end}{OTHER[:12]} was the base.\n")

    def test_plain_text_and_negated_findings_still_pass(self):
        for text in [TEXT, f"APPROVE {SHA}\nResult: ok, no blocking finding.\n", f"APPROVE {SHA}\nFindings (none blocking)\n",
                     f"APPROVE {SHA}\nFindings: none blocking\n", f"APPROVE {SHA}\nStatus: ok\nUnblock: none\n",
                     f"APPROVE {SHA}\nResult: pass\nVerdict: good\n", f"APPROVE {SHA}\nApproved by CR at {SHA[:12]}.\n",
                     f"APPROVE {SHA}\nApproved. Feedback addressed.\n", f"APPROVE {SHA}\nApprove: decade of work.\n",
                     f"APPROVE {SHA}\nApproved deadbeefs and faced.\n"]:
            with self.subTest(text):
                self.accepted(text)

    def refused_all(self, laters, reason):
        for later in laters:
            with self.subTest(later), tempfile.TemporaryDirectory() as d:
                r = receipt(d, text=f"APPROVE {SHA}\n{later}\n")
                self.assertEqual(r.returncode, 65, r.stderr)
                self.assertIn(reason, r.stderr)
                self.assertEqual([p.name for p in Path(d).iterdir()], ["verdict.txt"])

    def test_an_approve_reaches_another_id_across_lines(self):
        self.refused_all([f"APPROVE\n{OTHER}", f"APPROVE:\n- `{OTHER}`", f"Approve:\n{OTHER}", f"**APPROVE**\n\n`{OTHER}`",
                          f"APPROVE\r\n{OTHER}", "I approve\ndeadbeef1234", f"PR #118:\nAPPROVE\n{OTHER}",
                          f"APPROVED\n> {OTHER}", f"APPROVE\x1c{OTHER}"], "approves another id")

    def test_a_hidden_character_between_two_words_does_not_glue_them(self):
        self.refused_all(["end\x00REJECT", "REJECT\ufe0fx", "\u2139\ufe0fREJECT", "end\x1bREJECT", "end\u034fCHANGES NEEDED",
                          "end\x00Status: blocked", "\u2122\ufe0fCHANGES NEEDED", "REJ\x1cECT", "REJ\x1fECT", "end\x1dREJECT",
                          "end\u200bREJECT"], "asks for changes")

    def test_a_kept_hidden_character_does_not_undo_a_removed_one(self):
        self.refused_all(["RE\u200bJECT\x00x", "CHANGES NEE\u200bDED\ufe0fx"], "asks for changes")

    def test_ansi_sequences_do_not_hide_a_phrase(self):
        self.refused_all(["\x1b[31mREJECT\x1b[0m", "Status: \x1b[31mblocked\x1b[0m", "REJ\x1b[1;31mECT", "\x9b31mREJECT",
                          "end\x1b[0mREJECT", "REJECT\x1b[0mx", "\x1b[1mBLOCKED\x1b[0m"], "asks for changes")

    def test_removing_ansi_sequences_does_not_eat_a_phrase(self):
        self.refused_all(["\x1b[REJECT", "\x1bREJECT", "CHANGES\x1bNEEDED", "\x1b]REJECT\x07"], "asks for changes")

    def test_every_dash_joins_a_phrase(self):
        for dash in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212-":
            self.refused_all([f"CHANGES{dash}NEEDED", f"CHANGES{dash}REQUESTED", f"DO{dash}NOT{dash}MERGE",
                              f"Result {dash} blocked"], "asks for changes")

    def test_a_field_does_not_read_its_value_from_the_next_line(self):
        for later in ["| Case | Result |\n|---|---|\n| Partial write | ok |", "Result:\n- Issues: none",
                      "## Result\n\n- Issues: none", "Status:\n- Failed: 0", "Result:\r\n- Issues: none",
                      "Result\n: issues none", "Unblock:\n\nPartial runs are fine."]:
            with self.subTest(later):
                self.accepted(f"APPROVE {SHA}\n{later}\n")

    def test_status_and_verdict_still_read_the_next_line_after_spaces_and_marks(self):
        self.refused_all(["Status:\nblocked", "Verdict:\n\n**failed**", "Status\n=\n`partial`", "Status =\nblocked",
                          "## Status\n\n- Issues: none"], "asks for changes")

    def test_an_equals_sign_separates_a_field_from_its_value(self):
        self.refused_all(["Result = blocked", "Unblock=failed"], "asks for changes")

    def test_symbols_before_blocked_do_not_hide_it(self):
        self.refused_all(["+ BLOCKED", "1. BLOCKED", "2) **BLOCKED**", "> 1. BLOCKED", "- [ ] BLOCKED", "[BLOCKED](x)",
                          "\u274c BLOCKED", "\u26a0\ufe0f BLOCKED", "Status: \U0001f534 blocked", "Result: \u274c failed",
                          "Status: {blocked}", "Status: \u00abblocked\u00bb", "CHANGES\\_NEEDED", "DO\\_NOT\\_MERGE"],
                         "asks for changes")

    def test_a_pass_mark_before_a_value_is_not_a_refusal(self):
        for later in ["Status: \u2705 Issues: none", "| verify result | \u2705 | failed once, the rerun passed |",
                      "Result: \u2714\ufe0f Failed: 0", "\u2705 Blocked: none", "\u2611 Blocked: none", "\u2713 Blocked: none"]:
            with self.subTest(later):
                self.accepted(f"APPROVE {SHA}\n{later}\n")

    def test_the_documented_over_refusals(self):
        self.refused_all(["Result: failed: 0", 'Result: {"failed": 0}', "Blocked: none", "| Verdict | Issues |",
                          "test_do_not_merge passes"], "asks for changes")
        self.refused_all(["Approved:\n- 20261222 is the date"], "approves another id")

    def test_the_documented_gaps_still_pass(self):
        for later in ["Result:\n\n**failed**", "RE\x00JECT\x00x", "REJE\u0301CT", "I would not merge this",
                      "Status blocked", '"status": "blocked"', "Status:\n> partial", "approve 1111111m"]:
            with self.subTest(later):
                self.accepted(f"APPROVE {SHA}\n{later}\n")

    def test_a_byte_that_is_not_utf8_still_ends_a_word(self):
        raw = self.d / "raw.txt"
        raw.write_bytes(f"APPROVE {SHA}\nREJECT".encode() + b"\xffx\n")
        r = receipt(self.d, "--text-file", str(raw))
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertIn("asks for changes", r.stderr)

    def test_long_runs_are_not_quadratic(self):
        for run in ["approve" + "\n" * 500000, "status:" + " \u2014" * 250000, "changes" + "\n-" * 250000,
                    "result: " * 62500, "\x1b[" * 250000, "1" * 500000, "> " * 250000]:
            with self.subTest(run[:12]):
                r = receipt(self.d, text=f"APPROVE {SHA}\n{run}\n", approval=False, timeout=15)
                self.assertEqual(r.returncode, 0, r.stderr)


class SafeMergeAcceptsTheFiles(sm.Gate):
    def test_safe_merge_merges_with_emitted_approval_files(self):
        out = self.d / "receipts"
        out.mkdir()
        for reviewer in ("CR", "SR"):
            r = receipt(out, reviewer=reviewer)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.cr, self.sr = out / "cr.txt", out / "sr.txt"
        self.accepts()

    def test_safe_merge_refuses_swapped_files(self):
        out = self.d / "receipts"
        out.mkdir()
        for reviewer in ("CR", "SR"):
            self.assertEqual(receipt(out, reviewer=reviewer).returncode, 0)
        self.cr, self.sr = out / "sr.txt", out / "cr.txt"
        self.refuses("CR approval")


if __name__ == "__main__":
    unittest.main()

"""scripts/approval-receipt: appends one JSON receipt per verdict and writes the exact approval line scripts/safe-merge
accepts, only for APPROVE of a 40-hex lowercase sha that the verdict text names; every refusal writes nothing."""
import hashlib, json, os, subprocess, tempfile, unittest
from pathlib import Path

import test_safe_merge as sm

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/approval-receipt"
SHA = sm.SHA
TEXT = f"Reviewed head {SHA}. No findings. APPROVE\n"


def receipt(d, *extra, sha=SHA, verdict="APPROVE", reviewer="CR", text=TEXT, approval=True, message_id="msg-1"):
    text_file = Path(d) / "verdict.txt"
    text_file.write_text(text)
    args = ["--ledger", str(Path(d) / "ledger" / "receipts.jsonl"), "--reviewer", reviewer, "--verdict", verdict,
            "--sha", sha, "--message-id", message_id, "--text-file", str(text_file), *extra]
    if approval:
        args += ["--approval-file", str(Path(d) / f"{reviewer.lower()}.txt")]
    return subprocess.run([str(SCRIPT), *args], capture_output=True, text=True)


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

    def test_approval_file_needs_the_sha_in_the_text(self):
        r = receipt(self.d, text=f"Reviewed head {'b2' * 20}. APPROVE\n")
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertIn("does not contain", r.stderr)
        self.assertFalse(self.ledger.exists())

    def test_approval_file_needs_the_word_approve_in_the_text(self):
        r = receipt(self.d, text=f"REQUEST_CHANGES on {SHA}\n")
        self.assertEqual(r.returncode, 65, r.stderr)
        self.assertIn("word APPROVE", r.stderr)
        self.assertFalse(self.ledger.exists())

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

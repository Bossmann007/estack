import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class T(unittest.TestCase):
    def test_step_1_reads_a_style_guide_by_path_and_the_parity_case_grades_that_read(self):
        skill = (ROOT / "skills/retro/SKILL.md").read_text()
        step = next(line for line in skill.splitlines() if line.startswith("1. "))
        self.assertNotIn("Skill tool", skill)
        self.assertNotIn("writing-for-agents", skill)
        self.assertIn("/skills/technical-writing/SKILL.md", step)
        case = (ROOT / "evals/parity/retro/positive/case.yaml").read_text()
        self.assertIn("tool: Read", case)
        self.assertRegex(step, re.search(r"input_match: '([^']+)'", case).group(1))

    def test_evidence_never_quotes_a_secret_or_patient_data(self):
        skill = (ROOT / "skills/retro/SKILL.md").read_text()
        step = next(line for line in skill.splitlines() if line.startswith("3. "))
        self.assertIn("Never quote a secret or patient data as evidence: cite where it is and what kind it is, without the "
                      "value, and say that a secret must be rotated.", step)


if __name__ == "__main__":
    unittest.main()

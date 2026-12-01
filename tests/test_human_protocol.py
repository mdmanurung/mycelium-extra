"""Run: python3.12 tests/test_human_protocol.py

Checks the draft human-study protocol in tests/eval/protocol/human/protocol.md.
Each check is a function of the text, so a planted copy can be tested for red.
"""

import re
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDER = HERE / "eval" / "protocol" / "human"
PROTOCOL = FOLDER / "protocol.md"
IDS = [f"C-{n:02d}" for n in range(1, 18)]
PLACEHOLDERS = [
    "TODO-C-13",
    "TODO-C-14",
    "TODO-C-16-MODEL",
    "TODO-C-07-PERIOD",
    "TODO-C-17-LEVEL",
]
MODEL_BITS = ["glmer", "(1 | participant)", "(1 | scenario)", "nAGQ = 1"]
DOCUMENTS = {
    "protocol.md",
    "ethics-question.md",
    "information-sheet.md",
    "consent-form.md",
    "invitation.md",
    "decision-form.md",
    "scenario-brief.md",
}


def missing_ids(text):
    return [i for i in IDS if i not in text]


def first_line_is_draft(text):
    return text.splitlines()[0].startswith("DRAFT")


def missing_placeholders(text):
    return [p for p in PLACEHOLDERS if p not in text]


def missing_model_bits(text):
    return [b for b in MODEL_BITS if b not in text]


def has_sizes(text):
    return "12 confirmatory (3 per sequence) and 3 pilot" in text


def has_open_section(text):
    return bool(re.search(r"^#+\s*Open before hashing", text, re.M))


def comparator_ok(text):
    line = next((x for x in text.splitlines() if x.startswith("Comparator")), "")
    return "plain Claude Code" in line and "Mycelium alone" not in line


def settled_part(text):
    return text.split("## Open before hashing")[0]


def period_and_level_stay_open(text):
    """The period formula and the interval level stay out of settled text."""
    settled = settled_part(text)
    for m in re.finditer(r"\+ period", settled):
        if "Proposal from c-study.md section 7, not decided" not in settled[: m.start()]:
            return False
    return "95%" not in settled and "TODO-C-07-PERIOD" in settled


def claim_verbatim(text):
    return (
        "than researchers using the same agent without it." in text
        and "without it\" as plain Claude Code" in text
    )


def keeps_threat_clauses(text):
    needed = [
        "The scenario families come from the tool's own defect catalogue",
        "6 defect scenarios on 2 fixtures",
        "Scenario as a random effect; held-out scenarios",
    ]
    return all(n in text for n in needed)


def open_items_listed(text):
    open_part = text.split("## Open before hashing")[-1]
    needed = ["estimand", "Wald or profile", "kappa", "id-to-condition", "pilot participants are not reused"]
    return [n for n in needed if n not in open_part]


def hash_files(folder):
    return [p.name for p in folder.glob("*.sha256")]


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.text = PROTOCOL.read_text()

    def test_ids(self):
        self.assertEqual(missing_ids(self.text), [])

    def test_first_line(self):
        self.assertTrue(first_line_is_draft(self.text))

    def test_placeholders(self):
        self.assertEqual(missing_placeholders(self.text), [])

    def test_model_terms(self):
        self.assertEqual(missing_model_bits(self.text), [])

    def test_sizes(self):
        self.assertTrue(has_sizes(self.text))

    def test_open_section(self):
        self.assertTrue(has_open_section(self.text))

    def test_comparator(self):
        self.assertTrue(comparator_ok(self.text))

    def test_no_hash_file(self):
        self.assertEqual(hash_files(FOLDER), [])

    def test_seven_documents(self):
        self.assertEqual({p.name for p in FOLDER.glob("*.md")}, DOCUMENTS)

    def test_period_and_level_open(self):
        self.assertTrue(period_and_level_stay_open(self.text))

    def test_claim_verbatim(self):
        self.assertTrue(claim_verbatim(self.text))

    def test_threat_clauses(self):
        self.assertTrue(keeps_threat_clauses(self.text))

    def test_open_items(self):
        self.assertEqual(open_items_listed(self.text), [])

    def test_pilot_not_reused_is_not_settled(self):
        self.assertNotIn("Pilot participants are not reused", settled_part(self.text))

    def test_planted_cases_are_red(self):
        t = self.text
        self.assertIn("C-08", missing_ids(t.replace("C-08", "")))
        self.assertFalse(first_line_is_draft("# Protocol\n" + t))
        self.assertIn("TODO-C-14", missing_placeholders(t.replace("TODO-C-14", "")))
        self.assertIn("glmer", missing_model_bits(t.replace("glmer", "lm")))
        self.assertFalse(has_open_section(t.replace("Open before hashing", "Notes")))
        self.assertFalse(comparator_ok(t.replace("plain Claude Code", "Mycelium alone")))
        self.assertFalse(has_sizes(t.replace("12 confirmatory (3 per sequence)", "12 confirmatory participants")))
        self.assertFalse(has_sizes(t.replace("and 3 pilot", "and 4 pilot")))
        self.assertFalse(
            period_and_level_stay_open(t.replace("## Claim and", "caught ~ condition + period\n\n## Claim and"))
        )
        self.assertFalse(period_and_level_stay_open(t.replace("TODO-C-17-LEVEL`.", "95% two-sided.", 1)))
        self.assertFalse(claim_verbatim(t.replace("same agent without it", "plain Claude Code")))
        self.assertFalse(keeps_threat_clauses(t.replace("held-out scenarios", "")))
        self.assertIn("kappa", open_items_listed(t.replace("kappa", "agreement")))


if __name__ == "__main__":
    unittest.main()

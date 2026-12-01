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
    confirmatory = re.search(r"\b12\b[^\n]*confirmatory", text)
    pilot = re.search(r"\b3\b[^\n]*pilot", text)
    return bool(confirmatory) and bool(pilot)


def has_open_section(text):
    return bool(re.search(r"^#+\s*Open before hashing", text, re.M))


def comparator_ok(text):
    line = next((x for x in text.splitlines() if x.startswith("Comparator")), "")
    return "plain Claude Code" in line and "Mycelium alone" not in line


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

    def test_planted_cases_are_red(self):
        t = self.text
        self.assertIn("C-08", missing_ids(t.replace("C-08", "")))
        self.assertFalse(first_line_is_draft("# Protocol\n" + t))
        self.assertIn("TODO-C-14", missing_placeholders(t.replace("TODO-C-14", "")))
        self.assertIn("glmer", missing_model_bits(t.replace("glmer", "lm")))
        self.assertFalse(has_open_section(t.replace("Open before hashing", "Notes")))
        self.assertFalse(comparator_ok(t.replace("plain Claude Code", "Mycelium alone")))


if __name__ == "__main__":
    unittest.main()

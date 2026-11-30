"""Run: python3 skills/verify/tests/test_first_use_text.py

RS-09 (1.0 review R4-06): the report's summary rows are cut at a word, never in the middle of one.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(PLUGIN, "hooks"))
sys.dont_write_bytecode = True
import gate  # noqa: E402


class CutTest(unittest.TestCase):
    def setUp(self):
        self.verify = gate.load_verify()

    def test_a_cut_ends_at_a_word(self):
        text = "Output summary.tsv does not exist; whether a later step wrote it is not known here at all"
        for limit in range(20, len(text)):
            cut = self.verify.cut(text, limit)
            self.assertLessEqual(len(cut), limit, limit)
            if cut != text:
                self.assertTrue(cut.endswith("…"), cut)
                body = cut[:-1]
                self.assertTrue(text.startswith(body), cut)
                self.assertIn(text[len(body):len(body) + 1], (" ", ";", ","), (limit, cut))

    def test_a_single_long_word_is_still_cut_hard(self):
        self.assertEqual(self.verify.cut("x" * 300, 50), "x" * 49 + "…")

    def test_a_short_text_is_unchanged(self):
        self.assertEqual(self.verify.cut("short text", 120), "short text")


if __name__ == "__main__":
    unittest.main()

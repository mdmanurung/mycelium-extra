"""The README and control-model claims name the command forms the gate reads (RB-13).

    python3.12 tests/test_claim_scope.py
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def text(*parts):
    with open(os.path.join(REPO, *parts), encoding="utf-8") as handle:
        return " ".join(handle.read().split())


class ClaimScope(unittest.TestCase):
    def test_readme_scopes_the_denial_and_links_limits(self):
        readme = text("README.md")
        self.assertIn("of the command forms it reads", readme)
        self.assertIn("(docs/approval-gate.md#limits)", readme)
        self.assertNotIn("anything it could not check is shown as a gap", readme)
        self.assertNotRegex(readme, r"\d+\s*/\s*\d+ false|false.pass rate")

    def test_gate_doc_scopes_however_they_are_started(self):
        gate = text("docs", "approval-gate.md")
        self.assertRegex(gate, r"however they are started, of the command forms the gate reads")

    def test_control_model_does_not_promise_gaps_for_unread_runs(self):
        model = text("docs", "concepts", "control-model.md")
        self.assertIn("a hook the host killed at its timeout", model)
        self.assertIn("(../approval-gate.md#limits)", model)

    def test_limits_heading_exists(self):
        with open(os.path.join(REPO, "docs", "approval-gate.md"), encoding="utf-8") as handle:
            self.assertTrue(re.search(r"^## Limits$", handle.read(), re.M))


if __name__ == "__main__":
    unittest.main()

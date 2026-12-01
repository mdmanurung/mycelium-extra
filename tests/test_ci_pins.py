"""Run: python3 tests/test_ci_pins.py

The `gate-diff` job names one base commit and reads one oracle file, and `gate_diff.py --expect`
returns 1 when the file's `base` is not the commit `--base` resolves to. A re-base of the oracle
that leaves the workflow behind (or the reverse) is therefore red in CI for a reason no local test
named, and no suite here would say why. This test reads both, so the mismatch fails locally.
"""

import json
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = ".github/workflows/ci.yml"
EXPECTED = "hooks/tests/gate_diff_expected.json"
COMMAND = re.compile(r"gate_diff\.py --base (\S+) --expect (\S+)")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as handle:
        return handle.read()


class WorkflowPinsTest(unittest.TestCase):
    def test_gate_diff_base_matches_the_committed_oracle(self):
        found = COMMAND.search(read(WORKFLOW))
        self.assertIsNotNone(found, "no `gate_diff.py --base … --expect …` in " + WORKFLOW)
        pin, oracle = found.groups()
        self.assertEqual(oracle, EXPECTED, "the job reads a different oracle file")
        base = json.loads(read(EXPECTED))["base"]
        # The oracle stores the resolved commit; the workflow may name it in full or abbreviated.
        self.assertGreaterEqual(len(pin), 7, pin)
        self.assertTrue(base.startswith(pin), "{} pins {}, the oracle is {}".format(WORKFLOW, pin, base))


class TagTriggerTest(unittest.TestCase):
    """RC-18: a tag push must run the tests and the gate-diff job, so a release tag is never green by omission."""

    @staticmethod
    def problems(text):
        found = []
        push = re.search(r"^  push:\n((?:    .*\n)+)", text, re.M)
        if not push or not re.search(r"^    tags: \[\"\*\*\"\]\s*$", push.group(1), re.M):
            found.append("on.push has no tags: [\"**\"]")
        gate = re.search(r"^  gate-diff:\n(?:.*\n)*?    if: (.*)\n", text, re.M)
        if not gate or "startsWith(github.ref, 'refs/tags/')" not in gate.group(1):
            found.append("the gate-diff `if:` has no tag clause")
        return found

    def test_the_workflow_runs_on_tags_and_gate_diff_runs_on_a_tag(self):
        self.assertEqual(self.problems(read(WORKFLOW)), [])

    def test_a_copy_without_the_tag_trigger_or_clause_fails(self):
        text = read(WORKFLOW)
        no_trigger = text.replace('    tags: ["**"]\n', "")
        no_clause = text.replace(" || startsWith(github.ref, 'refs/tags/')", "")
        self.assertNotEqual(no_trigger, text)
        self.assertNotEqual(no_clause, text)
        self.assertEqual(len(self.problems(no_trigger)), 1)
        self.assertEqual(len(self.problems(no_clause)), 1)


class H5adCoverageTest(unittest.TestCase):
    """RS-11 (R6-02): 21 `.h5ad` tests skipped on every CI leg because the images had no h5py. The `tests` job
    installs it, makes a missing h5py a failure, and prints those tests' own log so a skip cannot pass unseen."""

    def test_the_tests_job_installs_h5py_and_requires_it(self):
        text = read(WORKFLOW)
        self.assertRegex(text, r"pip install[^\n]*h5py")
        self.assertIn("MX_REQUIRE_H5PY", text)

    def test_the_log_shows_the_h5ad_tests_ran_and_fails_on_a_skip(self):
        text = read(WORKFLOW)
        self.assertRegex(text, r"test_data_contract_check\.py -v H5adTest H5adLayerTest")
        self.assertIn("h5py is not installed", text)  # the skip reason the step greps for

    def test_the_data_contract_tests_fail_instead_of_skip_when_h5py_is_required(self):
        with open(os.path.join(REPO, "skills", "data-contract-check", "tests", "test_data_contract_check.py"),
                  encoding="utf-8") as handle:
            self.assertIn("MX_REQUIRE_H5PY", handle.read())

    def test_every_skip_that_cannot_run_in_ci_says_local_only(self):
        """The tests that need a gitignored pack or a Mycelium checkout cannot run on CI or in a clone; their skip
        reason names that, so a skip count is read as a count of local-only tests and not as a hole."""
        for rel in ("tests/test_sc_conventions_eval.py", "tests/test_mycelium_integration.py"):
            for reason in re.findall(r"skipUnless\(.*?,\s*'([^']+)'\)", read(rel)):
                self.assertTrue(reason.startswith("local-only:"), "{}: {}".format(rel, reason))
class DevelopmentDocTest(unittest.TestCase):
    def test_no_hand_written_audit_count(self):
        # the audit's count changes with every contract added; the run prints it, so the doc must not
        self.assertIsNone(re.search(r"\d+ locked contracts", read("docs/development.md")))


if __name__ == "__main__":
    unittest.main()

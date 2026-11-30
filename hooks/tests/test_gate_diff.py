"""Exact differential expectations must reject a missing, new or changed guard decision, and the
normalization must erase the interpreter's own noise without erasing a decision's output."""

import copy
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from gate_diff import PLAN, REPO, VOLATILE, bash, case, describe_difference, expectation_errors, run

# One line of what python3.14.5 prints on stderr for the frozen 0.10.2 gate; 3.12 prints nothing.
# Recorded from the failing CI job, so the pattern is checked against the text it must erase.
POSITIONAL_MAXSPLIT = (
    "<GATE>:<LINE>: DeprecationWarning: 'maxsplit' is passed as positional argument\n"
    '  reason = re.split(r"(?<=[.;])\\s", str(specific.get("permissionDecisionReason", "")), 1)[0]\n')


def normalized(text):
    for pattern, repl in VOLATILE:
        text = pattern.sub(repl, text)
    return text


class DifferentialOracleTest(unittest.TestCase):
    def test_exact_expectations_reject_mutations(self):
        observed = {"guard": {"old": {"out": "allow"}, "new": {"out": "deny"}}}
        expected = copy.deepcopy(observed)
        expected["guard"]["rationale"] = "repaired boundary"
        self.assertEqual(expectation_errors(observed, expected), [])
        self.assertTrue(expectation_errors({}, expected))
        self.assertTrue(expectation_errors(dict(observed, extra=observed["guard"]), expected))
        mutation = copy.deepcopy(observed)
        mutation["guard"]["new"]["out"] = "allow"
        self.assertTrue(expectation_errors(mutation, expected))


class VolatileTextTest(unittest.TestCase):
    def test_positional_maxsplit_warning_is_erased(self):
        self.assertEqual(normalized(POSITIONAL_MAXSPLIT), "")
        self.assertEqual(normalized(POSITIONAL_MAXSPLIT.replace("<GATE>:<LINE>:", "<GATE>:2520:")), "")
        # A decision's own stderr survives next to it, and another warning is not this warning.
        self.assertEqual(normalized(POSITIONAL_MAXSPLIT + "mycelium-extra gate: deny\n"),
                         "mycelium-extra gate: deny\n")
        other = "<GATE>:<LINE>: DeprecationWarning: some other api\n"
        self.assertEqual(normalized(other), other)


class LoadTest(unittest.TestCase):
    """RS-11 (R6-01): on a loaded host the gate's 3 s git timeout made both sides record `dirty: null`, so the
    oracle failed with no change in the code. The harness gives the gate's git calls a floor; the gate keeps 3 s."""

    def test_a_slow_git_does_not_change_what_the_oracle_records(self):
        shim = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, shim)
        with open(os.path.join(shim, "git"), "w") as handle:
            handle.write("#!/bin/sh\nsleep 3.2\nexec {} \"$@\"\n".format(shutil.which("git")))
        os.chmod(os.path.join(shim, "git"), 0o755)
        dirty = case("post dirty git", "post", bash("python analysis/x.py; python analysis/new.py", {"stdout": "2"}),
                     approvals=[(0, PLAN.replace("analysis/x.py", "analysis/x.py analysis/new.py"))], git="dirty")
        gate = os.path.join(REPO, "hooks", "gate.py")
        quick = run(gate, dirty)
        with mock.patch.dict(os.environ, {"PATH": shim + os.pathsep + os.environ["PATH"]}):
            slow = run(gate, dirty)
        self.assertIn('"dirty": true', "".join(text for _, text in quick["state"]))  # the case does reach git
        self.assertEqual(slow, quick)

    def test_the_gate_itself_still_times_out_git_at_three_seconds(self):  # the harness changes the test, not the product
        with open(os.path.join(REPO, "hooks", "gate.py"), encoding="utf-8") as handle:
            self.assertRegex(handle.read(), r"(?m)^GIT_TIMEOUT = 3$")


class DescribeDifferenceTest(unittest.TestCase):
    def test_the_whole_difference_is_printed_not_its_first_2000_characters(self):
        old = {"rc": 0, "out": "x" * 5000 + "TAIL-OLD\n", "err": "", "state": [("a.json", "1\n")]}
        new = dict(old, out="x" * 5000 + "TAIL-NEW\n", state=[("a.json", "2\n")])
        text = describe_difference("out", old, new) + describe_difference("state", old, new)
        self.assertIn("TAIL-OLD", text)
        self.assertIn("TAIL-NEW", text)
        self.assertIn("a.json", text)
        self.assertIn("-1", describe_difference("state", old, new))
        self.assertIn("+2", describe_difference("state", old, new))
        self.assertIn("rc old: 0", describe_difference("rc", old, dict(new, rc=1)))


if __name__ == "__main__":
    unittest.main()

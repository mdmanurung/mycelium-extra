"""Run: python3 hooks/tests/test_exitrule.py

One rule for whether a shell command succeeded, shared by the gate's receipts and the task tracker. The table is
written by hand from the rule in docs/reference/approval-gate-full.md: a zero counts only when nothing says the
call failed, was cut off or only started.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HOOKS)
import gate  # noqa: E402

OK, FAIL = "PostToolUse", "PostToolUseFailure"
CASES = [
    # event name, tool_input extras, tool_response, event extras, expected status
    (OK, {}, {}, {}, 0),
    (OK, {}, {"exit_code": 0}, {}, 0),
    (OK, {}, {"exit_code": 2}, {}, 2),
    (OK, {}, {"nested": {"returncode": 3}}, {}, 3),
    (OK, {}, {"exit_code": True}, {}, 0),  # a bool is not a code
    (OK, {"run_in_background": True}, {}, {}, "unknown"),
    (OK, {"run_in_background": "yes"}, {}, {}, "unknown"),
    (OK, {}, {"backgroundTaskId": "b1"}, {}, "unknown"),
    (OK, {}, {"backgroundTaskId": "b1", "exit_code": 0}, {}, "unknown"),
    (OK, {}, {"backgroundTaskId": "b1", "exit_code": 4}, {}, 4),
    (OK, {}, {"interrupted": True}, {}, "interrupted"),
    (OK, {}, {"interrupted": True, "exit_code": 0}, {}, "interrupted"),
    (OK, {}, {}, {"is_interrupt": True}, "interrupted"),
    (FAIL, {}, {"exit_code": 0}, {}, "failed"),
    (FAIL, {}, None, {"error": "Exit code 7\nboom"}, 7),
    (FAIL, {}, None, {"is_interrupt": True}, "interrupted"),
    (None, {}, {}, {}, "unknown"),
]


class ExitRuleTest(unittest.TestCase):
    def test_table(self):
        for name, extra_input, response, extra, expected in CASES:
            event = dict(extra, tool_input=dict({"command": "x"}, **extra_input), tool_response=response)
            if name:
                event["hook_event_name"] = name
            self.assertEqual(gate.exit_status(event)[0], expected, (name, extra_input, response, extra))


class MissingModuleTest(unittest.TestCase):
    """Without exitrule.py the gate still refuses an unapproved run; only the receipt is lost."""

    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.hooks = os.path.join(self.root, "plugin")
        shutil.copytree(HOOKS, self.hooks, ignore=shutil.ignore_patterns("__pycache__", "tests"))
        if os.path.exists(os.path.join(self.hooks, "exitrule.py")):
            os.remove(os.path.join(self.hooks, "exitrule.py"))
        for folder in (".mycelium-extra", "analysis"):
            os.makedirs(os.path.join(self.root, folder))
        with open(os.path.join(self.root, ".mycelium-extra", "gate.json"), "w") as handle:
            handle.write("{}")
        open(os.path.join(self.root, "analysis", "x.py"), "w").close()

    def launch(self, event, **payload):
        payload = dict(payload, session_id="s1", cwd=self.root, tool_name="Bash",
                       tool_input={"command": "python3 analysis/x.py"})
        out = subprocess.run([sys.executable, os.path.join(self.hooks, "gate_run.py"), event],
                             input=json.dumps(payload), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True, cwd=self.root)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout) if out.stdout.strip() else {}

    def test_pre_still_denies_and_post_says_no_receipt(self):
        reply = self.launch("tool")
        self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny")
        reply = self.launch("post", hook_event_name="PostToolUse", tool_response={})
        self.assertIn("no receipt was recorded", reply["systemMessage"])
        self.assertFalse(os.path.exists(os.path.join(self.root, ".mycelium-extra", "receipts.jsonl")))


if __name__ == "__main__":
    unittest.main()

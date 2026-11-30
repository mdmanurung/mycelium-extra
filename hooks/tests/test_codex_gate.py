"""Run: python3 hooks/tests/test_codex_gate.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(PLUGIN, "hooks"))
import gate


class CodexGateTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, ".mycelium-extra"))
        with open(os.path.join(self.root, ".mycelium-extra", "gate.json"), "w") as f:
            json.dump({}, f)

    def hook(self, action, **payload):
        payload.update(cwd=self.root, session_id="codex-test")
        result = subprocess.run(
            [sys.executable, os.path.join(PLUGIN, "hooks", "gate_run.py"),
             "--host", "codex", action], input=json.dumps(payload).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if result.stdout.strip() else None

    def test_approval_and_receipts(self):
        bash = dict(tool_name="Bash", tool_input={"command": "python analysis/x.py"})
        blocked = self.hook("tool", **bash)
        self.assertEqual(blocked["hookSpecificOutput"]["permissionDecision"], "deny")
        plan = "## Plan\n| 1 | run `analysis/x.py` | repo | check |\n\nPlan status: READY"
        notice = self.hook("stop", last_assistant_message=plan)
        digest = notice["systemMessage"].split("approve plan ")[1][:8]
        self.hook("prompt", prompt="approve plan " + digest)
        self.assertIsNone(self.hook("tool", **bash))
        for response in ({"exit_code": 0}, {"exit_code": 7}, {"output": "no exit status"}):
            self.hook("post", hook_event_name="PostToolUse", tool_response=response, **bash)
        with open(os.path.join(self.root, ".mycelium-extra", "receipts.jsonl")) as f:
            receipts = [json.loads(line) for line in f]
        self.assertEqual([r["exit_status"] for r in receipts], [0, 7, "unknown"])
        self.assertTrue(all(r["host"] == "codex" for r in receipts))

    def test_parking_an_idea_leaves_a_waiting_plan_approvable(self):
        plan = "## Plan\n| 1 | run `analysis/x.py` | repo | check |\n\nPlan status: READY"
        digest = self.hook("stop", last_assistant_message=plan)["systemMessage"].split("approve plan ")[1][:8]
        self.assertIsNone(self.hook("tool", tool_name="apply_patch", tool_input={
            "command": "*** Begin Patch\n*** Add File: todo/try-harmony.md\n+idea\n*** End Patch"}))
        self.hook("stop", last_assistant_message="Parked: try harmony (plan {} still waiting)".format(digest))
        self.hook("prompt", prompt="approve plan " + digest)
        self.assertIsNone(self.hook("tool", tool_name="Bash", tool_input={"command": "python analysis/x.py"}))

    def test_patch_protects_state_and_move_destination(self):
        for header in ("Add File: .mycelium-extra/approvals/fake.json",
                       "Delete File: .mycelium-extra/gate.json",
                       "Update File: .mycelium-extra/gate.json",
                       "Update File: notes.md\n*** Move to: .mycelium-extra/gate.json"):
            result = self.hook("tool", tool_name="apply_patch",
                               tool_input={"command": "*** Begin Patch\n*** " + header +
                                           "\n+x\n*** End Patch"})
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIsNone(self.hook("tool", tool_name="apply_patch", tool_input={
            "command": "*** Begin Patch\n*** Add File: notes.md\n+hello\n*** End Patch"}))

    def test_a_patch_run_from_a_shell_protects_state_too(self):  # stress finding 24
        patch = "*** Begin Patch\n*** Add File: .mycelium-extra/approvals/forged.json\n+{}\n*** End Patch"
        moved = "*** Begin Patch\n*** Update File: notes.md\n*** Move to: ./sub/../.mycelium-extra/gate.json\n*** End Patch"
        inside = "*** Begin Patch\n*** Add File: approvals/forged.json\n+{}\n*** End Patch"
        harmless = "*** Begin Patch\n*** Add File: notes.md\n+hello\n*** End Patch"
        denied = (
            ("exec_command", {"cmd": "apply_patch <<'EOF'\n" + patch + "\nEOF"}),
            ("exec_command", {"cmd": "apply_patch <<'EOF'\n" + moved + "\nEOF"}),
            ("exec_command", {"cmd": "cd .mycelium-extra && apply_patch <<'EOF'\n" + inside + "\nEOF"}),
            ("exec_command", {"cmd": "apply_patch <<-'EOF'\n\t" + patch.replace("\n", "\n\t") + "\nEOF"}),
            ("shell", {"command": ["apply_patch", patch]}),
            ("shell", {"command": ["bash", "-lc", "apply_patch <<'EOF'\n" + patch + "\nEOF"]}),
            ("shell_command", {"command": "applypatch <<'EOF'\n" + patch + "\nEOF"}),
        )
        for tool, data in denied:
            result = self.hook("tool", tool_name=tool, tool_input=data)
            self.assertIsNotNone(result, data)
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny", data)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".mycelium-extra", "approvals", "forged.json")))
        for tool, data in (("exec_command", {"cmd": "apply_patch <<'EOF'\n" + harmless + "\nEOF"}),
                           ("shell", {"command": ["apply_patch", harmless]})):
            self.assertIsNone(self.hook("tool", tool_name=tool, tool_input=data), data)

    def test_patch_lints_the_move_destination_through_the_codex_launcher(self):
        os.makedirs(os.path.join(self.root, "analysis"))
        with open(os.path.join(self.root, "analysis", "moved.py"), "w") as handle:
            handle.write("print(1)\n")
        with open(os.path.join(self.root, ".mycelium-extra", "tools.json"), "w") as handle:
            json.dump({"scilintr": "/missing/scilintr"}, handle)
        patch = "*** Begin Patch\n*** Update File: old.py\n*** Move to: analysis/moved.py\n*** End Patch"
        reply = self.hook("post", tool_name="apply_patch", tool_input={"command": patch})
        self.assertEqual(reply["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("not a clean result", reply["hookSpecificOutput"]["additionalContext"])
        with open(os.path.join(PLUGIN, "hooks", "codex.json")) as handle:
            groups = json.load(handle)["hooks"]["PostToolUse"]
        self.assertTrue(any(group.get("matcher") == "apply_patch" for group in groups))

    def test_codex_missing_status_is_not_success(self):
        for response in (None, False, {"exit_code": False},
                         "Process exited with code 0", '{"exit_code": 0}'):
            self.assertEqual(gate.exit_status({"host": "codex", "hook_event_name": "PostToolUse",
                                              "tool_response": response})[0], "unknown")

    def test_patch_paths_resolve_against_cwd_and_symlinks(self):
        os.mkdir(os.path.join(self.root, "sub"))
        os.symlink(os.path.join(self.root, ".mycelium-extra"), os.path.join(self.root, "alias"))
        for path in ("../.mycelium-extra/gate.json", "../alias/gate.json"):
            result = gate.on_tool({"cwd": os.path.join(self.root, "sub"),
                                   "tool_name": "apply_patch", "tool_input": {
                                       "command": "*** Begin Patch\n*** Delete File: " + path +
                                                  "\n*** End Patch"}}, self.root, {})
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny")


    # The adapter has no classifier of its own: both hosts run gate_run.py, so one table of 0.30.0 stress-test
    # commands (quotes in `$(...)`, heredoc delimiters, cd behind a keyword, sudo options, wrapped shells) must
    # give the same answer here as in hooks/tests/test_gate.py.
    SHELL = staticmethod(lambda command: dict(tool_name="Bash", tool_input={"command": command}))
    STRESS_DENIED = (
        """V="$(tr -d '"' < tools/cfg.json)" && python analysis/x.py .""",
        "cat <<END-OF-FILE\ntext\nEND-OF-FILE\npython analysis/x.py",
        "if true; then cd analysis; python x.py; fi",
        "sudo -u bob python analysis/x.py",
        "nohup bash <<'EOF'\npython analysis/x.py\nEOF",
        "dash -c 'python analysis/x.py'",
        "bash -c -l 'python analysis/x.py'",
        "((python analysis/x.py); echo done)",
        "echo 'python analysis/x.py' | (bash)",
        "sudo -nu bob python analysis/x.py",
        """echo "$(echo $'\\'')"; python analysis/x.py""",
    )
    STRESS_ALLOWED = ("git commit -m 'run `python analysis/x.py` first'", "ls # a; python analysis/x.py")

    def test_the_stress_test_commands_are_decided_as_in_the_gate_tests(self):
        for command in self.STRESS_DENIED:
            result = self.hook("tool", **self.SHELL(command))
            self.assertEqual(result["hookSpecificOutput"]["permissionDecision"], "deny", command)
        for command in self.STRESS_ALLOWED:
            self.assertIsNone(self.hook("tool", **self.SHELL(command)), command)


if __name__ == "__main__":
    unittest.main()

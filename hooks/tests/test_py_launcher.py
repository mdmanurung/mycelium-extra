"""hooks/py.sh picks a Python 3.12 or later; gate_run.py reports an older one through on_error."""

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCHER = os.path.join(HOOKS, "py.sh")
GATE_RUN = os.path.join(HOOKS, "gate_run.py")
PYTHON36 = "/usr/bin/python3.6"
OLD_PYTHON3 = "#!/bin/sh\n[ \"$1\" = -c ] && exit 1\n[ \"$1\" = -V ] && { echo Python 3.6.8; exit 0; }\necho old \"$@\"\n"


class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.bin = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.bin)

    def launch(self, args, env, stdin=""):
        return subprocess.run(["/bin/sh", LAUNCHER] + args, input=stdin, env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    @unittest.skipIf(sys.version_info < (3, 12), "the override test runs the launcher under the test interpreter, which must be 3.12+")
    def test_the_override_runs_a_script_from_stdin(self):
        env = dict(os.environ, MYCELIUM_EXTRA_PYTHON=sys.executable)
        out = self.launch(["-", "a b"], env, "import sys; print(sys.argv[1:], sys.version_info >= (3, 12))")
        self.assertEqual((out.returncode, out.stdout), (0, "['a b'] True\n"), out.stderr)

    def test_an_old_python3_alone_is_refused_except_by_a_hook(self):
        fake = os.path.join(self.bin, "python3")
        with open(fake, "w") as handle:
            handle.write(OLD_PYTHON3)
        os.chmod(fake, 0o755)
        env = {"PATH": self.bin}
        out = self.launch(["-"], env)
        self.assertEqual(out.returncode, 1)
        self.assertIn("needs Python 3.12 or later, found Python 3.6.8; set MYCELIUM_EXTRA_PYTHON", out.stderr)
        self.assertEqual(self.launch(["--hook", "x.py", "tool"], env).stdout, "old x.py tool\n")  # gate_run decides

    def test_a_versioned_python_wins_over_an_old_python3(self):
        for name, body in (("python3", OLD_PYTHON3), ("python3.12", "#!/bin/sh\necho new \"$@\"\n")):
            with open(os.path.join(self.bin, name), "w") as handle:
                handle.write(body)
            os.chmod(os.path.join(self.bin, name), 0o755)
        for args in (["-"], ["--hook", "-"]):
            self.assertEqual(self.launch(args, {"PATH": self.bin}).stdout, "new -\n", args)

    # W2-B (UD-33): the floor is 3.12. A python3.11 alone is refused; a python3.12 is picked (the control).
    def test_a_python_3_11_alone_is_refused_and_a_python_3_12_is_picked(self):
        self.shim("python3.11", "[ \"$1\" = -V ] && { echo Python 3.11.9; exit 0; }\necho eleven \"$@\"\n")
        out = self.launch(["-c", "x"], {"PATH": self.bin})
        self.assertEqual(out.returncode, 1)
        self.assertEqual(out.stdout, "")
        self.assertIn("needs Python 3.12 or later, found none; set MYCELIUM_EXTRA_PYTHON to one", out.stderr)
        self.shim("python3.12", "echo twelve \"$@\"\n")
        out = self.launch(["-c", "x"], {"PATH": self.bin})
        self.assertEqual((out.returncode, out.stdout), (0, "twelve -c x\n"), out.stderr)

    def gated_repo(self, policy):
        root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        os.makedirs(os.path.join(root, ".mycelium-extra"))
        with open(os.path.join(root, ".mycelium-extra", "gate.json"), "w") as handle:
            handle.write(json.dumps({"on_error": policy} if policy else {}))
        os.makedirs(os.path.join(root, "analysis"))
        os.symlink(shutil.which("grep"), os.path.join(self.bin, "grep"))
        return root

    def launch_in(self, cwd, env, args=("--hook", GATE_RUN, "tool")):
        return subprocess.run(["/bin/sh", LAUNCHER] + list(args), input="", env=env, cwd=cwd,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    # X23: a hook with no interpreter at all must answer in the hook protocol, not exit 127 with no JSON
    def test_no_interpreter_still_answers_in_the_hook_protocol(self):
        root = self.gated_repo(None)
        out = self.launch_in(root, {"PATH": self.bin})
        self.assertEqual(out.returncode, 0, out.stderr)
        payload = json.loads(out.stdout)
        self.assertIn("no Python interpreter was found", payload["systemMessage"])
        self.assertNotIn("hookSpecificOutput", payload)  # on_error is allow: say it, do not deny

    # RB-06 (R2b-N5): a folder with no gate.json above it never ran init, so the launcher stays silent
    def test_no_interpreter_in_a_repo_without_a_gate_says_nothing(self):
        bare = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, bare)
        out = self.launch_in(bare, {"PATH": self.bin})
        self.assertEqual((out.returncode, out.stdout), (0, ""), out.stderr)

    # RB-06 (R2b-B2, UD-06): on_error: deny holds in all four host shapes, not only at the project root
    def test_no_interpreter_with_on_error_deny_denies_in_every_host_shape(self):
        root = self.gated_repo("deny")
        shapes = {
            "claude code, project dir set, in a subfolder": (os.path.join(root, "analysis"), {"CLAUDE_PROJECT_DIR": root}),
            "codex, no project dir, at the root": (root, {}),
            "codex, no project dir, in a subfolder": (os.path.join(root, "analysis"), {}),
            "opencode, spawned in the call's folder": (os.path.join(root, "analysis"), {}),
        }
        for name, (cwd, extra) in shapes.items():
            out = self.launch_in(cwd, dict({"PATH": self.bin}, **extra), ("--hook", GATE_RUN, "--host", "codex", "tool"))
            self.assertEqual(out.returncode, 0, (name, out.stderr))
            decision = json.loads(out.stdout).get("hookSpecificOutput", {}).get("permissionDecision")
            self.assertEqual(decision, "deny", name)

    def test_no_interpreter_with_on_error_deny_denies_the_tool_call(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        os.makedirs(os.path.join(root, ".mycelium-extra"))
        with open(os.path.join(root, ".mycelium-extra", "gate.json"), "w") as handle:
            handle.write('{"on_error": "deny"}')
        out = self.launch(["--hook", GATE_RUN, "tool"],
                          {"PATH": self.bin, "CLAUDE_PROJECT_DIR": root})
        self.assertEqual(out.returncode, 0, out.stderr)
        payload = json.loads(out.stdout)
        self.assertEqual(payload["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("Do not work around this block", payload["hookSpecificOutput"]["permissionDecisionReason"])

    # stress finding 25: a python3.N on PATH that does not run (a pyenv shim) is skipped, not chosen
    def shim(self, name, body):
        with open(os.path.join(self.bin, name), "w") as handle:
            handle.write("#!/bin/sh\n" + body)
        os.chmod(os.path.join(self.bin, name), 0o755)

    def test_a_versioned_python_that_does_not_run_is_skipped(self):
        self.shim("python3.14", "echo 'pyenv: python3.14: command not found' >&2\nexit 127\n")
        self.shim("python3.12", "echo ok \"$@\"\n")
        for args in (["--hook", "x.py"], ["-c", "x"]):
            out = self.launch(args, {"PATH": self.bin})
            self.assertEqual((out.returncode, out.stdout), (0, "ok " + " ".join(a for a in args if a != "--hook") + "\n"), args)

    def test_only_a_broken_interpreter_still_answers_in_the_hook_protocol_and_honours_on_error(self):
        self.shim("python3.14", "exit 127\n")
        self.shim("python3", "exit 127\n")
        root = self.gated_root('{"on_error":"deny"}')
        env = {"PATH": self.bin, "CLAUDE_PROJECT_DIR": root}
        out = self.launch(["--hook", GATE_RUN, "tool"], env)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    # stress finding 27: the fallback finds gate.json the way gate_run.find_root does
    def gated_root(self, config):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        os.makedirs(os.path.join(root, ".mycelium-extra"))
        os.makedirs(os.path.join(root, "sub", "deeper"))
        with open(os.path.join(root, ".mycelium-extra", "gate.json"), "w") as handle:
            handle.write(config)
        return root

    def fallback(self, root, config_cwd, env_extra=None, event=None):
        # runs with the process cwd outside the repository and a PATH that holds nothing, not even grep
        if not os.path.exists(os.path.join(self.bin, "grep")):
            env = dict({"PATH": self.bin}, **(env_extra or {}))
        event = json.dumps({"cwd": config_cwd, "tool_name": "Bash"}) if event is None else event
        out = subprocess.run(["/bin/sh", LAUNCHER, "--hook", GATE_RUN, "tool"], input=event, env=env, cwd=self.bin,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_the_fallback_walks_up_from_the_event_cwd(self):
        root = self.gated_root('{"on_error":"deny"}')
        sub = os.path.join(root, "sub", "deeper")
        for env in ({}, {"CLAUDE_PROJECT_DIR": sub}):  # the Codex form has none; a project dir below the root
            payload = self.fallback(os.path.join(root, "sub"), sub, env)
            self.assertEqual(payload["hookSpecificOutput"]["permissionDecision"], "deny", env)

    def test_the_fallback_reads_a_multi_line_gate_json(self):
        root = self.gated_root('{\n  "on_error":\n    "deny"\n}\n')
        payload = self.fallback(root, root)
        self.assertEqual(payload["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_the_fallback_reads_on_error_with_shell_builtins_alone(self):  # stress finding 27, round 2
        for config, denies in (('{"on_error":"deny"}', True), ('{ "a": 1,\n "on_error" : "deny" }  \n', True),
                               ('  {"x": {"on_error": "allow"}, "on_error": "deny"}', True),
                               ('{"on_error":"allow"}', False), ('{"on_error":"denyish"}', False),
                               ('{"on_error":deny}', False), ('{"other":"deny"}', False), ('"on_error": "deny"', False)):
            payload = self.fallback(*([self.gated_root(config)] * 2))
            self.assertEqual("hookSpecificOutput" in payload, denies, config)

    def test_the_fallback_agrees_with_gate_run_on_a_truncated_gate_json(self):
        root = self.gated_root('{"on_error": "deny"')  # unreadable to gate_run.py: it cannot opt in
        payload = self.fallback(root, root, {"CLAUDE_PROJECT_DIR": root})
        self.assertNotIn("hookSpecificOutput", payload)

    def test_a_missing_python3_is_reported_without_shell_noise(self):  # stress finding 52
        out = subprocess.run(["/bin/sh", os.path.join(HOOKS, "mxpy"), "-c", "print(1)"], env={"PATH": self.bin},
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 1)
        self.assertEqual(out.stderr, "mycelium-extra needs Python 3.12 or later, found none; "
                                     "set MYCELIUM_EXTRA_PYTHON to one\n")


class OldPythonGateTest(unittest.TestCase):
    @unittest.skipIf(sys.version_info < (3, 8), "ast.parse(feature_version=) needs Python 3.8+; the 3.6 run below is the real check")
    def test_gate_run_stays_parseable_by_python_3_6(self):
        with open(GATE_RUN, encoding="utf-8") as handle:
            ast.parse(handle.read(), feature_version=(3, 6))  # best effort; the 3.6 run below is the real check

    @unittest.skipUnless(os.path.exists(PYTHON36), "needs " + PYTHON36)
    def test_an_old_python_follows_on_error(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        event = json.dumps({"cwd": root, "hook_event_name": "PreToolUse", "tool_name": "Bash",
                            "tool_input": {"command": "ls"}})

        def hook():
            out = subprocess.run([PYTHON36, GATE_RUN, "tool"], input=event, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, universal_newlines=True,
                                 env=dict(os.environ, MYCELIUM_EXTRA_REEXEC="1"))  # no hand-off: on_error decides
            self.assertEqual(out.returncode, 0, out.stderr)
            return json.loads(out.stdout) if out.stdout.strip() else None

        self.assertIsNone(hook())  # no gate here: silent
        os.makedirs(os.path.join(root, ".mycelium-extra"))
        for policy, decision in ((None, None), ("deny", "deny")):
            with open(os.path.join(root, ".mycelium-extra", "gate.json"), "w") as handle:
                json.dump({"on_error": policy} if policy else {}, handle)
            result = hook()
            text = json.dumps(result)
            self.assertIn("needs Python 3.12 or later", text)
            self.assertEqual(result.get("hookSpecificOutput", {}).get("permissionDecision"), decision)

    @unittest.skipUnless(os.path.exists(PYTHON36), "needs " + PYTHON36)
    def test_a_registration_that_runs_python3_directly_is_handed_to_py_sh(self):
        root, bin_dir = tempfile.mkdtemp(), tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        self.addCleanup(shutil.rmtree, bin_dir)
        os.makedirs(os.path.join(root, ".mycelium-extra"))
        with open(os.path.join(root, ".mycelium-extra", "gate.json"), "w") as handle:
            handle.write("{}")
        with open(os.path.join(bin_dir, "python3.12"), "w") as handle:
            handle.write("#!/bin/sh\necho \"$@\"\n/bin/cat\n")  # a newer Python that reports what it was given
        os.chmod(os.path.join(bin_dir, "python3.12"), 0o755)
        event = json.dumps({"cwd": root, "hook_event_name": "PreToolUse", "tool_name": "Bash",
                            "tool_input": {"command": "caf\u00e9"}})
        out = subprocess.run([PYTHON36, GATE_RUN, "tool"], input=event.encode("utf-8"), stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, env={"PATH": bin_dir})
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.decode("utf-8"), GATE_RUN + " tool\n" + event)
        self.assertFalse(os.path.exists(os.path.join(root, ".mycelium-extra", "gate-errors.jsonl")))


if __name__ == "__main__":
    unittest.main()

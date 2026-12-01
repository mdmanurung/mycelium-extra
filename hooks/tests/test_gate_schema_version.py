"""Run: python3 hooks/tests/test_gate_schema_version.py

RC-23 for the records hooks/gate.py writes: approvals, pending plan entries, repins, launches and gate-errors
lines carry the integer `schema_version` 1. Every reader still accepts a record without it (state written
before this change stays valid). `script-pins/<hash>.json` is a path-keyed map and gets no marker.
"""

import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import gate  # noqa: E402

PLAN = "## Plan\n| 1 | run `analysis/x.py` | repo | check |\n\nPlan status: READY"
DIGEST = "0000abcd"


class SchemaVersionTest(unittest.TestCase):
    def setUp(self):
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        for key in ("CONDA_DEFAULT_ENV", "CONDA_PREFIX", "VIRTUAL_ENV", "PIXI_ENVIRONMENT_NAME"):
            os.environ.pop(key, None)
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        os.environ["HOME"] = home
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, ".mycelium-extra"))
        with open(os.path.join(self.root, ".mycelium-extra", "gate.json"), "w") as handle:
            json.dump({}, handle)
        os.makedirs(os.path.join(self.root, "analysis"))
        self.script = os.path.join(self.root, "analysis", "x.py")
        with open(self.script, "w") as handle:
            handle.write("print(1)\n")
        self.config = dict(gate.DEFAULTS, _notices=[])
        gate.clear_scan_memo()

    def path(self, *parts):
        return os.path.join(self.root, ".mycelium-extra", *parts)

    def event(self, **extra):
        return dict({"session_id": "s1", "cwd": self.root}, **extra)

    def load(self, *parts):
        with open(self.path(*parts)) as handle:
            return json.load(handle)

    def lines(self, *parts):
        with open(self.path(*parts)) as handle:
            return [json.loads(line) for line in handle]

    def show_and_approve(self, text=PLAN):
        gate.on_stop(self.event(last_assistant_message=text), self.root, self.config)
        digest = gate.read_json(self.path("pending", "s1.json"), [])[-1]["hash"]
        gate.on_prompt(self.event(prompt="approve plan " + digest), self.root, self.config)
        return digest

    def tool(self, command="python analysis/x.py", **extra):
        return gate.on_tool(self.event(tool_name="Bash", tool_input={"command": command}, **extra),
                            self.root, self.config)

    # ---------------------------------------------------------------- writers

    def test_approval_record_has_the_marker(self):
        digest = self.show_and_approve()
        self.assertEqual(self.load("approvals", digest + ".json")["schema_version"], 1)

    def test_pending_plan_entry_has_the_marker(self):
        gate.on_stop(self.event(last_assistant_message=PLAN), self.root, self.config)
        entry, = self.load("pending", "s1.json")
        self.assertEqual(entry["schema_version"], 1)

    def test_freeze_pending_entry_has_the_marker(self):
        digest = self.show_and_approve()
        with open(self.script, "w") as handle:
            handle.write("print(2)\n")
        entry, _ = gate.freeze_entry(self.root, self.config, digest)
        self.assertEqual(entry["schema_version"], 1)

    def test_repin_line_has_the_marker(self):
        digest = self.show_and_approve()
        self.assertIsNone(self.tool())
        with open(self.script, "w") as handle:
            handle.write("print(1)\nprint(2)\n")
        self.assertIsNotNone(self.tool())  # the re-pin notice
        line, = self.lines("repins", digest + ".jsonl")
        self.assertEqual(line["schema_version"], 1)

    def test_launch_record_has_the_marker(self):
        self.show_and_approve()
        self.tool()
        name, = os.listdir(self.path("launches"))
        self.assertEqual(self.load("launches", name)["schema_version"], 1)

    def test_ambiguous_launch_wrapper_and_attempts_have_the_marker(self):
        self.show_and_approve()
        self.tool()
        self.tool()
        name, = os.listdir(self.path("launches"))
        record = self.load("launches", name)
        self.assertTrue(record["ambiguous"])
        self.assertEqual([record["schema_version"]] + [a["schema_version"] for a in record["attempts"]], [1, 1, 1])

    def test_abandoned_launch_copy_has_the_marker(self):
        self.show_and_approve()
        folder = self.path("launches")
        os.makedirs(folder)
        old = os.path.join(folder, "old.json")
        with open(old, "w") as handle:
            json.dump({"ts": 1.0, "attempt_id": "a1", "runs": {}}, handle)  # written before the marker existed
        stale = time.time() - gate.LAUNCH_SECONDS - 60
        os.utime(old, (stale, stale))
        self.tool()  # a new launch sweeps the stale record into abandoned/
        kept, = os.listdir(os.path.join(folder, "abandoned"))
        self.assertEqual(self.load("launches", "abandoned", kept)["schema_version"], 1)

    def test_very_late_report_copy_has_the_marker(self):
        self.show_and_approve()
        event = self.event(tool_name="Bash", tool_input={"command": "python analysis/x.py"}, tool_use_id="c1")
        os.makedirs(self.path("launches"))
        gate.write_json(gate.launch_path(self.root, event), {"ts": 1.0, "attempt_id": "a1", "runs": {}})
        self.assertEqual(gate.take_attempt(self.root, event)["match"], "unmatched")
        kept, = os.listdir(self.path("launches", "abandoned"))
        self.assertEqual(self.load("launches", "abandoned", kept)["schema_version"], 1)

    def test_gate_errors_lines_have_the_marker(self):
        with mock.patch.dict(sys.modules, {"stateio": mock.Mock(locked=mock.Mock(side_effect=OSError("busy")))}):
            with gate.state_lock(self.root, "demo"):
                pass
        os.makedirs(self.root + "/.living", exist_ok=True)
        with mock.patch.object(gate, "plan_analysis_docs", side_effect=OSError("boom")):
            gate.set_planning_line(self.root, PLAN, DIGEST, time.time(), dict(self.config, planning_line=True))
        lines = self.lines("gate-errors.jsonl")
        self.assertEqual([line["event"] for line in lines], ["state_lock", "planning_line"])
        self.assertEqual([line["schema_version"] for line in lines], [1, 1])

    def test_script_pins_map_gets_no_marker(self):
        digest = self.show_and_approve()
        self.tool()
        pins = gate.read_script_pins(self.root, digest)
        self.assertNotIn("schema_version", pins)

    # ---------------------------------------------------------------- readers

    def old_approval(self, **extra):
        record = {"hash": DIGEST, "approved_at": time.time(), "session_id": "s1", "plan": PLAN,
                  "pins": {}, "scripts": {}}
        record.update(extra)
        gate.write_json(self.path("approvals", DIGEST + ".json"), record)
        gate.clear_scan_memo()
        return record

    def check_read_approval(self, reader):
        self.old_approval()
        self.assertEqual(reader(self.path("approvals", DIGEST + ".json"))["hash"], DIGEST)

    def test_read_approval_accepts_a_record_without_the_marker(self):
        self.check_read_approval(gate.read_approval)

    def test_a_reader_that_requires_the_marker_fails_the_old_record_check(self):
        def strict(path):  # the planted fault
            record = gate.read_approval(path)
            if "schema_version" not in record:
                raise gate.InvalidApproval("schema_version missing")
            return record

        with self.assertRaises(gate.InvalidApproval):
            self.check_read_approval(strict)

    def test_scan_and_covering_accept_a_record_without_the_marker(self):
        self.old_approval()
        self.assertEqual([r["hash"] for r in gate.scan_approvals(self.root, self.config)], [DIGEST])
        self.assertEqual([r["hash"] for r in gate.active_approvals(self.root, self.config, "s1")], [DIGEST])
        self.assertIsNone(self.tool())  # the run the plan names passes on an old record

    def test_plan_ready_and_pending_approval_accept_an_entry_without_the_marker(self):
        entry = {"hash": DIGEST, "ts": time.time(), "text": PLAN, "pins": {}, "scripts": {}, "ready": True}
        self.assertTrue(gate.plan_ready(entry))
        gate.write_json(self.path("pending", "s1.json"), [entry])
        gate.on_prompt(self.event(prompt="approve plan " + DIGEST), self.root, self.config)
        self.assertEqual(self.load("approvals", DIGEST + ".json")["hash"], DIGEST)

    def test_read_repins_accepts_a_line_without_the_marker(self):
        os.makedirs(self.path("repins"))
        pin = {"size": 9, "mtime": 0, "sha256": "a" * 64}
        with open(self.path("repins", DIGEST + ".jsonl"), "w") as handle:
            handle.write(json.dumps({"ts": 1.0, "hash": DIGEST, "rel": "analysis/x.py", "pin": pin}) + "\n")
        self.assertEqual([e["rel"] for e in gate.read_repins(self.root, DIGEST)], ["analysis/x.py"])

    def test_take_attempt_and_open_launches_accept_a_record_without_the_marker(self):
        event = self.event(tool_name="Bash", tool_input={"command": "python analysis/x.py"}, tool_use_id="c1")
        os.makedirs(self.path("launches"))
        old = {"ts": time.time(), "attempt_id": "a1", "call_id": "c1", "cwd": ".",
               "runs": {"python analysis/x.py": [{"paths": ["analysis/x.py"], "plans": [DIGEST], "pins": {}}]},
               "pins_unchecked": []}
        gate.write_json(gate.launch_path(self.root, event), old)
        self.assertEqual(gate.open_launches(self.root, DIGEST, 0), 1)
        taken = gate.take_attempt(self.root, event)
        self.assertEqual((taken["match"], taken["attempt"]["attempt_id"]), ("matched", "a1"))


if __name__ == "__main__":
    unittest.main()

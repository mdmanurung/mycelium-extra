"""Run: python3 skills/track-changes/tests/test_track_changes.py

Approvals, re-pins and receipts come from the real gate hooks; the collector then reads them. Case names carry
the acceptance IDs of docs/archive/roadmap/10-focus-track-changes.md."""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PLUGIN = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
SCRIPT = os.path.join(PLUGIN, "skills", "track-changes", "scripts", "track_changes.py")
GATE = os.path.join(PLUGIN, "hooks", "gate.py")
sys.path.insert(0, os.path.join(PLUGIN, "hooks"))
sys.dont_write_bytecode = True

spec = importlib.util.spec_from_file_location("track_changes_under_test", SCRIPT)
tc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tc)
FIT = "analysis/a/scripts/01_fit.py"
PLOT = "analysis/a/scripts/02_plot.py"


def plan(choice, *extra, outputs="analysis/a/outputs/"):
    steps = ["run `{}`".format(FIT)] + list(extra)
    rows = ["| {} | {} | {} | user | ok |".format(i + 1, step, choice if i == 0 else "x") for i, step in enumerate(steps)]
    return "\n".join(["**Objective.** Fit the model.", "", "Outputs: " + outputs, "",
                      "| # | Step | Choice | Source | Validation |", "|---|---|---|---|---|"] + rows + ["", "Plan status: READY"])


class Base(unittest.TestCase):
    def setUp(self):
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        os.environ["HOME"] = home
        os.environ["CLAUDE_CODE_SESSION_ID"] = "s1"  # the session the hooks below act as
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, ".mycelium-extra"))
        self.write(".mycelium-extra/gate.json", "{}")
        self.write(FIT, "min_cells = 500\n", mtime=time.time() - 3600)
        self.write("analysis/a/A.md", "Objective: Characterize interferon response.\n")
        os.makedirs(os.path.join(self.root, "analysis", "b"))
        self.calls = 0

    def write(self, rel, text, mtime=None):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as handle:
            handle.write(text)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def hook(self, event, payload, session="s1"):
        payload = dict(payload, session_id=session, cwd=self.root)
        proc = subprocess.run([sys.executable, GATE, event], input=json.dumps(payload).encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout.decode("utf-8")) if proc.stdout.strip() else None

    def approve(self, text):
        notice = self.hook("stop", {"last_assistant_message": text})["systemMessage"]
        digest = notice.split("approve plan ")[1][:8]
        self.hook("prompt", {"prompt": "approve plan " + digest})
        return digest

    def run_cmd(self, command, code=0, pre=True):
        self.calls += 1
        call = "toolu_{}".format(self.calls)
        if pre:
            reply = self.hook("tool", {"tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": call})
            self.assertNotEqual(((reply or {}).get("hookSpecificOutput") or {}).get("permissionDecision"), "deny", reply)
        event = {"tool_name": "Bash", "tool_input": {"command": command}, "tool_response": {"stdout": "", "exit_code": code}}
        if pre:
            event["tool_use_id"] = call
        self.hook("post", event)

    def cli(self, *args, fail=False, env=None, repo=None):
        with open(SCRIPT) as source:
            proc = subprocess.run([sys.executable, "-", "--plugin-root", PLUGIN, "--repo", repo or self.root] + list(args),
                                  stdin=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.root,
                                  universal_newlines=True, env=env)
        if fail:
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            return proc.stderr
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def collect(self, **kw):
        args = argparse.Namespace(repo=self.root, analysis=kw.get("analysis"), original=kw.get("original"),
                                  current=kw.get("current"), transcript=kw.get("transcript"), session=kw.get("session"))
        gate, focus, verify = tc.load(PLUGIN)
        return tc.collect(args, gate, focus, verify)

    def items(self, data, kind=None):
        return [i for i in data["items"] if kind is None or i["kind"] == kind]

    def two_plans(self):
        """Original plan runs FIT once; FIT is edited (500 -> 200); an amended plan naming 200 is approved."""
        first = self.approve(plan("min_cells 500"))
        self.run_cmd("python " + FIT)
        self.write(FIT, "min_cells = 200\n", mtime=time.time() - 1800)
        second = self.approve(plan("min_cells 200", outputs="analysis/a/outputs2/"))
        return first, second

    def tree(self):
        found = {}
        top = os.path.join(self.root, ".mycelium-extra")
        for folder, dirs, files in os.walk(top):
            if os.path.join("", "track-changes") in folder.replace(top, ""):
                continue
            for name in files:
                path = os.path.join(folder, name)
                with open(path, "rb") as handle:
                    found[os.path.relpath(path, top)] = hashlib.sha256(handle.read()).hexdigest()
        return found


def bound(*checks, outputs="analysis/a/outputs/", choice="min_cells 500"):
    """plan() plus a validation-bindings block; a check is (id, command argument)."""
    entries = [{"id": i, "plan_row": "1", "required": True, "defined_by": "researcher-approved",
                "test_paths": ["analysis/a/checks/c1.py"], "invocation": ["python3", "analysis/a/checks/c1.py", arg],
                "evidence_path": "analysis/a/outputs/{}.json".format(i)} for i, arg in checks]
    return plan(choice, outputs=outputs) + "\n\n<!-- validation-bindings " + json.dumps({"version": 1, "checks": entries}) + " -->"


class LostCoverageTest(Base):
    """A4: one attention item when an approved revision drops or redefines validation coverage (acceptance C4-04 to C4-13)."""

    def setUp(self):
        super().setUp()
        self.write("analysis/a/checks/c1.py", "print(1)\n")

    def lost(self, first_text, second_text):
        first = self.approve(first_text)
        self.write(FIT, "min_cells = 200\n", mtime=time.time() - 1800)
        second = self.approve(second_text)
        data = self.collect(analysis="analysis/a", original=first, current=second)
        return data, [i for i in self.items(data, "plan") if i["title"].startswith("Possible lost plan coverage")], first, second

    def test_a_removed_required_binding_is_one_potential_loss_not_an_unauthorized_run(self):  # C4-04, C4-08
        data, found, first, second = self.lost(bound(("PAIRING_01", "a"), ("JOIN_01", "b")), bound(("JOIN_01", "b"), outputs="analysis/a/outputs/ "))
        self.assertEqual(len(found), 1)
        item = found[0]
        self.assertIn("PAIRING_01", item["observed"])
        self.assertNotIn("JOIN_01", item["observed"])
        self.assertEqual((item["bucket"], item["authorization_relation"], item["historical"]), ("attention", "covered_current", "different_original"))
        self.assertIn("no longer be tested", item["potential"])
        self.assertIn("verify diff {} {}".format(first, second), " ".join(item["next"]))
        self.assertNotIn("unauthorized", json.dumps(item).lower())
        self.assertIn("later authorized revision", item["authorization"])

    def test_the_same_id_with_another_command_is_a_changed_definition_not_a_removal(self):  # C4-13
        data, found, _, _ = self.lost(bound(("PAIRING_01", "a")), bound(("PAIRING_01", "different")))
        self.assertEqual(len(found), 1)
        self.assertIn("definition changed", found[0]["observed"])
        self.assertNotIn("no longer in the plan", found[0]["observed"])

    def test_a_replacement_is_reported_beside_the_removal_and_never_called_equivalent(self):  # C4-05
        data, found, _, _ = self.lost(bound(("OLD_01", "a")), bound(("NEW_01", "a")))
        self.assertIn("OLD_01", found[0]["observed"])
        self.assertIn("NEW_01", found[0]["observed"])
        self.assertIn("not assessed", found[0]["observed"])

    def test_a_dropped_output_is_a_literal_change_not_a_missing_file(self):  # C4-04
        data, found, _, _ = self.lost(bound(("A_01", "a"), outputs="analysis/a/outputs/ analysis/a/summary.tsv"),
                                      bound(("A_01", "a"), outputs="analysis/a/outputs/"))
        self.assertEqual(len(found), 1)
        self.assertIn("summary.tsv", found[0]["observed"])
        self.assertNotIn("missing", found[0]["observed"])

    def test_a_changed_choice_with_the_same_checks_raises_no_coverage_item(self):  # C4-06
        data, found, _, _ = self.lost(bound(("A_01", "a")), bound(("A_01", "a"), choice="min_cells 200"))
        self.assertEqual(found, [])
        self.assertTrue(any(i["kind"] == "plan" for i in data["items"]))  # the row change is still reported

    def test_the_item_id_is_the_same_on_every_scan(self):  # C4-11
        first = self.approve(bound(("A_01", "a")))
        self.write(FIT, "min_cells = 200\n", mtime=time.time() - 1800)
        second = self.approve(plan("min_cells 500"))
        ids = [[i["id"] for i in self.items(self.collect(analysis="analysis/a", original=first, current=second), "plan")
                if i["title"].startswith("Possible lost")] for _ in range(2)]
        self.assertEqual(len(ids[0]), 1)
        self.assertEqual(ids[0], ids[1])

    def test_an_unreadable_or_absent_block_is_a_limitation_never_zero_losses(self):  # C4-07, C4-09
        gate, _, verify = tc.load(PLUGIN)
        good = bound(("A_01", "a"))
        for bad, text in (("not valid JSON", good.split("<!--")[0] + "<!-- validation-bindings {nope -->"),
                          ("unsupported version", good.replace('"version": 1', '"version": 9'))):
            snap = tc.Snapshot()
            tc.lost_coverage(gate, snap, {"hash": "aaaaaaaa", "plan": good}, {"hash": "bbbbbbbb", "plan": text}, "E1", "E2", [])
            self.assertEqual(snap.items, [], bad)
            self.assertTrue(any("could not be compared" in line for line in snap.limitations), bad)
        snap = tc.Snapshot()  # no block on either side: nothing to compare, nothing to claim
        tc.lost_coverage(gate, snap, {"hash": "aaaaaaaa", "plan": plan("x")}, {"hash": "bbbbbbbb", "plan": plan("y")}, "E1", "E2", [])
        self.assertEqual((snap.items, snap.limitations), ([], []))


class RunStatusTest(Base):
    """A RUN.txt status flip or a retargeted `current` is an attention item at the next snapshot."""
    A, B = "run_20261101_fit", "run_20261102_fit"

    def runs(self, a="status: current", b="status: current", target=None):
        for name, text in ((self.A, a), (self.B, b)):
            self.write("analysis/a/outputs/{}/RUN.txt".format(name), "kind: analysis\n" + text + "\n")
        link = os.path.join(self.root, "analysis", "a", "outputs", "current")
        if os.path.lexists(link):
            os.remove(link)
        os.symlink(target or self.B, link)

    def prior(self, data):
        self.write(".mycelium-extra/track-changes/analysis__a/snapshot.json", json.dumps(dict(data, analysis_path="analysis/a")))

    def found(self, data):
        return self.items(data, "run")

    def test_a_status_flip_is_reported_with_old_and_new(self):
        self.runs(b="status: superseded")
        self.prior({"runs": {"status": {self.A: "current", self.B: "current"}, "current": self.B}})
        data = self.collect(analysis="analysis/a")
        found = self.found(data)
        self.assertEqual(len(found), 1, found)
        self.assertEqual((found[0]["bucket"], found[0]["baseline"], found[0]["current"]), ("attention", "current", "superseded"))
        self.assertIn(self.B, found[0]["title"])
        self.assertEqual(data["runs"], {"status": {self.A: "current", self.B: "superseded"}, "current": self.B})
        self.assertEqual(data["schema"], "mycelium-extra.track-changes.v1")

    def test_the_normal_lifecycle_moves_are_routine_and_a_removed_run_is_not(self):
        self.runs(a="status: done", b="status: running")
        self.prior({"runs": {"status": {self.A: "running", self.B: "failed"}, "current": self.B}})
        found = {i["title"].split(":")[0]: i["bucket"] for i in self.found(self.collect(analysis="analysis/a"))}
        self.assertEqual(found, {self.A: "routine", self.B: "routine"})
        shutil.rmtree(os.path.join(self.root, "analysis", "a", "outputs", self.A))
        self.prior({"runs": {"status": {self.A: "running", self.B: "running"}, "current": self.B}})
        found = {i["title"].split(":")[0]: i["bucket"] for i in self.found(self.collect(analysis="analysis/a"))}
        self.assertEqual(found, {self.A: "attention"})

    def test_a_retargeted_current_is_reported(self):
        self.runs(target=self.A)
        self.prior({"runs": {"status": {self.A: "current", self.B: "current"}, "current": self.B}})
        found = self.found(self.collect(analysis="analysis/a"))
        self.assertEqual(len(found), 1, found)
        self.assertEqual((found[0]["bucket"], found[0]["baseline"], found[0]["current"]), ("attention", self.B, self.A))

    def test_nothing_changed_gives_no_item_and_a_first_snapshot_says_it_has_no_baseline(self):
        self.runs()
        self.prior({"runs": {"status": {self.A: "current", self.B: "current"}, "current": self.B}})
        self.assertEqual(self.found(self.collect(analysis="analysis/a")), [])
        shutil.rmtree(os.path.join(self.root, ".mycelium-extra", "track-changes"))
        data = self.collect(analysis="analysis/a")
        self.assertEqual(self.found(data), [])
        self.assertTrue(any("no earlier snapshot" in l and "run status" in l for l in data["coverage"]["limitations"]))


class ChangeLogTest(Base):
    """A steps layout: logs/CHANGES.md entries replace RUN.txt as the run signal; .code-hashes.tsv is state."""
    OLD = "## 2026-11-10 08:00 abc1233 ok"
    NEW = "## 2026-11-12 09:30 abc1234 ok"
    BAD = "## 2026-11-12 10:00 abc1235 failed"

    def log(self, *heads):
        self.write("analysis/a/outputs/01_fit/01_fit.tsv", "x\n")
        self.write("analysis/a/logs/CHANGES.md", "# Changes\n\n" + "\n\n".join(heads) + "\n")
        self.write("analysis/a/logs/.code-hashes.tsv", "deadbeef\tcode/01_fit.R\n")

    def prior(self, heads):
        self.write(".mycelium-extra/track-changes/analysis__a/snapshot.json", json.dumps(
            {"analysis_path": "analysis/a", "runs": {"status": {}, "current": None, "changes": heads}}))

    def found(self, data):
        return self.items(data, "run")

    def test_a_new_ok_entry_is_routine_and_a_failed_one_is_attention(self):
        self.log(self.OLD, self.NEW, self.BAD)
        self.prior([self.OLD])
        data = self.collect(analysis="analysis/a")
        found = {i["current"]: i["bucket"] for i in self.found(data)}
        self.assertEqual(found, {self.NEW[3:]: "routine", self.BAD[3:]: "attention"})
        self.assertEqual(data["runs"]["changes"], [self.OLD, self.NEW, self.BAD])

    def test_a_dropped_entry_is_attention_and_the_hash_file_is_not_read(self):
        self.log(self.NEW)
        self.prior([self.OLD, self.NEW])
        found = self.found(self.collect(analysis="analysis/a"))
        self.assertEqual([(i["bucket"], i["current"]) for i in found], [("attention", "(gone)")])
        self.assertNotIn("code-hashes", json.dumps(found))

    def test_nothing_new_gives_no_item_and_a_first_snapshot_has_no_baseline(self):
        self.log(self.OLD)
        self.prior([self.OLD])
        self.assertEqual(self.found(self.collect(analysis="analysis/a")), [])
        shutil.rmtree(os.path.join(self.root, ".mycelium-extra", "track-changes"))
        data = self.collect(analysis="analysis/a")
        self.assertEqual(self.found(data), [])
        self.assertTrue(any("CHANGES.md" in l and "no earlier snapshot" in l for l in data["coverage"]["limitations"]))

    def test_an_old_snapshot_without_the_key_reports_no_entries(self):
        self.log(self.OLD)
        self.write(".mycelium-extra/track-changes/analysis__a/snapshot.json", json.dumps(
            {"analysis_path": "analysis/a", "runs": {"status": {}, "current": None}}))
        data = self.collect(analysis="analysis/a")
        self.assertEqual(self.found(data), [])
        self.assertTrue(any("CHANGES.md" in l for l in data["coverage"]["limitations"]))


class ReportSectionsTest(Base):
    """A whole-file rewrite of reports/*.qmd that drops sections is an attention item at the next snapshot."""
    QMD = "analysis/a/reports/a.qmd"
    FULL = "# A\n\n## Overview\n\n```{r}\n## not a heading\n```\n\n## Results\n\n### 1. Fit\n"

    def prior(self, reports):
        self.write(".mycelium-extra/track-changes/analysis__a/snapshot.json",
                   json.dumps({"analysis_path": "analysis/a", "reports": reports}))

    def report_items(self, data):
        return self.items(data, "report")

    def test_a_section_dropped_since_the_last_snapshot_is_attention(self):
        self.write(self.QMD, self.FULL)
        self.prior({self.QMD: ["## Overview", "## Results", "### 1. Fit"]})
        self.write(self.QMD, "# A\n\n## Overview\n")
        data = self.collect(analysis="analysis/a")
        found = self.report_items(data)
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0]["bucket"], "attention")
        self.assertIn("## Results", found[0]["observed"])
        self.assertIn("### 1. Fit", found[0]["observed"])
        self.assertNotIn("## Overview", found[0]["observed"])
        self.assertEqual(data["reports"], {self.QMD: ["## Overview"]})

    def test_a_deleted_report_is_attention(self):
        self.prior({self.QMD: ["## Overview"]})
        found = self.report_items(self.collect(analysis="analysis/a"))
        self.assertEqual(len(found), 1, found)
        self.assertIn("file is gone", found[0]["title"])

    def test_unchanged_headings_give_no_item(self):  # control for the two cases above
        self.write(self.QMD, self.FULL)
        self.prior({self.QMD: ["## Overview", "## Results", "### 1. Fit"]})
        data = self.collect(analysis="analysis/a")
        self.assertEqual(self.report_items(data), [])
        self.assertEqual(data["reports"][self.QMD], ["## Overview", "## Results", "### 1. Fit"])

    def test_first_snapshot_is_a_limitation_not_a_pass(self):
        self.write(self.QMD, self.FULL)
        data = self.collect(analysis="analysis/a")
        self.assertEqual(self.report_items(data), [])
        self.assertIn("report sections have no earlier snapshot to compare", data["coverage"]["limitations"])

    def test_the_cli_records_headings_for_the_next_run(self):
        self.write(self.QMD, self.FULL)
        self.cli("--analysis", "analysis/a")
        self.write(self.QMD, "# A\n")
        self.cli("--analysis", "analysis/a")
        with open(os.path.join(self.root, ".mycelium-extra/track-changes/analysis__a/snapshot.json")) as handle:
            data = json.load(handle)
        self.assertEqual(len(self.report_items(data)), 1)


class PlansAndCodeTest(Base):
    def test_two_plans_name_the_folder_so_the_original_must_be_chosen(self):  # F10
        first, second = self.two_plans()
        message = self.cli("--analysis", "analysis/a", fail=True)
        self.assertIn(first, message)
        self.assertIn(second, message)
        self.assertIn("--original", message)
        self.assertFalse(os.path.isdir(os.path.join(self.root, ".mycelium-extra", "track-changes")))
        self.assertIn("no approved plan deadbeef", self.cli("--analysis", "analysis/a", "--original", "deadbeef", fail=True))
        self.assertRegex(message, r"{} \(approved \d\d-\d\d \d\d:\d\d; Fit the model".format(second))

    def test_a_long_list_of_candidate_plans_is_capped(self):  # F10
        for i in range(10):
            self.approve(plan("min_cells {}".format(100 + i)))
        message = self.cli("--analysis", "analysis/a", fail=True)
        self.assertIn("10 approved plans name paths inside analysis/a", message)
        self.assertIn("and 2 more (`verify list` shows them all)", message)
        self.assertEqual(message.count("(approved "), 8)

    def test_a_later_approved_amendment_is_not_called_unauthorized(self):  # F09
        first, second = self.two_plans()
        data = self.collect(analysis="analysis/a", original=first)
        self.assertEqual((data["baselines"]["original_plan"], data["baselines"]["current_plan"], data["baselines"]["relation"]),
                         (first, second, "explicit"))
        plan_item = [i for i in self.items(data, "plan") if "Choice" in i["title"] or "choice" in i["title"]][0]
        self.assertEqual((plan_item["authorization_relation"], plan_item["historical"]), ("covered_current", "different_original"))
        self.assertIn("500", plan_item["title"])
        self.assertIn("200", plan_item["title"])
        self.assertIn("later authorized revision", plan_item["authorization"])
        self.assertNotIn("unauthorized", json.dumps(data).lower().replace("not unauthorized", ""))

    def test_edit_after_the_current_approval_is_unfrozen_with_a_diff(self):
        first, second = self.two_plans()
        self.write(FIT, "min_cells = 50\nalpha = 0.01\n", mtime=time.time())
        data = self.collect(analysis="analysis/a", original=first)
        code = self.items(data, "code")[0]
        self.assertEqual((code["bucket"], code["authorization_relation"], code["difference"]), ("attention", "not_established", "observed"))
        self.assertIn("edited since approval " + second, code["title"])
        self.assertEqual(code["historical"], "different_original")
        self.assertTrue(any(d[0] == "add" and "alpha" in d[1] for d in code["diff"]))
        self.assertTrue(any(d[0] == "del" and "500" in d[1] for d in code["diff"]))  # against the ORIGINAL pin
        self.assertIn("Potential analytical implication", code["potential"])  # 50 and 0.01 are not in the plan
        self.assertEqual(code["consequence"], "potential")
        self.assertIn("freeze " + second, " ".join(code["next"]))

    def test_a_change_whose_numbers_the_plan_already_holds_claims_no_implication(self):  # F11
        first, second = self.two_plans()
        data = self.collect(analysis="analysis/a", original=first)
        code = self.items(data, "code")[0]
        self.assertEqual(code["bucket"], "authorized")  # 200 is in the amended plan and frozen into it
        self.assertEqual(code["potential"], "")
        self.assertEqual(code["authorization_relation"], "covered_current")

    def test_repin_count_and_no_invented_baseline(self):  # F08, F20
        first, second = self.two_plans()
        self.write(PLOT, "print(1)\n", mtime=time.time() - 100)
        third = self.approve(plan("min_cells 200", "run `{}`".format(PLOT), outputs="analysis/a/outputs3/"))
        self.write(PLOT, "print(2)\n", mtime=time.time())
        self.run_cmd("python " + PLOT)  # a run after the edit re-pins it as working code
        data = self.collect(analysis="analysis/a", original=first, current=third)
        item = [i for i in self.items(data, "code") if i["file"] == PLOT][0]
        self.assertIn("re-pinned 1x since approval", item["unknown"])
        self.assertIn("not available (script absent from the original approval)", item["baseline"])
        self.assertEqual(item["historical"], "no_baseline")

    def test_missing_snapshot_is_unavailable_not_fabricated(self):  # F08
        first, second = self.two_plans()
        shutil.rmtree(os.path.join(self.root, ".mycelium-extra", "scripts"))
        self.write(FIT, "min_cells = 7\n", mtime=time.time())
        data = self.collect(analysis="analysis/a", original=first)
        code = self.items(data, "code")[0]
        self.assertEqual((code["difference"], code["diff"]), ("unavailable", []))
        self.assertIn("no line diff exists", code["observed"])
        self.assertTrue(any("no kept baseline snapshot" in l for l in data["coverage"]["limitations"]))

    def test_secret_like_strings_never_reach_any_artifact(self):  # F24
        first, second = self.two_plans()
        secret = "sk-abcdefghijklmnopqrstuvwxyz0123"
        self.write(FIT, 'min_cells = 200\nAPI_KEY = "{}"\npassword = hunter2xyz\n'.format(secret), mtime=time.time())
        out = self.cli("--analysis", "analysis/a", "--original", first)
        folder = os.path.join(self.root, ".mycelium-extra", "track-changes", "analysis__a")
        blob = out
        for name in ("snapshot.json", "brief.md", "report.html"):
            with open(os.path.join(folder, name)) as handle:
                blob += handle.read()
        self.assertNotIn(secret, blob)
        self.assertNotIn("hunter2xyz", blob)
        self.assertIn("[redacted]", blob)
        self.assertIn("replaced with [redacted]", blob)


class ReviewFixesTest(Base):
    def test_a_wildcard_output_is_a_pattern_never_missing(self):
        self.approve(plan("min_cells 500", outputs="analysis/a/outputs/de_<contrast>.csv"))
        data = self.collect(analysis="analysis/a")
        self.assertEqual(self.items(data, "output"), [])
        self.assertTrue(any("pattern(s) matched no file" in l and "de_*.csv" in l for l in data["coverage"]["limitations"]))
        self.write("analysis/a/outputs/de_x.csv", "x\n", mtime=time.time() - 7200)
        self.write(FIT, "min_cells = 7\n", mtime=time.time())
        item = self.items(self.collect(analysis="analysis/a"), "output")[0]
        self.assertIn("analysis/a/outputs/de_x.csv", item["observed"])  # the file the pattern found, not the pattern
        self.assertNotIn("missing", item["title"])

    def test_a_malformed_approval_is_a_message_not_a_traceback(self):
        digest = self.approve(plan("min_cells 500"))
        with open(os.path.join(self.root, ".mycelium-extra", "approvals", digest + ".json"), "w") as handle:
            json.dump({"hash": digest, "plan": 5}, handle)
        message = self.cli("--analysis", "analysis/a", fail=True)
        self.assertIn("invalid approval state", message)
        self.assertNotIn("Traceback", message)

    def test_a_failed_write_still_shows_the_card(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside)
        folder = os.path.join(self.root, ".mycelium-extra", "track-changes", "analysis__a")
        os.makedirs(folder)
        os.symlink(os.path.join(outside, "brief.md"), os.path.join(folder, "brief.md"))  # the state writer refuses
        out = self.cli("--analysis", "analysis/a")
        self.assertIn("Attention", out)
        self.assertIn("Files      none written: refusing a symlinked state target", out)

    def test_redaction_covers_quoted_keys_and_auth_schemes(self):
        redact = tc.Redactor()
        for line in ('"password": "hunter2"', "'api_key': 'abc123def'", "Authorization: Bearer abcdef1234567890",
                     "token=xyz987", "x = 1  # secret: s3cr3tvalue"):
            out = redact(line)
            for leak in ("hunter2", "abc123def", "abcdef1234567890", "xyz987", "s3cr3tvalue"):
                self.assertNotIn(leak, out, line)
        self.assertEqual(redact.count, 5)
        self.assertEqual(redact("min_cells = 500"), "min_cells = 500")

    def test_the_objective_text_is_redacted_too(self):
        self.write("analysis/a/A.md", "Objective: fit with token=abc123xyz789 for the run.\n")
        data = self.collect(analysis="analysis/a")
        self.assertNotIn("abc123xyz789", json.dumps(data))

    def test_legacy_receipts_and_multi_plan_receipts_are_not_misread(self):
        first, second = self.two_plans()
        now = time.time()
        with open(os.path.join(self.root, ".mycelium-extra", "receipts.jsonl"), "a") as handle:
            for record in ({"ts": now, "plans": [second], "kind": "python", "paths": [FIT], "launch_match": "matched", "explore": False},
                           {"ts": now + 1, "plans": [first, second], "kind": "python", "paths": [FIT], "exit_status": 0,
                            "launch_match": "matched", "approval_instance": "deadbeefdeadbeef", "explore": False}):
                handle.write(json.dumps(record) + "\n")
        item = self.items(self.collect(analysis="analysis/a", original=first), "execution")[0]
        self.assertIn("0 failed", item["title"])  # no exit_status is unknown, not "exited None"
        self.assertIn("run completion is unknown for 1 run(s)", item["unknown"])
        self.assertNotIn("different approval instance", item["authorization"])  # a two-plan receipt says nothing about this instance

    def test_edits_outside_the_project_path_are_counted(self):
        path = os.path.join(self.root, "session.jsonl")
        edit = {"type": "assistant", "timestamp": tc.iso(time.time() + 20), "message": {"content": [
            {"type": "tool_use", "name": "Edit", "input": {"file_path": "/somewhere/else/x.py"}}]}}
        with open(path, "w") as handle:
            handle.write(json.dumps(edit) + "\n")
        self.hook("prompt", {"prompt": "focus analysis/a", "transcript_path": path})
        data = self.collect()
        self.assertTrue(any("1 transcript edit(s) lay outside the project path" in l for l in data["coverage"]["limitations"]))

    def test_two_folders_never_share_a_report_folder(self):
        for rel in ("analysis/a-b", "analysis/a/b"):
            os.makedirs(os.path.join(self.root, rel), exist_ok=True)
            self.cli("--analysis", rel)
        folders = sorted(os.listdir(os.path.join(self.root, ".mycelium-extra", "track-changes")))
        self.assertEqual(folders, ["analysis__a-b", "analysis__a__b"])

    def test_scripts_nothing_pinned_are_listed_as_not_observed(self):
        data = self.collect(analysis="analysis/a")
        self.assertIn("scripts no approval pinned and no run touched", data["coverage"]["not_observed"])


    def test_pinned_inputs_are_listed_as_not_observed(self):  # RS-06, R3b-03: a changed input is not compared here
        data = self.collect(analysis="analysis/a")
        self.assertIn("pinned inputs (use verify report)", data["coverage"]["not_observed"])


class ExplainTest(Base):
    def edited(self):
        first, second = self.two_plans()
        self.write(FIT, "min_cells = 50\nalpha = 0.01\n", mtime=time.time())
        item = self.items(self.collect(analysis="analysis/a", original=first), "code")[0]
        return first, item

    def test_explain_prints_five_headings_and_writes_nothing(self):  # M4
        first, item = self.edited()
        before = self.tree()
        out = self.cli("--analysis", "analysis/a", "--original", first, "--explain", item["id"])
        heads = [l for l in out.splitlines() if l and not l.startswith(" ") and not l.startswith("mycelium-extra")]
        self.assertEqual(heads[:5], ["Observed", "Potential", "Unknown", "Authorization", "Evidence"])
        self.assertIn("Potential analytical implication", out)
        self.assertFalse(os.path.exists(os.path.join(self.root, ".mycelium-extra", "track-changes")))
        self.assertEqual(before, self.tree())
        for word in ("safe", "validated", "in scope", "no impact"):
            self.assertNotRegex(out.replace("approves, freezes and validates nothing", ""), r"\b" + word + r"\b")

    def test_explain_takes_a_unique_prefix_and_refuses_the_rest(self):  # M4
        first, item = self.edited()
        self.assertIn(item["id"], self.cli("--analysis", "analysis/a", "--original", first, "--explain", item["id"][:4]))
        message = self.cli("--analysis", "analysis/a", "--original", first, "--explain", "nope", fail=True)
        self.assertIn("no item matches", message)
        self.assertIn(item["id"], message)

    def test_explain_is_bounded(self):  # M4
        first, item = self.edited()
        out = self.cli("--analysis", "analysis/a", "--original", first, "--explain", item["id"])
        self.assertLess(len(out.splitlines()), 30)
        self.assertLess(len(out), 3000)


class PlanWalkthroughTest(Base):
    """The Plan view: the approved plan's steps in order, each with the command it recorded and that
    command's output. It is text only; collecting a report never runs one."""

    def evidence_plan(self, rows, text=None):
        block = "<!-- plan-evidence " + json.dumps({"version": 1, "rows": rows}) + " -->"
        return self.approve((text or plan("min_cells 500")) + "\n\n" + block)

    def test_the_walkthrough_joins_the_block_to_the_plan_rows(self):
        digest = self.evidence_plan([
            {"row": "1", "depends_on": [], "evidence": [
                {"claim": "one script", "cmd": "ls analysis/a/scripts", "out": "01_fit.py"}]},
            {"row": "2", "depends_on": ["1"], "evidence": [
                {"claim": "the threshold", "cmd": "head -n 1 analysis/a/scripts/01_fit.py",
                 "out": "min_cells = 500"}]}], text=plan("min_cells 500", "fit the model"))
        walk = self.collect(analysis="analysis/a")["walkthrough"]
        self.assertEqual(walk["plan"], "current approved plan " + digest)
        self.assertEqual([r["row"] for r in walk["rows"]], ["1", "2"])
        self.assertEqual(walk["rows"][1]["step"], "fit the model")
        self.assertEqual(walk["rows"][1]["depends_on"], ["1"])
        self.assertEqual(walk["rows"][1]["evidence"][0]["cmd"], "head -n 1 analysis/a/scripts/01_fit.py")
        self.assertEqual(walk["rows"][1]["evidence"][0]["out"], "min_cells = 500")

    def test_collecting_never_runs_a_recorded_command(self):  # the page shows text; verify re-runs
        self.evidence_plan([{"row": "1", "evidence": [
            {"claim": "would write", "cmd": "touch analysis/a/ran.txt", "out": ""}]}])
        self.collect(analysis="analysis/a")
        self.assertFalse(os.path.exists(os.path.join(self.root, "analysis/a/ran.txt")))

    def test_a_secret_like_command_never_reaches_the_page(self):
        self.write("analysis/a/A.md", "Objective: Characterize interferon response.\n")
        self.evidence_plan([{"row": "1", "evidence": [
            {"claim": "api", "cmd": "curl --token=hunter2 https://example.test", "out": "ok"}]}])
        data = self.collect(analysis="analysis/a")
        self.assertNotIn("hunter2", json.dumps(data))
        self.assertIn("[redacted]", data["walkthrough"]["rows"][0]["evidence"][0]["cmd"])

    def test_a_block_that_does_not_parse_is_a_note_and_the_rows_still_show(self):
        text = plan("min_cells 500") + "\n\n<!-- plan-evidence {not json} -->"
        self.approve(text)
        walk = self.collect(analysis="analysis/a")["walkthrough"]
        self.assertIn("did not parse", walk["note"])
        self.assertEqual([r["row"] for r in walk["rows"]], ["1"])
        self.assertEqual(walk["rows"][0]["evidence"], [])

    def test_a_plan_without_a_block_still_walks_its_rows(self):
        self.approve(plan("min_cells 500"))
        walk = self.collect(analysis="analysis/a")["walkthrough"]
        self.assertEqual(walk["note"], "")
        self.assertEqual([r["row"] for r in walk["rows"]], ["1"])
        self.assertEqual(walk["rows"][0]["evidence"], [])


class ExecutionAndOutputsTest(Base):
    def test_failed_then_successful_retry_keeps_both(self):  # F17
        digest = self.approve(plan("min_cells 500"))
        self.run_cmd("python " + FIT, code=1)
        self.run_cmd("python " + FIT, code=0)
        item = self.items(self.collect(analysis="analysis/a"), "execution")[0]
        self.assertEqual(item["bucket"], "attention")
        self.assertIn("exited 1; a later run of the same path", item["observed"])
        self.assertIn("(both kept)", item["observed"])
        self.assertIn("2 run(s), 1 failed", item["title"])

    def test_unmatched_launch_and_sbatch_claim_nothing_about_completion(self):  # F18, F19
        digest = self.approve(plan("min_cells 500"))
        self.run_cmd("python " + FIT, pre=False)  # no Pre: the gate never saw the launch
        with open(os.path.join(self.root, ".mycelium-extra", "receipts.jsonl"), "a") as handle:
            handle.write(json.dumps({"ts": time.time(), "plans": [digest], "kind": "sbatch", "paths": [FIT], "exit_status": "unknown",
                                     "launch_match": "matched", "explore": False}) + "\n")
        item = self.items(self.collect(analysis="analysis/a"), "execution")[0]
        self.assertEqual(item["bucket"], "attention")
        self.assertIn("Execution evidence gap", item["summary"])
        self.assertIn("1 sbatch submission(s) show submission only, not that the job finished", item["unknown"])
        self.assertIn("1 run(s) had no matched launch record", item["unknown"])
        self.assertNotIn("verified", json.dumps(item).lower())

    def test_outputs_older_than_the_code_are_flagged_never_called_current(self):
        first, second = self.two_plans()
        self.write("analysis/a/outputs2/result.tsv", "x\n", mtime=time.time() - 7200)
        self.write(FIT, "min_cells = 200\n# touched\n", mtime=time.time())
        self.write("analysis/a/outputs2/result.tsv", "x\n", mtime=time.time() - 7200)
        plan_text = plan("min_cells 200", outputs="analysis/a/outputs2/result.tsv")
        third = self.approve(plan_text)
        self.write(FIT, "min_cells = 201\n", mtime=time.time())
        self.write("analysis/a/outputs2/result.tsv", "x\n", mtime=time.time() - 7200)
        data = self.collect(analysis="analysis/a", original=first, current=third)
        out = self.items(data, "output")
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0]["currency"], out[0]["bucket"]), ("older_than_change", "attention"))
        self.assertIn("modification time", out[0]["unknown"])


class FocusAndTranscriptTest(Base):
    def transcript(self, lines):
        path = os.path.join(self.root, "session.jsonl")
        with open(path, "w") as handle:
            for line in lines:
                handle.write((line if isinstance(line, str) else json.dumps(line)) + "\n")
        return path

    def tool(self, name, side=False, **inp):
        return {"type": "assistant", "isSidechain": side, "timestamp": tc.iso(time.time() + 20),
                "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}

    def focused(self, lines):
        path = self.transcript(lines)
        self.hook("prompt", {"prompt": "focus analysis/a", "transcript_path": path})
        return path

    def test_direct_edit_to_another_analysis_is_shown_with_its_uncertainty(self):  # F14, F13, F15, F16, F24
        secret = "hunter2-do-not-copy"
        self.focused([
            {"type": "user", "timestamp": tc.iso(time.time() + 1), "message": {"content": "my key is " + secret}},
            self.tool("Edit", file_path=os.path.join(self.root, "analysis/b/model.py")),
            self.tool("Write", side=True, file_path=os.path.join(self.root, "analysis/b/extra.py")),
            self.tool("Edit", file_path=os.path.join(self.root, FIT)),
            self.tool("Edit", file_path=os.path.join(self.root, "tools/helper.py")),
            self.tool("Bash", command="python analysis/b/model.py --token " + secret),
            "{not json at all tool_use",
        ])
        data = self.collect()
        self.assertEqual(data["analysis_path"], "analysis/a")
        far = [i for i in self.items(data, "focus") if i["file"].startswith("analysis/b")][0]
        self.assertEqual((far["bucket"], far["focus_relation"], far["semantic_relation"]), ("attention", "outside_path", "unassessed"))
        self.assertEqual(far["attribution"], "contextual")  # one of the two edits came from a subagent
        self.assertIn("Relationship to current focus not established", far["summary"])
        self.assertIn("may be a supporting dependency", far["unknown"])
        shared = [i for i in self.items(data, "focus") if i["bucket"] == "routine"][0]
        self.assertEqual(shared["focus_relation"], "unknown")
        self.assertFalse([i for i in data["items"] if FIT in i["file"] and i["kind"] == "focus"])  # inside the focus: not drift
        self.assertEqual(data["coverage"]["claude_transcript"], "partial")
        self.assertIn("`focus switch analysis/b`", tc.card(data).splitlines()[-1])  # the target, not a word of the title
        self.assertTrue(any("shell commands mention other analyses (analysis/b x1)" in l for l in data["coverage"]["limitations"]))
        self.assertNotIn(secret, json.dumps(data))  # no prompt or command text is kept

    def test_siblings_under_nbs_are_other_analyses_too(self):  # real repos keep analyses under nbs/
        for name in ("topic_a", "topic_b"):
            os.makedirs(os.path.join(self.root, "nbs", name))
        path = self.transcript([
            self.tool("Edit", file_path=os.path.join(self.root, "nbs/topic_b/fit.py")),
            self.tool("Edit", file_path=os.path.join(self.root, "nbs/topic_a/inside.py")),
            self.tool("Edit", file_path=os.path.join(self.root, "analysis/a/elsewhere.py")),
            self.tool("Bash", command="python nbs/topic_b/fit.py"),
        ])
        self.hook("prompt", {"prompt": "focus nbs/topic_a", "transcript_path": path})
        data = self.collect()
        self.assertEqual(data["analysis_path"], "nbs/topic_a")
        far = [i for i in self.items(data, "focus") if i["bucket"] == "attention"]
        self.assertEqual([i["target"] for i in far], ["nbs/topic_b"])
        self.assertIn("`focus switch nbs/topic_b`", tc.card(data).splitlines()[-1])
        shared = [i for i in self.items(data, "focus") if i["bucket"] == "routine"][0]
        self.assertIn("outside nbs/ during the focus", shared["title"])
        self.assertTrue(any("nbs/topic_b x1" in l for l in data["coverage"]["limitations"]))

    def test_edits_before_the_focus_started_are_not_counted(self):
        old = self.tool("Edit", file_path=os.path.join(self.root, "analysis/b/old.py"))
        old["timestamp"] = tc.iso(time.time() - 3600)
        self.focused([old])
        self.assertEqual(self.items(self.collect(), "focus"), [])

    def test_a_large_transcript_is_read_in_part_and_says_so(self):  # F22
        lines = [self.tool("Edit", file_path=os.path.join(self.root, "analysis/b/m{}.py".format(i))) for i in range(400)]
        self.focused(lines)
        tc.CAP_TRANSCRIPT_BYTES, saved = 20000, tc.CAP_TRANSCRIPT_BYTES
        self.addCleanup(setattr, tc, "CAP_TRANSCRIPT_BYTES", saved)
        data = self.collect()
        self.assertEqual(data["coverage"]["claude_transcript"], "partial")
        self.assertIn("only the last 19 KB of the transcript was read", data["coverage"]["transcript_note"])
        self.assertLess(len(self.items(data, "focus")[0]["evidence"]), 400)  # a part of the edits, not all of them

    def test_no_observation_is_not_reported_as_staying_on_task(self):  # F30
        self.hook("prompt", {"prompt": "focus analysis/a"})
        data = self.collect()
        self.assertEqual(data["items"], [])
        text = tc.card(data) + tc.brief(data)
        self.assertIn("Unknown", tc.card(data))
        self.assertIn("shell-made edits", text)
        self.assertNotRegex(text.lower(), r"on task|stayed focused|no drift|no issues")

    def test_item_ids_survive_a_regeneration(self):
        first, second = self.two_plans()
        a = self.collect(analysis="analysis/a", original=first)
        time.sleep(1.1)
        b = self.collect(analysis="analysis/a", original=first)
        self.assertNotEqual(a["generated_at"], b["generated_at"])
        self.assertEqual([i["id"] for i in a["items"]], [i["id"] for i in b["items"]])


class DamagedApprovalTest(Base):
    def test_a_damaged_approval_record_is_reported_not_skipped_silently(self):
        digest = self.approve("Plan\n\n| 1 | run `{}` | x | repo | check |\n\nPlan status: READY".format(FIT))
        self.write(".mycelium-extra/approval-instances/{}/000.json".format(digest), "{not json")
        snap = self.collect(analysis="analysis/a")
        lines = snap["coverage"]["limitations"]
        self.assertTrue(any("damaged" in l and "000.json" in l for l in lines), lines)


class SafetyTest(Base):
    def test_the_report_changes_nothing_but_its_own_folder(self):  # F25
        first, second = self.two_plans()
        self.hook("prompt", {"prompt": "focus analysis/a"})
        before = self.tree()
        mtimes = {p: os.path.getmtime(os.path.join(self.root, ".mycelium-extra", p)) for p in before}
        scripts = os.path.getmtime(os.path.join(self.root, FIT))
        self.cli("--original", first)
        self.assertEqual(self.tree(), before)
        self.assertEqual({p: os.path.getmtime(os.path.join(self.root, ".mycelium-extra", p)) for p in before}, mtimes)
        self.assertEqual(os.path.getmtime(os.path.join(self.root, FIT)), scripts)
        folder = os.path.join(self.root, ".mycelium-extra", "track-changes", "analysis__a")
        self.assertEqual(sorted(os.listdir(folder)), ["brief.md", "report.html", "snapshot.json"])
        self.assertTrue(all(oct(os.stat(os.path.join(folder, n)).st_mode & 0o777) == "0o600" for n in os.listdir(folder)))

    def test_a_linked_output_folder_is_refused(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside)
        os.symlink(outside, os.path.join(self.root, ".mycelium-extra", "track-changes"))
        self.assertIn("refusing to write", self.cli("--analysis", "analysis/a", fail=True))
        self.assertEqual(os.listdir(outside), [])

    def test_html_is_inert_for_hostile_values(self):  # F23, F29
        evil = "</script><img src=x onerror=alert(1)> \"'&"
        first = self.approve(plan("min_cells 500"))
        self.write(FIT, "min_cells = 500\n", mtime=time.time() - 3600)
        second = self.approve(plan(evil, outputs="analysis/a/outputs2/"))
        self.cli("--analysis", "analysis/a", "--original", first)
        with open(os.path.join(self.root, ".mycelium-extra", "track-changes", "analysis__a", "report.html"), encoding="utf-8") as handle:
            page = handle.read()
        self.assertEqual(page.count("</script>"), 2)  # the data block and the viewer: nothing inside a value can end one
        self.assertNotIn("<img", page)
        payload = re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S).group(1)
        data = json.loads(payload)
        self.assertTrue(any("</script>" in i["observed"] for i in data["items"]))  # the value survives, as text
        self.assertIn("Content-Security-Policy", page)
        for banned in ("innerHTML", "eval(", "fetch(", "XMLHttpRequest", "http://", "https://", "outerHTML", "document.write"):
            self.assertNotIn(banned, page)

    def test_embedded_data_escapes_line_separators_and_markup(self):  # F23
        render = tc.load_render(PLUGIN)
        hostile = "</script><!-- \u2028 \u2029 \"' & <b>"
        data = {"analysis_path": hostile, "items": [{"title": hostile}], "evidence": [], "timeline": [], "counts": {}}
        page = render.render(data, "brief " + hostile)
        self.assertEqual(page.count("</script>"), 2)
        payload = page.split('id="data">')[1].split("</script>")[0]
        for raw in ("<!--", "\u2028", "\u2029", "<b>"):
            self.assertNotIn(raw, payload)
        self.assertEqual(json.loads(payload)["items"][0]["title"], hostile)  # and it decodes back exactly

    def test_viewer_runs_and_every_control_clicks(self):
        node = shutil.which("node")
        if not node and os.environ.get("MX_REQUIRE_NODE"):  # set by the CI job that has Node: the viewer must not go untested
            self.fail("node is required here (MX_REQUIRE_NODE is set)")
        if not node:
            self.skipTest("node not installed")
        first, second = self.two_plans()
        self.write(FIT, "min_cells = 50\nalpha = 0.01\n", mtime=time.time())
        self.cli("--analysis", "analysis/a", "--original", first)
        page = os.path.join(self.root, ".mycelium-extra", "track-changes", "analysis__a", "report.html")
        proc = subprocess.run([node, os.path.join(HERE, "viewer_smoke.js"), page], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK clicks=", proc.stdout)

    def test_viewer_draws_the_plan_walkthrough(self):
        node = shutil.which("node")
        if not node and os.environ.get("MX_REQUIRE_NODE"):  # set by the CI job that has Node: the viewer must not go untested
            self.fail("node is required here (MX_REQUIRE_NODE is set)")
        if not node:
            self.skipTest("node not installed")
        block = "<!-- plan-evidence " + json.dumps({"version": 1, "rows": [
            {"row": "1", "depends_on": [], "evidence": [
                {"claim": "one script", "cmd": "ls analysis/a/scripts", "out": "01_fit.py"}]}]}) + " -->"
        self.approve(plan("min_cells 500") + "\n\n" + block)
        self.cli("--analysis", "analysis/a")
        page = os.path.join(self.root, ".mycelium-extra", "track-changes", "analysis__a", "report.html")
        with open(page, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("ls analysis/a/scripts", text)  # the recorded command and its output reach the page
        self.assertIn("01_fit.py", text)
        proc = subprocess.run([node, os.path.join(HERE, "viewer_smoke.js"), page], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK clicks=", proc.stdout)

    def draw_states(self, page, *labels):
        """Draw a report page under the DOM stub (viewer_states.js); one dict per step: text, pills, dots."""
        node = shutil.which("node")
        if not node and os.environ.get("MX_REQUIRE_NODE"):
            self.fail("node is required here (MX_REQUIRE_NODE is set)")
        if not node:
            self.skipTest("node not installed")
        proc = subprocess.run([node, os.path.join(HERE, "viewer_states.js"), page] + list(labels), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return [json.loads(line) for line in proc.stdout.splitlines()]

    def page_of(self, **fields):
        """A minimal report payload, rendered to a page in the test folder."""
        data = {"analysis_path": "analysis/a", "generated_at": "t", "objective": {"text": "o", "source": ""}, "focus": {},
                "baselines": {"original_plan": "", "current_plan": ""}, "counts": {"attention": 0, "authorized": 0, "routine": 0},
                "coverage": {"limitations": [], "not_observed": []}, "items": [], "evidence": [], "timeline": []}
        data.update(fields)
        path = os.path.join(self.root, "state.html")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(tc.load_render(PLUGIN).render(data, ""))
        return path

    def item(self, **fields):
        base = {"id": "I-1", "kind": "code", "title": "t", "bucket": "attention", "file": "analysis/a/s.py", "difference": "observed",
                "focus_relation": "x", "semantic_relation": "x", "authorization_relation": "covered_current", "historical": "x",
                "consequence": "x", "attribution": "x", "currency": "not_checked", "summary": "s", "observed": "", "potential": "",
                "unknown": "", "baseline": "", "current": "", "authorization": "", "context": "", "limitations": [], "next": [],
                "evidence": [], "diff": []}
        base.update(fields)
        return base

    def test_viewer_empty_report_says_so_instead_of_a_blank_list(self):  # no runs, no changes
        page = self.page_of()
        review, evidence = self.draw_states(page, "Evidence")
        self.assertIn("No changes were recorded", review["text"])
        self.assertNotIn("Select a change", review["text"])  # nothing to select
        self.assertIn("not evidence that nothing changed or ran", review["text"])
        self.assertIn("No evidence records were kept", evidence["text"])

    def test_viewer_status_is_a_pill_with_a_word_not_a_dot(self):
        items = [self.item(id="I-1", bucket="attention", title="a"), self.item(id="I-2", bucket="authorized", title="b"),
                 self.item(id="I-3", bucket="routine", title="c")]
        page = self.page_of(items=items, counts={"attention": 1, "authorized": 1, "routine": 1})
        (state,) = self.draw_states(page)
        everything = self.draw_states(page, "All")[1]  # the All filter shows every row
        self.assertEqual(state["dots"], 0)
        words = [(cls.split(" ")[1], word) for cls, word in everything["pills"]]
        self.assertIn(("gap", "gap"), words)  # the JSON bucket is `attention`; a person reads `gap`
        self.assertIn(("pass", "pass"), words)
        self.assertIn(("routine", "routine"), words)
        self.assertNotIn("attention", [word for _, word in words])
        self.assertNotIn("authorized", [word for _, word in words])
        self.assertTrue(any(c.startswith("Gap") for c in re.findall(r"chip[^\n]*", state["text"])) or "Gap" in state["text"])
        css = os.path.join(PLUGIN, "skills", "track-changes", "assets", "viewer.css")
        with open(css, encoding="utf-8") as handle:
            self.assertNotIn(".dot", handle.read())

    def test_viewer_names_a_stale_pin_and_a_stale_output(self):
        pin = {"id": "E-1", "source": "pin", "ref": "r", "detail": "d"}
        edited = self.item(id="I-1", title="edited", authorization_relation="not_established", evidence=["E-1"])
        brand_new = self.item(id="I-2", title="newscript", authorization_relation="not_established")  # no pin, so none to be stale
        old_output = self.item(id="I-3", title="outputs", kind="output", currency="older_than_change")
        page = self.page_of(items=[edited, brand_new, old_output], evidence=[pin], counts={"attention": 3, "authorized": 0, "routine": 0})
        first, second, third = self.draw_states(page, "newscript", "outputs")
        stale = lambda state: [word for cls, word in state["pills"] if cls == "pill stale" and word.startswith("stale ")]
        self.assertEqual(stale(first), ["stale pin"])
        self.assertEqual(stale(second), [])
        self.assertEqual(stale(third), ["stale output"])

    def test_viewer_long_paths_wrap_and_show_in_full(self):
        long_path = "analysis/a/" + "very_long_directory_name/" * 12 + "01_fit.py"
        page = self.page_of(items=[self.item(file=long_path, title="t " + "x" * 300)], counts={"attention": 1, "authorized": 0, "routine": 0})
        (state,) = self.draw_states(page)
        self.assertIn(long_path, state["text"])  # the row clips the path; the detail shows it whole
        css = os.path.join(PLUGIN, "skills", "track-changes", "assets", "viewer.css")
        with open(css, encoding="utf-8") as handle:
            text = handle.read()
        self.assertRegex(text, r"#app \{[^}]*overflow-wrap: anywhere")
        self.assertRegex(text, r"\.step \.btn \{[^}]*white-space: normal")  # a long command must not clip under overflow-x: clip

    def test_viewer_text_colours_pass_wcag_aa(self):
        css = os.path.join(PLUGIN, "skills", "track-changes", "assets", "viewer.css")
        with open(css, encoding="utf-8") as handle:
            text = handle.read()

        def lum(hex_value):
            rgb = [int(hex_value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
            return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]

        def ratio(a, b):
            hi, lo = sorted((lum(a), lum(b)), reverse=True)
            return (hi + 0.05) / (lo + 0.05)

        light = text.split(':root[data-theme="dark"]')[0]
        dark = text.split(':root[data-theme="dark"]')[1].split("@media")[0]
        used = set(re.findall(r"(?<![-\w])color: var\(--([\w-]+)\)", text))
        alias = {"st-authorized": "pass", "st-attention": "stale", "st-routine": "routine"}
        used = {alias.get(name, name) for name in used}
        self.assertIn("fail", used)
        for theme in (light, dark):
            tok = dict(re.findall(r"--([\w-]+): (#[0-9a-f]{6});", theme))
            for name in used - {"focus"}:
                for ground in ("paper", "paper-2"):
                    self.assertGreaterEqual(ratio(tok[name], tok[ground]), 4.5, "{} on {}".format(name, ground))

    def asset(self, name):
        with open(os.path.join(PLUGIN, "skills", "track-changes", "assets", name), encoding="utf-8") as handle:
            return handle.read()

    def test_viewer_views_are_pressed_buttons_not_half_a_tab_pattern(self):  # T3, T6, T12
        item = self.item(diff=[["add", "+x"]], baseline="b")
        page = self.page_of(items=[item], counts={"attention": 1, "authorized": 0, "routine": 0})
        review, diff = self.draw_states(page, "Diff")
        self.assertNotIn("tab", review["roles"])  # tab roles without arrow keys and panels would mislead
        self.assertNotIn("tablist", review["roles"])
        self.assertEqual([v[0] for v in review["views"]][:1], ["true"])
        self.assertEqual([v[0] for v in diff["views"]].count("true"), 1)
        self.assertIn(review["themePressed"], ("true", "false"))
        self.assertTrue(review["live"])  # the copy result is announced
        self.assertEqual(len(diff["scrollers"]), 1)  # the diff box takes a tab stop and a name

    def test_viewer_selected_journal_row_is_not_the_focus_ring(self):  # T5
        rule = re.search(r'\.journal \[aria-pressed="true"\] \{([^}]*)\}', self.asset("viewer.css")).group(1)
        self.assertNotIn("accent", rule)  # the accent is the focus ring
        self.assertNotRegex(rule, r"border:\s*2px")  # and a wider border moves the box

    def test_viewer_control_borders_have_3_to_1_contrast(self):  # T8
        css = self.asset("viewer.css")
        for selector in (r"\.btn", r"\.search"):
            self.assertRegex(css, selector + r" \{[^}]*border: 1px solid var\(--ink-2\)")
        self.assertRegex(css, r'\.chip\[aria-pressed="true"\] \{[^}]*border-color: var\(--ink-2\)')
        with open(os.path.join(PLUGIN, "DESIGN.md"), encoding="utf-8") as handle:
            design = handle.read()
        tok = dict(re.findall(r'^  ([\w-]+): "(#[0-9a-f]{6})"', design, re.M))

        def lum(hex_value):
            rgb = [int(hex_value[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
            return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]

        for ink, paper in (("ink-2", "paper"), ("ink-2-dark", "paper-dark")):
            hi, lo = sorted((lum(tok[ink]), lum(tok[paper])), reverse=True)
            self.assertGreaterEqual((hi + 0.05) / (lo + 0.05), 3.0, ink)

    def test_viewer_has_one_main_landmark(self):  # T13
        page = self.page_of()
        with open(page, encoding="utf-8") as handle:
            text = handle.read()
        self.assertEqual(text.count("<main"), 1)
        self.assertNotIn('h("main"', self.asset("journal.js"))  # the journal view must not nest a second one

    def test_viewer_script_parses(self):
        node = shutil.which("node")
        if not node and os.environ.get("MX_REQUIRE_NODE"):  # set by the CI job that has Node: the viewer must not go untested
            self.fail("node is required here (MX_REQUIRE_NODE is set)")
        if not node:
            self.skipTest("node not installed")
        js = os.path.join(PLUGIN, "skills", "track-changes", "assets", "viewer.js")
        proc = subprocess.run([node, "--check", js], stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_no_focus_needs_an_explicit_analysis_when_several_exist(self):  # F32
        message = self.cli(fail=True)
        self.assertIn("pass --analysis <folder>", message)
        self.assertIn("analysis/a", message)
        self.assertIn("Attention", self.cli("--analysis", "analysis/a", "--no-write"))

    def test_unsafe_analysis_path_is_refused(self):  # F07
        for bad in ("analysis/../etc", "/etc", "analysis/nope"):
            self.assertIn("no focus", self.cli("--analysis", bad, fail=True))

    def test_each_session_uses_only_its_own_focus(self):  # F03
        self.hook("prompt", {"prompt": "focus analysis/a"}, "s1")
        self.hook("prompt", {"prompt": "focus analysis/b"}, "s2")
        self.assertIn("track-changes analysis/a", self.cli("--no-write"))  # $CLAUDE_CODE_SESSION_ID is s1
        self.assertIn("track-changes analysis/b", self.cli("--session", "s2", "--no-write"))
        bare = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        message = self.cli("--no-write", fail=True, env=bare)
        self.assertIn("no session id", message)
        self.assertIn("pass --analysis", message)

    def test_a_focus_left_open_by_an_earlier_session_is_not_this_sessions(self):  # F06
        self.hook("prompt", {"prompt": "focus analysis/b"}, "old-session")  # never ended
        message = self.cli(fail=True)  # this session (s1) has no focus
        self.assertIn("this session has no open focus", message)
        data = self.collect(analysis="analysis/a")
        self.assertFalse(data["focus"]["active_at_snapshot"])
        self.assertEqual(data["coverage"]["claude_transcript"], "not_requested")
        self.assertFalse(self.collect(analysis="analysis/b")["focus"]["active_at_snapshot"])  # old-session's focus is not s1's

    def test_without_a_gate_it_still_reports_what_it_cannot_read(self):  # F26
        bare = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, bare)
        os.makedirs(os.path.join(bare, "analysis", "x"))
        with open(SCRIPT) as source:
            proc = subprocess.run([sys.executable, "-", "--plugin-root", PLUGIN, "--repo", bare, "--analysis", "analysis/x",
                                   "--no-write", "--json"], stdin=source, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  cwd=bare, universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(any("no .mycelium-extra/gate.json" in l for l in data["coverage"]["limitations"]))
        self.assertEqual(data["coverage"]["mycelium"], "absent")

    def test_card_shape(self):
        first, second = self.two_plans()
        card = self.cli("--analysis", "analysis/a", "--original", first)
        lines = card.splitlines()
        self.assertTrue(lines[0].startswith("mycelium-extra · track-changes analysis/a · snapshot "))
        self.assertTrue(lines[1].startswith("Baseline   original {} · current {}".format(first, second)))
        self.assertTrue(any(l.startswith("Attention  ") for l in lines))
        self.assertTrue(any(l.startswith("Unknown    ") for l in lines))
        self.assertTrue(any(l.startswith("▶ ") for l in lines))
        self.assertIn("(newest approved plan naming this folder; --current to choose)", lines[1])
        explicit = self.cli("--analysis", "analysis/a", "--original", first, "--current", second, "--no-write")
        self.assertNotIn("--current to choose", explicit)


if __name__ == "__main__":
    unittest.main()

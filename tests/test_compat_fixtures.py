"""Backward-read fixtures (RC-26): today's readers on the records mycelium-extra 0.39.1 wrote.

Run: python3.12 tests/test_compat_fixtures.py

`tests/fixtures/compat-1.0/project/` holds one session's records (see its README): the state folder as
`state/` (the repository's .gitignore drops `.mycelium-extra/`), the provenance bundle of the plan, and the
analysis it came from. Each test copies the project to a temporary folder, renames `state/` back, restores the file
times the records name, and runs one reader. The fixtures are never regenerated; a later format needs a new
folder. The red case at the end patches the completion reader to require a new key and shows the checks fail.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FIXTURE = os.path.join(HERE, "fixtures", "compat-1.0", "project")
HOOKS = os.path.join(REPO, "hooks")
VERIFY = os.path.join(REPO, "skills", "verify", "scripts", "verify.py")
TRACK = os.path.join(REPO, "skills", "track-changes", "scripts", "track_changes.py")
PACKET = os.path.join(REPO, "skills", "plan-review", "scripts", "review_packet.py")
sys.path.insert(0, HOOKS)
import gate  # noqa: E402
import focus  # noqa: E402
import provenance  # noqa: E402

DIGEST = "fe7b4d89"
ANALYSIS = "analysis/vaccine-response"
PROV = ANALYSIS + "/provenance"
SESSION = "compat-session"
RUN_FOLDER = "run_20261201_paired-test"
EXPECT = ANALYSIS + "/tests/expect.json"
SCRIPT_01, SCRIPT_02, SCRIPT_03 = (ANALYSIS + "/scripts/" + n for n in
                                   ("01_select_samples.py", "02_paired_test.py", "03_summary.R"))
ROOT_TOKEN = "/FIXTURE_ROOT"


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def read_text(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def write_json(path, value):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle)


def completion_check(module, folder):
    """The completion reader under test: the fixture bundle is complete, and a bundle with no marker is legacy."""
    got = module.bundle_state(folder, DIGEST)
    if got != "complete":
        raise AssertionError("bundle_state read the 0.39.1 completion marker as {!r}".format(got))


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class CompatFixtures(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mx-compat-test-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "project")
        shutil.copytree(FIXTURE, self.root, symlinks=True)
        os.rename(os.path.join(self.root, "state"), os.path.join(self.root, ".mycelium-extra"))
        self.state = os.path.join(self.root, ".mycelium-extra")
        self.restore_times()
        subprocess.run(["git", "init", "-q", self.root], check=True)
        subprocess.run(["git", "-C", self.root, "add", "-A"], check=True)
        subprocess.run(["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"],
                       check=True, stdout=subprocess.PIPE)

    # ------------------------------------------------------------ the copy

    def receipts(self):
        with open(os.path.join(self.state, "receipts.jsonl"), encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def restore_times(self):
        """A checkout sets every file time to now. Give back the times the receipts recorded for scripts, pinned
        inputs and outputs, so size-and-time checks read the files as the session left them."""
        times = {}
        for receipt in self.receipts():  # a later receipt of the same file wins
            if isinstance(receipt.get("script"), dict) and receipt["script"].get("path"):
                times[receipt["script"]["path"]] = receipt["script"]["mtime_ns"]
            for rel, pin in (receipt.get("pins") or {}).items():
                times[rel] = pin["mtime_ns"]
            for rel, pair in (receipt.get("outputs_after") or {}).items():
                times[rel] = pair[1]
        for ns in (read_json(os.path.join(self.state, "script-pins", DIGEST + ".json"))[SCRIPT_03],):
            times[SCRIPT_03] = ns["mtime_ns"]
        for rel, ns in times.items():
            os.utime(os.path.join(self.root, rel), ns=(ns, ns))

    def extend_window(self):
        """Copy only: the fixture's approval is older than 24 hours by now, so widen the window in the copy's
        gate.json instead of moving any time. The order the records name (approval, re-pin, launch) stays as written.
        The open launch gets a fresh time, since the gate calls a launch record older than a day abandoned."""
        gate_json = os.path.join(self.state, "gate.json")
        config = read_json(gate_json)
        config["approval_hours"] = 24 * 365 * 100
        write_json(gate_json, config)
        folder = os.path.join(self.state, "launches")
        for name in os.listdir(folder):
            if name.endswith(".json"):
                path = os.path.join(folder, name)
                record = read_json(path)
                record["ts"] = record["started"] = time.time() - 60
                write_json(path, record)

    def env(self):
        env = dict(os.environ)
        for name in ("VIRTUAL_ENV", "CLAUDE_PLUGIN_ROOT", "CONDA_PREFIX"):
            env.pop(name, None)
        return env

    def run_cli(self, *argv, **kw):
        proc = subprocess.run(list(argv), cwd=self.root, env=self.env(), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        if not kw.get("fail_ok"):
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        return proc

    def verify(self, *args):
        return self.run_cli(sys.executable, VERIFY, "--plugin-root", REPO, "--repo", self.root, *args)

    def hook(self, entry, event):
        event = dict(event, cwd=self.root)
        proc = subprocess.run([sys.executable, os.path.join(HOOKS, "gate_run.py"), entry], cwd=self.root,
                              env=self.env(), input=json.dumps(event), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout) if proc.stdout.strip() else None

    # ------------------------------------------------------------ the ratified surface

    def test_verify_stale_reads_the_bundle_and_finds_nothing_stale(self):
        # a clean result names no plan, so the plan is named by the checks around it: `status` and the stale control
        out = self.verify("stale", "--content").stdout
        self.assertIn("0 of 1 verified plans stale.", out)
        self.assertIn("content checked against the saved SHA256", out)  # it read the plan's saved output hashes
        self.assertIn(DIGEST, self.verify("status").stdout)

    def test_verify_stale_still_sees_an_edit_after_the_bundle(self):  # control: the reader is not just silent
        with open(os.path.join(self.root, SCRIPT_02), "a", encoding="utf-8") as handle:
            handle.write("\n# edited after the bundle\n")
        out = self.verify("stale").stdout
        self.assertIn("## Plan {} - `{}`".format(DIGEST, ANALYSIS), out)
        self.assertIn("1 of 1 verified plans stale.", out)

    def test_verify_status_reads_the_row(self):
        rows = json.loads(self.verify("status", "--json").stdout)
        self.assertEqual(len(rows), 1, rows)
        row = rows[0]
        self.assertEqual((row["hash"], row["analysis_dir"], row["verified"]),
                         (DIGEST, ANALYSIS, "CONFORMS_WITH_GAPS (complete)"))
        self.assertEqual((row["runs"], row["lint"], row["manifest"]), (6, "clean", "listed: active"))

    def test_verify_runs_lists_the_analysis(self):
        out = self.verify("runs", ANALYSIS).stdout
        self.assertIn("# Runs in `{}`".format(ANALYSIS), out)
        row = [line for line in out.splitlines() if line.startswith("| " + RUN_FOLDER)]
        self.assertEqual(len(row), 1, out)  # the old record: one run folder with its RUN.txt label
        self.assertEqual([c.strip() for c in row[0].strip("|").split("|")][:4], [RUN_FOLDER, "1", "-", "current"])
        self.assertNotIn("No `run_<YYYYMMDD>_<slug>` folders here.", out)
        self.assertIn("## Findings\n\nNone.", out)  # a labelled run raises no finding
        self.assertIn(DIGEST, read_text(os.path.join(self.root, ANALYSIS, RUN_FOLDER, "RUN.txt")))  # the label names the plan

    def test_verify_refs_finds_the_script_in_the_saved_plan(self):
        result = json.loads(self.verify("refs", SCRIPT_01, "--json").stdout)
        self.assertEqual([b["hash"] for b in result["bundles"]], [DIGEST])
        self.assertEqual(result["bundles"][0]["hits"][0][0], "possible")
        self.assertEqual(result["unsearched"], 0)  # the bundle has a validation record, so its pins are searched

    def test_verify_refs_searches_the_validation_record(self):  # validation-<hash>.json
        record = read_json(os.path.join(self.root, PROV, "validation-{}.json".format(DIGEST)))
        self.assertEqual(record["hash"], DIGEST)
        sha = record["binding"]["checks"][0]["files"][EXPECT]
        result = json.loads(self.verify("refs", EXPECT, "--sha", sha, "--json").stdout)
        self.assertEqual([b["hash"] for b in result["bundles"]], [DIGEST])
        hit = result["bundles"][0]["hits"][0]
        self.assertEqual((hit[0], hit[1], hit[2]), ("definite", "V1", EXPECT))  # the pinned file is found by its SHA256
        other = json.loads(self.verify("refs", EXPECT, "--sha", "0" * 64, "--json").stdout)  # control: another file
        self.assertEqual(other["bundles"][0]["hits"][0][0], "possible")

    def test_the_rest_of_the_bundle_is_listed_in_the_marker_and_read_by_its_format(self):
        folder = os.path.join(self.root, PROV)
        marker = read_json(os.path.join(folder, "complete-{}.json".format(DIGEST)))
        for name in ("validation-{}.json", "env-{}.txt", "pip-{}.txt", "rule-envs-{}.json"):
            self.assertIn(name.format(DIGEST), marker["sha256"])
        env = read_text(os.path.join(folder, "env-{}.txt".format(DIGEST)))  # conda list --explicit blocks
        self.assertIn("@EXPLICIT\nhttps://conda.example/pkgs/numpy-1.26.4.conda#", env)
        self.assertIn("fixture-pkg==0.1", read_text(os.path.join(folder, "pip-{}.txt".format(DIGEST))))
        rule_envs = read_json(os.path.join(folder, "rule-envs-{}.json".format(DIGEST)))
        self.assertEqual((rule_envs["schema"], rule_envs["hash"]), ("mycelium-extra.rule-envs.v1", DIGEST))
        self.assertEqual([(e["rule"], e["file"]) for e in rule_envs["envs"]],
                         [("step02_paired_test", ANALYSIS + "/envs/step02.yaml")])
        # the completion reader checks each of them: another byte in one member and the bundle is interrupted
        self.assertEqual(provenance.bundle_state(folder, DIGEST), "complete")
        with open(os.path.join(folder, "pip-{}.txt".format(DIGEST)), "a", encoding="utf-8") as handle:
            handle.write("# edited\n")
        self.assertNotEqual(provenance.bundle_state(folder, DIGEST), "complete")

    def test_provenance_completion_marker_is_read_as_complete(self):
        completion_check(provenance, os.path.join(self.root, PROV))

    def test_the_marker_readers_in_crate_and_the_journal_take_the_old_marker(self):
        marker = read_json(os.path.join(self.root, PROV, "complete-{}.json".format(DIGEST)))
        self.verify("crate", DIGEST, "--analysis-dir", ANALYSIS)
        crate = read_json(os.path.join(self.root, PROV, "crate-" + DIGEST, "ro-crate-metadata.json"))
        graph = {e.get("name"): e for e in crate["@graph"] if isinstance(e, dict)}
        name = "evidence-{}.json".format(DIGEST)
        self.assertEqual(graph[name]["sha256"], marker["sha256"][name])
        proc = self.run_cli(sys.executable, TRACK, "--plugin-root", REPO, "--repo", self.root, "--analysis", ANALYSIS,
                            "--session", SESSION, "--journal", "--json", "--no-write")
        journal = json.loads(proc.stdout)
        self.assertEqual(journal["coverage"]["handoffs"], "available")
        self.assertIn("verification", [e["kind"] for e in journal["events"]])

    def test_gate_reads_the_approval_and_lists_it_as_active(self):
        record = gate.read_approval(os.path.join(self.state, "approvals", DIGEST + ".json"))
        self.assertEqual(record["hash"], DIGEST)
        self.assertIn("scripts/01_select_samples.py", record["plan"])
        self.extend_window()
        active = gate.active_approvals(self.root, gate.load_config(self.root))
        self.assertEqual([r["hash"] for r in active], [DIGEST])

    def test_the_pending_plan_entries_are_shown_again_by_the_card_command(self):
        entries = read_json(os.path.join(self.state, "pending", SESSION + ".json"))
        self.assertEqual([e["hash"] for e in entries], [DIGEST, "9177f5db"])
        for entry in entries:
            event = {"prompt": "card {} full".format(entry["hash"]), "session_id": SESSION,
                     "hook_event_name": "UserPromptSubmit"}
            reply = self.hook("prompt", event)
            self.assertIn("plan {} ready for approval".format(entry["hash"]), reply["reason"])

    def test_the_approval_instance_is_read_by_verify_and_track_changes(self):
        instance = gate.read_json(os.path.join(self.state, "approval-instances", DIGEST,
                                               os.listdir(os.path.join(self.state, "approval-instances", DIGEST))[0]), None)
        self.assertEqual(instance["schema"], "mycelium-extra.approval-instance.v1")
        proc = self.run_cli(sys.executable, TRACK, "--plugin-root", REPO, "--repo", self.root, "--analysis", ANALYSIS,
                            "--session", SESSION, "--json", "--no-write")
        data = json.loads(proc.stdout)
        self.assertEqual(data["baselines"]["current_instance"], instance["instance_id"])
        self.assertIn("Execution record: 6 run(s), 0 failed, 0 unmatched", [i["title"] for i in data["items"]])

    def test_a_covered_run_is_allowed_under_the_old_approval(self):
        self.extend_window()
        event = {"tool_name": "Bash", "tool_input": {"command": "python3 " + SCRIPT_01}, "session_id": SESSION,
                 "hook_event_name": "PreToolUse"}
        self.assertIsNone(self.hook("tool", event))
        # control: a script no plan names is denied by the same gate, so a silent allow means the approval was read
        event["tool_input"]["command"] = "python3 analysis/vaccine-response/scripts/04_extra_plot.py"
        reply = self.hook("tool", event)
        self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny")

    def test_the_post_hook_takes_the_open_launch(self):
        self.extend_window()
        launches = os.path.join(self.state, "launches")
        self.assertEqual([n for n in os.listdir(launches) if n.endswith(".json")], ["c33b151415adef2c.json"])
        before = len(self.receipts())
        event = {"tool_name": "Bash", "tool_input": {"command": "python3 " + SCRIPT_02}, "session_id": SESSION,
                 "hook_event_name": "PostToolUse",
                 "tool_response": {"stdout": "", "stderr": "", "interrupted": False, "isImage": False}}
        self.hook("post", event)
        added = self.receipts()[before:]
        self.assertEqual([(r["launch_match"], r["plans"]) for r in added], [("matched", [DIGEST])])
        self.assertEqual([n for n in os.listdir(launches) if n.endswith(".json")], [])

    def test_the_repin_journal_and_the_script_pins_are_read(self):
        repins = gate.read_repins(self.root, DIGEST)
        self.assertEqual([(e["rel"], e["added"], e["removed"]) for e in repins], [(SCRIPT_01, 2, 0)])
        pins = gate.read_script_pins(self.root, DIGEST)
        self.assertEqual(list(pins), [SCRIPT_03])
        self.assertTrue(gate.valid_pins(pins))
        kept = os.path.join(self.state, "scripts", repins[0]["old"])  # the pre-edit copy, kept under its hash
        with open(kept, "rb") as handle:
            self.assertEqual(__import__("hashlib").sha256(handle.read()).hexdigest(), repins[0]["old"])

    def test_the_gate_error_journal_is_counted_as_a_gap(self):
        verify = load_module(VERIFY, "verify_compat")
        verify.load_gate(REPO)
        with open(os.path.join(self.state, "gate-errors.jsonl"), encoding="utf-8") as handle:
            errors = [json.loads(line) for line in handle]
        self.assertEqual(len(errors), 1)
        gaps = []

        class Report(object):
            def add(self, kind, text):
                gaps.append((kind, text))

        counted = verify.gate_error_gaps(self.root, Report(), errors[0]["ts"] - 100, {SESSION})
        self.assertEqual(counted, 1)
        self.assertEqual(len(gaps), 1)
        self.assertIn("Gate error at", gaps[0][1])
        self.assertIn("event `tool`", gaps[0][1])

    def test_tools_json_is_read_by_the_gate(self):
        self.assertEqual(gate.lint_tools(self.root), (ROOT_TOKEN + "/fake-lint", ROOT_TOKEN + "/fake-rscript"))
        self.assertEqual(read_json(os.path.join(self.state, "tools.json"))["scilintr_r"], "0.1.1")

    def test_the_focus_record_is_read(self):
        record = focus.read(self.root, SESSION)
        self.assertEqual(record["schema"], "mycelium-extra.focus.v1")
        self.assertEqual(record["session_id"], SESSION)
        self.assertEqual(record["episodes"][-1]["analysis_path"], ANALYSIS)

    def test_the_review_packet_loads_and_its_consent_verifies(self):
        folder = os.path.join(self.state, "review-packets")
        digest = os.listdir(folder)[0]
        out = self.run_cli(sys.executable, PACKET, "verify", "--digest", digest[:12], "--root", self.root).stdout
        self.assertIn("Verified digest " + digest, out)
        self.assertIn("packet.txt", out)
        # control: without the consent record the same packet is refused
        os.remove(os.path.join(self.state, "review-consent", digest + ".json"))
        proc = self.run_cli(sys.executable, PACKET, "verify", "--digest", digest[:12], "--root", self.root,
                            fail_ok=True)
        self.assertEqual(proc.returncode, 3)
        self.assertIn("no consent record", proc.stdout)

    def test_the_loop_guard_reuses_the_cached_hash(self):
        guard = load_module(os.path.join(HOOKS, "loop_guard.py"), "loop_guard_compat")
        cache_path = os.path.join(self.state, "loop_guard_hashes.json")
        with open(cache_path, encoding="utf-8") as handle:
            text = handle.read().replace(ROOT_TOKEN, self.root)  # the keys are absolute paths
        with open(cache_path, "w", encoding="utf-8") as handle:
            handle.write(text)
        cache = read_json(cache_path)
        score = os.path.join(self.root, "analysis", "method-demo", "bench", "score.py")
        size, mtime_ns, digest = cache[score]
        os.utime(score, ns=(mtime_ns, mtime_ns))
        skipped = []
        hasher, _ = guard.evaluator_hasher(self.root, time.monotonic() - 1, skipped)  # no time left to hash anything
        self.assertEqual(hasher(score), digest)  # so only the cache can answer
        self.assertEqual(skipped, [])
        os.utime(score, ns=(mtime_ns + 1, mtime_ns + 1))  # control: another mtime is a miss, and out of time
        hasher, _ = guard.evaluator_hasher(self.root, time.monotonic() - 1, skipped)
        self.assertIsNone(hasher(score))
        self.assertEqual(skipped, [score])

    def test_track_changes_compares_with_the_old_snapshot(self):
        qmd = os.path.join(self.root, ANALYSIS, "reports", "extra.qmd")
        with open(qmd, "w", encoding="utf-8") as handle:
            handle.write("## Methods\n\n## Results\n")
        args = (sys.executable, TRACK, "--plugin-root", REPO, "--repo", self.root, "--analysis", ANALYSIS,
                "--session", SESSION, "--json", "--no-write")
        limit = "report sections have no earlier snapshot to compare"
        old = json.loads(self.run_cli(*args).stdout)
        self.assertNotIn(limit, old["coverage"]["limitations"])
        shutil.rmtree(os.path.join(self.state, "track-changes"))  # control: with no snapshot the limit is stated
        new = json.loads(self.run_cli(*args).stdout)
        self.assertIn(limit, new["coverage"]["limitations"])
        self.assertTrue(read_json(os.path.join(FIXTURE, "state", "track-changes", "analysis__vaccine-response",
                                               "snapshot.json"))["schema"].endswith(".track-changes.v1"))

    def test_the_gate_json_is_the_settings_file_init_wrote(self):
        self.assertEqual(read_json(os.path.join(self.state, "gate.json")), {})
        config = gate.load_config(self.root)
        self.assertEqual(config["approval_hours"], gate.DEFAULTS["approval_hours"])
        self.assertEqual(config["gated_paths"], gate.DEFAULTS["gated_paths"])

    # ------------------------------------------------------------ no machine path in a fixture

    def test_no_fixture_file_holds_a_machine_path_or_a_name(self):
        banned = ("/tmp/", "/exports/", "/home/", "/Users/")  # an absolute path of any machine
        for folder, _, files in os.walk(FIXTURE):
            for name in files:
                with open(os.path.join(folder, name), "rb") as handle:
                    raw = handle.read().decode("utf-8", "replace")
                for word in banned:
                    self.assertNotIn(word, raw, os.path.join(folder, name))


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class PlantedRequiredKey(unittest.TestCase):
    """Red case with its control (RC-26): a completion reader that requires `schema_version` must fail the check."""

    def patched_provenance(self):
        tmp = tempfile.mkdtemp(prefix="mx-compat-red-")
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(HOOKS, "provenance.py"), encoding="utf-8") as handle:
            source = handle.read()
        needle = '        members = value["sha256"]\n'
        self.assertEqual(source.count(needle), 1, "the planted fault no longer applies; update this test")
        patched = os.path.join(tmp, "provenance_patched.py")
        with open(patched, "w", encoding="utf-8") as handle:
            handle.write(source.replace(needle, needle + '        value["schema_version"]\n'))
        return load_module(patched, "provenance_patched")

    def test_the_unpatched_reader_passes(self):  # control
        completion_check(provenance, os.path.join(FIXTURE, "analysis", "vaccine-response", "provenance"))

    def test_a_reader_that_requires_the_key_fails_the_check(self):  # red
        module = self.patched_provenance()
        with self.assertRaises(AssertionError) as caught:
            completion_check(module, os.path.join(FIXTURE, "analysis", "vaccine-response", "provenance"))
        self.assertIn("interrupted", str(caught.exception))


if __name__ == "__main__":
    unittest.main()

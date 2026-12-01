"""Run: python3 hooks/tests/test_gate_dry_run.py

RC-13 (UD-10): a `-n` dry run of snakemake or of an analysis `run.sh` passes the gate without a plan.
The change is at the decision level; `classify` and `analyse_command` still read these as gated runs
(tests/bench scores them), so a plan that names the run still covers it as before.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

GATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "gate.py")
SMK_PLAN = "## Plan\n| 1 | run `snakemake` | repo | check |\n\nPlan status: READY"

PASSES = [
    "snakemake -n",
    "snakemake -np",
    "snakemake -n -s workflow/Snakefile",
    "conda run -n smk snakemake -n",
    "bash analysis/x/run.sh -n",
    "cd analysis/x && bash run.sh -n",
    "bash analysis/x/run.sh -pn",
    "analysis/x/run.sh -n",
]
DENIED = [
    "snakemake",
    "snakemake -j 4",
    "snakemake -R name",
    "snakemake --dry-run",  # UD-10 names `-n` only; the long forms wait for the user (wave 3)
    "snakemake --dryrun",
    "bash analysis/x/run.sh --dry-run",
    "conda run -n smk snakemake",  # the wrapper's own -n is not a dry run
    "srun -n 4 snakemake",
    "bash analysis/x/run.sh",
    "bash analysis/x/other.sh -n",
    "python analysis/x.py -n",
    "sbatch -n 4 job.sh",
    "sbatch --wrap='snakemake -n'",
    "nextflow run main.nf -n",
    "snakemake -n; python analysis/x.py",
    "snakemake -n && bash analysis/x/run.sh",
    "MYCELIUM_EXTRA_EXPLORE=1 snakemake -n",  # no `allow explore` in this session
    "source analysis/x/run.sh -n",
    ". analysis/x/run.sh -n",
    "nohup bash analysis/x/run.sh -n",
    # user decision 2026-12-01 ("close all of them"): only a true dry run passes with no plan
    'SNAKEMAKE="python analysis/x.py" bash analysis/x/run.sh -n',  # run.sh execs ${SNAKEMAKE:-snakemake}
    "FOO=1 bash analysis/x/run.sh -n",
    "FOO=1 analysis/x/run.sh -n",
    "PATH=/tmp/bin snakemake -n",
    "env PATH=/tmp/bin snakemake -n",
    "analysis/x/snakemake -n",  # a repo script that is named snakemake
    "./snakemake -n",
    "bash -s analysis/x/run.sh -n",  # bash reads stdin and does not run run.sh
    "bash -xs analysis/x/run.sh -n",
    "bash -c analysis/x/run.sh -n",
    "bash -n analysis/x/run.sh -n",
    "bash -o pipefail analysis/x/run.sh -n",
    "snakemake -- -n",  # after `--` the token is a target
    "bash $X/run.sh -n",  # unresolved expansions in a path or argument
    "bash ${X}/run.sh -n",
    "bash $(echo analysis/x)/run.sh -n",
    "bash `echo analysis/x`/run.sh -n",
    "bash analysis/*/run.sh -n",
    "for f in analysis/*/; do bash $f/run.sh -n; done",
    "snakemake -n -s $X/Snakefile",
    "snakemake -n -s analysis/*/Snakefile",
    "snakemake -n --config a=$X",
    "snakemake -n $(cat targets)",
    "cd $DIR && bash run.sh -n",
]
# `bash -n run.sh` is bash's own no-exec flag, before the path. The base gate (0f2434e) denied it; pinned.
BASE_DECISION_BASH_N = True  # denied


class DryRunTest(unittest.TestCase):
    entry = GATE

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
        os.makedirs(os.path.join(self.root, "analysis", "x"))
        script = os.path.join(self.root, "analysis", "x", "run.sh")
        with open(script, "w") as handle:
            handle.write("#!/bin/bash\n")
        os.chmod(script, 0o755)

    def hook(self, event, payload, cwd=None, session="s1"):
        payload = dict(payload, session_id=session, cwd=cwd or self.root)
        proc = subprocess.Popen([sys.executable, self.entry, event], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = proc.communicate(json.dumps(payload).encode("utf-8"))
        self.assertEqual(proc.returncode, 0, err)
        return json.loads(out.decode("utf-8")) if out.strip() else None

    def bash(self, command):
        return self.hook("tool", {"tool_name": "Bash", "tool_input": {"command": command}})

    def denied(self, result):
        return bool(result) and result.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    def path(self, *parts):
        return os.path.join(self.root, ".mycelium-extra", *parts)

    def approve(self, text):
        notice = self.hook("stop", {"last_assistant_message": text})
        digest = notice["systemMessage"].split("approve plan ")[1][:8]
        self.hook("prompt", {"prompt": "approve plan " + digest})
        return digest

    def receipts(self):
        if not os.path.isfile(self.path("receipts.jsonl")):
            return []
        with open(self.path("receipts.jsonl")) as handle:
            return [json.loads(line) for line in handle]

    def test_a_dry_run_passes_without_a_plan(self):
        for command in PASSES:
            with self.subTest(command=command):
                self.assertFalse(self.denied(self.bash(command)), command)

    def test_other_runs_stay_denied(self):
        for command in DENIED:
            with self.subTest(command=command):
                self.assertTrue(self.denied(self.bash(command)), command)

    def test_bash_own_n_flag_keeps_the_base_decision(self):
        self.assertEqual(self.denied(self.bash("bash -n analysis/x/run.sh")), BASE_DECISION_BASH_N)

    def test_a_plan_less_dry_run_leaves_a_receipt_with_no_plan(self):
        command = "snakemake -n"
        self.assertFalse(self.denied(self.bash(command)))
        self.hook("post", {"tool_name": "Bash", "tool_input": {"command": command},
                           "tool_response": {"exit_code": 0}})
        receipt, = self.receipts()
        self.assertEqual(receipt["plans"], [])

    def test_a_covered_dry_run_still_writes_its_launch_record(self):
        digest = self.approve(SMK_PLAN)
        self.assertFalse(self.denied(self.bash("snakemake -n")))
        launches = [n for n in os.listdir(self.path("launches")) if n.endswith(".json")]
        self.assertEqual(len(launches), 1)
        with open(self.path("launches", launches[0])) as handle:
            record = json.load(handle)
        self.assertEqual([entry["plans"] for entries in record["runs"].values() for entry in entries], [[digest]])
        self.hook("post", {"tool_name": "Bash", "tool_input": {"command": "snakemake -n"},
                           "tool_response": {"exit_code": 0}})
        receipt, = self.receipts()
        self.assertEqual(receipt["plans"], [digest])


if __name__ == "__main__":
    unittest.main()

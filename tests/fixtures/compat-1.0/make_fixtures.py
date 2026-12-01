"""Build the backward-read fixtures in tests/fixtures/compat-1.0/project/ (RC-26).

Run once, at the commit the README names, and never again: the files are what that release wrote. A later
state format needs a new folder (compat-1.1, ...), not a rerun of this script.

    python3.12 tests/fixtures/compat-1.0/make_fixtures.py [--out DIR]

One session on the end-to-end fixture project makes every record: real hook events go through
`hooks/py.sh --hook hooks/gate_run.py`, `verify write` writes the bundle, and the other writers run as
their tests run them. No model and no host are involved, and nothing is sent anywhere. The state folder is
saved as `state/` (the repository's .gitignore drops every folder named `.mycelium-extra`); the test renames
it back in a temporary copy. The temporary root is replaced by ROOT_TOKEN in every file.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(REPO, "tests", "e2e"))
import harness  # noqa: E402

ROOT_TOKEN = "/FIXTURE_ROOT"
SESSION = "compat-session"
STATE = ".mycelium-extra"
SAVED_STATE = "state"
ANALYSIS = harness.ANALYSIS
SCRIPTS = harness.SCRIPTS
METHOD = "analysis/method-demo"  # holds the frozen evaluator the loop guard hashes
HOOKS = os.path.join(REPO, "hooks")
PY_SH = os.path.join(HOOKS, "py.sh")
CHECK = ANALYSIS + "/scripts/04_check.py"
CHECK_OUT = ANALYSIS + "/outputs/check.json"
EXPECT = ANALYSIS + "/tests/expect.json"
SNAKEFILE = ANALYSIS + "/Snakefile"
SNAKE_CMD = "snakemake --use-conda --cores 1 -s " + SNAKEFILE
RULE_ENV = ANALYSIS + "/envs/step02.yaml"
RUN_FOLDER = "run_20261201_paired-test"
CHECK_TEXT = """import hashlib, json
raw = open("{expect}", "rb").read()
result = {{"schema": "mycelium-extra.contract_result.v1", "status": "passed", "exit_code": 0, "runnable": "all_ran",
          "not_run": [], "contract": {{"path": "{expect}", "sha256": hashlib.sha256(raw).hexdigest()}}, "checks": []}}
open("{out}", "w").write(json.dumps(result))
""".format(expect=EXPECT, out=CHECK_OUT)
BINDING = {"version": 1, "checks": [{"id": "V1", "plan_row": "4", "required": True, "defined_by": "researcher-approved",
                                     "test_paths": [EXPECT], "invocation": ["python3", CHECK],
                                     "evidence_path": CHECK_OUT}]}


class FixtureProject(harness.Project):
    """The e2e project, with hooks launched as hooks.json launches them (`py.sh --hook gate_run.py <entry>`)."""

    def hook(self, entry, payload, cwd=None):
        event = dict(payload, session_id=self.session, cwd=cwd or self.root)
        event.setdefault("hook_event_name", harness.EVENTS.get(entry, entry))
        proc = subprocess.Popen(["sh", PY_SH, "--hook", harness.GATE_RUN, entry], cwd=cwd or self.root, env=self.env(),
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = proc.communicate(json.dumps(event, ensure_ascii=False).encode("utf-8"))
        if proc.returncode != 0:
            raise harness.HarnessError("gate {} exited {}: {}".format(entry, proc.returncode, err.decode("utf-8")))
        text = out.decode("utf-8").strip()
        result = json.loads(text) if text else None
        if "gate error" in (result or {}).get("systemMessage", ""):
            raise harness.HarnessError("gate {} broke: {}".format(entry, result["systemMessage"]))
        return result

    def env(self):
        env = super().env()
        pybin = os.path.join(self.tmp, "pybin")  # `python3` in the skills' documented commands is this Python
        if not os.path.isdir(pybin):
            os.makedirs(pybin)
            os.symlink(sys.executable, os.path.join(pybin, "python3"))
        env["PATH"] = os.pathsep.join([pybin, env["PATH"]])
        env["CONDA_PREFIX"] = os.path.join(self.tmp, "envs", "vaccine-env")  # the session's conda env (fake_env)
        return env

    def stub(self, name):
        """A program on PATH that exits 0 and does nothing (snakemake: nothing here runs a workflow)."""
        path = os.path.join(self.tmp, "pybin", name)
        with open(path, "w") as handle:
            handle.write("#!/bin/sh\nexit 0\n")
        os.chmod(path, 0o755)

    def say(self, text):
        """A prompt the user types."""
        return self.hook("prompt", {"prompt": text, "hook_event_name": "UserPromptSubmit"})


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def fake_env(prefix, packages, pip):
    """A conda env as conda leaves it: one conda-meta record per package and pip's *.dist-info folders."""
    for name, version in packages:
        site = "lib/python3.12/site-packages/{}-{}.dist-info".format(name, version)
        record = {"name": name, "version": version, "url": "https://conda.example/pkgs/{}-{}.conda".format(name, version),
                  "md5": hashlib.md5(name.encode()).hexdigest(), "files": [site + "/METADATA"]}
        write(os.path.join(prefix, "conda-meta", "{}-{}.json".format(name, version)), json.dumps(record))
    for name, version in pip:
        dist = os.path.join(prefix, "lib", "python3.12", "site-packages", "{}-{}.dist-info".format(name, version))
        write(os.path.join(dist, "METADATA"), "Metadata-Version: 2.1\nName: {}\nVersion: {}\n".format(name, version))
        write(os.path.join(dist, "INSTALLER"), "pip\n")


def plan_with_checks():
    """The baseline plan plus a fourth step (a check bound to a validation record) and a fifth (snakemake)."""
    text = harness.plan_text()
    text = text.replace("analysis/vaccine-response/outputs/summary.tsv\n",
                        "analysis/vaccine-response/outputs/summary.tsv " + CHECK_OUT + "\n", 1)
    rows = ("| 4 | run `{}` | exact counts file as pinned | default: matches step 2 | check passes |\n"
            "| 5 | run `{}` | per-rule conda env | default: matches step 2 | exits 0 |\n").format(CHECK, SNAKE_CMD)
    text = text.replace("\nPlan status: READY", rows + "\n<!-- validation-bindings {} -->\n\nPlan status: READY".format(
        json.dumps(BINDING)), 1)
    return text


def run(p, *argv, **kw):
    proc = subprocess.run(list(argv), cwd=p.root, env=p.env(), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, input=kw.get("stdin"))
    if proc.returncode != 0 and not kw.get("ok"):
        raise harness.HarnessError("{} exited {}:\n{}{}".format(" ".join(argv), proc.returncode, proc.stdout, proc.stderr))
    return proc


def build(p):
    """One session that leaves a record of every kind in the state folder and the provenance folder."""
    # the session's conda env, the check script and its expectation, a rule env for the Snakefile
    fake_env(os.path.join(p.tmp, "envs", "vaccine-env"), [("numpy", "1.26.4"), ("pip", "24.0")], [("fixture-pkg", "0.1")])
    write(p.path(CHECK), CHECK_TEXT)
    write(p.path(EXPECT), '{"rows": 1}\n')
    write(p.path(RULE_ENV), "name: step02\ndependencies:\n  - scipy=1.11\n")
    p.edit(SNAKEFILE, lambda text: text.replace('    log:\n        "logs/02_paired_test.log",',
                                                '    conda:\n        "envs/step02.yaml"\n    log:\n        "logs/02_paired_test.log",'))
    built = p.path(".snakemake", "conda", "0123456789abcdef")  # as `snakemake --use-conda` leaves it
    os.makedirs(os.path.dirname(built))
    shutil.copy(p.path(RULE_ENV), built + ".yaml")
    fake_env(built, [("scipy", "1.11.4")], [("rule-pkg", "2.0")])
    p.stub("snakemake")
    # step 3's script does not exist when the plan is shown, so the gate pins it at its first run (script-pins/)
    late = p.path(SCRIPTS[2])
    with open(late, "rb") as handle:
        late_bytes = handle.read()
    os.remove(late)
    digest = p.approve(plan_with_checks())[0]
    with open(late, "wb") as handle:
        handle.write(late_bytes)
    results = [p.run_step(s) for s in SCRIPTS[:2]]
    results.append(p.run_step(SCRIPTS[2]))
    # a script edited after approval, then run again: the gate re-pins it (repins/, script-pins/, scripts/)
    p.edit(SCRIPTS[0], lambda text: text + "\n# edited after approval, as a researcher tightens a filter\n")
    again = p.run_step(SCRIPTS[0])
    assert again.receipts, "the re-run of the edited script left no receipt"
    results[0] = again
    snake = p.agent_bash(SNAKE_CMD)
    assert snake.receipts, "the snakemake run left no receipt"
    checked = p.agent_bash("python3 " + CHECK)
    assert checked.receipts, "the check run left no receipt"
    pairs = [(harness.out_of(s), r.receipts[0]) for s, r in zip(SCRIPTS, results) if r.receipts]
    pairs.append((CHECK_OUT, checked.receipts[0]))
    p.space_outputs(pairs)
    p.lineage()
    p.fill_ledger(digest)
    code, out, err = p.verify("write", digest, "--analysis-dir", ANALYSIS)
    assert code == 0, out + err
    # a labelled run folder (the results convention), so `verify runs` has a row to read
    run_dir = p.path(ANALYSIS, RUN_FOLDER)
    shutil.copy(p.path(harness.out_of(SCRIPTS[1])), os.path.join(os.makedirs(run_dir, exist_ok=True) or run_dir, "de_results.tsv"))
    write(os.path.join(run_dir, "RUN.txt"), "run: {}\nstatus: current\nversion: 1\nreads: -\nsuperseded_by: -\n"
          "note: paired test of plan {}\n".format(RUN_FOLDER, digest))
    # a plan shown but not approved: one more plan entry in pending/<session>.json
    p.hook("stop", {"last_assistant_message": harness.plan_text("baseline").replace("vaccine-response", "vaccine-followup"),
                    "stop_hook_active": False, "hook_event_name": "Stop"})

    state = p.path(STATE)
    # gate-errors.jsonl: the gate's own error record, written by gate_run.error_output
    gate_run = load(harness.GATE_RUN, "gate_run_fixture")
    gate_run.error_output("tool", "fixture: an error the gate logged", p.root,
                          event={"session_id": SESSION, "hook_event_name": "PreToolUse"}, root=p.root)
    # tools.json: init --tools with fake linters, as its tests do
    gate_init = load(os.path.join(REPO, "skills", "init", "scripts", "gate_init.py"), "gate_init_fixture")
    lint, rscript = os.path.join(p.tmp, "fake-lint"), os.path.join(p.tmp, "fake-rscript")
    for path, text in ((lint, ""), (rscript, "0.1.1")):
        with open(path, "w") as handle:
            handle.write("#!/bin/sh\nprintf '%s' '{}'\nexit 0\n".format(text))
        os.chmod(path, 0o755)
    gate_init.record_tools(p.root, (lint, rscript), False)
    # focus/<session>.json: a typed `focus`
    reply = p.say("focus " + ANALYSIS)
    assert "focus started" in json.dumps(reply), reply
    # review-packets/<digest>/ and review-consent/<digest>.json: prepare, then the typed `send packet`
    packet = os.path.join(p.tmp, "packet.txt")
    with open(packet, "w") as handle:
        handle.write("Review packet for the vaccine-response plan. Nothing is sent anywhere.\nredactions: []\n")
    packet_cli = os.path.join(REPO, "skills", "plan-review", "scripts", "review_packet.py")
    prepared = run(p, sys.executable, packet_cli, "prepare", "--packet", packet, "--root", p.root)
    digest64 = os.listdir(os.path.join(state, "review-packets"))[0]
    time.sleep(1.1)  # the consent must be newer than the manifest's time
    consent = p.say("send packet " + digest64[:12])
    assert "consent recorded" in json.dumps(consent), (consent, prepared.stdout)
    # loop_guard_hashes.json: the loop guard's Stop hook on a tree with a frozen evaluator
    bench = os.path.join(p.root, METHOD, "bench")
    os.makedirs(bench)
    for name, text in (("card.md", "metric: auc\n"), ("score.py", "print(1)\n")):
        with open(os.path.join(bench, name), "w") as handle:
            handle.write(text)
    tree = os.path.join(REPO, "skills", "iterate", "scripts", "tree.py")
    run(p, sys.executable, tree, "--analysis", p.path(METHOD), "add", "base", "--kind", "baseline", "--mode",
        "method", "--run-cmd", "python bench/score.py", "--readout", "auc", "--repair-cap", "2", "--floor", "2",
        "--card", "bench/card.md", "--replicates", "3", "--margin", "0.01 auc", "--test-split", "none")
    run(p, sys.executable, tree, "--analysis", p.path(METHOD), "freeze-evaluator", "--file", "bench/score.py")
    gate_json = p.path(STATE, "gate.json")
    with open(gate_json, "rb") as handle:
        original = handle.read()
    config = json.loads(original.decode("utf-8"))
    config["loops"] = "block"
    with open(gate_json, "w") as handle:
        json.dump(config, handle)
    event = {"session_id": SESSION, "cwd": p.root, "hook_event_name": "Stop", "stop_hook_active": False}
    stop = run(p, "sh", PY_SH, "--hook", os.path.join(HOOKS, "loop_guard.py"), "stop", stdin=json.dumps(event))
    with open(gate_json, "wb") as handle:  # gate.json stays exactly what init wrote
        handle.write(original)
    assert os.path.isfile(os.path.join(state, "loop_guard_hashes.json")), stop.stdout + stop.stderr
    # track-changes/<analysis>/snapshot.json
    tracker = os.path.join(REPO, "skills", "track-changes", "scripts", "track_changes.py")
    run(p, "sh", os.path.join(HOOKS, "mxpy"), "-", "--plugin-root", REPO, "--repo", p.root, "--analysis", ANALYSIS,
        "--session", SESSION, stdin=open(tracker).read())
    # an open launch: a covered run's PreToolUse with no PostToolUse after it
    pre = p.pre_bash("python3 " + SCRIPTS[1])
    assert pre is None, pre
    return digest


def tidy(p):
    """Remove what no reader here needs: bytecode, locks, in-flight transactions, host-dependent bookkeeping."""
    for folder, dirs, files in os.walk(p.root, topdown=True):
        if ".git" in dirs:
            dirs.remove(".git")
        for name in list(dirs):
            if name in ("__pycache__", ".transactions"):
                shutil.rmtree(os.path.join(folder, name))
                dirs.remove(name)
        for name in files:
            if name.endswith(".lock") or name in ("gate-errors.seen.json", "loop_guard_seen.json", "approvals.jsonl",
                        "explore.log", "denies.jsonl"):
                os.remove(os.path.join(folder, name))
    for name in ("locks",):
        path = p.path(STATE, name)
        if os.path.isdir(path):
            shutil.rmtree(path)


def scrub(p, out):
    """Copy the project to `out` without .git, state folder renamed, the temporary root replaced by ROOT_TOKEN."""
    if os.path.exists(out):
        shutil.rmtree(out)
    shutil.copytree(p.root, out, ignore=shutil.ignore_patterns(".git"), symlinks=True)
    os.rename(os.path.join(out, STATE), os.path.join(out, SAVED_STATE))
    roots = sorted({p.root, p.tmp, os.path.realpath(p.tmp)}, key=len, reverse=True)
    changed = []
    for folder, _, files in os.walk(out):
        for name in files:
            path = os.path.join(folder, name)
            with open(path, "rb") as handle:
                raw = handle.read()
            new = raw
            for root in roots:
                new = new.replace(root.encode("utf-8"), ROOT_TOKEN.encode("utf-8"))
            if new != raw:
                with open(path, "wb") as handle:
                    handle.write(new)
                changed.append(os.path.relpath(path, out))
    reseal(out)
    return changed


def reseal(out):
    """A bundle's completion marker holds each member's sha256; a member whose path was replaced gets its new one.
    The marker keeps the key set and layout `provenance.record` writes."""
    for folder, _, files in os.walk(out):
        for name in files:
            if name.startswith("complete-") and name.endswith(".json"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as handle:
                    marker = json.load(handle)
                for member in marker["sha256"]:
                    with open(os.path.join(folder, member), "rb") as handle:
                        marker["sha256"][member] = hashlib.sha256(handle.read()).hexdigest()
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(json.dumps(marker, sort_keys=True, indent=2) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=os.path.join(HERE, "project"))
    args = parser.parse_args(argv)
    root = tempfile.mkdtemp(prefix="mx-compat-")
    p = FixtureProject(root, r=False)
    p.session = SESSION
    try:
        p._setup()
        digest = build(p)
        tidy(p)
        changed = scrub(p, args.out)
    finally:
        p.close()
    print("plan {}; wrote {}; paths replaced in: {}".format(digest, args.out, ", ".join(sorted(changed)) or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

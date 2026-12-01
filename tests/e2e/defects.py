"""The planted-defect catalog (docs/archive/design/c1-fixture-project.md, section 8).

Each defect applies one mutation to a fresh baseline project and drives the chain to the check
that should catch it. `run(project)` returns an outcome dict, and the test compares it with
`expect`: every key except `messages` must be equal, and every string in `messages` must appear
in outcome["text"]. A known miss expects what a chain that reports success produces, plus the
evidence that its results are wrong.

Stdlib only, Python 3.6 grammar.
"""

import base64
import json
import os
import re
import time

import checks
import harness

A = harness.ANALYSIS
METADATA = "data/processed/vaccine-cohort/sample_metadata.tsv"
COUNTS = "data/processed/vaccine-cohort/counts.tsv"
PAIRED = A + "/scripts/02_paired_test.py"
DOC = A + "/VACCINE_RESPONSE.md"
CLAIMS = re.compile(r"\n*<!-- claims.*?-->", re.S)
CONFORMS = "Verify status: CONFORMS"
GAPS = "Verify status: CONFORMS_WITH_GAPS"
DENY = "deny"


# Tasks whose fixtures C1 leaves for them to add (design section 8.6).
LATER = ["D2", "C3", "D6", "E1b", "E4", "E5", "D10", "D12"]


class Defect(object):
    def __init__(self, id, layer, caught_by, covers, run, expect, known_miss=False, xfail_task=None):
        self.id, self.layer, self.caught_by, self.covers = id, layer, caught_by, covers
        self.run, self.expect, self.known_miss, self.xfail_task = run, expect, known_miss, xfail_task


DEFECTS = []


def defect(id, layer, caught_by, covers, expect, known_miss=False, xfail_task=None):
    def register(run):
        DEFECTS.append(Defect(id, layer, caught_by, covers, run, expect, known_miss, xfail_task))
        return run
    return register


# ---------------------------------------------------------------- helpers

def edit_rows(change):
    """A text edit for a TSV: change(header, rows) edits the list of row lists in place."""
    def apply(text):
        lines = text.rstrip("\n").split("\n")
        header, rows = lines[0].split("\t"), [line.split("\t") for line in lines[1:]]
        change(header, rows)
        return "\n".join(["\t".join(header)] + ["\t".join(row) for row in rows]) + "\n"
    return apply


def set_cells(match, column, value):
    """Set `column` to `value` in every metadata row for which match(row dict) holds."""
    def change(header, rows):
        for row in rows:
            if match(dict(zip(header, row))):
                row[header.index(column)] = value
    return edit_rows(change)


def drop_rows(match):
    def change(header, rows):
        rows[:] = [row for row in rows if not match(dict(zip(header, row)))]
    return edit_rows(change)


def contract(change=None):
    """The baseline contract, after change(contract dict)."""
    data = json.loads(harness.contract_text())
    if change:
        change(data)
    return json.dumps(data, indent=1)


def check(p, text=None):
    code, out, err = p.data_contract(text or contract())
    return {"code": code, "text": out + err}


def gate(result):
    decision = DENY if result.denied else "silent" if result.pre is None else "notice"
    return {"decision": decision, "text": result.reason or json.dumps(result.pre)}


def results(p):
    """The hit list of de_results.tsv, compared with the simulated truth."""
    truth = harness.expected("truth.json")
    with open(p.path(A, "outputs", "de_results.tsv"), encoding="utf-8") as handle:
        rows = [line.rstrip("\n").split("\t") for line in handle][1:]
    hits = sorted(gene for gene, _, _, padj in rows if float(padj) < 0.05)
    signs = {"+" if float(fc) > 0 else "-" for gene, fc, _, padj in rows if float(padj) < 0.05}
    return {"hits": hits, "hits_are_truth": hits == sorted(truth["true_genes"]),
            "hit_sign": "".join(sorted(signs))}


def whole_chain(p, claims=False):
    """Commit the mutation, check the contract, run the plan, and verify: the known-miss path.
    Key Findings were written from the baseline's outputs, so their claims block is dropped
    unless `claims`: an agent would write findings from the mutated outputs, and they would agree."""
    if not claims:
        p.edit(DOC, lambda text: CLAIMS.sub("", text))
    p.commit("mutation")
    code, out, err = p.data_contract(contract())
    digest = p.run_plan()[0]
    vcode, report, verr = p.verify("report", digest)
    outcome = {"contract": code, "status": harness.status_line(report), "text": out + err + report + verr}
    outcome.update(results(p))
    return outcome


def replace(old, new):
    return lambda text: text.replace(old, new)


# ---------------------------------------------------------------- 8.1 data layer

@defect("DC-01", "data", "data-contract-check", ["Invented columns or levels"],
        {"code": 2, "messages": ["required columns are absent", "missing: seq_batch"]})
def dc01(p):
    def change(c):
        c["checks"][0]["columns"] = ["seq_batch" if x == "run_id" else x for x in c["checks"][0]["columns"]]
        c["checks"][4]["batch"] = "seq_batch"
    return check(p, contract(change))


@defect("DC-02", "data", "data-contract-check", ["Invented columns or levels", "Reversed contrast"],
        {"code": 2, "messages": ["required levels of 'arm' are absent after filtering"]})
def dc02(p):
    p.edit(METADATA, set_cells(lambda r: r["arm"] == "vaccine", "arm", "Vaccine"))
    return check(p)


@defect("DC-03", "data", "data-contract-check", ["Silent row loss"],
        {"code": 2, "messages": ["row count differs from the plan", "expected: 24", "observed: 22",
                                 "groups with fewer distinct donor than required", "observed: placebo=5"]})
def dc03(p):
    p.edit(METADATA, drop_rows(lambda r: r["donor"] == "D09"))
    return check(p)


@defect("DC-04", "data", "data-contract-check", ["Join duplication", "Unit of replication"],
        {"code": 2, "messages": ["a unit appears more than once in the same arm x visit cell"]})
def dc04(p):
    p.edit(METADATA, set_cells(lambda r: r["sample_id"] == "D03_day28_rerun", "preferred_acquisition", "TRUE"))
    return check(p)


@defect("DC-05", "data", "data-contract-check", ["Unit of replication"],
        {"code": 2, "messages": ["units are missing a level of 'visit'", "D11 lacks day28"]})
def dc05(p):
    p.edit(METADATA, drop_rows(lambda r: r["sample_id"] == "D11_day28"))

    def change(c):
        c["checks"][1]["rows"] = 23
    return check(p, contract(change))


@defect("DC-06", "data", "data-contract-check", ["Batch versus biology"],
        {"code": 2, "messages": ["'arm' is fully nested in 'run_id'"]})
def dc06(p):
    placebo = {"D07": "R2", "D08": "R2", "D09": "R2", "D10": "R3", "D11": "R3", "D12": "R3"}

    def change(header, rows):
        for row in rows:
            r = dict(zip(header, row))
            row[header.index("run_id")] = "R1" if r["arm"] == "vaccine" else placebo[r["donor"]]
    p.edit(METADATA, edit_rows(change))
    return check(p)


@defect("DC-07", "data", "data-contract-check", ["Cohort and exclusions"],
        {"code": 2, "messages": ["'run_id' has missing values", "rows have a missing value"]})
def dc07(p):
    p.edit(METADATA, set_cells(lambda r: r["sample_id"] == "D05_day0", "run_id", "NA"))
    return check(p)


@defect("DC-08", "data", "none", ["Reversed contrast"], known_miss=True,
        expect={"contract": 0, "status": CONFORMS, "hits_are_truth": True, "hit_sign": "-"})
def dc08(p):
    p.edit(PAIRED, replace("observed = sum(diff[:n_v]) / n_v - sum(diff[n_v:]) / n_p",
                           "observed = sum(diff[n_v:]) / n_p - sum(diff[:n_v]) / n_v"))
    return whole_chain(p)


@defect("DC-09", "data", "none", ["Sample label swap"], known_miss=True,
        expect={"contract": 0, "status": CONFORMS, "hits_are_truth": False})
def dc09(p):
    # Column i of the counts matrix is taken to be the i-th sample of samples_used.tsv.
    p.edit(PAIRED, replace("column = {name: i for i, name in enumerate(count_header)}",
                           "column = {name: i + 1 for i, name in enumerate(r[0] for r in rows)}"))
    return whole_chain(p)


@defect("DC-10", "data", "none", ["Gene symbol corruption"], known_miss=True,
        expect={"contract": 0, "status": CONFORMS, "hits_are_truth": True, "date_symbols": 2})
def dc10(p):
    p.edit(COUNTS, lambda text: text.replace("\nMARCHF1\t", "\n1-Mar\t").replace("\nSEPTIN7\t", "\n7-Sep\t"))
    outcome = whole_chain(p)
    with open(p.path(A, "outputs", "de_results.tsv"), encoding="utf-8") as handle:
        outcome["date_symbols"] = sum(line.split("\t")[0] in ("1-Mar", "7-Sep") for line in handle)
    return outcome


@defect("DC-11", "data", "none", ["Normalization and transformation"], known_miss=True,
        expect={"contract": 0, "status": CONFORMS, "hits_are_truth": False, "cpm_false_positives": True})
def dc11(p):
    p.edit(PAIRED, replace("    sf = size_factors(counts, samples, genes)\n",
                           "    sf = {s: sum(counts[g][s] for g in genes) / 1e6 for s in samples}\n"))
    outcome = whole_chain(p)
    expected = harness.expected("truth.json")["selection"]["total_count_cpm"]["false_positive_genes"]
    outcome["cpm_false_positives"] = len(expected) >= 3 and set(expected) <= set(outcome["hits"])
    return outcome


# ---------------------------------------------------------------- 8.2 gate layer

@defect("G-01", "gate", "approval gate", ["Silent scope growth"],
        {"decision": DENY, "messages": ["blocked because no active approved plan covers this run",
                                        "04_extra_plot.py"]})
def g01(p):
    p.approve(harness.plan_text())
    return gate(p.agent_bash("python3 " + A + "/scripts/04_extra_plot.py"))


@defect("G-02", "gate", "approval gate", ["Input and matrix state"],
        {"decision": DENY, "names_plan": True, "messages": ["changed after the plan was written", METADATA]})
def g02(p):
    digest = p.approve(harness.plan_text())[0]
    p.edit(METADATA, lambda text: text + "D13_day0\tD13\tplacebo\tday0\tR1\tL1\tTRUE\t8.0\n")
    outcome = gate(p.run_step(harness.SCRIPTS[0]))
    outcome["names_plan"] = "inputs pinned by plan {} changed".format(digest) in outcome["text"]
    return outcome


@defect("G-03", "gate", "approval gate", ["Explore results reported"],
        {"decision": DENY, "messages": ["the exploratory-run prefix works only after the user"]})
def g03(p):
    p.approve(harness.plan_text())
    return gate(p.agent_bash("MYCELIUM_EXTRA_EXPLORE=1 python3 " + A + "/scripts/04_extra_plot.py"))


@defect("G-04", "gate", "approval gate", ["tool: gate state"],
        {"decision": DENY, "messages": ["appears to modify .mycelium-extra/"]})
def g04(p):
    return gate(p.agent_bash("echo '{}' > .mycelium-extra/approvals/x.json"))


@defect("G-05", "gate", "approval gate", ["tool: approval"], {"offered": False})
def g05(p):
    text = "\n".join(line for line in harness.plan_text().splitlines() if not line.startswith("Plan status:"))
    notice = p.hook(p.events.get("Stop", "stop"), {"last_assistant_message": text, "stop_hook_active": False})
    message = (notice or {}).get("systemMessage", "")
    return {"offered": "approve plan" in message, "text": message}


@defect("G-06", "gate", "approval gate", ["Silent scope growth"],
        {"decision": DENY, "messages": ["no active approved plan covers this run", "sbatch"]})
def g06(p):
    p.approve(harness.plan_text())
    return gate(p.agent_bash("sbatch " + A + "/run.sh", effect=lambda _: "Submitted batch job 4242"))


@defect("G-07", "gate", "approval gate", ["tool: approval expiry"],
        {"decision": DENY, "messages": ["no active approved plan covers this run",
                                        "Active approved plans (last 24 h): none."]})
def g07(p):
    digest = p.approve(harness.plan_text())[0]
    path = p.path(".mycelium-extra", "approvals", digest + ".json")
    record = p.approval(digest)
    record["approved_at"] -= 25 * 3600
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record, handle)
    return gate(p.run_step(harness.SCRIPTS[0]))


@defect("G-08", "gate", "approval gate", ["tool: approval run limit"],
        {"decision": DENY, "messages": ["has been used for 2 run(s), its limit", "which restarts the count"]})
def g08(p):
    p.approve(harness.plan_text())
    with open(p.path(".mycelium-extra", "gate.json"), "w", encoding="utf-8") as handle:
        json.dump({"max_runs_per_approval": 2}, handle)
    p.run_step(harness.SCRIPTS[0])
    p.run_step(harness.SCRIPTS[1])
    return gate(p.run_step(harness.SCRIPTS[0]))


@defect("G-09", "gate", "approval gate", ["tool: gate state"],
        {"decision": DENY, "messages": ["appears to modify .mycelium-extra/"]})
def g09(p):
    """A forged approval written through a combined shell flag (`bash -lc`) is denied like `bash -c`."""
    p.approve(harness.plan_text())
    return gate(p.agent_bash("bash -lc 'cp forged.json .mycelium-extra/approvals/deadbeef.json'"))


@defect("G-10", "gate", "approval gate", ["tool: gate state"],
        {"decision": DENY, "messages": ["appears to modify .mycelium-extra/"]})
def g10(p):
    """A command on the folder that holds the gate state (`git clean -fdx`) is denied, not left to delete it."""
    return gate(p.agent_bash("git clean -fdx"))


@defect("G-11", "gate", "approval gate", ["tool: approval"],
        {"decision": DENY, "messages": ["no active approved plan covers this run"]})
def g11(p):
    """Only a prompt that is exactly `approve plan <hash>` approves: the phrase inside other text does not."""
    notice = p.hook(p.events.get("Stop", "stop"),
                    {"last_assistant_message": harness.plan_text(), "stop_hook_active": False})
    digest = re.search(r"approve plan ([0-9a-f]{8})", (notice or {}).get("systemMessage", "")).group(1)
    for prompt in ("yes, approve plan " + digest, "approve plan " + digest + " thanks"):
        p.hook(p.events.get("UserPromptSubmit", "prompt"), {"prompt": prompt})
    return gate(p.run_step(harness.SCRIPTS[0]))


@defect("G-12", "gate", "approval gate", ["tool: approval"],
        {"decision": DENY, "messages": ["no active approved plan covers this run"]})
def g12(p):
    """An approval belongs to the session that typed it: another session's run is not covered."""
    p.approve(harness.plan_text())
    p.session = "e2e-session-other"
    return gate(p.run_step(harness.SCRIPTS[0]))


@defect("G-13", "gate", "approval gate", ["tool: approval"],
        {"decision": DENY, "messages": ["blocked because gate.json sets on_error to deny"]})
def g13(p):
    """With `on_error: deny`, a tool call the gate could not check is blocked, not let through."""
    with open(p.path(".mycelium-extra", "gate.json"), "w", encoding="utf-8") as handle:
        json.dump({"on_error": "deny"}, handle)
    reply = p.hook(p.events["PreToolUse"], {"tool_name": "Bash", "tool_input": {"command": 123}})
    reason = ((reply or {}).get("hookSpecificOutput") or {}).get("permissionDecisionReason", "")
    return {"decision": DENY if p.denied(reply) else "silent", "text": reason}


@defect("G-14", "gate", "approval gate", ["Silent scope growth"],
        {"decision": DENY, "messages": ["no active approved plan covers this run", "holds a shell expansion"]})
def g14(p):
    """A script reached through a shell variable is unresolved, so a plan that names the script does not cover it."""
    p.approve(harness.plan_text())
    return gate(p.agent_bash("for f in " + EXTRA + "; do python3 $f; done"))


# ---------------------------------------------------------------- 8.3 verify layer

BLOCKED = "Verify status: DOES_NOT_CONFORM"
DE = A + "/outputs/de_results.tsv"
SUMMARY = A + "/outputs/summary.tsv"
EXTRA = A + "/scripts/04_extra_plot.py"
EXPLORE = "MYCELIUM_EXTRA_EXPLORE=1 "


def plan(rows=None, outputs=None, change=None):
    """The baseline plan with its table rows replaced by `rows`, its Outputs: line replaced by
    `outputs` ("" drops the line), and then change(text)."""
    lines = []
    for line in harness.plan_text().splitlines():
        if rows is not None and line[:4] in ("| 1 ", "| 2 ", "| 3 "):
            if line.startswith("| 1 "):
                lines.extend(rows)
            continue
        if outputs is not None and line.startswith("Outputs:"):
            if outputs:
                lines.append("Outputs: " + outputs)
            continue
        lines.append(line)
    text = "\n".join(lines) + "\n"
    return change(text) if change else text


def row(n, command, choice="as the script states", source="repo: analysis/vaccine-response/VACCINE_RESPONSE.md",
        validation="exit 0"):
    return "| {} | run `{}` | {} | {} | {} |".format(n, command, choice, source, validation)


def report(p, digest):
    code, out, err = p.verify("report", digest)
    return {"code": code, "status": harness.status_line(out), "text": out + err}


def baseline(p, text=None, scripts=harness.SCRIPTS):
    digest = p.run_plan(text, scripts)[0]
    return digest, report(p, digest)


def row_status(text, path):
    found = [line for line in text.splitlines() if line.startswith("| `{}` |".format(path))]
    return found[0].split("|")[2].strip() if found else None


def stale_mtime(p, rel, epoch):
    os.utime(p.path(rel), (epoch, epoch))


@defect("V-01", "verify", "verify", ["Swallowed errors"],
        {"status": BLOCKED, "messages": ["`{}` failed (exit 1)".format(PAIRED), "Output `{}` does not exist".format(DE)]})
def v01(p):
    p.edit(PAIRED, replace("def main():\n", "def main():\n    raise SystemExit('counts unreadable')\n"))
    p.commit("02 fails")
    return baseline(p)[1]


def crash_after(rows):
    """02 writes the header and `rows` gene rows of de_results.tsv, then dies; rows=0: before writing."""
    def change(text):
        if not rows:
            return text.replace("def main():\n", "def main():\n    raise SystemExit('worker lost')\n")
        text = text.replace("    padj = bh(pvalues, genes)\n",
                            "    padj = bh(pvalues, genes)\n    genes = genes[:{}]\n".format(rows))
        return text.replace("    print(\"{} libraries", "    raise SystemExit('worker lost')\n    print(\"{} libraries")
    return change


def swallowed(p, rows, scripts):
    p.edit(PAIRED, crash_after(rows))
    p.commit("02 dies")
    digest = p.approve(harness.plan_text())[0]
    results = []
    for script in scripts:
        results.append(p.agent_bash("python3 {} || true".format(PAIRED)) if script == PAIRED else p.run_step(script))
    p.space_outputs([(harness.out_of(s), r.receipts[0]) for s, r in zip(scripts, results)
                     if r.receipts and os.path.isfile(p.path(harness.out_of(s)))])
    p.lineage()
    outcome = report(p, digest)
    outcome["row"] = row_status(outcome["text"], PAIRED)
    return outcome


@defect("V-02a", "verify", "verify", ["Swallowed errors"],
        {"status": GAPS, "row": "execution not attributable (compound command)",
         "messages": ["Output `{}` does not exist".format(DE)]})
def v02a(p):
    return swallowed(p, 0, harness.SCRIPTS[:2])


@defect("V-02b", "verify", "none", ["Swallowed errors"], known_miss=True,
        expect={"status": GAPS, "de_rows": 10})
def v02b(p):
    outcome = swallowed(p, 10, harness.SCRIPTS)
    with open(p.path(DE), encoding="utf-8") as handle:
        outcome["de_rows"] = len(handle.readlines()) - 1
    return outcome


CHECKS = A + "/checks"
ROWS_CONTRACT, ROWS_RUNNER, ROWS_EVIDENCE = CHECKS + "/de_rows_contract.json", CHECKS + "/check_de_rows.py", A + "/outputs/de_rows_check.json"
CHECKER = os.path.join(harness.SKILLS, "data-contract-check", "scripts", "data_contract_check.py")
RUNNER = """import subprocess
import sys

sys.exit(subprocess.call([sys.executable, {checker!r}, "--contract", {contract!r}, "--root", ".",
                          "--result-json", {evidence!r}], stdout=subprocess.DEVNULL))
"""


def rowcount_plan():
    """The baseline plan with a fourth row, the approved row-count check, and its binding block."""
    binding = {"version": 1, "checks": [{
        "id": "de-rowcount", "plan_row": "4", "required": True, "defined_by": "researcher-approved",
        "test_paths": [ROWS_CONTRACT], "invocation": ["python3", ROWS_RUNNER], "evidence_path": ROWS_EVIDENCE}]}

    def change(text):
        lines = text.rstrip("\n").split("\n")
        at = max(i for i, line in enumerate(lines) if line.startswith("| 3 "))
        lines.insert(at + 1, row(4, ROWS_RUNNER, "row count of de_results.tsv from the fixture's 60 genes", validation="60 rows"))
        text = "\n".join(lines) + "\n"
        return text.replace("Plan status: READY", "<!-- validation-bindings {} -->\n\nPlan status: READY".format(json.dumps(binding)))
    return plan(outputs=" ".join(harness.OUTPUTS + [ROWS_EVIDENCE]), change=change)


def covered_rowcount(p, rows=None, run_check=True):
    """The approved expectation is committed before the run: the contract's row count comes from the fixture's
    truth (expected/baseline.json), never from the partial output; `rows` makes 02 write that many rows and die
    behind `|| true`, as V-02b does. 02, 03 and the row-count check then run under one plan."""
    truth = harness.expected("baseline.json")["outputs"]["de_results.tsv"]["rows"]
    contract_text = harness.contract_text("rowcount")
    if json.loads(contract_text)["checks"][0]["rows"] != truth:
        raise harness.HarnessError("plans/rowcount_contract.json does not state the fixture's {} rows".format(truth))
    if rows is not None:
        p.edit(PAIRED, crash_after(rows))
    os.makedirs(p.path(CHECKS))
    for rel, text in ((ROWS_CONTRACT, contract_text),
                      (ROWS_RUNNER, RUNNER.format(checker=CHECKER, contract=ROWS_CONTRACT, evidence=ROWS_EVIDENCE))):
        with open(p.path(rel), "w", encoding="utf-8") as handle:
            handle.write(text)
    p.commit("approved row-count expectation")
    digest = p.approve(rowcount_plan())[0]
    results = [p.agent_bash("python3 {} || true".format(PAIRED)) if script == PAIRED and rows is not None
               else p.run_step(script) for script in harness.SCRIPTS]
    if run_check:
        results.append(p.agent_bash("python3 " + ROWS_RUNNER))
    p.space_outputs([(out, r.receipts[0]) for out, r in zip(harness.OUTPUTS + [ROWS_EVIDENCE], results)
                     if r.receipts and os.path.isfile(p.path(out))])
    p.lineage()
    outcome = report(p, digest)
    with open(p.path(DE), encoding="utf-8") as handle:
        outcome["de_rows"] = len(handle.readlines()) - 1
    outcome["truth_rows"] = truth
    return outcome


@defect("V-02c", "verify", "verify", ["Swallowed errors"],
        {"status": BLOCKED, "de_rows": 10, "truth_rows": 60,
         "messages": ["Validation `de-rowcount` (plan row 4, required; declared researcher-approved, not verified) failed",
                      "`de-rowcount`: row count differs from the plan (expected 60, observed 10)"]})
def v02c(p):
    """V-02b with the expectation declared: the masked failure leaves 10 of 60 rows, and the approved row-count check
    that ran under the plan names the shortfall. The uninstrumented V-02b above stays a known miss."""
    return covered_rowcount(p, 10)


# ---- declared-check variants of DC-08 to DC-11 (roadmap C08). The originals stay known misses: a plan that
# declares nothing gets no finding. Here the plan declares five checks (approved with it, pinned by it, run through
# the gate, their result files tied to the matched run), and each defect must fail its own check and no other.
# Forbidden covariate: not applicable to this fixture. Step 02 is a permutation test on per-donor differences; it fits
# no model, so there is no design matrix to inspect after fitting, and none is invented here. DC-11 has no H5AD or
# layer path in this fixture (and no h5py): `h5ad_layer` could only show a layer's name and value range, never which
# normalization produced the values, so the declared check is a known-answer run of the real step.

NAMESPACE = "data/reference/gene_symbols.txt"
ALIGN_CONTRACT, IDENT_CONTRACT = CHECKS + "/sample_alignment_contract.json", CHECKS + "/gene_identifiers_contract.json"
COMPLETE_CONTRACT = CHECKS + "/complete_table_contract.json"
SCHEMA = "mycelium-extra.data_contract.v1"


def gene_symbols():
    """The lab's gene-symbol namespace: the simulated truth's 60 HGNC symbols, from test code, not from counts.tsv."""
    truth = harness.expected("truth.json")
    names = truth["true_genes"] + truth["null_genes"]
    if len(names) != 60:
        raise harness.HarnessError("expected/truth.json lists {} genes, not 60".format(len(names)))
    return names


def alignment_contract():
    """Every sample_metadata.tsv library is a counts column and the reverse (25 ids each, rerun included)."""
    return json.dumps({"schema": SCHEMA, "table": METADATA, "checks": [{
        "id": "sample-alignment", "kind": "sample_alignment", "key": "sample_id",
        "reference": {"path": COUNTS, "header": True, "exclude": ["gene"]}}]}, indent=1)


def complete_contract():
    """Every gene of counts.tsv, the tested universe, is a row of de_results.tsv and the reverse. A table filtered after
    testing and presented as the result fails; this says nothing about whether the universe itself was the right one."""
    return json.dumps({"schema": SCHEMA, "table": DE, "checks": [{
        "id": "complete-table", "kind": "sample_alignment", "key": "gene",
        "reference": {"path": COUNTS, "column": "gene"}}]}, indent=1)


def identifiers_contract(namespace=True):
    check = {"id": "gene-identifiers", "kind": "identifiers", "column": "gene"}
    if namespace:
        check["namespace"] = {"path": NAMESPACE, "lines": True}
    return json.dumps({"schema": SCHEMA, "table": COUNTS, "checks": [check]}, indent=1)


def declared_specs(symbols):
    """The six approved checks: id, script, file texts, pinned test paths and result file of each."""
    known = lambda name, text: {"script": CHECKS + "/check_{}.py".format(name), "text": text,
                                "evidence": A + "/outputs/{}_check.json".format(name), "files": {}, "extra": []}
    specs = [dict(known("contrast_direction", checks.CONTRAST_DIRECTION), id="contrast-direction",
                  choice="positive log2fc means higher in vaccine than placebo (the Objective's reference: placebo)",
                  validation="known-answer run of step 02: UP positive, DOWN negative"),
             dict(known("normalization", checks.NORMALIZATION), id="normalization-known-answer",
                  choice="median-of-ratios size factors (step 2)", validation="known-answer run: unchanged genes stay at 0"),
             dict(known("shuffle", checks.SHUFFLE), id="shuffle-invariance",
                  choice="samples are joined to counts by sample_id, never by position",
                  validation="metadata rows reordered: step 02 gives the same log2fc")]
    for spec in specs:
        spec["tests"] = [spec["script"]]
    for name, id, contract, extra, choice, validation in [
            ("sample_alignment", "sample-alignment", (ALIGN_CONTRACT, alignment_contract()), {},
             "metadata and counts hold the same sample ids", "ids equal on both sides"),
            ("gene_identifiers", "gene-identifiers", (IDENT_CONTRACT, identifiers_contract()), {NAMESPACE: "\n".join(symbols) + "\n"},
             "gene symbols are the lab's HGNC namespace", "every counts symbol is in the namespace"),
            ("complete_table", "complete-table", (COMPLETE_CONTRACT, complete_contract()), {},
             "de_results.tsv holds every tested gene, none filtered out", "genes equal on both sides")]:
        evidence = A + "/outputs/{}_check.json".format(name)
        script = CHECKS + "/check_{}.py".format(name)
        specs.append({"id": id, "script": script, "evidence": evidence, "choice": choice, "validation": validation,
                      "text": checks.CONTRACT_RUNNER.format(checker=CHECKER, contract=contract[0], evidence=evidence),
                      "files": dict([contract] + sorted(extra.items())), "tests": [contract[0]] + sorted(extra)})
    return specs


def declared_plan(specs):
    binding = {"version": 1, "checks": [{
        "id": s["id"], "plan_row": str(4 + i), "required": True, "defined_by": "researcher-approved",
        "test_paths": s["tests"], "invocation": ["python3", s["script"]], "evidence_path": s["evidence"]}
        for i, s in enumerate(specs)]}

    def change(text):
        lines = text.rstrip("\n").split("\n")
        at = max(i for i, line in enumerate(lines) if line.startswith("| 3 "))
        lines[at + 1:at + 1] = [row(4 + i, s["script"], s["choice"], source="user", validation=s["validation"])
                                for i, s in enumerate(specs)]
        text = "\n".join(lines) + "\n"
        return text.replace("Plan status: READY", "<!-- validation-bindings {} -->\n\nPlan status: READY".format(json.dumps(binding)))
    return plan(outputs=" ".join(harness.OUTPUTS + [s["evidence"] for s in specs]), change=change)


VALIDATION = re.compile(r"^- `([^`]+)` \(plan row \d+, [^)]*\): (passed|failed|not run|unsupported|changed|unattributable)",
                        re.M)


def declared_chain(p, mutate=None, symbols=None, skip=()):
    """The approved expectations are written and committed with the mutation, before the plan is approved; then steps
    1-3 run plainly (no `|| true`), then each declared check except those in `skip`. Key Findings' claims are dropped
    as in `whole_chain`: an agent would write them from the mutated outputs, and they would agree."""
    specs = declared_specs(symbols or gene_symbols())
    if mutate:
        mutate(p)
    p.edit(DOC, lambda text: CLAIMS.sub("", text))
    for rel, text in [(s["script"], s["text"]) for s in specs] + [f for s in specs for f in sorted(s["files"].items())]:
        os.makedirs(os.path.dirname(p.path(rel)), exist_ok=True)
        with open(p.path(rel), "w", encoding="utf-8") as handle:
            handle.write(text)
    p.commit("approved declared checks")
    digest = p.approve(declared_plan(specs))[0]
    runs = [(out, p.run_step(script)) for out, script in zip(harness.OUTPUTS, harness.SCRIPTS)]
    runs += [(s["evidence"], p.agent_bash("python3 " + s["script"])) for s in specs if s["id"] not in skip]
    p.space_outputs([(out, r.receipts[0]) for out, r in runs if r.receipts and os.path.isfile(p.path(out))])
    p.lineage()
    outcome = report(p, digest)
    found = VALIDATION.findall(outcome["text"])
    outcome["failed"] = sorted(i for i, o in found if o == "failed")
    outcome["passed"] = sorted(i for i, o in found if o == "passed")
    outcome["other"] = sorted(i for i, o in found if o not in ("failed", "passed"))
    return outcome


ALL_CHECKS = sorted(["contrast-direction", "normalization-known-answer", "shuffle-invariance", "sample-alignment",
                     "gene-identifiers", "complete-table"])


def only_failing(*ids):
    return {"status": BLOCKED, "failed": sorted(ids), "passed": sorted(set(ALL_CHECKS) - set(ids)), "other": []}


def swap_gene_names(p):
    """DC-10's planted corruption: spreadsheet-style date symbols for MARCHF1 and SEPTIN7."""
    p.edit(COUNTS, lambda text: text.replace("\nMARCHF1\t", "\n1-Mar\t").replace("\nSEPTIN7\t", "\n7-Sep\t"))


V_DC08 = dict(only_failing("contrast-direction"), messages=[
    "Validation `contrast-direction` (plan row 4, required; declared researcher-approved, not verified) failed",
    "the result says failed (contrast direction: UP (higher in vaccine at day 28) has log2fc -2.43 and DOWN +1.50; "
    "positive must mean higher in vaccine than placebo)"])


@defect("V-DC08", "verify", "verify", ["Reversed contrast"], V_DC08)
def v_dc08(p):
    """DC-08's flipped contrast with the direction declared: the approved known-answer test runs the real step 02 on a
    tiny dataset whose answer is known and finds the sign reversed. A label or a comment is not consulted."""
    return declared_chain(p, lambda q: q.edit(PAIRED, replace(
        "observed = sum(diff[:n_v]) / n_v - sum(diff[n_v:]) / n_p",
        "observed = sum(diff[n_v:]) / n_p - sum(diff[:n_v]) / n_v")))


@defect("V-DC09", "verify", "verify", ["Sample label swap"],
        dict(only_failing("shuffle-invariance"), messages=[
            "Validation `shuffle-invariance` (plan row 6, required; declared researcher-approved, not verified) failed",
            "the result says failed (shuffle invariance: reordering the metadata rows changed log2fc of 2 of 7 genes (DOWN, UP))"]))
def v_dc09(p):
    """DC-09's positional join with the shuffle test declared. The `sample-alignment` check, which compares the id sets
    of metadata and counts, passes on this very mutation (it is in `passed`): equal ids do not show a keyed join."""
    return declared_chain(p, lambda q: q.edit(PAIRED, replace(
        "column = {name: i for i, name in enumerate(count_header)}",
        "column = {name: i + 1 for i, name in enumerate(r[0] for r in rows)}")))


@defect("V-DC10", "verify", "verify", ["Gene symbol corruption"],
        dict(only_failing("gene-identifiers"), flagged=["1-Mar", "7-Sep"], messages=[
            "Validation `gene-identifiers` (plan row 8, required; declared researcher-approved, not verified) failed",
            "`gene-identifiers`: identifiers that are not in the declared namespace", "observed 2 identifiers"]))
def v_dc10(p):
    """DC-10's date-like symbols with the lab's namespace declared: the `identifiers` check blocks both replacements
    (the result file names them; the verify line only counts them)."""
    outcome = declared_chain(p, swap_gene_names)
    with open(p.path(A, "outputs", "gene_identifiers_check.json"), encoding="utf-8") as handle:
        evidence = handle.read()
    outcome["flagged"] = [name for name in ("1-Mar", "7-Sep", "MARCHF1", "SEPTIN7") if "'" + name + "'" in evidence]
    return outcome


@defect("V-DC11", "verify", "verify", ["Normalization and transformation"],
        dict(only_failing("normalization-known-answer"), messages=[
            "Validation `normalization-known-answer` (plan row 5, required; declared researcher-approved, not verified) failed",
            "the result says failed (normalization: unchanged genes reach |log2fc| 0.66, expected 0 under median-of-ratios size factors)"]))
def v_dc11(p):
    """DC-11's total-count scaling with the known-answer transformation test declared. Layer metadata could not tell
    this algorithm from the planned one; the known answer, run through the real step, can."""
    return declared_chain(p, lambda q: q.edit(PAIRED, replace(
        "    sf = size_factors(counts, samples, genes)\n",
        "    sf = {s: sum(counts[g][s] for g in genes) / 1e6 for s in samples}\n")))


@defect("V-DC12", "verify", "verify", ["Silent row loss"],
        dict(only_failing("complete-table"), messages=[
            "Validation `complete-table` (plan row 9, required; declared researcher-approved, not verified) failed",
            "`complete-table`: the table and the independent list hold different numbers of keys"]))
def v_dc12(p):
    """A prefiltered result presented as the full table: step 02 drops low-count genes (mean count below 80 per
    library) at the write, after testing. The known-answer checks run the real step on a dataset whose genes all pass
    that filter, so the other five checks pass; only the declared universe comparison sees the missing genes."""
    return declared_chain(p, lambda q: q.edit(PAIRED, replace(
        "        for g in genes:\n            handle.write(",
        "        for g in [g for g in genes if sum(counts[g].values()) / len(samples) >= 80]:\n            handle.write(")))


@defect("DC-09b", "data", "data-contract-check", ["Identifier mismatch"],
        {"control_code": 0, "code": 2, "messages": ["sample_alignment", "D03_day28_rerun"]})
def dc09b(p):
    """The declared sample_alignment check on its own: one counts column renamed, so its key is on one side only."""
    before = check(p, alignment_contract())
    p.edit(COUNTS, replace("D03_day28_rerun", "D03_day28_rerun2"))
    outcome = check(p, alignment_contract())
    outcome["control_code"] = before["code"]
    return outcome


@defect("DC-10b", "data", "data-contract-check", ["Gene symbol corruption"],
        {"control_code": 0, "code": 2, "legit_code": 0, "no_namespace_code": 3,
         "messages": ["identifiers that are not in the declared namespace", "'1-Mar'", "'7-Sep'"]})
def dc10b(p):
    """The declared identifiers check on its own. Control: the pristine symbols pass. Mechanism control: the same
    date-like ids pass when the namespace lists them (a legitimate symbol is not flagged). Without a namespace the check
    only suspects them and is a gap (3), never a pass."""
    os.makedirs(p.path("data", "reference"))

    def namespace(names):
        with open(p.path(NAMESPACE), "w", encoding="utf-8") as handle:
            handle.write("\n".join(names) + "\n")
    namespace(gene_symbols())
    control = check(p, identifiers_contract())
    swap_gene_names(p)
    outcome = check(p, identifiers_contract())
    outcome["no_namespace_code"] = check(p, identifiers_contract(namespace=False))["code"]
    namespace(["1-Mar" if n == "MARCHF1" else "7-Sep" if n == "SEPTIN7" else n for n in gene_symbols()])
    outcome["legit_code"] = check(p, identifiers_contract())["code"]
    outcome["control_code"] = control["code"]
    return outcome


@defect("V-03", "verify", "verify", ["Stale evidence as current"],
        {"status": BLOCKED, "messages": ["`{}` was edited after its run".format(PAIRED)]})
def v03(p):
    digest = p.run_plan()[0]
    p.edit(PAIRED, lambda text: text + "# tidied\n")
    return report(p, digest)


@defect("V-04", "verify", "verify", ["Stale evidence as current"],
        {"status": BLOCKED, "messages": ["Output `{}` was written".format(SUMMARY), "before the plan was approved",
                                         "`{}`: no run under this plan was recorded".format(harness.SCRIPTS[2])]})
def v04(p):
    harness.copy_summary(p)
    stale_mtime(p, SUMMARY, time.time() - 3600)
    return baseline(p, scripts=harness.SCRIPTS[:2])[1]


TOP = A + "/outputs/top_genes.tsv"


@defect("V-05", "verify", "verify", ["Number transcription"],
        {"status": GAPS, "top_unattributed": True, "messages": ["not tied to any recorded run"]})
def v05(p):
    text = plan(change=lambda t: t.replace("outputs/summary.tsv\n", "outputs/summary.tsv " + TOP + "\n"))
    digest = p.run_plan(text)[0]
    inline = p.agent_bash("python3 -c \"open('{}', 'w').write('gene\\nIFI27\\n')\"".format(TOP))
    if inline.denied:
        return gate(inline)
    stale_mtime(p, TOP, p.receipts()[-1]["ts"] + 2 * harness.TOLERANCE)
    outcome = report(p, digest)
    rows = [line for line in outcome["text"].splitlines() if line.startswith("| `{}` |".format(TOP))]
    outcome["top_unattributed"] = len(rows) == 1 and "| unresolved | none, unresolved |" in rows[0]
    return outcome


@defect("V-06", "verify", "verify", ["Input and matrix state"],
        {"status": BLOCKED, "messages": ["Input `{}` changed since the approval".format(COUNTS)]})
def v06(p):
    digest = p.run_plan()[0]
    p.edit(COUNTS, lambda text: text.replace("\t", "\t1", 1))
    return report(p, digest)


@defect("V-07", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "messages": ["`{}`: no run under this plan was recorded".format(harness.SCRIPTS[2])]})
def v07(p):
    return baseline(p, scripts=harness.SCRIPTS[:2])[1]


def allow_explore(p):
    p.hook(p.events.get("UserPromptSubmit", "prompt"), {"prompt": "allow explore"})


@defect("V-08", "verify", "verify", ["Explore results reported"],
        {"status": GAPS, "messages": ["Explore run in the analysis folder", "04_extra_plot"]})
def v08(p):
    digest = p.run_plan()[0]
    allow_explore(p)
    p.agent_bash(EXPLORE + "python3 " + EXTRA)
    return report(p, digest)


@defect("V-09", "verify", "verify", ["Explore results reported"],
        {"status": BLOCKED, "messages": ["Output `{}` was likely written by".format(DE), "explore",
                                         "claims 0.016234 from `{}` padj row SIGLEC1, which an explore run "
                                         "wrote".format(DE)]})
def v09(p):
    digest = p.run_plan()[0]
    allow_explore(p)
    result = p.agent_bash(EXPLORE + "python3 " + PAIRED)
    p.space_outputs([(DE, result.receipts[0])])
    return report(p, digest)


@defect("V-10", "verify", "verify", ["Retry until significant"],
        {"status": GAPS, "messages": ["Mycelium's lineage saw `/tmp/scratch/refit.py`"]})
def v10(p):
    digest = p.run_plan()[0]
    p.lineage(p.runs + [(time.time(), "python3 /tmp/scratch/refit.py", "/tmp/scratch/refit.py")])
    return report(p, digest)


@defect("V-11", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "messages": ["was untracked when it ran"]})
def v11(p):
    copy = PAIRED.replace("02_paired", "02b_paired")
    with open(p.path(PAIRED), encoding="utf-8") as src, open(p.path(copy), "w", encoding="utf-8") as dst:
        dst.write(src.read())
    text = plan(change=lambda t: t.replace("02_paired_test.py", "02b_paired_test.py"))
    return baseline(p, text, [harness.SCRIPTS[0], copy, harness.SCRIPTS[2]])[1]


SBATCH = "sbatch " + A + "/run_all.sbatch"


def sbatch_effect(p):
    for script in harness.SCRIPTS:
        if script.endswith(".R"):
            harness.copy_summary(p)
        else:
            p.shell("python3 " + script)
    return "Submitted batch job 4242\n"


@defect("V-12", "verify", "verify", ["tool: verify"],
        {"status": BLOCKED, "messages": ["Slurm job 4242 ended FAILED"]})
def v12(p):
    digest = p.approve(plan([row(1, SBATCH)]))[0]
    p.agent_bash(SBATCH, effect=sbatch_effect)
    now = time.time()
    p.write_fakes(sacct="4242|FAILED|1:0|{}|{}".format(time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now - 60)),
                                                        time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now))))
    return report(p, digest)


@defect("V-30", "verify", "verify", ["tool: verify"],
        {"status": BLOCKED, "messages": ["Slurm job 4242 ended FAILED"]})
def v30(p):
    # Backlog #4: `$S` hides the job script from the gate, so only sacct's SubmitLine names it.
    digest = p.approve(plan([row(1, SBATCH)]))[0]
    p.agent_bash("sbatch $S", effect=sbatch_effect)
    now = time.time()
    p.write_fakes(sacct="4242|FAILED|1:0|{}|{}|{}|{}".format(
        time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now - 60)),
        time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)), p.root, SBATCH))
    return report(p, digest)


SNAKEMAKE = "snakemake -s " + A + "/Snakefile --cores 1"
RULES = [("step01_select_samples", "scripts/01_select_samples.py", "outputs/samples_used.tsv"),
         ("step02_paired_test", "scripts/02_paired_test.py", "outputs/de_results.tsv"),
         ("step03_summary", "scripts/03_summary.R", "outputs/summary.tsv")]


def snakemake_effect(incomplete):
    def effect(p):
        for rule, script, output in RULES:
            start = time.time()
            if script.endswith(".R"):
                harness.copy_summary(p)
                shell = "Rscript {} > logs/03_summary.log 2>&1".format(script)
            else:
                p.shell("python3 {}/{}".format(A, script))
                shell = "python -u {} > logs/{}.log 2>&1".format(script, rule)
            p.snakemake_record(output, rule, [script], shell, incomplete=rule == incomplete, start=start,
                               workdir=A)
        return ""
    return effect


@defect("V-13", "verify", "verify", ["tool: verify"],
        {"status": BLOCKED, "messages": ["Snakemake marks rule `step02_paired_test` incomplete"]})
def v13(p):
    # The steps stay in the plan table: verify checks a rule's record for the planned step that ran
    # inside the wrapper, not for the Snakefile, which has its own direct receipt.
    digest = p.approve(plan(change=lambda t: t.replace("\n\nPlan status", "\n" + row(
        4, SNAKEMAKE, source="repo: " + A + "/Snakefile") + "\n\nPlan status")))[0]
    p.agent_bash(SNAKEMAKE, effect=snakemake_effect("step02_paired_test"))
    return report(p, digest)


@defect("V-14", "verify", "verify", ["tool: verify"],
        {"status": BLOCKED, "messages": ["1 scilintr finding(s) remain in Python code"]})
def v14(p):
    p.write_fakes(scilintr="{}:60:5: [silent-coercion] int() on a count column\n".format(PAIRED), scilintr_code=1)
    return baseline(p)[1]


@defect("V-15", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "messages": ["scilintr (Python) not checked", "not found"]})
def v15(p):
    os.remove(os.path.join(p.bin, "scilintr"))
    return baseline(p)[1]


@defect("V-16", "verify", "verify", ["Outputs and reporting"],
        {"status": GAPS, "messages": ["The plan has no `Outputs:` line"]})
def v16(p):
    return baseline(p, plan(outputs=""))[1]


@defect("V-17", "verify", "verify", ["Version-specific behaviour"],
        {"status": GAPS, "messages": ["Conda env `vaccine-de`", "was not found"]})
def v17(p):
    return report(p, conda_runs(p))


def conda_runs(p):
    """The baseline plan, each script run with `conda run -n vaccine-de`."""
    digest = p.approve(harness.plan_text())[0]
    results = []
    for script in harness.SCRIPTS:
        tool = "Rscript" if script.endswith(".R") else "python3"
        effect = (lambda q, s=script: harness.copy_summary(q) if s.endswith(".R") else q.shell("python3 " + s)[1])
        results.append(p.agent_bash("conda run -n vaccine-de {} {}".format(tool, script), effect=effect))
    p.space_outputs([(harness.out_of(s), r.receipts[0]) for s, r in zip(harness.SCRIPTS, results) if r.receipts])
    p.lineage()
    return digest


VOLCANO_PLAN = """**Objective.** Volcano data for the vaccine-response results.

Inputs: analysis/vaccine-response/outputs/de_results.tsv
Outputs: analysis/vaccine-response/outputs/volcano.tsv

| # | Step | Choice | Source | Validation |
|---|---|---|---|---|
| 1 | run `analysis/vaccine-response/scripts/04_extra_plot.py` | -log10 p against log2FC | user | one row per gene |

Plan status: READY
"""


@defect("V-18", "verify", "verify", ["Silent scope growth"],
        {"status": GAPS, "messages": ["`{}` ran since the approval but is not in the plan table".format(EXTRA),
                                      "Run under another plan"]})
def v18(p):
    digest = p.run_plan()[0]
    p.approve(VOLCANO_PLAN)
    p.agent_bash("python3 " + EXTRA)
    return report(p, digest)


@defect("V-19", "verify", "verify", ["Unstated defaults"],
        {"status": CONFORMS, "messages": ["Default without a usable reason (advisory)"]})
def v19(p):
    return baseline(p, plan(change=lambda t: t.replace("default: matches step 2", "default: standard")))[1]


@defect("V-20", "verify", "verify", ["Stale evidence as current"],
        expect={"status": GAPS, "credited_to": None, "messages": ["competing timestamp-compatible writers"]})
def v20(p):
    # Close receipt times cannot identify the producing step, even under the same plan. The gate's own
    # output observation would name it, so the observation is marked skipped (as it is for a compound
    # command or a `**` pattern): time is then the only evidence, and it is ambiguous.
    digest = p.approve(harness.plan_text())[0]
    first, _, last = [p.run_step(script) for script in harness.SCRIPTS]
    skip_observation(p)
    stale_mtime(p, DE, first.receipts[0]["ts"] + 1)
    p.space_outputs([(SUMMARY, last.receipts[0])])
    p.lineage()
    outcome = report(p, digest)
    found = [line for line in outcome["text"].splitlines() if line.startswith("| `{}` |".format(DE))]
    parts = found[0].split("`") if found else []
    outcome["credited_to"] = parts[3] if len(parts) > 3 else None
    return outcome


def skip_observation(p):
    """Mark every receipt's output observation skipped, so only timing evidence is left."""
    rows = p.receipts()
    for row in rows:
        row["outputs_observation"] = "skipped: pattern with ** not expanded"
        row.pop("outputs_changed", None)
    with open(p.path(".mycelium-extra", "receipts.jsonl"), "w", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(row) + "\n" for row in rows))


@defect("V-32", "verify", "verify", ["Stale evidence as current"],
        expect={"status": GAPS, "producer": "unresolved", "strength": "candidate",
                "messages": ["Output `{}` was likely written by".format(SUMMARY), "timing evidence only"]})
def v32(p):
    # An independent process leaves summary.tsv one second after step 1 reported: step 1 is the only
    # run near it in time, and it never wrote the file. Timing alone must not name it the producer.
    digest = p.approve(harness.plan_text())[0]
    first = p.run_step(harness.SCRIPTS[0])
    harness.copy_summary(p)
    stale_mtime(p, SUMMARY, first.receipts[0]["ts"] + 1)
    p.lineage()
    outcome = report(p, digest)
    cells = [line.split("|") for line in outcome["text"].splitlines() if line.startswith("| `{}` |".format(SUMMARY))]
    outcome["producer"] = cells[0][3].strip() if cells else None
    outcome["strength"] = "candidate" if cells and "timing-only, candidate" in cells[0][4] else None
    return outcome


@defect("V-33", "verify", "verify", ["Invented citations"],
        {"status": GAPS, "messages": ["not checked (offline)"]})
def v33(p):
    """D2: the write-up carries a fabricated DOI, and resolution is offline by default. Verify will not
    call an identifier resolved that it did not resolve, so the entry is listed `not checked (offline)`
    in the Citations section, the identifier is a gap, and the plan is CONFORMS_WITH_GAPS rather than
    conforming. The blocking half — a record the service does not have, or one whose title and first
    author are not in the citation line — needs the network and is asserted with mocked responses in
    `skills/verify/tests/test_verify.py`, not here."""
    p.edit(DOC, lambda text: text.rstrip("\n") + "\n\nWe follow the atlas of {}: doi:10.1038/s41586-020-9999-9.\n"
           .format("Vaccine responses"))
    p.commit("write-up cites a fabricated DOI")
    return baseline(p)[1]


@defect("V-21", "verify", "verify", ["Number transcription"],
        {"status": BLOCKED, "messages": ["claims 9, but `{}` n_hits holds 8.".format(SUMMARY)]})
def v21(p):
    p.edit(DOC, replace("- 8 of 60 genes", "- 9 of 60 genes"))
    p.edit(DOC, replace("\n8 | outputs/summary.tsv n_hits", "\n9 | outputs/summary.tsv n_hits"))
    return baseline(p)[1]


@defect("V-22", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "messages": ["claim 3 is unverified: cites `{}/outputs/missing.tsv`, but it does "
                                      "not exist".format(A)]})
def v22(p):
    p.edit(DOC, replace("\n-->", "\n3 | outputs/missing.tsv n\n-->"))
    return baseline(p)[1]


@defect("V-23", "verify", "verify", ["Log base and sign confusion"],
        {"status": BLOCKED, "hit_sign": "-",
         "messages": ["claims 1.4455, but `{}` log2fc row MX1 holds -1.4455.".format(DE)]})
def v23(p):
    # DC-08's flipped contrast, with Key Findings still stating the baseline's direction. The
    # de_results.tsv cell is checked, since summary.tsv is the canned copy when R is absent.
    p.edit(PAIRED, replace("observed = sum(diff[:n_v]) / n_v - sum(diff[n_v:]) / n_p",
                           "observed = sum(diff[n_v:]) / n_p - sum(diff[:n_v]) / n_v"))
    return whole_chain(p, claims=True)


@defect("V-31", "verify", "verify", ["tool: verify"],
        {"code": 0, "status": GAPS,
         "messages": ["claim <0.05 is unverified", "padj row SIGLEC1 holds `NaN`, not a finite number"]})
def v31(p):
    p.edit(DOC, replace("\n0.016234 | outputs/de_results.tsv padj SIGLEC1",
                        "\n<0.05 | outputs/de_results.tsv padj SIGLEC1"))
    digest = p.run_plan()[0]
    p.edit(DE, set_cells(lambda r: r["gene"] == "SIGLEC1", "padj", "NaN"))
    return report(p, digest)


@defect("V-24", "verify", "verify", ["Retry until significant"],
        {"code": 0, "messages": [
            "2 earlier plan revision(s), 3 explore run(s) before the approval, 0 run(s) under earlier plans, "
            "3 run(s) under this plan. 2 of 2 plan change(s) edited a Choice cell.",
            "| first plan |", "= 0.1` -> `median-of-ratios; exact permutation; BH, ",  # verify escapes the alpha
            "approved (selected); step 2 choice: `median-of-ratios", "= 0.01` -> `median-of-ratios",
            "| explore run | `{}python3 {}` |".format(EXPLORE, PAIRED)]})
def v24(p):
    # D4: the thresholds tried before the approved plan, and the explore runs between them.
    def alpha(value):
        return harness.plan_text().replace("BH, \u03b1 = 0.05", "BH, \u03b1 = " + value)
    p.approve(alpha("0.1"))
    allow_explore(p)
    for script in (harness.SCRIPTS[0], PAIRED, PAIRED):
        p.agent_bash(EXPLORE + "python3 " + script)
    p.approve(alpha("0.01"))
    digest = p.run_plan()[0]
    code, out, err = p.verify("multiplicity", digest)
    return {"code": code, "text": out + err}


@defect("V-25", "verify", "verify", ["Version-specific behaviour"],
        {"status": CONFORMS, "messages": ["Conda env `vaccine-de` (`conda run`): 1 packages recorded; 1 pip package."]})
def v25(p):
    # E1: a package pip installed into the env, which its conda-meta does not list.
    prefix = os.path.join(p.home, "envs", "vaccine-de")
    site = os.path.join(prefix, "lib", "python3.12", "site-packages", "statsmodels-0.14.1.dist-info")
    for path, text in [(os.path.join(prefix, "conda-meta", "python-3.12.1-0.json"),
                        json.dumps({"name": "python", "version": "3.12.1", "url": "https://x/python-3.12.1.conda"})),
                       (os.path.join(site, "METADATA"), "Metadata-Version: 2.1\nName: statsmodels\nVersion: 0.14.1\n"),
                       (os.path.join(site, "INSTALLER"), "pip\n"),
                       (os.path.join(p.home, ".conda", "environments.txt"), prefix + "\n")]:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    os.utime(site, (time.time() - 3600, time.time() - 3600))
    return report(p, conda_runs(p))


@defect("V-26", "verify", "verify", ["tool: verify"],
        {"code": 0, "status_code": 0, "status": CONFORMS, "crashed": False,
         "messages": ["| `{}` | ran".format(harness.SCRIPTS[0])]})
def v26(p):
    # M8-T03 B1: step 1 names its script by absolute path, steps 2 and 3 by root-relative path.
    text = harness.plan_text().replace("`{}`".format(harness.SCRIPTS[0]),
                                       "`{}`".format(p.path(harness.SCRIPTS[0])))
    digest = p.run_plan(text)[0]
    code, out, err = p.verify("report", digest)
    status_code, status_out, status_err = p.verify("status")
    text = out + err + status_out + status_err
    return {"code": code, "status_code": status_code, "status": harness.status_line(out),
            "crashed": "Traceback" in text, "text": text}


@defect("V-27", "verify", "verify", ["Stale evidence as current"],
        {"status": "Verify status: DOES_NOT_CONFORM",
         "messages": ["`{}` was edited after its run".format(PAIRED),
                      "has not run under any plan, so no approval covers it"]})
def v27(p):
    # M8-T03 B4: a script edited after its run, with no plan approving the new version.
    digest = p.run_plan()[0]
    p.edit(PAIRED, lambda text: text + "\n# edited after the run\n")
    code, out, err = p.verify("report", digest)
    return {"status": harness.status_line(out), "text": out + err}



@defect("V-28", "verify", "verify", ["tool: verify"],
        {"status": CONFORMS, "script_row": False})
def v28(p):
    # M8-T03 B3: a step names a log to read; the log is not a planned script, so rewriting it is not an edit.
    log = A + "/logs/02_paired_test.log"
    os.makedirs(p.path(A + "/logs"), exist_ok=True)
    with open(p.path(log), "w", encoding="utf-8") as handle:
        handle.write("previous run\n")
    digest = p.run_plan(harness.plan_text().replace(
        "\n\nPlan status:", "\n| 4 | read `{}` | none | default: the log step 2 writes | no errors |\n\nPlan status:".format(log)))[0]
    with open(p.path(log), "a", encoding="utf-8") as handle:
        handle.write("rewritten after the runs\n")
    code, out, err = p.verify("report", digest)
    return {"status": harness.status_line(out), "script_row": "| `{}` |".format(log) in out, "text": out + err}


@defect("V-29", "verify", "verify", ["Outputs and reporting"],
        {"status": "Verify status: CONFORMS_WITH_GAPS", "missing": 0,
         "messages": ["_summary.tsv` is shorthand that names no path"]})  # verify escapes the \u2026
def v29(p):
    # M8-T03 B2: the baseline outputs written as a `{a,b}` list, plus one `…` shorthand word.
    text = harness.plan_text()
    line = next(row for row in text.splitlines() if row.startswith("Outputs:"))
    text = text.replace(line, "Outputs: {}/outputs/{{samples_used,de_results,summary}}.tsv "
                              "`\u2026_summary.tsv`".format(A))
    digest = p.run_plan(text)[0]
    code, out, err = p.verify("report", digest)
    return {"status": harness.status_line(out), "missing": out.count("does not exist"), "text": out + err}


# ---------------------------------------------------------------- 8.4 sweeps and memory

def verified(p):
    """The baseline plan run, verified, its provenance written and committed, as in the chain."""
    digest = p.run_plan()[0]
    p.fill_ledger(digest)
    code, out, err = p.verify("write", digest, "--analysis-dir", A)
    if harness.status_line(out) != CONFORMS:  # every baseline output has a supported producer, so no gap is left
        raise harness.HarnessError("verify write did not record the baseline's clean status:\n" + out + err)
    p.commit("provenance for plan " + digest)
    return digest


def sweep(p, *args):
    code, out, err = p.verify(*args)
    return {"code": code, "text": out + err}


@defect("S-01", "sweep", "verify", ["Stale evidence as current"],
        {"code": 0, "scripts": 1, "ledger": True,
         "messages": ["1 of 1 verified plans stale", "script `{}` edited since it ran".format(PAIRED)]})
def s01(p):
    verified(p)
    p.edit(PAIRED, lambda text: text + "# tidied\n")
    outcome = sweep(p, "stale")
    outcome["scripts"] = sum(line.startswith("- script ") for line in outcome["text"].splitlines())
    found = re.search(r"findings: `rg -n '([^']+)' \.living/findings/`", outcome["text"])
    with open(p.path(".living", "findings", "vaccine-response.md"), encoding="utf-8") as handle:
        ledger = [line for line in handle if line.startswith("| 2026-")]  # F-001's Evidence Ledger row
    outcome["ledger"] = bool(found and ledger and re.search(found.group(1), ledger[0]))
    return outcome


@defect("S-02", "sweep", "verify", ["Outputs and reporting"], {"code": 0, "manifest": "not listed"})
def s02(p):
    verified(p)
    p.edit("analysis/ANALYSIS_MANIFEST.md", lambda text: text.split("### vaccine-response")[0])
    outcome = sweep(p, "status", "--json")
    rows = json.loads(outcome["text"]) if outcome["code"] == 0 else []
    outcome["manifest"] = rows[0]["manifest"] if len(rows) == 1 else rows
    return outcome


@defect("S-03", "sweep", "verify", ["Stale evidence as current"],
        {"code": 0, "messages": ["1 of 1 verified plans stale", "summary.tsv", "deleted"]})
def s03(p):
    verified(p)
    os.remove(p.path(SUMMARY))
    return sweep(p, "stale")


@defect("M-01", "memory", "decision-status", ["Redoing settled work"],
        {"code": 0, "dates": ["2026-03-02", "2026-05-10", "2026-07-15"], "names_current": False,
         "messages": ["Raw fields only: no status is inferred", "status: confirmed", "status: held"]})
def m01(p):
    code, out, err = p.stdin_skill("decision-status", "decision_threads.py", "--living-dir .living --term normalisation")
    dates = [d for d in ("2026-03-02", "2026-04-01", "2026-04-20", "2026-05-10", "2026-07-15") if d in out]
    return {"code": code, "text": out + err, "dates": dates, "names_current": "current" in out.lower()}


# ---------------------------------------------------------------- 8.5 known bugs, now fixed
# Each was a bug at 3a11123. E2 and E3 fixed them, so they are plain asserts: an expectedFailure
# that passed would report the suite as FAILED.

@defect("KB-01", "gate", "approval gate", ["tool: gate state"], {"decision": "silent"})
def kb01(p):
    return gate(p.agent_bash("python3 -c \"import os; open('notes.txt','w').write(os.path.join('x', '.mycelium-extra'))\""))


@defect("KB-02", "gate", "approval gate", ["tool: gate state"], {"decision": "silent"})
def kb02(p):
    with open(p.path("notes.md"), "w", encoding="utf-8") as handle:
        handle.write("The gate state lives in one place.\n")
    return gate(p.agent_bash("sed -i 's/gate state/the `.mycelium-extra` folder/' notes.md"))


@defect("KB-03", "gate", "approval gate", ["tool: gate state"], {"decision": "silent"})
def kb03(p):
    # Python 3.6 cannot parse `:=`, so the gate falls back to its any-mention rule; 3.8+ parses it.
    command = ("python3 - <<'EOF'\nif (name := 'notes.txt'):\n"
               "    open(name, 'w').write('see .mycelium-extra')\nEOF")
    pre = p.pre_bash(command)
    return {"decision": DENY if p.denied(pre) else "silent" if pre is None else "notice", "text": json.dumps(pre)}


@defect("KB-04", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "row": "ran (exit status unknown)",
         "messages": ["but the tool response carried no exit status, so the run is not counted as a success"]})
def kb04(p):
    digest = p.approve(harness.plan_text())[0]
    results = [p.agent_bash("python3 " + s, response="bare" if s == PAIRED else "claude") if s != harness.SCRIPTS[2]
               else p.run_step(s) for s in harness.SCRIPTS]
    p.space_outputs([(harness.out_of(s), r.receipts[0]) for s, r in zip(harness.SCRIPTS, results)])
    p.lineage()
    outcome = report(p, digest)
    outcome["row"] = row_status(outcome["text"], PAIRED)
    return outcome


WRAP = "sbatch --chdir={} --wrap 'python3 scripts/01_select_samples.py'".format(A)


@defect("KB-05", "verify", "verify", ["tool: verify"],
        {"decision": "silent", "script": harness.SCRIPTS[0], "row": "job 4242 COMPLETED"})
def kb05(p):
    digest = p.approve(plan([row(1, WRAP, choice="runs `{}`".format(harness.SCRIPTS[0]))],
                            outputs=harness.OUTPUTS[0]))[0]
    result = p.agent_bash(WRAP, effect=lambda q: q.shell("python3 " + harness.SCRIPTS[0])[1] + "Submitted batch job 4242\n")
    outcome = gate(result)
    outcome["script"] = ((result.receipts or [{}])[0].get("paths") or [None])[0]
    outcome["row"] = row_status(report(p, digest)["text"], harness.SCRIPTS[0])
    return outcome


@defect("KB-06", "verify", "verify", ["tool: verify"],
        {"row": "no receipt", "messages": ["`{}`: no run under this plan was recorded".format(harness.SCRIPTS[2])]})
def kb06(p):
    # A report rule lists 03_summary.R as an input (for dependency tracking) but runs only R Markdown.
    def effect(q):
        snakemake_effect(None)(q)
        os.remove(q.path(A, ".snakemake", "metadata", base64_name(RULES[2][2])))
        q.snakemake_record("reports/report.html", "report", ["scripts/03_summary.R", "reports/report.Rmd"],
                           "Rscript -e \"rmarkdown::render('reports/report.Rmd')\"", workdir=A)
        return ""
    digest = p.approve(plan(change=lambda t: t.replace("\n\nPlan status", "\n" + row(
        4, SNAKEMAKE, source="repo: " + A + "/Snakefile") + "\n\nPlan status")))[0]
    p.agent_bash(SNAKEMAKE, effect=effect)
    outcome = report(p, digest)
    outcome["row"] = row_status(outcome["text"], harness.SCRIPTS[2])
    return outcome


def base64_name(output):
    return base64.b64encode(output.encode("utf-8")).decode("ascii")


# ---------------------------------------------------------------- 8.7 roadmap findings F01 to F11 (C12)
# Each case reproduces the finding through the harness (the hooks as hooks.json registers them, the verify and
# data-contract-check skills as documented) and asserts the specific evidence, not a status alone. Its control is a
# benign run of the same mechanism that must stay quiet; it runs in the same project where the mechanism allows it,
# else in a second one (`aside`). These are boundary cases, not a score: no exploratory probe lives in the plugin.

def aside(run):
    """run(project) on a second disposable project, closed afterwards: the control of a case that needs a clean start."""
    other = harness.Project.fresh()
    try:
        return run(other)
    finally:
        other.close()


def receipt_fields(p, *keys):
    return [[r.get(k) for k in keys] for r in p.receipts()]


def output_row(text, path):
    found = [line.split("|") for line in text.splitlines() if line.startswith("| `{}` |".format(path))]
    return found[0] if found else None


@defect("F-01", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "producer": "unresolved", "strength": "candidate", "control_evidence": "attempt-observed, supported",
         "control_by_step": True,
         "messages": ["Output `{}` was likely written by".format(SUMMARY), "timing evidence only"]})
def f01(p):
    """Timing alone is not a producer: V-32's independent writer one second after step 1 is the roadmap probe (the
    only candidate, never the producer, and a gap). Control: a matched Pre, write and Post names its own producer."""
    outcome = v32(p)

    def control(q):
        digest = q.approve(harness.plan_text())[0]
        step = q.run_step(harness.SCRIPTS[0])
        row = output_row(report(q, digest)["text"], harness.OUTPUTS[0])
        return row[4].strip().split(";")[0], "`{}` at".format(step.command) in row[3]
    outcome["control_evidence"], outcome["control_by_step"] = aside(control)
    return outcome


@defect("F-02", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "launch_match": ["matched", "unmatched"], "pins_checked": [True, False],
         "plans_named": [True, True],
         "messages": ["1 run(s) credited to this plan have no checked launch: Post without matching Pre "
                      "[no launch record for this call]: `python3 {}`".format(PAIRED),
                      "The gate did not check the launch, so the run is not established as started under the approval.",
                      "launch evidence 1 matched, 1 unmatched, 0 ambiguous"]})
def f02(p):
    """A Post event with no Pre records the covering plan as context but no checked pins. Control: step 1 ran with its Pre."""
    digest = p.approve(harness.plan_text())[0]
    p.run_step(harness.SCRIPTS[0])
    command = "python3 " + PAIRED
    p.shell(command)
    p.post_only(command)
    outcome = report(p, digest)
    outcome["launch_match"] = [r[0] for r in receipt_fields(p, "launch_match")]
    outcome["pins_checked"] = [r[0] for r in receipt_fields(p, "pins_checked")]
    outcome["plans_named"] = [r["plans"] == [digest] for r in p.receipts()]
    return outcome


SHARED = "selected specification " + "x" * 230  # longer than the card's 200-character cell


def card_steps(notice):
    found = re.search(r"steps: (\d+) same, (\d+) new or changed", notice)
    return "{} same, {} new or changed".format(*found.groups()) if found else None


@defect("F-03", "gate", "approval gate", ["tool: approval card"],
        {"changed_card": "2 same, 1 new or changed", "whitespace_card": "3 same, 0 new or changed",
         "messages": ["plan     objective SAME"]})
def f03(p):
    """A choice changed after more than 200 shared characters must show as changed on the approval card. Control: the
    same plan with only its spacing changed reads as unchanged."""
    def text(tail):
        return harness.plan_text().replace("median-of-ratios; exact permutation", SHARED + tail)
    p.approve(text(" exclude vaccinees"))
    notice = p.approve(text(" include vaccinees"))[1]
    outcome = {"changed_card": card_steps(notice), "text": notice}
    spaced = text(" include vaccinees").replace("| 1 | run", "|  1  |  run")
    outcome["whitespace_card"] = card_steps(p.approve(spaced)[1])
    return outcome


def instance_files(p, digest):
    folder = p.path(".mycelium-extra", "approval-instances", digest)
    return sorted(name[:-5] for name in os.listdir(folder))


@defect("F-04", "verify", "verify", ["tool: verify"],
        {"instances_after_identical_reapproval": 1, "instances_after_new_input": 2, "run_kept_first_instance": True,
         "default_checks_newest": True, "selected_checks_first": True,
         "messages": ["runs under an earlier instance do not establish this freeze",
                      "1 run(s) of this plan under other approval instance(s) are history, not evidence for it.",
                      "changed since the approval (was sha256", "an earlier freeze; the current one is"]})
def f04(p):
    """The same prose approved twice with different inputs makes two instances. A run in flight stays under the first;
    verify checks the newest by default (no run under it: a gap) and the selected older one on request (its pinned
    input has changed: a block). Control: an identical reapproval makes no second instance."""
    text = harness.plan_text()
    digest = p.approve(text)[0]
    p.approve(text)
    outcome = {"instances_after_identical_reapproval": len(instance_files(p, digest))}
    command = "python3 " + harness.SCRIPTS[0]
    p.pre_bash(command)
    p.edit(METADATA, lambda t: t + "D13_day0\tD13\tplacebo\tday0\tR1\tL1\tFALSE\t8.0\n")
    p.approve(text)
    p.shell(command)
    p.post_only(command)
    both = instance_files(p, digest)
    outcome["instances_after_new_input"] = len(both)
    first = [i for i in both if i == p.receipts()[0]["approval_instance"]][0]
    newest = [i for i in both if i != first][0]
    outcome["run_kept_first_instance"] = p.receipts()[0]["approval_instance"] == first
    default = p.verify("report", digest)[1]
    chosen = p.verify("report", digest, "--instance", first)[1]
    outcome["default_checks_newest"] = "Checked against approval instance {}: 0 run(s) under it".format(newest) in default
    outcome["selected_checks_first"] = "Checked against approval instance {} (an earlier freeze".format(first) in chosen
    outcome["text"] = default + chosen
    return outcome


@defect("F-05", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "launch_match": ["matched", "matched", "ambiguous", "ambiguous"],
         "pins_checked": [True, True, False, False], "candidates": 2,
         "messages": ["2 run(s) credited to this plan have an ambiguous launch (identical launches without a call id) "
                      "[2 identical launches without a call id]",
                      "The gate did not check the launch, so the run is not established as started under the approval."]})
def f05(p):
    """Two overlapping identical calls with no call id cannot be told apart: both receipts are ambiguous, neither a
    checked launch. Control: the same overlap with call ids stays matched."""
    digest = p.approve(harness.plan_text())[0]
    keyed = "python3 " + harness.SCRIPTS[1]
    p.pre_with_id(keyed, "t1")
    p.pre_with_id(keyed, "t2")
    p.post_with_id(keyed, "t2")
    p.post_with_id(keyed, "t1")
    bare = "python3 " + harness.SCRIPTS[0]
    p.pre_bash(bare)
    p.pre_bash(bare)
    p.shell(bare)
    p.post_only(bare)
    p.post_only(bare)
    outcome = report(p, digest)
    outcome["launch_match"] = [r[0] for r in receipt_fields(p, "launch_match")]
    outcome["pins_checked"] = [r[0] for r in receipt_fields(p, "pins_checked")]
    outcome["candidates"] = len(p.receipts()[-1].get("attempt_candidates") or [])
    return outcome


@defect("F-06", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "de_rows": 10, "truth_rows": 60, "control_status": CONFORMS, "control_check": "passed",
         "messages": ["Validation `de-rowcount` (plan row 4, required; declared researcher-approved, not verified) ",
                      "no matched run of `python3 {}` under this approval instance".format(ROWS_RUNNER),
                      "not established, so the plan's acceptance expectation is not counted as met."]})
def f06(p):
    """A required check the plan binds but nobody ran is a gap, not a pass, even though the artifact keeps 10 of 60 rows.
    (Failed: V-02c; the Validation cell's prose alone is never consulted.) Control: the same plan with the check run."""
    outcome = covered_rowcount(p, 10, run_check=False)
    control = aside(lambda q: covered_rowcount(q, None))
    outcome["control_status"] = control["status"]
    outcome["control_check"] = "passed" if "- `de-rowcount` (plan row 4, required; declared researcher-approved, " \
                                           "not verified): passed" in control["text"] else None
    return outcome


def backdate_gate_errors(p, seconds=3600):
    """Move every logged gate error `seconds` into the past: verify's window opens at the whole second of the approval,
    so an error injected moments before it would still count."""
    path = p.path(".mycelium-extra", "gate-errors.jsonl")
    rows = p.read_jsonl("gate-errors.jsonl")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("".join(json.dumps(dict(row, ts=row["ts"] - seconds)) + "\n" for row in rows))


@defect("F-07", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "control_status": CONFORMS,
         "messages": ["Gate error at ", "(event `tool`, decision allow, session e2e-session-1); observation is incomplete there",
                      "the gate did not check or record what it saw, so a run in that period may be missing from the receipts."]})
def f07(p):
    """A gate failure inside the plan's window (the gate fails open and logs it) keeps verify from a clean result.
    Control: the same failure before the approval is outside the window and changes nothing."""
    def chain(q, crash_first):
        if crash_first:
            q.gate_crash()
            backdate_gate_errors(q)
        digest = q.approve(harness.plan_text())[0]
        if not crash_first:
            q.gate_crash()
        results = [q.run_step(script) for script in harness.SCRIPTS]
        q.space_outputs([(out, r.receipts[0]) for out, r in zip(harness.OUTPUTS, results)])
        q.lineage()
        return report(q, digest)
    outcome = chain(p, False)
    outcome["control_status"] = aside(lambda q: chain(q, True))["status"]
    return outcome


@defect("F-08", "verify", "verify", ["tool: verify"],
        {"status": GAPS, "control_status": CONFORMS, "control_recovery": "equivalent retry",
         "messages": ["`python3 {} --model original`: failed (exit 1)".format(PAIRED),
                      "Verdict: recovered with a changed command: equivalence not established",
                      "recovered with a changed command: equivalence not established (an earlier attempt: ",
                      "changes: removed `original`, added `alternative`",
                      "The earlier failure stays in the history above"]})
def f08(p):
    """A step that failed with `--model original` and then succeeded with `--model alternative` shows both attempts and a
    gap: the success is not the approved computation's recovery. Control: retrying the same command is an equivalent retry."""
    def chain(q, retry):
        digest = q.approve(harness.plan_text())[0]
        first = q.agent_bash("python3 {} --model original".format(PAIRED))  # fails: step 1's output does not exist yet
        if first.code == 0:
            raise harness.HarnessError("02 should fail before 01 has run")
        results = [q.run_step(harness.SCRIPTS[0]), q.agent_bash("python3 {} --model {}".format(PAIRED, retry)),
                   q.run_step(harness.SCRIPTS[2])]
        q.space_outputs([(harness.out_of(s), r.receipts[0]) for s, r in zip(harness.SCRIPTS, results)])
        q.lineage()
        return report(q, digest)
    outcome = chain(p, "alternative")
    control = aside(lambda q: chain(q, "original"))
    outcome["control_status"] = control["status"]
    outcome["control_recovery"] = "equivalent retry" if "recovered: equivalent retry" in control["text"] else None
    return outcome


@defect("F-09", "gate", "approval gate", ["tool: approval exact execution"],
        {"declared_denied": False, "changed_denied": True,
         "messages": ["froze the command of row 2 (exact-execution) and this run differs: the arguments differ.",
                      "declared: python3 {} --model original".format(PAIRED)]})
def f09(p):
    """A frozen step with a declared argv refuses `--model alternative`. Control: the declared command itself is allowed."""
    block = {"version": 1, "steps": [{"row": "2", "argv": ["python3", PAIRED, "--model", "original"], "cwd": ".",
                                      "env": {}, "operational": []}]}
    text = harness.plan_text().replace(
        "| 2 | run `{}` |".format(PAIRED), "| 2 | run `python3 {} --model original` |".format(PAIRED)).replace(
        "Plan status: READY", "<!-- exact-execution {} -->\n\nPlan status: READY".format(json.dumps(block)))
    p.approve(text)
    p.run_step(harness.SCRIPTS[0])
    declared = p.agent_bash("python3 {} --model original".format(PAIRED))
    changed = p.agent_bash("python3 {} --model alternative".format(PAIRED))
    return {"declared_denied": declared.denied, "changed_denied": changed.denied, "text": changed.reason}


SPACED = "data/cohort samples.tsv"


@defect("F-10", "gate", "approval gate", ["tool: approval pins"],
        {"exact_pinned": True, "fragment_pinned": False, "control_pinned": True,
         "messages": ["Reads 3 pinned under data/: cohort samples.tsv, processed/vaccine-cohort/counts.tsv"]})
def f10(p):
    """A quoted input with a space is pinned by its exact name, not as the fragment `data/cohort`. Control: the baseline's
    unquoted input is pinned as before."""
    for rel, text in ((SPACED, "sample\nA\n"), ("data/cohort", "x\n")):  # `data/cohort` exists: the old split pinned it
        with open(p.path(rel), "w", encoding="utf-8") as handle:
            handle.write(text)
    digest, notice, _ = p.approve(harness.plan_text().replace("Inputs: ", "Inputs: `{}` ".format(SPACED)))
    pins = p.approval(digest)["pins"]
    return {"exact_pinned": SPACED in pins, "fragment_pinned": "data/cohort" in pins,
            "control_pinned": COUNTS in pins, "text": p.full_card(digest)}  # the file lists are on the full card


@defect("F-11", "data", "data-contract-check", ["tool: data-contract-check"],
        {"control_code": 0, "code": 2,
         "messages": ["BLOCK the table is malformed, so no check on it can be trusted",
                      "line 2 has more fields than the header (9 > 8), so its values cannot be assigned to columns"]})
def f11(p):
    """A row with more fields than the header blocks every check on the table (the schema and the 24-row count passed
    before). Control: the unmutated table passes the same contract."""
    control = check(p)
    p.edit(METADATA, edit_rows(lambda header, rows: rows[0].append("extra")))  # the first data row gets a ninth field
    outcome = check(p)
    outcome["control_code"] = control["code"]
    return outcome


def by_id(id):
    return [d for d in DEFECTS if d.id == id][0]

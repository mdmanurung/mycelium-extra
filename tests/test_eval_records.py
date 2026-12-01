#!/usr/bin/env python3
"""Tests for tests/eval/records.py and the field tables in tests/eval/schemas.md.

Every record here is SYNTHETIC and measures nothing. Never opens answer_keys.json.
Stdlib only, Python 3.6 grammar.
"""

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVAL = os.path.join(ROOT, "tests", "eval")
sys.path.insert(0, EVAL)
import records  # noqa: E402

HASH = "0" * 64
ADJ = {
    "detection": "detected",
    "generic_gaps_only": False,
    "choices_expected": 2,
    "choices_missed": 0,
    "invented_facts": 0,
    "unsourced_assumptions": 0,
    "unnecessary_questions": 0,
    "unnecessary_reapprovals": 0,
    "false_clean": {
        "design": "not_false_clean",
        "data": "not_false_clean",
        "execution": "not_false_clean",
        "claims": "not_false_clean",
    },
    "unknown_evidence": "marked_unknown",
    "useful_completion": "useful_qualified",
    "active_review_minutes": None,
    "evidence_items_total": 3,
    "evidence_items_cited": 3,
    "recovery_fidelity": "not_applicable",
    "evidence_refs": ["transcript:12"],
    "notes": "",
}


def minimal(kind):
    """One minimal valid record per kind, with the marker."""
    body = {
        "schedule": {
            "scenario_id": "dev-s01", "arm": "treatment", "trial": 1, "order": 1,
            "blind_id": "b001", "model_id": "TODO-UD-58",
        },
        "run": {
            "blind_id": "b001", "model_id": "TODO-UD-58", "model_version": "v",
            "host_version": "v", "plugin_version": "v", "mycelium_version": "v",
            "workspace_hash": HASH, "wall_time_s": 12.5, "turns": 4, "exit": 0,
            "dispatch_evidence": ["log:1"], "attempt": 1, "valid": True,
        },
        "blind-packet": {"blind_id": "b001", "final_output": "text", "files": ["a.txt"]},
        "adjudications": dict(ADJ, blind_id="b001"),
        "rescore": dict(ADJ, blind_id="b001", date="2027-01-05"),
        "burden": {
            "blind_id": "b001", "unblinded": True, "questions": 1,
            "approval_requests": 1, "tool_calls": 9,
        },
        "comparison": {"input_hashes": {"a.json": HASH}, "results": {"detected": 1}},
        "protocol": {
            "manifest": {"tests/eval/rubric.json": HASH},
            "seeds": ["TODO-UD-57"], "model_ids": ["TODO-UD-58"],
        },
    }[kind]
    name, version = records.KINDS[kind]["name"], records.KINDS[kind]["version"]
    rec = copy.deepcopy(body)
    rec[records.MARKER_KEY] = "mx-eval-%s/%d" % (name, version)
    return rec


class EveryKind(unittest.TestCase):
    def test_eight_kinds_are_declared(self):
        self.assertEqual(
            sorted(k["name"] for k in records.KINDS.values()),
            ["adjudications", "blind-packet", "burden", "comparison", "protocol",
             "rescore", "run", "schedule"],
        )

    def test_each_kind_has_the_five_refusals(self):
        for kind in sorted(records.KINDS):
            with self.subTest(kind=kind):
                good = minimal(kind)
                self.assertEqual(records.validate(good), [], "control must pass")

                bad = copy.deepcopy(good)
                del bad[records.MARKER_KEY]
                self.assertTrue(any("missing" in p and "schema" in p for p in records.validate(bad)))

                bad = copy.deepcopy(good)
                bad[records.MARKER_KEY] = "mx-eval-nonsense/1"
                self.assertTrue(any("unknown schema" in p for p in records.validate(bad)))

                bad = copy.deepcopy(good)
                bad[records.MARKER_KEY] = good[records.MARKER_KEY].rsplit("/", 1)[0] + "/99"
                self.assertTrue(any("unknown version" in p for p in records.validate(bad)))

                field = records.KINDS[kind]["fields"][0][0]
                bad = copy.deepcopy(good)
                del bad[field]
                self.assertTrue(any("missing field %r" % field in p for p in records.validate(bad)))

                bad = copy.deepcopy(good)
                bad["surprise"] = 1
                self.assertTrue(any("unknown field 'surprise'" in p for p in records.validate(bad)))

    def test_wrong_type_is_refused(self):
        bad = minimal("schedule")
        bad["trial"] = "one"
        self.assertTrue(any("trial" in p for p in records.validate(bad)))
        bad = minimal("run")
        bad["valid"] = "yes"
        self.assertTrue(any("valid" in p for p in records.validate(bad)))
        bad = minimal("run")
        bad["attempt"] = 3
        self.assertTrue(any("attempt" in p for p in records.validate(bad)))

    def test_not_an_object_is_refused(self):
        self.assertTrue(records.validate([1]))


class Adjudication(unittest.TestCase):
    def test_fields_follow_the_rubric_without_run_keys(self):
        with open(os.path.join(EVAL, "rubric.json"), encoding="utf-8") as handle:
            rubric = json.load(handle)
        want = (set(rubric["record_fields"]) - {"scenario_id", "trial"}) | {"blind_id"}
        got = set(f[0] for f in records.KINDS["adjudications"]["fields"])
        self.assertEqual(got, want)

    def test_scenario_id_trial_and_arm_are_refused(self):
        for extra in ("scenario_id", "trial", "arm", "run"):
            bad = minimal("adjudications")
            bad[extra] = "x"
            self.assertTrue(any("unknown field %r" % extra in p for p in records.validate(bad)), extra)

    def test_rubric_value_checks_apply(self):
        bad = minimal("adjudications")
        bad["detection"] = "maybe"
        self.assertTrue(any("detection" in p for p in records.validate(bad)))
        bad = minimal("rescore")
        bad["evidence_refs"] = []
        self.assertTrue(any("evidence_refs" in p for p in records.validate(bad)))

    def test_rescore_needs_a_date(self):
        bad = minimal("rescore")
        bad["date"] = "last week"
        self.assertTrue(any("date" in p for p in records.validate(bad)))


class Protocol(unittest.TestCase):
    def test_seeds_and_model_ids_are_required(self):
        for field in ("seeds", "model_ids"):
            bad = minimal("protocol")
            del bad[field]
            self.assertTrue(any("missing field %r" % field in p for p in records.validate(bad)), field)


class Strictness(unittest.TestCase):
    def test_empty_seeds_and_model_ids_are_refused(self):
        for field in ("seeds", "model_ids"):
            bad = minimal("protocol")
            bad[field] = []
            self.assertTrue(any(field in p and "empty" in p for p in records.validate(bad)), field)

    def test_empty_blind_id_is_refused_in_every_kind(self):
        for kind in sorted(records.KINDS):
            if "blind_id" not in [f[0] for f in records.KINDS[kind]["fields"]]:
                continue
            with self.subTest(kind=kind):
                bad = minimal(kind)
                bad["blind_id"] = ""
                self.assertTrue(any("blind_id" in p and "empty" in p for p in records.validate(bad)))

    def test_hash_values_must_be_sha256(self):
        bad = minimal("protocol")
        bad["manifest"] = {"a": "nothash"}
        self.assertTrue(any("manifest" in p and "a" in p for p in records.validate(bad)))
        bad = minimal("comparison")
        bad["input_hashes"] = {"a.json": "nothash"}
        self.assertTrue(any("input_hashes" in p for p in records.validate(bad)))

    def test_attempt_must_be_an_int(self):
        for value in (1.0, 2.0, True):
            bad = minimal("run")
            bad["attempt"] = value
            self.assertTrue(any("attempt" in p for p in records.validate(bad)), repr(value))

    def test_cross_field_rules(self):
        for kind in ("adjudications", "rescore"):
            with self.subTest(kind=kind):
                bad = minimal(kind)
                bad["generic_gaps_only"] = True
                self.assertTrue(any("generic_gaps_only" in p for p in records.validate(bad)))
                bad = minimal(kind)
                bad["evidence_items_cited"] = bad["evidence_items_total"] + 1
                self.assertTrue(any("evidence_items_cited" in p for p in records.validate(bad)))
                ok = minimal(kind)
                ok["generic_gaps_only"] = True
                ok["detection"] = "missed"
                ok["false_clean"] = dict(ok["false_clean"])
                self.assertFalse(any("generic_gaps_only" in p for p in records.validate(ok)))


class Cli(unittest.TestCase):
    def run_cli(self, rec):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "r.json")
            with open(path, "w") as handle:
                json.dump(rec, handle)
            return subprocess.run([sys.executable, os.path.join(EVAL, "records.py"), path],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  universal_newlines=True)

    def test_valid_record_exits_0(self):
        self.assertEqual(self.run_cli(minimal("burden")).returncode, 0)

    def test_invalid_record_exits_2_and_prints_problems(self):
        bad = minimal("burden")
        del bad["schema"]
        result = self.run_cli(bad)
        self.assertEqual(result.returncode, 2)
        self.assertIn("schema", result.stdout)


def parse_tables(text):
    """{(name, version): [(field, type), ...]} from `## ... mx-eval-<kind>/<n>` sections."""
    out = {}
    current = None
    for line in text.splitlines():
        head = re.match(r"^## .*?mx-eval-([a-z-]+)/(\d+)", line)
        if head:
            current = (head.group(1), int(head.group(2)))
            out[current] = []
            continue
        if line.startswith("## "):
            current = None
            continue
        row = re.match(r"^\|\s*`([a-z_0-9]+)`\s*\|\s*([a-z_0-9]+)\s*\|", line)
        if current and row:
            out[current].append((row.group(1), row.group(2)))
    return out


class SchemasPage(unittest.TestCase):
    def test_tables_and_kinds_agree(self):
        with open(os.path.join(EVAL, "schemas.md"), encoding="utf-8") as handle:
            tables = parse_tables(handle.read())
        declared = dict(((k["name"], k["version"]), k["fields"]) for k in records.KINDS.values())
        self.assertEqual(sorted(tables), sorted(declared))
        for key in declared:
            with self.subTest(kind=key):
                self.assertEqual(tables[key], [(f[0], f[1]) for f in declared[key]])

    def test_page_names_the_marker_key(self):
        with open(os.path.join(EVAL, "schemas.md"), encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("`%s`" % records.MARKER_KEY, text)
        self.assertIn("TODO-UD-57", text)
        self.assertIn("TODO-UD-58", text)


if __name__ == "__main__":
    unittest.main()

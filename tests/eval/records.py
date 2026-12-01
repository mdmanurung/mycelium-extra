#!/usr/bin/env python3
"""Check one Track R record against its declared kind (see schemas.md).

Usage: records.py FILE.json

Prints every problem and exits 2 when there is one; prints `ok` and exits 0 otherwise. Offline,
never reads answer_keys.json. A record carries a marker, `schema: "mx-eval-<kind>/<n>"`. It is
refused for a missing marker, an unknown kind, an unknown version, a missing field, an unknown
field or a wrong type. The marker key and the kind names live only in this file (MARKER_KEY and
KINDS), so changing to an integer `schema_version` is one edit here.

Stdlib only, Python 3.6 grammar.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import score  # noqa: E402  (reuses its value checks for the rubric field types)

MARKER_KEY = "schema"
MARKER_RE = re.compile(r"^mx-eval-([a-z-]+)/([0-9]+)$")
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
SHA_RE = re.compile(r"^[0-9a-f]{64}$")


def marker(name, version):
    return "mx-eval-%s/%d" % (name, version)


def F(name, kind, who, **spec):
    """A field: (name, type, who writes it, spec for the value check)."""
    spec["type"] = kind
    return (name, kind, who, spec)


with open(os.path.join(HERE, "rubric.json"), encoding="utf-8") as _handle:
    RUBRIC = json.load(_handle)

# The rubric's record fields, minus the two the schedule holds, plus the blind id.
ADJUDICATION_FIELDS = [F("blind_id", "string", "pre-filled from the packet, never typed", nonempty=True)] + [
    (name, spec["type"], "adjudicator", spec)
    for name, spec in RUBRIC["record_fields"].items()
    if name not in ("scenario_id", "trial")
]

SCRIPT = "schedule script"
HARNESS = "run harness"

KINDS = {
    "schedule": {"name": "schedule", "version": 1, "fields": [
        F("scenario_id", "string", SCRIPT),
        F("arm", "string", SCRIPT),
        F("trial", "count", SCRIPT, min=1),
        F("order", "count", SCRIPT, min=1),
        F("blind_id", "string", SCRIPT, nonempty=True),
        F("model_id", "string", SCRIPT),
    ]},
    "run": {"name": "run", "version": 1, "fields": [
        F("blind_id", "string", HARNESS, nonempty=True),
        F("model_id", "string", HARNESS),
        F("model_version", "string", HARNESS),
        F("host_version", "string", HARNESS),
        F("plugin_version", "string", HARNESS),
        F("mycelium_version", "string", HARNESS),
        F("workspace_hash", "sha256", HARNESS),
        F("wall_time_s", "number", HARNESS),
        F("turns", "count", HARNESS),
        F("exit", "int", HARNESS),
        F("dispatch_evidence", "list", HARNESS),
        F("attempt", "enum", HARNESS, values=[1, 2]),
        F("valid", "bool", HARNESS),
    ]},
    "blind-packet": {"name": "blind-packet", "version": 1, "fields": [
        F("blind_id", "string", "packet script", nonempty=True),
        F("final_output", "string", "packet script"),
        F("files", "list", "packet script"),
    ]},
    "adjudications": {"name": "adjudications", "version": 2, "fields": ADJUDICATION_FIELDS},
    "rescore": {"name": "rescore", "version": 1,
                "fields": ADJUDICATION_FIELDS + [F("date", "date", "adjudicator")]},
    "burden": {"name": "burden", "version": 1, "fields": [
        F("blind_id", "string", "reviewer, unblinded", nonempty=True),
        F("unblinded", "bool", "reviewer, unblinded"),
        F("questions", "count", "reviewer, unblinded"),
        F("approval_requests", "count", "reviewer, unblinded"),
        F("tool_calls", "count", "reviewer, unblinded"),
    ]},
    "comparison": {"name": "comparison", "version": 1, "fields": [
        F("input_hashes", "object", "scorer script only", hashes=True),
        F("results", "object", "scorer script only"),
    ]},
    "protocol": {"name": "protocol", "version": 1, "fields": [
        F("manifest", "object", "coordinator", hashes=True),
        F("seeds", "list", "coordinator", nonempty=True),
        F("model_ids", "list", "coordinator", nonempty=True),
    ]},
}


def is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_field(name, kind, spec, value, errors):
    where = "record"
    if kind == "int":
        if not score.is_int(value):
            errors.append("%s: %s must be an integer, got %r" % (where, name, value))
    elif kind == "number":
        if not is_number(value) or value < 0:
            errors.append("%s: %s must be a number >= 0, got %r" % (where, name, value))
    elif kind == "date":
        if not isinstance(value, str) or not DATE_RE.match(value):
            errors.append("%s: %s must be a YYYY-MM-DD date, got %r" % (where, name, value))
    elif kind == "sha256":
        if not isinstance(value, str) or not SHA_RE.match(value):
            errors.append("%s: %s must be a 64-character lowercase sha256, got %r" % (where, name, value))
    elif kind == "object":
        if not isinstance(value, dict):
            errors.append("%s: %s must be an object" % (where, name))
        elif spec.get("hashes"):
            for key in sorted(value):
                if not isinstance(value[key], str) or not SHA_RE.match(value[key]):
                    errors.append("%s: %s[%r] must be a 64-character lowercase sha256" % (where, name, key))
    elif kind == "list":
        if not isinstance(value, list):
            errors.append("%s: %s must be a list" % (where, name))
    elif kind == "enum" and any(not isinstance(v, str) for v in spec["values"]):
        if type(value) is not int or value not in spec["values"]:
            errors.append("%s: %s must be one of %s, got %r" % (where, name, spec["values"], value))
    else:
        score.check_value(name, spec, value, RUBRIC, errors, where)
    if spec.get("nonempty") and value in ("", []):
        errors.append("%s: %s must not be empty" % (where, name))


def validate(record):
    """Every problem in one record, as a list of strings (empty = valid)."""
    if not isinstance(record, dict):
        return ["the record must be a JSON object"]
    if MARKER_KEY not in record:
        return ["missing field %r (the kind marker)" % MARKER_KEY]
    found = MARKER_RE.match(record[MARKER_KEY]) if isinstance(record[MARKER_KEY], str) else None
    kinds = dict((k["name"], k) for k in KINDS.values())
    if not found or found.group(1) not in kinds:
        return ["unknown schema %r" % (record[MARKER_KEY],)]
    kind = kinds[found.group(1)]
    if int(found.group(2)) != kind["version"]:
        return ["unknown version %s of %s (known: %d)" % (found.group(2), kind["name"], kind["version"])]
    errors = []
    names = [f[0] for f in kind["fields"]]
    for k in sorted(set(record) - set(names) - {MARKER_KEY}):
        errors.append("unknown field %r" % k)
    for k in names:
        if k not in record:
            errors.append("missing field %r" % k)
    for name, ftype, _who, spec in kind["fields"]:
        if name in record:
            check_field(name, ftype, spec, record[name], errors)
    if kind["name"] in ("adjudications", "rescore") and not errors:
        # Cross-field rules, the same two score.py applies to /1 files.
        if record["detection"] == "detected" and record["generic_gaps_only"]:
            errors.append("detected is incompatible with generic_gaps_only (a generic gap is not detection)")
        if record["evidence_items_cited"] > record["evidence_items_total"]:
            errors.append("evidence_items_cited exceeds evidence_items_total")
    return errors


def main(argv):
    if len(argv) != 1:
        print("usage: records.py FILE.json")
        return 2
    with open(argv[0], encoding="utf-8") as handle:
        problems = validate(json.load(handle))
    for p in problems:
        print(p)
    if problems:
        return 2
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

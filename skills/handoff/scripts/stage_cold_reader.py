#!/usr/bin/env python3
"""Stage a handoff for the cold-reader test.

Purpose: copy HANDOFF.md and each file it points to into an empty folder, and list
         each pointer to a missing file in MISSING.txt, one per line.
Run:     python3 stage_cold_reader.py HANDOFF.md STAGE_DIR [--root PROJECT_DIR]
Pointers: `path:line` and `path` under Read first, Next action and Pending plan;
         the figure path after the dash in each `Results:` line.
"""

import argparse
import os
import re
import shutil

POINTER_SECTIONS = ("Next action", "Pending plan", "Read first")
TICK = re.compile(r"`([^`\s]+)`")
SKIP_RESULT = ("table fallback", "unsupported")


def pointer(token):
    token = re.sub(r":\d+(-\d+)?$", "", token.strip().lstrip("(").rstrip(").,;"))
    looks_like_path = "/" in token or re.search(r"\.\w{1,5}$", token)
    return token if looks_like_path and not token.startswith(("http", "-")) else None


def collect(text):
    found = []
    section = ""
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
        if section in POINTER_SECTIONS:
            found += [pointer(t) for t in TICK.findall(line)]
        elif line.lstrip("- ").startswith("Results:") and " — " in line:
            tail = line.split(" — ", 1)[1].strip()
            if not tail.startswith(SKIP_RESULT):
                found.append(pointer(tail.split()[0].strip("`")))
    return sorted({p for p in found if p})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("document")
    parser.add_argument("stage")
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    with open(args.document, encoding="utf-8") as handle:
        text = handle.read()
    os.makedirs(args.stage, exist_ok=True)
    shutil.copy(args.document, os.path.join(args.stage, os.path.basename(args.document)))
    missing = []
    for rel in collect(text):
        source = os.path.join(args.root, rel)
        if not os.path.isfile(source):
            missing.append(rel)
            continue
        target = os.path.join(args.stage, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy(source, target)
    if missing:
        with open(os.path.join(args.stage, "MISSING.txt"), "w", encoding="utf-8") as out:
            out.write("\n".join(missing) + "\n")


if __name__ == "__main__":
    main()

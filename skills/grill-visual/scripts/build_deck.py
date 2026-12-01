"""Build the grill-visual deck: one self-contained HTML page, one grill question per column.

Run:
  <skill-dir>/../../hooks/mxpy - --questions=<file> --skill=<skill-dir> [--root=<repo>] [--out=<file>] < <skill-dir>/scripts/build_deck.py
  python3 skills/grill-visual/scripts/build_deck.py questions.json [--root <repo>] [--out <file>]

Input: a questions JSON file (schema in skills/grill-visual/references/questions-schema.md).
Output: .mycelium-extra-artifacts/grill-<slug>.html under --root (default: the current folder), or --out.
Figures are embedded as base64. The page grants and approves nothing; it only copies answer lines.
Python 3.12+, standard library only. Exit 1 with every problem listed when the file does not validate.
"""

import argparse
import base64
import functools
import hashlib
import html
import json
import math
import os
import re
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

# Run from stdin (hooks/mxpy - < build_deck.py) there is no __file__: pass --skill=<skill-dir> instead.
SKILL_DIR = Path(__file__).resolve().parent.parent if "__file__" in globals() else None

TAGS = ("measured", "stated", "estimate", "judgement", "unknown", "na", "note")
SOURCED = ("measured", "stated", "estimate", "note")  # these need a source path (a note: the chat or plan line)
STRENGTH = ("measured", "stated", "estimate", "note", "judgement", "unknown", "na")  # strongest first
PLACEHOLDER_SRC = {"n/a", "na", "none", "tbd", "todo", "x", "-", "unknown", "see above"}
EVIDENCE_KINDS = ("paper", "repo_count", "benchmark")
SHAPES = ("change", "none", "risk", "unk")
KINDS = ("choice", "seed", "no_default")
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
        ".webp": "image/webp", ".svg": "image/svg+xml"}
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MIN_FIGURE_BYTES = 200  # a 4-byte stub is not a figure
MIN_FIGURE_PX = 50
MAX_FIGURE_BYTES = 11_000_000  # raw bytes; base64 adds a third and the Artifact page limit is 16 MB
MAX_HOURS = 1000
ARTIFACT_DIR = ".mycelium-extra-artifacts"
ID_RE = re.compile(r"[a-z][a-z0-9-]{0,40}")
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
KEY_RE = re.compile(r"[A-Za-z0-9]{1,8}")
UD_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,15}")
BAD_VERSIONS = {"latest", "n/a", "na", "unknown", "0", "0.0", "0.0.0", "x", "none", "current"}
OWN_PACKAGES = {"mycelium-extra", "mycelium"}
RECOMMEND_WORDS = re.compile(r"\b(recommend\w*|best)\b", re.I)
NEGATED_RECOMMEND = re.compile(r"\b(no|not|neither|nor|without)\b[^.]{0,40}?\brecommend\w*", re.I)  # "No option is recommended"
SEED_WORDS = re.compile(r"\b(seeds?|random[_ ]state|set\.seed)\b", re.I)
GRANT_WORDS = re.compile(r"\b(approv\w*|granted|grants)\b", re.I)

CHIP = {"measured": "measured", "stated": "stated", "estimate": "estimate", "judgement": "judgement",
        "unknown": "unknown", "na": "n/a", "note": "user note"}
STATE_WORD = {"change": "changes", "none": "no change", "risk": "could go wrong", "unk": "unknown"}
EV_LEGEND = [("measured", "number in a saved file"), ("stated", "a repo file says it"),
             ("estimate", "arithmetic on repo text"), ("judgement", "reasoned here"),
             ("unknown", "nothing found"), ("na", "no number applies")]


class DeckError(Exception):
    """Raised with every validation problem, one per line."""


# ---------------------------------------------------------------- text helpers
def a(text):
    """Escape for an attribute value."""
    return html.escape(str(text).replace("`", ""), quote=True)


def t(text):
    """Escape text; `x` becomes <code>x</code>."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(str(text), quote=False))


def chip(tag):
    return f'<span class="chip ev-{tag}">{CHIP[tag]}</span>'


def shape(kind, label=True):
    aria = f'role="img" aria-label="{STATE_WORD[kind]}"' if label else 'aria-hidden="true"'
    return f'<svg class="shape s-{kind}" {aria}><use href="#sh-{kind}"/></svg>'


def src(text):
    return f'<span class="src">{t(text)}</span>' if text else ""


def badge(kind, text):
    return f'<span class="bdg bdg-{kind}">{t(text)}</span>'


def ob(key):
    return f'<span class="ob">{a(key)}</span>'


# ---------------------------------------------------------------- validation
def need(errors, where, obj, key, kind=str):
    """Require obj[key] to be a non-empty value of the given type."""
    value = obj.get(key) if isinstance(obj, dict) else None
    ok = isinstance(value, kind) and not isinstance(value, bool) and (value.strip() if isinstance(value, str) else value)
    if not ok:
        errors.append(f"{where}.{key}: required, a non-empty {kind.__name__}")
        return None
    return value


def text_list(errors, where, obj, key, required=False):
    """An optional (or required) list of non-empty strings."""
    value = obj.get(key) if isinstance(obj, dict) else None
    if value is None and not required:
        return []
    if not isinstance(value, list) or (required and not value) or not all(isinstance(x, str) and x.strip() for x in value):
        errors.append(f"{where}.{key}: must be a {'non-empty ' if required else ''}list of non-empty strings")
        return []
    return value


def check_src(errors, where, tag, src):
    """A sourced line needs a real-looking source; a measured line needs a file name in it."""
    src = src.strip() if isinstance(src, str) else ""
    if tag in SOURCED:
        if len(src) < 4 or src.lower() in PLACEHOLDER_SRC:
            errors.append(f"{where}.src: a {tag} line needs a source path (file:line, finding id or saved result), not {src!r}")
        elif tag == "measured" and not re.search(r"\w\.\w", src):
            errors.append(f"{where}.src: a measured line must name the saved file that holds the number (got {src!r})")


def check_item(errors, where, item):
    """One evidence line: it needs a tag, and a source unless the tag is judgement, unknown or na."""
    if not isinstance(item, dict):
        errors.append(f"{where}: must be an object with tag, text and src")
        return None
    tag = item.get("tag")
    if tag not in TAGS:
        errors.append(f"{where}.tag: evidence tag must be one of {', '.join(TAGS)} (got {tag!r})")
    need(errors, where, item, "text")
    check_src(errors, where, tag, item.get("src"))
    return tag


def check_evidence_ref(errors, where, ref):
    """A named paper, repo count or benchmark: {kind, ref, src}."""
    if not isinstance(ref, dict) or ref.get("kind") not in EVIDENCE_KINDS:
        errors.append(f"{where}.kind: one of {', '.join(EVIDENCE_KINDS)}")
        return
    for field in ("ref", "src"):
        need(errors, where, ref, field)


def check_option(errors, where, q, opt, keys):
    if not isinstance(opt, dict):
        errors.append(f"{where}: must be an object")
        return
    key = need(errors, where, opt, "key")
    if key is not None and not KEY_RE.fullmatch(key):
        errors.append(f"{where}.key: 1 to 8 letters or digits, because the copied line is '<ud>: option <key>'")
        key = None
    if key is not None and key in keys:
        errors.append(f"{where}.key: duplicate option key {key!r} in question {q.get('id')!r}")
    keys.append(key)
    for field in ("name", "gist", "full"):
        need(errors, where, opt, field)
    for field in ("hours", "hours_if_only_documented"):
        if field in opt:
            v = opt[field]
            if not (isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and 0 <= v <= MAX_HOURS):
                errors.append(f"{where}.{field}: must be a number of hours from 0 to {MAX_HOURS}")
    if "hours" in opt or "hours_if_only_documented" in opt:
        need(errors, where, opt, "hours_src")
    undo = opt.get("undo")
    if not isinstance(undo, dict):
        errors.append(f"{where}.undo: needs text and an evidence tag")
    else:
        check_item(errors, f"{where}.undo", undo)
    basis = opt.get("basis")
    if not isinstance(basis, list) or not basis:
        errors.append(f"{where}.basis: at least one evidence line is required")
    else:
        for n, item in enumerate(basis):
            check_item(errors, f"{where}.basis[{n}]", item)
    default = opt.get("package_default")
    if default is not None:
        if not isinstance(default, dict) or not all(isinstance(default.get(k), str) and default[k].strip() for k in ("package", "version", "value", "src")):
            errors.append(f"{where}.package_default: needs package, version, value and src (where the default was read)")
        else:
            if default["version"].strip().lower() in BAD_VERSIONS:
                errors.append(f"{where}.package_default.version: a real version, not {default['version']!r}")
            if default["package"].strip().lower().replace("_", "-") in OWN_PACKAGES:
                errors.append(f"{where}.package_default.package: this repo's own behaviour is not a package default")
    if "recommended" in opt and not isinstance(opt["recommended"], bool):
        errors.append(f"{where}.recommended: must be true or false")
    if "recommendation_evidence" in opt:
        check_evidence_ref(errors, f"{where}.recommendation_evidence", opt["recommendation_evidence"])
        if isinstance(opt["recommendation_evidence"], dict):
            need(errors, f"{where}.recommendation_evidence", opt["recommendation_evidence"], "default_fails")
    if "alternative_evidence" in opt:
        check_evidence_ref(errors, f"{where}.alternative_evidence", opt["alternative_evidence"])


def recommends(text):
    return bool(RECOMMEND_WORDS.search(NEGATED_RECOMMEND.sub("", str(text or ""))))


def check_recommendations(errors, w, q, options):
    """The impactful-choices rule: Recommended is the package default; alternatives need named evidence."""
    opts = [o for o in options if isinstance(o, dict)]
    kind = q.get("kind")
    defaults = [o for o in opts if o.get("package_default") is not None]
    recs = [o for o in opts if o.get("recommended") is True]
    if len(recs) > 1:
        errors.append(f"{w}.options: at most one option is recommended")
    if len(defaults) > 1:
        errors.append(f"{w}.options: at most one option holds the package default")
    if kind in ("seed", "no_default"):
        if recs or defaults:
            errors.append(f"{w}: a {kind} question gets no recommended option and no package default")
        for o in opts:
            for field in ("name", "gist", "full"):
                if recommends(o.get(field)):
                    errors.append(f"{w}.options: option {o.get('key')!r} {field} recommends in a {kind} question; leave the preference out")
        trade_text = q["trade"].get("text") if isinstance(q.get("trade"), dict) else ""
        if recommends(q.get("keyline")) or recommends(trade_text):
            errors.append(f"{w}: keyline or trade text recommends in a {kind} question; leave the preference out")
        return
    if kind == "choice":
        names = " ".join(str(x) for x in [q.get("question"), q.get("short")] + [o.get("name") for o in opts])
        if SEED_WORDS.search(names):
            errors.append(f"{w}.kind: this reads as a seed question; set kind to 'seed' (a seed gets no recommendation)")
        for o in recs:
            if o.get("package_default") is not None:
                continue
            if not defaults:
                errors.append(f"{w}.options: option {o.get('key')!r} is recommended but no option holds a package default; "
                              "leave it unrecommended (CLAUDE.md: Recommended is the package default)")
            elif not isinstance(o.get("recommendation_evidence"), dict):
                errors.append(f"{w}.options: option {o.get('key')!r} is recommended but is not the package default; "
                              "overriding a default needs recommendation_evidence {kind, ref, src, default_fails}")
        if defaults:
            for o in opts:
                if o.get("package_default") is None and not isinstance(o.get("alternative_evidence"), dict):
                    errors.append(f"{w}.options: option {o.get('key')!r} is an alternative to a package default and needs "
                                  "alternative_evidence {kind, ref, src}; without it show the default alone")


def check_row_cell(errors, where, cell):
    """Return the set of item tags in the cell."""
    if not isinstance(cell, dict):
        errors.append(f"{where}: must be an object")
        return set()
    if cell.get("shape") not in SHAPES:
        errors.append(f"{where}.shape: must be one of {', '.join(SHAPES)}")
    need(errors, where, cell, "head")
    tags = set()
    items = cell.get("items")
    if not isinstance(items, list) or not items:
        errors.append(f"{where}.items: at least one consequence line with a tag and source is required")
    else:
        for n, item in enumerate(items):
            tag = check_item(errors, f"{where}.items[{n}]", item)
            if tag in TAGS:
                tags.add(tag)
    ctag = cell.get("tag")
    if ctag not in TAGS:
        errors.append(f"{where}.tag: evidence tag must be one of {', '.join(TAGS)} (got {ctag!r})")
    elif tags:
        strongest = next(x for x in STRENGTH if x in tags)
        if STRENGTH.index(ctag) < STRENGTH.index(strongest):
            errors.append(f"{where}.tag: the cell chip says {ctag!r} but its strongest line is only {strongest!r}")
    for n, go in enumerate(cell.get("go") or []):
        if not isinstance(go, dict) or go.get("to") not in ("consequences", "evidence", "answer") or not isinstance(go.get("text"), str) or not go["text"].strip():
            errors.append(f"{where}.go[{n}]: needs text and to = consequences, evidence or answer")
    return tags


def figure_file(root, path):
    """Resolve a figure path; return (full, problem). It must sit under root and not in the artifact folder."""
    try:
        full = (root / path).resolve()
        rel = full.relative_to(root)
    except (ValueError, OSError):
        return None, f"figure path must stay under the repository root ({root}): {path}"
    if ARTIFACT_DIR in rel.parts:
        return None, f"a page drawn for the deck is not a saved analysis figure: {path}"
    return full, None


@functools.lru_cache(maxsize=64)
def _read(path, mtime, size):
    return Path(path).read_bytes()


def read_figure(full):
    st = full.stat()
    return _read(str(full), st.st_mtime_ns, st.st_size)


def image_size(data, suffix):
    """Return (width, height) from the file header, or None when the bytes are not that image type."""
    try:
        if suffix == ".png":
            if data.startswith(PNG_MAGIC) and data[12:16] == b"IHDR":
                return struct.unpack(">II", data[16:24])
        elif suffix == ".gif":
            if data[:6] in (b"GIF87a", b"GIF89a"):
                return struct.unpack("<HH", data[6:10])
        elif suffix in (".jpg", ".jpeg"):
            if data[:3] == b"\xff\xd8\xff":
                i = 2
                while i + 9 < len(data):
                    if data[i] != 0xFF:
                        i += 1
                        continue
                    marker = data[i + 1]
                    if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
                        i += 2 if marker != 0xFF else 1
                        continue
                    if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
                        h, w = struct.unpack(">HH", data[i + 5:i + 9])
                        return w, h
                    i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
        elif suffix == ".webp":
            if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
                chunk = data[12:16]
                if chunk == b"VP8X":
                    return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
                if chunk == b"VP8L":
                    bits = int.from_bytes(data[21:25], "little")
                    return 1 + (bits & 0x3FFF), 1 + ((bits >> 14) & 0x3FFF)
                if chunk == b"VP8 ":
                    return struct.unpack("<HH", data[26:30])[0] & 0x3FFF, struct.unpack("<HH", data[26:30])[1] & 0x3FFF
    except (struct.error, IndexError):
        return None
    return None


def figure_problem(data, suffix):
    """Return why these bytes are not a real figure, or None."""
    if len(data) < MIN_FIGURE_BYTES:
        return "file is a stub, so it was never opened"
    if suffix == ".svg":
        if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
            return "an SVG with a DOCTYPE or ENTITY is refused"
        try:
            root = ET.fromstring(data)
        except ET.ParseError:
            return "not parseable SVG"
        if not root.tag.endswith("}svg") and root.tag != "svg" or len(root) == 0:
            return "SVG has no drawn content"
        return None
    size = image_size(data, suffix)
    if size is None:
        return f"bytes are not a real {suffix[1:].upper()} image"
    if min(size) < MIN_FIGURE_PX:
        return f"image is {size[0]}x{size[1]} px, under {MIN_FIGURE_PX} px, so it is not a figure"
    return None


def check_evidence(errors, where, ev, root):
    if not isinstance(ev, dict):
        errors.append(f"{where}: required, an object with kind = figures or none")
        return
    kind = ev.get("kind")
    if kind == "figures":
        figs = ev.get("figures")
        if not isinstance(figs, list) or not figs:
            errors.append(f"{where}.figures: at least one figure; with no saved figure use kind = none")
            return
        total, biggest = 0, ("", 0)
        for n, fig in enumerate(figs):
            w = f"{where}.figures[{n}]"
            path = need(errors, w, fig, "path")
            for field in ("take", "alt", "caption", "data_src"):
                need(errors, w, fig, field)
            seen = need(errors, w, fig, "inspected")
            if seen and len(seen.split()) < 5:
                errors.append(f"{w}.inspected: say what you saw in the figure, in a sentence of at least five words")
            if path:
                full, problem = figure_file(root, path)
                if problem:
                    errors.append(f"{w}.path: {problem}")
                elif not full.is_file():
                    errors.append(f"{w}.path: figure does not exist: {path}")
                elif full.suffix.lower() not in MIME:
                    errors.append(f"{w}.path: not an image type ({', '.join(MIME)}): {path}")
                else:
                    try:
                        data = read_figure(full)
                    except OSError as err:
                        errors.append(f"{w}.path: cannot read {path}: {err}")
                        continue
                    bad = figure_problem(data, full.suffix.lower())
                    if bad:
                        errors.append(f"{w}.path: {bad}: {path}")
                    total += len(data)
                    if len(data) > biggest[1]:
                        biggest = (path, len(data))
        if total > MAX_FIGURE_BYTES:
            errors.append(f"{where}.figures: {total / 1e6:.1f} MB of figures; the page limit is 16 MB with base64 growth, "
                          f"so keep a deck under {MAX_FIGURE_BYTES / 1e6:.0f} MB. Largest: {biggest[0]} ({biggest[1] / 1e6:.1f} MB)")
        caveats = ev.get("caveats")
        if caveats is not None and not isinstance(caveats, list):
            errors.append(f"{where}.caveats: must be a list of objects")
            caveats = []
        for n, cav in enumerate(caveats or []):
            w = f"{where}.caveats[{n}]"
            if not isinstance(cav, dict):
                errors.append(f"{w}: must be an object with lead, text, tag and src")
                continue
            for field in ("lead", "text"):
                need(errors, w, cav, field)
            check_item(errors, w, {"tag": cav.get("tag"), "text": cav.get("text"), "src": cav.get("src")})
            if "detail" in cav and not (isinstance(cav["detail"], str) and cav["detail"].strip()):
                errors.append(f"{w}.detail: must be a non-empty string")
    elif kind == "none":
        for field in ("finding", "lead", "fallback", "fallback_src", "searched"):
            need(errors, where, ev, field)
        if isinstance(ev.get("fallback"), str) and not ev["fallback"].strip().lower().startswith("table fallback:"):
            errors.append(f"{where}.fallback: must start with 'table fallback:' and give the reason")
        cols = ev.get("columns")
        if not isinstance(cols, list) or len(cols) != 3 or not all(isinstance(c, str) and c.strip() for c in cols):
            errors.append(f"{where}.columns: exactly three column names")
        rows = ev.get("rows")
        if not isinstance(rows, list) or not rows:
            errors.append(f"{where}.rows: at least one probe or table row")
        else:
            for n, row in enumerate(rows):
                w = f"{where}.rows[{n}]"
                for field in ("name", "what", "raw", "verdict", "src"):
                    need(errors, w, row, field)
                if not isinstance(row, dict) or row.get("shape") not in SHAPES:
                    errors.append(f"{w}.shape: must be one of {', '.join(SHAPES)}")
    else:
        errors.append(f"{where}.kind: must be 'figures' or 'none' (got {kind!r})")


def check_recorded(errors, w, rec, keys):
    if not isinstance(rec, dict) or rec.get("key") not in keys:
        errors.append(f"{w}.recorded.key: must name one of the option keys {keys}")
        return
    src = need(errors, f"{w}.recorded", rec, "src")
    if src and not re.search(r":\d+", src):
        errors.append(f"{w}.recorded.src: name the plan file and line that holds the answer, such as PLAN.md:193")
    if "date" in rec and not (isinstance(rec["date"], str) and rec["date"].strip()):
        errors.append(f"{w}.recorded.date: must be a non-empty string")


def validate(deck, root):
    """Return a list of problems; an empty list means the deck can be built."""
    root = Path(root).resolve()
    errors = []
    if not isinstance(deck, dict):
        return ["the file must hold one JSON object"]
    slug = need(errors, "deck", deck, "slug")
    if slug and not SLUG_RE.fullmatch(slug):
        errors.append("deck.slug: lowercase letters, digits and '-' only")
    if "title" in deck and not (isinstance(deck["title"], str) and 1 <= len(deck["title"].split()) <= 4):
        errors.append("deck.title: two to four words")
    if "lead" in deck and not (isinstance(deck["lead"], str) and deck["lead"].strip()):
        errors.append("deck.lead: must be a non-empty string")
    for field in ("title", "lead"):
        if isinstance(deck.get(field), str) and GRANT_WORDS.search(deck[field]):
            errors.append(f"deck.{field}: must not say approve, approved or granted; the page approves nothing")
    questions = deck.get("questions")
    if not isinstance(questions, list) or not questions:
        errors.append("deck.questions: at least one question is required")
        return errors
    ids, uds = [], []
    for i, q in enumerate(questions):
        w = f"questions[{i}]"
        if not isinstance(q, dict):
            errors.append(f"{w}: must be an object")
            continue
        qid = need(errors, w, q, "id")
        if qid and not ID_RE.fullmatch(qid):
            errors.append(f"{w}.id: lowercase letters, digits and '-', starting with a letter")
        if qid:
            if qid in ids:
                errors.append(f"{w}.id: duplicate question id {qid!r}")
            ids.append(qid)
        ud = need(errors, w, q, "ud")
        if ud and not UD_RE.fullmatch(ud):
            errors.append(f"{w}.ud: 1 to 16 letters, digits or '-' (no ':' or space), because the answer line is '<ud>: option <key>'")
        elif ud and ud.lower().startswith("approv"):
            errors.append(f"{w}.ud: must not start with 'approve'")
        if ud:
            if ud in uds:
                errors.append(f"{w}.ud: duplicate decision label {ud!r}")
            uds.append(ud)
        for field in ("short", "question"):
            need(errors, w, q, field)
        text_list(errors, w, q, "why", required=True)
        text_list(errors, w, q, "details")
        text_list(errors, w, q, "notes")
        for field in ("gloss", "keyline", "matrix_note"):
            if field in q and not (isinstance(q[field], str) and q[field].strip()):
                errors.append(f"{w}.{field}: must be a non-empty string")
        if q.get("kind") not in KINDS:
            errors.append(f"{w}.kind: required, one of {', '.join(KINDS)}")
        trade = q.get("trade")
        if isinstance(trade, dict):
            check_item(errors, f"{w}.trade", trade)
        else:
            errors.append(f"{w}.trade: required, an object with text, tag and src")
        keys = []
        options = q.get("options")
        if not isinstance(options, list) or len(options) < 2:
            errors.append(f"{w}.options: at least two options")
            options = []
        for n, opt in enumerate(options):
            check_option(errors, f"{w}.options[{n}]", q, opt, keys)
        check_recommendations(errors, w, q, options)
        rec = q.get("recorded")
        if rec is not None:
            check_recorded(errors, w, rec, keys)
        rows = q.get("rows")
        if not isinstance(rows, list) or len(rows) < 2:
            errors.append(f"{w}.rows: at least two consequence rows (for example the effect on the headline result, and the effort to undo)")
            rows = []
        option_tags = [set() for _ in options]
        for r, row in enumerate(rows):
            cells = row.get("cells") if isinstance(row, dict) else None
            need(errors, f"{w}.rows[{r}]", row, "label")
            if not isinstance(cells, list) or len(cells) != len(options):
                errors.append(f"{w}.rows[{r}].cells: one cell per option ({len(options)}), in option order")
                continue
            for c, cell in enumerate(cells):
                option_tags[c] |= check_row_cell(errors, f"{w}.rows[{r}].cells[{c}]", cell)
        for c, tags in enumerate(option_tags):
            if rows and tags == {"na"}:
                errors.append(f"{w}.options[{c}]: every consequence line is 'na', so the matrix says nothing about this option")
        check_evidence(errors, f"{w}.evidence", q.get("evidence"), root)
        unknowns = q.get("unknowns")
        if not isinstance(unknowns, list):
            errors.append(f"{w}.unknowns: required, a list (empty only when nothing is unknown)")
            unknowns = []
        if not unknowns and _has_unknown_line(q):
            errors.append(f"{w}.unknowns: an evidence line is tagged 'unknown', so list what is unknown and what would settle it")
        for n, unk in enumerate(unknowns):
            uw = f"{w}.unknowns[{n}]"
            if not isinstance(unk, dict):
                errors.append(f"{uw}: must be an object with text, fix and affects")
                continue
            need(errors, uw, unk, "text")
            fix = need(errors, uw, unk, "fix")
            if fix and len(fix.split()) < 3:
                errors.append(f"{uw}.fix: say what would settle it (a file, a command or a person), in at least three words")
            aff = unk.get("affects")
            if not isinstance(aff, list) or not aff or not all(isinstance(x, str) for x in aff) or not set(aff) <= set(k for k in keys if k):
                errors.append(f"{uw}.affects: a non-empty list of option keys from {keys}")
            if "only_user" in unk and not isinstance(unk["only_user"], bool):
                errors.append(f"{uw}.only_user: must be true or false")
    return errors


def _has_unknown_line(q):
    """True when any evidence line of the question is tagged unknown."""
    found = []

    def walk(o):
        if isinstance(o, dict):
            if o.get("tag") == "unknown" and "text" in o:
                found.append(1)
            for k, v in o.items():
                if k != "unknowns":
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(q)
    return bool(found)


# ---------------------------------------------------------------- question slide
def slide(sid, col, nav, step, qa, body, extra=""):
    hidden = "" if sid == "title" else " hidden"
    return (f'<section class="slide" role="group" data-id="{a(sid)}" data-col="{col}" data-nav="{a(nav)}" '
            f'data-step="{a(step)}" data-qa="{a(qa)}" aria-roledescription="slide" aria-label="{a(qa)}: {a(step)}"{hidden}>\n'
            f'<div class="scroll" tabindex="0" role="region" aria-label="{a(step)}, scrollable"><div class="wrap">\n{body}\n</div></div>{extra}\n</section>')


def option_badges(o, q):
    out = []
    rec = q.get("recorded")
    if rec and rec["key"] == o["key"]:
        out.append(("rec", "recorded"))
    d = o.get("package_default")
    if d:
        out.append(("def", f'default: {d["package"]} {d["version"]} = {d["value"]}'))
    if o.get("recommended"):
        out.append(("rc", "recommended"))
    if o.get("candidate"):
        out.append(("cand", "candidate, not in plan"))
    return out


def tile(q, o, scale):
    rec = bool(q.get("recorded")) and q["recorded"]["key"] == o["key"]
    badges = "".join(badge(k, x) for k, x in option_badges(o, q))
    hours = o.get("hours")
    if hours is None:
        eff = '<p class="eff-none"><span class="gl">Effort</span> not estimated</p>'
    else:
        label = f"{hours} hours on a 0 to {scale} hour scale"
        mark = tick = ""
        if o.get("hours_if_only_documented"):
            h2 = o["hours_if_only_documented"]
            mark = f'<b style="left:{round(100 * h2 / scale, 1)}%"></b>'
            tick = f'<span class="tickn muted">Black tick: {h2} h if only documented.</span>'
            label = f"{hours} hours, or {h2} hours if only documented, on a 0 to {scale} hour scale"
        bar = f'<div class="bar" role="img" aria-label="{a(label)}"><i style="width:{round(100 * hours / scale, 1)}%"></i>{mark}</div>'
        eff = (f'<div class="eff"><span class="gl">Effort</span><div class="barwrap">{bar}</div><span class="gv">{hours} h</span>'
               f'<span class="axis"><span>0</span><span>{scale} h</span></span>{tick}'
               f'<span class="tickn muted">Source: {t(o["hours_src"])}</span></div>')
    basis = "".join(f'<p>{chip(b["tag"])} {t(b["text"])}{src(b.get("src"))}</p>' for b in o["basis"])
    why = ""
    if o.get("recommended") and not o.get("package_default"):
        ev = o["recommendation_evidence"]
        why = f'<p><b>Why recommended:</b> the package default fails on this data: {t(ev["default_fails"])} ({t(ev["kind"])}: {t(ev["ref"])}, <code>{t(ev["src"])}</code>)</p>'
    return f'''<li class="tile{" is-rec" if rec else ""}">
  <header>{ob(o["key"])}<div><h2>{t(o["name"])}</h2><p class="gist">{t(o["gist"])}</p><div class="bdgs">{badges}</div></div></header>
  {eff}
  <details><summary>Wording, undo and basis</summary><div><p>{t(o["full"])}</p>{why}<p><b>Undo:</b> {t(o["undo"]["text"])} {chip(o["undo"]["tag"])}</p>{basis}</div></details>
</li>'''


def status_row(q):
    qid = q["id"]
    rec = q.get("recorded")
    if rec:
        o = next(x for x in q["options"] if x["key"] == rec["key"])
        when = f' {t(rec["date"])}' if rec.get("date") else ""
        return (f'<div class="status-row"><span class="status">Recorded{when}: <strong>option {a(o["key"])}, {t(o["name"])}</strong></span>\n'
                f'<button type="button" class="btn" data-confirm="{qid}" aria-pressed="false">Keep option {a(o["key"])}</button>\n'
                f'<a class="btn alt" href="#{qid}-answer">Change&hellip;</a><span class="qpick" id="qpick-{qid}" role="status"></span></div>')
    r = next((x for x in q["options"] if x.get("recommended")), None)
    word = f"Open. Recommended: option {a(r['key'])}, {t(r['name'])}." if r else "Open. No option is recommended."
    return (f'<div class="status-row"><span class="status">{word}</span>\n'
            f'<a class="btn" href="#{qid}-answer">Pick an answer</a><span class="qpick" id="qpick-{qid}" role="status"></span></div>')


def question_slide(i, nq, q, scale):
    why = " ".join(f"<span>{t(w)}</span>" for w in q["why"])
    drawer = "".join(f"<p>{t(d)}</p>" for d in q.get("details") or [])
    rec = q.get("recorded")
    if rec and rec.get("src"):
        drawer += f'<p>Recorded answer: <code>{t(rec["src"])}</code>.</p>'
    drawer += f'<p>Trade-off source: <code>{t(q["trade"]["src"])}</code>.</p>' if q["trade"].get("src") else ""
    for o in q["options"]:
        ev = o.get("alternative_evidence")
        if ev:
            drawer += f'<p>Option {t(o["key"])} as an alternative to the default: {t(ev["kind"])}, {t(ev["ref"])} (<code>{t(ev["src"])}</code>).</p>'
    gloss = f'<p class="gloss">{t(q["gloss"])}</p>' if q.get("gloss") else ""
    keyline = f'<p class="keyline">{t(q["keyline"])}</p>' if q.get("keyline") else ""
    body = f'''<h1 tabindex="-1">{t(q["question"])}</h1>
<p class="why">{why}</p>
{gloss}
<div class="trade"><b>Trade-off</b><p>{t(q["trade"]["text"])} {chip(q["trade"]["tag"])}</p></div>
{status_row(q)}
{keyline}
<ul class="tiles n{len(q["options"])}">{"".join(tile(q, o, scale) for o in q["options"])}</ul>
<details class="more"><summary>Wording and basis</summary><div>{drawer}</div></details>'''
    return slide(q["id"], i + 1, f"Question {i + 1}", "Question", qa_label(i, nq, q), body)


def qa_label(i, nq, q):
    return f"Question {i + 1} of {nq} \u00b7 {q['ud']}"


# ---------------------------------------------------------------- consequences slide
def cell(q, o, c):
    items = "".join(f'<p>{chip(x["tag"])} {t(x["text"])}{src(x.get("src"))}</p>' for x in c["items"])
    if c.get("go"):
        items += '<p class="golinks">' + " ".join(f'<a class="btn alt sm" href="#{q["id"]}-{g["to"]}">{t(g["text"])}</a>' for g in c["go"]) + "</p>"
    sub = f'<span class="csub">{t(c["sub"])}</span>' if c.get("sub") else ""
    word = STATE_WORD[c["shape"]]
    return f'''<td role="cell" data-label="Option {a(o["key"])}: {a(o["name"])}"><div class="cellbox st-{c["shape"]}">
<button type="button" class="cellbtn" aria-expanded="false" aria-label="Option {a(o["key"])}, {word}: {a(c["head"])}. Open the detail."><span class="ob" aria-hidden="true">{a(o["key"])}</span>{shape(c["shape"], False)}<span class="cs"><span class="ct">{t(c["head"])}</span>{sub}<span class="cchip">{chip(c["tag"])}</span></span></button>
<div class="cell-full" hidden><h2>Option {a(o["key"])}: {t(o["name"])}</h2>{items}</div></div></td>'''


def consequences_slide(i, nq, q):
    opts = q["options"]
    heads = "".join(f'<th role="columnheader" scope="col">{ob(o["key"])}<span class="n">{t(o["name"])}</span></th>' for o in opts)
    rows = ""
    for row in q["rows"]:
        rows += (f'<tr role="row"><th role="rowheader" scope="row">{t(row["label"])}</th>'
                 + "".join(cell(q, o, c) for o, c in zip(opts, row["cells"])) + "</tr>")
    legend = "".join(f"<span>{shape(k, False)}{STATE_WORD[k]}</span>" for k in SHAPES)
    ev = "".join(f"<span>{chip(k)} {d}</span>" for k, d in EV_LEGEND)
    mx = f'<p class="mxnote">{t(q["matrix_note"])}</p>' if q.get("matrix_note") else ""
    nf = '<p class="small muted">No saved figure. See the table fallback on the Evidence slide.</p>' if q["evidence"]["kind"] == "none" else ""
    body = f'''<h1 tabindex="-1">What each option leads to</h1>
<div class="subrow"><p class="sub-h">Tap a cell to read the sentence and source.</p><div class="legend" role="group" aria-label="Shape key">{legend}</div></div>
{mx}{nf}
<table class="mx" role="table" aria-label="Consequences of each option"><thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Question</th>{heads}</tr></thead><tbody role="rowgroup">{rows}</tbody></table>
<details class="more"><summary>Evidence tags</summary><div class="legend">{ev}</div></details>'''
    sheet = ('<div class="sheet" role="dialog" aria-label="Cell detail" hidden><div class="sheet-head"><span class="sheet-t">Detail</span>'
             '<button type="button" class="btn alt sm sheet-close">Close</button></div><div class="sheet-body"></div></div>')
    return slide(f"{q['id']}-consequences", i + 1, "Consequences", "Consequences", qa_label(i, nq, q), body, sheet)


# ---------------------------------------------------------------- evidence slides
def embed(path, root):
    full, _ = figure_file(root, path)
    data = base64.b64encode(read_figure(full)).decode()
    return f"data:{MIME[full.suffix.lower()]};base64,{data}"


def fingerprint(path, root):
    """Short sha256 and size of the embedded file, so the page names exactly what it shows."""
    full, _ = figure_file(root, path)
    raw = read_figure(full)
    return f"sha256 {hashlib.sha256(raw).hexdigest()[:16]}, {len(raw)} bytes"


def fig_block(f, n, ev, root):
    img = (f'<button type="button" class="zoombtn" aria-label="Open figure {n} full size"><img alt="{a(f["alt"])}" src="{embed(f["path"], root)}">'
           '<span class="zoomhint">Tap to enlarge</span></button>')
    keyline = f'<p class="small muted">{t(ev["keyline"])}</p>' if ev.get("keyline") else ""
    return f'''<figure>
    <div class="plot">{img}</div>
    {keyline}
    <details class="cap"><summary>Caption, file and inspection</summary><div><p><strong>Figure {n}.</strong> {t(f["caption"])}</p><p class="muted">File: <code>{t(f["path"])}</code> ({fingerprint(f["path"], root)})</p><p class="muted">Data: <code>{t(f["data_src"])}</code></p><p class="muted">{t(f["inspected"])}</p></div></details>
  </figure>'''


def flag_line(f):
    return f'<p class="flag">{shape("risk", False)}<span>{t(f["flag"])}</span></p>' if f.get("flag") else ""


def figure_slides(i, nq, q, root):
    """One evidence slide per figure, all in the question's column. The caveats sit on the first."""
    ev = q["evidence"]
    figs = ev["figures"]
    nf = len(figs)
    slides = []
    for n, f in enumerate(figs, 1):
        aside = matters = gloss = ""
        if n == 1:
            cavs = ""
            for k, c in enumerate(ev.get("caveats") or [], 1):
                det = f'<details><summary>Detail</summary><p>{chip("stated")} {t(c["detail"])}</p></details>' if c.get("detail") else ""
                cavs += f'<li><b>{k}</b><div><strong>{t(c["lead"])}</strong> {t(c["text"])} {chip(c["tag"])}{src(c.get("src"))}{det}</div></li>'
            if cavs:
                aside = (f'<aside class="cav" aria-label="Caveats on this figure"><h2>{shape("risk", False)}Read the figure with these {len(ev["caveats"])} caveats</h2>'
                         f'<ol class="cavl">{cavs}</ol>' + (f'<p class="small muted">{t(ev["note"])}</p>' if ev.get("note") else "") + "</aside>")
            matters = f'<p class="matters">{t(ev["matters"])}</p>' if ev.get("matters") else ""
            gloss = f'<p class="gloss">{t(ev["gloss"])}</p>' if ev.get("gloss") else ""
        rnd = f", {t(f['round'])}" if f.get("round") else ""
        of = f" of {nf}" if nf > 1 else ""
        body = f'''<p class="kicker">{t(q["ud"])} &middot; Evidence &middot; Figure {n}{of}{rnd}</p>
<h1 class="take" tabindex="-1">{t(f["take"])}</h1>
<p class="small muted">Figure file: <code>{t(f["path"])}</code>. Data: <code>{t(f["data_src"])}</code>.</p>
{flag_line(f)}
{matters}
<div class="figgrid">
  {fig_block(f, n, ev, root)}
  {aside}
</div>
{gloss}'''
        nav = "Evidence" + (f" {n} of {nf}" if nf > 1 else "")
        sid = f"{q['id']}-evidence" + (f"-{n}" if n > 1 else "")
        slides.append(slide(sid, i + 1, nav, nav, qa_label(i, nq, q), body))
    return slides


def nofig_slide(i, nq, q):
    ev = q["evidence"]
    cols = ev["columns"]
    head = "".join(f'<th role="columnheader" scope="col">{t(c)}</th>' for c in cols)
    rows = ""
    for r in ev["rows"]:
        rows += (f'<tr role="row"><th role="rowheader" scope="row" data-label="{a(cols[0])}">{t(r["name"])}</th>'
                 f'<td role="cell" data-label="{a(cols[1])}">{t(r["what"])}<details class="rawrow"><summary>Raw result</summary><p>{t(r["raw"])}</p><p class="muted small">Source: <code>{t(r["src"])}</code></p></details></td>'
                 f'<td role="cell" data-label="{a(cols[2])}"><span class="verdict">{shape(r["shape"], False)}{t(r["verdict"])}</span></td></tr>')
    body = f'''<p class="kicker">{t(q["ud"])} &middot; No saved figure &middot; <code>unsupported: no inspected figure</code></p>
<h1 tabindex="-1">{t(ev["finding"])}</h1>
<p class="lead">{t(ev["lead"])} A plot needs your approval.</p>
<p class="fallback"><span class="chip ev-note">table fallback</span> {t(ev["fallback"].strip()[len("table fallback:"):].strip())} <span class="muted small">Source: {t(ev["fallback_src"])}.</span></p>
<div class="tablewrap"><table class="probe" role="table" aria-label="Probe evidence"><thead role="rowgroup"><tr role="row">{head}</tr></thead><tbody role="rowgroup">{rows}</tbody></table></div>
<details class="more"><summary>How the figure search went, and sources</summary><div><p>{t(ev["searched"])}</p>{"<p>Source: " + t(ev["src"]) + "</p>" if ev.get("src") else ""}</div></details>'''
    return slide(f"{q['id']}-evidence", i + 1, "Evidence", "Evidence", qa_label(i, nq, q), body)


# ---------------------------------------------------------------- answer slide
def unknown(u):
    aff = " ".join(f'<span class="ob"><span class="vh">Option </span>{a(n)}</span>' for n in u["affects"])
    mine = bool(u.get("only_user"))
    only = '<span class="only">Only you can settle this</span>' if mine else ""
    return (f'<li class="{"mine" if mine else ""}">{shape("unk", False)}<div>{only}<strong>{t(u["text"])}</strong>'
            f'<span class="fix">Would settle it: {t(u["fix"])}</span><span class="aff">Affects option {aff}</span></div></li>')


def answer_slide(i, nq, q):
    rec = q.get("recorded")
    btns = ""
    for o in q["options"]:
        is_rec = bool(rec) and rec["key"] == o["key"]
        verb = "Pick" if not rec else "Keep" if is_rec else "Change to"
        extra = "".join(badge(k, x) for k, x in option_badges(o, q))
        btns += (f'<button type="button" class="optbtn" data-q="{q["id"]}" data-key="{a(o["key"])}" aria-pressed="false">'
                 f'<span class="verb">{verb}</span>{ob(o["key"])}<span class="on">{t(o["name"])}</span>{extra}'
                 f'<span class="line">Copies <code>{t(q["ud"])}: option {t(o["key"])}</code></span></button>')
    unks = sorted(q["unknowns"], key=lambda u: not u.get("only_user"))
    notes = "".join(f"<p>{t(n)}</p>" for n in q.get("notes") or [])
    notes_block = f'<details class="more"><summary>Notes and sources</summary><div>{notes}</div></details>' if notes else ""
    unk_block = (f'<details class="more"><summary>What is not known ({len(unks)})</summary><div><ul class="unk">{"".join(unknown(u) for u in unks)}</ul></div></details>'
                 if unks else "")
    heading = "Keep the recorded answer or change it" if rec else "Pick an answer"
    body = f'''<h1 tabindex="-1">{heading}</h1>
<div class="answer">
  <div class="btns" role="group" aria-label="Pick an answer for {a(q["ud"])}">{btns}</div>
  <div class="field"><label for="field-{q["id"]}" class="small muted">Answer line</label><input id="field-{q["id"]}" type="text" readonly value="" placeholder="Pick an answer above"></div>
  <p class="picked" id="picked-{q["id"]}" role="status" aria-live="polite">Not picked yet.</p>
  <p class="small muted">Copies a line only.</p>
</div>
{unk_block}
{notes_block}'''
    return slide(f"{q['id']}-answer", i + 1, "Answer", "Your answer", qa_label(i, nq, q), body)


# ---------------------------------------------------------------- title and summary
def deck_map(nq):
    cw, gap, x0 = 120, 60, 20
    width = x0 * 2 + (nq + 1) * cw + nq * gap
    svg = [f'<svg viewBox="0 0 {width} 190" role="img" aria-label="Deck map. Each question is a column of slides. Right arrow goes to the next question. Down arrow goes deeper: consequences, evidence, your answer. A summary closes the deck." class="map"><defs><marker id="ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 8 4 0 8Z" fill="currentColor"/></marker></defs>']
    for c in range(nq + 1):
        x = x0 + c * (cw + gap)
        if c < nq:
            svg.append(f'<text x="{x + cw / 2}" y="16" text-anchor="middle" class="mt">Question {c + 1}</text>')
            for r, nm in enumerate(["Question", "Consequences", "Evidence", "Your answer"]):
                y = 28 + r * 40
                svg.append(f'<rect x="{x}" y="{y}" width="{cw}" height="24" rx="3" class="mr{" mr0" if r == 0 else ""}"/><text x="{x + cw / 2}" y="{y + 16}" text-anchor="middle" class="mtx">{nm}</text>')
                if r < 3:
                    svg.append(f'<line x1="{x + 14}" y1="{y + 25}" x2="{x + 14}" y2="{y + 38}" class="ml" marker-end="url(#ah)"/>')
                    if c == 0 and r == 0:
                        svg.append(f'<text x="{x + 22}" y="{y + 36}" class="ma">deeper</text>')
            svg.append(f'<line x1="{x + cw + 4}" y1="40" x2="{x + cw + gap - 6}" y2="40" class="ml" marker-end="url(#ah)"/>')
            if c == 0:
                svg.append(f'<text x="{x + cw + gap / 2 - 1}" y="34" text-anchor="middle" class="ma">next</text>')
        else:
            svg.append(f'<text x="{x + cw / 2}" y="16" text-anchor="middle" class="mt">End</text><rect x="{x}" y="28" width="{cw}" height="24" rx="3" class="mr"/><text x="{x + cw / 2}" y="44" text-anchor="middle" class="mtx">Summary</text>')
    svg.append("</svg>")
    return "".join(svg)


def title_slide(deck, nq):
    n_word = f"{nq} plan decision" + ("" if nq == 1 else "s")
    lead = deck.get("lead") or f"{n_word} to settle. One question per slide."
    body = f'''<h1 tabindex="-1">{t(deck.get("title", "Grill Deck"))}</h1>
<p class="lead">{t(lead)}</p>
<p class="notice"><strong>This page grants nothing and approves nothing.</strong> It copies lines you paste in chat.</p>
<p><button type="button" class="btn big" data-start>Start: Question 1</button></p>
<details class="more"><summary>How to move</summary><div><figure class="mapfig">{deck_map(nq)}<figcaption class="small muted">Right arrow: next question. Down arrow: deeper. Esc: every slide.</figcaption></figure>
<p class="small">Arrows move. Space and PageDown go on, PageUp goes back. On a phone, swipe or use the buttons below.</p></div></details>'''
    return slide("title", 0, "Start", "Start", deck.get("title", "Grill Deck"), body)


def summary_slide(questions):
    rows = ""
    for q in questions:
        rec = q.get("recorded")
        if rec:
            o = next(x for x in q["options"] if x["key"] == rec["key"])
            recd = f'option {a(o["key"])}: {t(o["name"])}'
        else:
            recd = "open"
        rows += (f'<tr role="row" data-q="{q["id"]}"><th role="rowheader" scope="row" data-label="Decision"><span class="ud">{t(q["ud"])}</span> {t(q["short"])}</th>'
                 f'<td role="cell" data-label="Recorded">{recd}</td>'
                 f'<td role="cell" data-label="Your pick"><span class="pick" id="sumpick-{q["id"]}">not picked yet</span></td>'
                 f'<td role="cell" data-label="Go"><a class="btn alt sm" href="#{q["id"]}-answer">Open answer</a></td></tr>')
    body = f'''<h1 tabindex="-1">Your picks</h1>
<div class="tablewrap"><table class="probe sum" role="table" aria-label="Summary of picks"><thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Decision</th><th role="columnheader" scope="col">Recorded answer</th><th role="columnheader" scope="col">Your pick</th><th role="columnheader" scope="col"><span class="vh">Go</span></th></tr></thead><tbody role="rowgroup" id="sumbody">{rows}</tbody></table></div>
<div class="answer">
  <p><button type="button" class="btn big" id="copyall" disabled>Copy all answers</button></p>
  <label for="allfield" class="small muted">Lines to paste in chat, once</label>
  <textarea id="allfield" readonly rows="3" placeholder="Pick an answer on each question first."></textarea>
  <p class="picked" id="allstate" role="status" aria-live="polite"></p>
</div>'''
    return slide("summary", len(questions) + 1, "Summary", "Summary", "All questions", body)


# ---------------------------------------------------------------- build
def hours_scale(questions):
    top = [o.get(k) or 0 for q in questions for o in q["options"] for k in ("hours", "hours_if_only_documented")]
    return max(1, math.ceil(max(top + [1])))


def render(deck, root, skill_dir=None):
    questions = deck["questions"]
    nq = len(questions)
    scale = hours_scale(questions)
    slides = [title_slide(deck, nq)]
    for i, q in enumerate(questions):
        slides.append(question_slide(i, nq, q, scale))
        slides.append(consequences_slide(i, nq, q))
        slides.extend(figure_slides(i, nq, q, root) if q["evidence"]["kind"] == "figures" else [nofig_slide(i, nq, q)])
        slides.append(answer_slide(i, nq, q))
    slides.append(summary_slide(questions))
    qdata = [{"id": q["id"], "ud": q["ud"], "short": q["short"], "recorded": (q.get("recorded") or {}).get("key"),
              "opts": [{"key": o["key"], "name": o["name"]} for o in q["options"]]} for q in questions]
    page = ((Path(skill_dir) if skill_dir else SKILL_DIR) / "templates" / "deck.html").read_text(encoding="utf-8")
    # one pass, so substituted text is never scanned again for placeholders
    qjson = (json.dumps(qdata).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
             .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
    values = {"TITLE": html.escape(deck.get("title", "Grill Deck")), "SLIDES": "\n".join(slides), "QDATA": qjson}
    return re.sub(r"\{\{(TITLE|SLIDES|QDATA)\}\}", lambda m: values[m.group(1)], page)


def target_path(deck, root, out=None):
    """The page path: --out (a relative one resolves against root) or <root>/.mycelium-extra-artifacts/grill-<slug>.html."""
    root = Path(root).resolve()
    if out:
        out = Path(out)
        return out if out.is_absolute() else root / out
    return root / ARTIFACT_DIR / f"grill-{deck['slug']}.html"


def build(deck, root, out=None, skill_dir=None):
    """Validate, render and write the deck; return the output path. The write is atomic."""
    root = Path(root).resolve()
    errors = validate(deck, root)
    if errors:
        raise DeckError("\n".join(errors))
    target = target_path(deck, root, out)
    page = render(deck, root, skill_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".grill-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(page)
        os.replace(tmp, target)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise
    return target


def _reject_constant(name):
    raise ValueError(f"{name} is not valid JSON")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("questions", nargs="?", help="questions JSON file")
    ap.add_argument("--questions", dest="questions_opt", help="same, as an option (for runs from stdin)")
    ap.add_argument("--skill", help="skill folder; needed only when the script runs from stdin")
    ap.add_argument("--root", default=".", help="repository root: figure paths, a relative --out and the default output resolve here")
    ap.add_argument("--out", help="output file (default: <root>/.mycelium-extra-artifacts/grill-<slug>.html)")
    args = ap.parse_args()
    args.questions = args.questions_opt or args.questions
    if not args.questions or (SKILL_DIR is None and not args.skill):
        ap.error("give the questions file, and --skill=<skill-dir> when running from stdin")
    try:
        deck = json.loads(Path(args.questions).read_text(encoding="utf-8"), parse_constant=_reject_constant)
    except (OSError, ValueError) as err:
        print(f"cannot read {args.questions}: {err}", file=sys.stderr)
        return 1
    try:
        existed = False
        if isinstance(deck, dict) and isinstance(deck.get("slug"), str) and SLUG_RE.fullmatch(deck["slug"]):
            existed = target_path(deck, args.root, args.out).exists()
        target = build(deck, args.root, args.out, args.skill)
    except DeckError as err:
        print(f"{args.questions} does not validate:\n{err}", file=sys.stderr)
        return 1
    except Exception as err:  # a bad file must end in one line, not a traceback
        print(f"cannot build {args.questions}: {type(err).__name__}: {err}", file=sys.stderr)
        return 1
    root = Path(args.root).resolve()
    try:
        target.resolve().relative_to(root / ARTIFACT_DIR)
    except ValueError:
        print(f"warning: {target} is outside {root / ARTIFACT_DIR}, the folder the gate leaves open for artifact pages", file=sys.stderr)
    note = " (overwrote an earlier page)" if existed else ""
    print(f"{target} ({target.stat().st_size} bytes, {len(deck['questions'])} questions){note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

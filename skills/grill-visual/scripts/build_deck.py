"""Build the grill-visual deck: one self-contained HTML page, one grill question per column.

Run:
  <skill-dir>/../../hooks/mxpy - --questions=<file> --skill=<skill-dir> [--root=<repo>] [--out=<file>] < <skill-dir>/scripts/build_deck.py
  python3 skills/grill-visual/scripts/build_deck.py questions.json [--root <repo>] [--out <file>]

Input: a questions JSON file (schema in skills/grill-visual/references/questions-schema.md).
Output: .mycelium-extra-artifacts/grill-<slug>.html under --root (default: the current folder), or --out.
Figures are embedded as base64. The page grants and approves nothing; it only copies answer lines.
Python 3.9+, standard library only. Exit 1 with every problem listed when the file does not validate.
"""

import argparse
import base64
import html
import json
import math
import re
import sys
from pathlib import Path

# Run from stdin (hooks/mxpy - < build_deck.py) there is no __file__: pass --skill=<skill-dir> instead.
SKILL_DIR = Path(__file__).resolve().parent.parent if "__file__" in globals() else None

TAGS = ("measured", "stated", "estimate", "judgement", "unknown", "na", "note")
SOURCED = ("measured", "stated", "estimate")  # these need a source path
SHAPES = ("change", "none", "risk", "unk")
KINDS = ("choice", "seed", "no_default")
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
        ".webp": "image/webp", ".svg": "image/svg+xml"}
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MIN_FIGURE_BYTES = 200  # a 4-byte stub is not a figure
ID_RE = re.compile(r"^[a-z][a-z0-9-]{0,40}$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")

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
    ok = isinstance(value, kind) and (value.strip() if isinstance(value, str) else value)
    if not ok:
        errors.append(f"{where}.{key}: required, a non-empty {kind.__name__}")
        return None
    return value


def check_item(errors, where, item):
    """One evidence line: it needs a tag, and a source unless the tag is judgement, unknown or na."""
    if not isinstance(item, dict):
        errors.append(f"{where}: must be an object with tag, text and src")
        return
    tag = item.get("tag")
    if tag not in TAGS:
        errors.append(f"{where}.tag: evidence tag must be one of {', '.join(TAGS)} (got {tag!r})")
    need(errors, where, item, "text")
    if tag in SOURCED and not str(item.get("src") or "").strip():
        errors.append(f"{where}.src: a {tag} line needs a source path (file:line, finding id or saved result)")


def check_option(errors, where, q, opt, keys):
    if not isinstance(opt, dict):
        errors.append(f"{where}: must be an object")
        return
    key = need(errors, where, opt, "key")
    if key in keys:
        errors.append(f"{where}.key: duplicate option key {key!r} in question {q.get('id')!r}")
    keys.append(key)
    for field in ("name", "gist", "full"):
        need(errors, where, opt, field)
    for field in ("hours", "hours_if_only_documented"):
        if field in opt and not (isinstance(opt[field], (int, float)) and not isinstance(opt[field], bool) and opt[field] >= 0):
            errors.append(f"{where}.{field}: must be a number of hours >= 0")
    undo = opt.get("undo")
    if not isinstance(undo, dict) or not str(undo.get("text") or "").strip() or undo.get("tag") not in TAGS:
        errors.append(f"{where}.undo: needs text and an evidence tag")
    basis = opt.get("basis")
    if not isinstance(basis, list) or not basis:
        errors.append(f"{where}.basis: at least one evidence line is required")
    else:
        for n, item in enumerate(basis):
            check_item(errors, f"{where}.basis[{n}]", item)
    default = opt.get("package_default")
    if default is not None:
        if not isinstance(default, dict) or not all(str(default.get(k) or "").strip() for k in ("package", "version", "value")):
            errors.append(f"{where}.package_default: needs package, version and value")
    kind = q.get("kind", "choice")
    if kind != "choice" and (opt.get("recommended") or default is not None):
        errors.append(f"{where}: a {kind} question gets no recommended option and no package default")
    if opt.get("recommended") and default is None and not str(opt.get("recommendation_evidence") or "").strip():
        errors.append(f"{where}: option is recommended but is not a package default (package_default) and names no "
                      "recommendation_evidence (a paper, a repo count or a measured benchmark)")


def check_row_cell(errors, where, cell):
    if not isinstance(cell, dict):
        errors.append(f"{where}: must be an object")
        return
    if cell.get("shape") not in SHAPES:
        errors.append(f"{where}.shape: must be one of {', '.join(SHAPES)}")
    need(errors, where, cell, "head")
    if cell.get("tag") not in TAGS:
        errors.append(f"{where}.tag: evidence tag must be one of {', '.join(TAGS)} (got {cell.get('tag')!r})")
    items = cell.get("items")
    if not isinstance(items, list) or not items:
        errors.append(f"{where}.items: at least one consequence line with a tag and source is required")
    else:
        for n, item in enumerate(items):
            check_item(errors, f"{where}.items[{n}]", item)
    for n, go in enumerate(cell.get("go") or []):
        if not isinstance(go, dict) or go.get("to") not in ("consequences", "evidence", "answer") or not go.get("text"):
            errors.append(f"{where}.go[{n}]: needs text and to = consequences, evidence or answer")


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
        for n, fig in enumerate(figs):
            w = f"{where}.figures[{n}]"
            path = need(errors, w, fig, "path")
            for field in ("take", "alt", "caption", "inspected"):
                need(errors, w, fig, field)
            if path:
                full = Path(path) if Path(path).is_absolute() else root / path
                if not full.is_file():
                    errors.append(f"{w}.path: figure does not exist: {path}")
                elif full.suffix.lower() not in MIME:
                    errors.append(f"{w}.path: not an image type ({', '.join(MIME)}): {path}")
                elif full.stat().st_size < MIN_FIGURE_BYTES or (full.suffix.lower() == ".png" and not full.read_bytes().startswith(PNG_MAGIC)):
                    errors.append(f"{w}.path: file is a stub or not a real image, so it was never opened: {path}")
        for n, cav in enumerate(ev.get("caveats") or []):
            w = f"{where}.caveats[{n}]"
            for field in ("lead", "text"):
                need(errors, w, cav, field)
            check_item(errors, w, {"tag": cav.get("tag"), "text": cav.get("text"), "src": cav.get("src")})
    elif kind == "none":
        for field in ("finding", "lead", "fallback", "fallback_src", "searched"):
            need(errors, where, ev, field)
        cols = ev.get("columns")
        if not isinstance(cols, list) or len(cols) != 3:
            errors.append(f"{where}.columns: exactly three column names")
        rows = ev.get("rows")
        if not isinstance(rows, list) or not rows:
            errors.append(f"{where}.rows: at least one probe or table row")
        else:
            for n, row in enumerate(rows):
                w = f"{where}.rows[{n}]"
                for field in ("name", "what", "raw", "verdict"):
                    need(errors, w, row, field)
                if not isinstance(row, dict) or row.get("shape") not in SHAPES:
                    errors.append(f"{w}.shape: must be one of {', '.join(SHAPES)}")
    else:
        errors.append(f"{where}.kind: must be 'figures' or 'none' (got {kind!r})")


def validate(deck, root):
    """Return a list of problems; an empty list means the deck can be built."""
    root = Path(root)
    errors = []
    if not isinstance(deck, dict):
        return ["the file must hold one JSON object"]
    slug = need(errors, "deck", deck, "slug")
    if slug and not SLUG_RE.match(slug):
        errors.append("deck.slug: lowercase letters, digits and '-' only")
    if "title" in deck and not (isinstance(deck["title"], str) and 1 <= len(deck["title"].split()) <= 4):
        errors.append("deck.title: two to four words")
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
        if qid and not ID_RE.match(qid):
            errors.append(f"{w}.id: lowercase letters, digits and '-', starting with a letter")
        if qid in ids:
            errors.append(f"{w}.id: duplicate question id {qid!r}")
        ids.append(qid)
        ud = need(errors, w, q, "ud")
        if ud in uds:
            errors.append(f"{w}.ud: duplicate decision label {ud!r}")
        uds.append(ud)
        if ud and (":" in ud or "\n" in ud):
            errors.append(f"{w}.ud: no ':' or newline, because the answer line is '<ud>: option <key>'")
        for field in ("short", "question"):
            need(errors, w, q, field)
        if not isinstance(q.get("why"), list) or not q["why"]:
            errors.append(f"{w}.why: at least one sentence")
        if q.get("kind", "choice") not in KINDS:
            errors.append(f"{w}.kind: must be one of {', '.join(KINDS)}")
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
        if sum(1 for o in options if isinstance(o, dict) and o.get("recommended")) > 1:
            errors.append(f"{w}.options: at most one option is recommended")
        rec = q.get("recorded")
        if rec is not None:
            if not isinstance(rec, dict) or rec.get("key") not in keys:
                errors.append(f"{w}.recorded.key: must name one of the option keys {keys}")
        rows = q.get("rows")
        if not isinstance(rows, list) or not rows:
            errors.append(f"{w}.rows: at least one consequence row")
            rows = []
        for r, row in enumerate(rows):
            cells = row.get("cells") if isinstance(row, dict) else None
            need(errors, f"{w}.rows[{r}]", row, "label")
            if not isinstance(cells, list) or len(cells) != len(options):
                errors.append(f"{w}.rows[{r}].cells: one cell per option ({len(options)}), in option order")
                continue
            for c, cell in enumerate(cells):
                check_row_cell(errors, f"{w}.rows[{r}].cells[{c}]", cell)
        check_evidence(errors, f"{w}.evidence", q.get("evidence"), root)
        unknowns = q.get("unknowns")
        if not isinstance(unknowns, list):
            errors.append(f"{w}.unknowns: required, a list (may be empty only when nothing is unknown)")
            unknowns = []
        for n, unk in enumerate(unknowns):
            for field in ("text", "fix"):
                need(errors, f"{w}.unknowns[{n}]", unk, field)
            if not isinstance(unk, dict) or not set(unk.get("affects") or []) <= set(keys) or not unk.get("affects"):
                errors.append(f"{w}.unknowns[{n}].affects: option keys from {keys}")
    return errors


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
               f'<span class="axis"><span>0</span><span>{scale} h</span></span>{tick}</div>')
    basis = "".join(f'<p>{chip(b["tag"])} {t(b["text"])}{src(b.get("src"))}</p>' for b in o["basis"])
    why = ""
    if o.get("recommended") and not o.get("package_default"):
        why = f'<p><b>Why recommended:</b> {t(o["recommendation_evidence"])}</p>'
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
                f'<button type="button" class="btn" data-confirm="{qid}" aria-pressed="false">Confirm option {a(o["key"])}</button>\n'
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
    return f"Question {i + 1} of {nq} &middot; {html.escape(q['ud'])}"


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
    full = Path(path) if Path(path).is_absolute() else root / path
    data = base64.b64encode(full.read_bytes()).decode()
    return f"data:{MIME[full.suffix.lower()]};base64,{data}"


def fig_block(f, n, ev, root):
    img = (f'<button type="button" class="zoombtn" aria-label="Open figure {n} full size"><img alt="{a(f["alt"])}" src="{embed(f["path"], root)}">'
           '<span class="zoomhint">Tap to enlarge</span></button>')
    keyline = f'<p class="small muted">{t(ev["keyline"])}</p>' if ev.get("keyline") else ""
    return f'''<figure>
    <div class="plot">{img}</div>
    {keyline}
    <details class="cap"><summary>Caption, file and inspection</summary><div><p><strong>Figure {n}.</strong> {t(f["caption"])}</p><p class="muted">File: <code>{t(f["path"])}</code></p><p class="muted">{t(f["inspected"])}</p></div></details>
  </figure>'''


def flag_line(f):
    return f'<p class="flag">{shape("risk", False)}<span>{t(f["flag"])}</span></p>' if f.get("flag") else ""


def figure_slide(i, nq, q, root):
    ev = q["evidence"]
    figs = ev["figures"]
    f0, earlier = figs[0], figs[1:]
    cavs = ""
    for n, c in enumerate(ev.get("caveats") or [], 1):
        det = f'<details><summary>Detail</summary><p>{chip("stated")} {t(c["detail"])}</p></details>' if c.get("detail") else ""
        cavs += f'<li><b>{n}</b><div><strong>{t(c["lead"])}</strong> {t(c["text"])} {chip(c["tag"])}{src(c.get("src"))}{det}</div></li>'
    aside = ""
    if cavs:
        aside = (f'<aside class="cav" aria-label="Caveats on this figure"><h2>{shape("risk", False)}Read the figure with these {len(ev["caveats"])} caveats</h2>'
                 f'<ol class="cavl">{cavs}</ol>' + (f'<p class="small muted">{t(ev["note"])}</p>' if ev.get("note") else "") + "</aside>")
    older = ""
    for n, f in enumerate(earlier, 2):
        older += f'<div class="older"><h3>Figure {n}. {t(f["take"])}</h3>{flag_line(f)}{fig_block(f, n, ev, root)}</div>'
    more = f'<details class="more"><summary>Other figures ({len(earlier)})</summary><div>{older}</div></details>' if earlier else ""
    matters = f'<p class="matters">{t(ev["matters"])}</p>' if ev.get("matters") else ""
    gloss = f'<p class="gloss">{t(ev["gloss"])}</p>' if ev.get("gloss") else ""
    rnd = f", {t(f0['round'])}" if f0.get("round") else ""
    body = f'''<p class="kicker">{html.escape(q["ud"])} &middot; Evidence &middot; Figure 1{rnd}</p>
<h1 class="take" tabindex="-1">{t(f0["take"])}</h1>
{flag_line(f0)}
{matters}
<div class="figgrid">
  {fig_block(f0, 1, ev, root)}
  {aside}
</div>
{gloss}
{more}'''
    return slide(f"{q['id']}-evidence", i + 1, "Evidence", "Evidence", qa_label(i, nq, q), body)


def nofig_slide(i, nq, q):
    ev = q["evidence"]
    cols = ev["columns"]
    head = "".join(f'<th role="columnheader" scope="col">{t(c)}</th>' for c in cols)
    rows = ""
    for r in ev["rows"]:
        rows += (f'<tr role="row"><th role="rowheader" scope="row" data-label="{a(cols[0])}">{t(r["name"])}</th>'
                 f'<td role="cell" data-label="{a(cols[1])}">{t(r["what"])}<details class="rawrow"><summary>Raw result</summary><p>{t(r["raw"])}</p></details></td>'
                 f'<td role="cell" data-label="{a(cols[2])}"><span class="verdict">{shape(r["shape"], False)}{t(r["verdict"])}</span></td></tr>')
    body = f'''<p class="kicker">{html.escape(q["ud"])} &middot; No saved figure &middot; <code>unsupported: no inspected figure</code></p>
<h1 tabindex="-1">{t(ev["finding"])}</h1>
<p class="lead">{t(ev["lead"])} A plot needs your approval.</p>
<p class="fallback"><span class="chip ev-note">table fallback</span> {t(ev["fallback"])} <span class="muted small">Source: {t(ev["fallback_src"])}.</span></p>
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
        verb = "Pick" if not rec else "Confirm" if is_rec else "Change to"
        extra = "".join(badge(k, x) for k, x in option_badges(o, q))
        btns += (f'<button type="button" class="optbtn" data-q="{q["id"]}" data-key="{a(o["key"])}" aria-pressed="false">'
                 f'<span class="verb">{verb}</span>{ob(o["key"])}<span class="on">{t(o["name"])}</span>{extra}'
                 f'<span class="line">Copies <code>{t(q["ud"])}: option {t(o["key"])}</code></span></button>')
    unks = sorted(q["unknowns"], key=lambda u: not u.get("only_user"))
    notes = "".join(f"<p>{t(n)}</p>" for n in q.get("notes") or [])
    notes_block = f'<details class="more"><summary>Notes and sources</summary><div>{notes}</div></details>' if notes else ""
    unk_block = (f'<details class="more"><summary>What is not known ({len(unks)})</summary><div><ul class="unk">{"".join(unknown(u) for u in unks)}</ul></div></details>'
                 if unks else "")
    heading = "Confirm the recorded answer or change it" if rec else "Pick an answer"
    body = f'''<h1 tabindex="-1">{heading}</h1>
<div class="answer">
  <div class="btns" role="group" aria-label="Pick an answer for {a(q["ud"])}">{btns}</div>
  <div class="field"><label for="field-{q["id"]}" class="small muted">Line copied</label><input id="field-{q["id"]}" type="text" readonly value="" placeholder="Pick an answer above"></div>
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
    svg = [f'<svg viewBox="0 0 {width} 190" role="img" aria-label="Deck map. Each question is a column of four slides. Right arrow goes to the next question. Down arrow goes deeper: consequences, evidence, your answer. A summary closes the deck." class="map"><defs><marker id="ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0 8 4 0 8Z" fill="currentColor"/></marker></defs>']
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
    any_rec = False
    for q in questions:
        rec = q.get("recorded")
        any_rec = any_rec or bool(rec)
        if rec:
            o = next(x for x in q["options"] if x["key"] == rec["key"])
            recd = f'option {a(o["key"])}: {t(o["name"])}'
        else:
            recd = "open"
        rows += (f'<tr role="row" data-q="{q["id"]}"><th role="rowheader" scope="row" data-label="Decision"><span class="ud">{html.escape(q["ud"])}</span> {t(q["short"])}</th>'
                 f'<td role="cell" data-label="Recorded">{recd}</td>'
                 f'<td role="cell" data-label="Your pick"><span class="pick" id="sumpick-{q["id"]}">not picked yet</span></td>'
                 f'<td role="cell" data-label="Go"><a class="btn alt sm" href="#{q["id"]}-answer">Open answer</a></td></tr>')
    confirm_all = ('<p><button type="button" class="btn alt" id="confirmall">Confirm all recorded</button> '
                   '<span class="small muted">Fills only the questions you have not picked.</span></p>') if any_rec else '<button type="button" id="confirmall" hidden></button>'
    body = f'''<h1 tabindex="-1">Your picks</h1>
<div class="tablewrap"><table class="probe sum" role="table" aria-label="Summary of picks"><thead role="rowgroup"><tr role="row"><th role="columnheader" scope="col">Decision</th><th role="columnheader" scope="col">Recorded answer</th><th role="columnheader" scope="col">Your pick</th><th role="columnheader" scope="col"><span class="vh">Go</span></th></tr></thead><tbody role="rowgroup" id="sumbody">{rows}</tbody></table></div>
<div class="answer">
  {confirm_all}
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
        slides.append(figure_slide(i, nq, q, root) if q["evidence"]["kind"] == "figures" else nofig_slide(i, nq, q))
        slides.append(answer_slide(i, nq, q))
    slides.append(summary_slide(questions))
    qdata = [{"id": q["id"], "ud": q["ud"], "short": q["short"], "recorded": (q.get("recorded") or {}).get("key"),
              "opts": [{"key": o["key"], "name": o["name"]} for o in q["options"]]} for q in questions]
    page = ((Path(skill_dir) if skill_dir else SKILL_DIR) / "templates" / "deck.html").read_text(encoding="utf-8")
    qjson = json.dumps(qdata).replace("</", "<\\/")
    page = page.replace("{{TITLE}}", html.escape(deck.get("title", "Grill Deck")))
    return page.replace("{{SLIDES}}", "\n".join(slides)).replace("{{QDATA}}", qjson)


def build(deck, root, out=None, skill_dir=None):
    """Validate, render and write the deck; return the output path."""
    root = Path(root).resolve()
    errors = validate(deck, root)
    if errors:
        raise DeckError("\n".join(errors))
    target = Path(out) if out else root / ".mycelium-extra-artifacts" / f"grill-{deck['slug']}.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(deck, root, skill_dir), encoding="utf-8")
    return target


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("questions", nargs="?", help="questions JSON file")
    ap.add_argument("--questions", dest="questions_opt", help="same, as an option (for runs from stdin)")
    ap.add_argument("--skill", help="skill folder; needed only when the script runs from stdin")
    ap.add_argument("--root", default=".", help="repository root: figure paths and the default output resolve here")
    ap.add_argument("--out", help="output file (default: <root>/.mycelium-extra-artifacts/grill-<slug>.html)")
    args = ap.parse_args()
    args.questions = args.questions_opt or args.questions
    if not args.questions or (SKILL_DIR is None and not args.skill):
        ap.error("give the questions file, and --skill=<skill-dir> when running from stdin")
    try:
        deck = json.loads(Path(args.questions).read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        print(f"cannot read {args.questions}: {err}", file=sys.stderr)
        return 1
    try:
        target = build(deck, args.root, args.out, args.skill)
    except DeckError as err:
        print(f"{args.questions} does not validate:\n{err}", file=sys.stderr)
        return 1
    print(f"{target} ({target.stat().st_size} bytes, {len(deck['questions'])} questions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

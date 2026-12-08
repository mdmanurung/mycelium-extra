#!/usr/bin/env python3
"""Task tracker and lab notebook (Claude Code hooks).

  task_track.py prompt | pre | post | stop | start | end      (event JSON on stdin)

The first file change after a request creates todo/<date>-<slug>.md. Every later command and edit is logged in
.mycelium-extra/tasks/<slug>.log.jsonl as E1, E2, ... A ticked checklist line must cite a successful E id. When
every line is ticked and proven, the task closes and an entry goes to labbook/<date>.md.

Typed words, read only from the user's prompt: `accept [task]`, `note: <text>`, `tracker off`, `tracker on`.

It runs in a git repository or a Mycelium project, never in the home folder. It records and reminds; it approves
nothing. A failure here never blocks a tool call or a turn.
"""

import datetime
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from stateio import atomic, locked, write  # noqa: E402

STATE = os.path.join(".mycelium-extra", "tasks")
OWN = ("todo/", "labbook/", ".mycelium-extra/", ".mycelium/", ".living/", ".git/")  # changes here start no task
JOINABLE = ("open", "waiting")
STATUSES = ("open", "waiting", "blocked", "dropped", "done")
BUSY_MINUTES = 30  # a task another session touched this recently is not joined
EDITORS = ("Write", "Edit", "MultiEdit", "NotebookEdit")

ACCEPT = re.compile(r"^\s*accept(?:\s+task)?(?:\s+([\w.-]+))?\s*[.!]?\s*$", re.IGNORECASE)
NOTE = re.compile(r"^\s*note:\s*(\S.*)$", re.IGNORECASE | re.DOTALL)
TOGGLE = re.compile(r"^\s*tracker\s+(off|on)\s*[.!]?\s*$", re.IGNORECASE)
ITEM = re.compile(r"^\s*(\d+)\.\s+\[([ xX])\]\s+(.*)$")
CITED = re.compile(r"\(((?:E\d+)(?:\s*,\s*E\d+)*)\)")
STATUS_LINE = re.compile(r"^Status:\s*(\w+).*$", re.MULTILINE)
# a lone `&` (not `&&`, `2>&1`, `&>` or `|&`), or a leading `!`
UNPROVEN = re.compile(r"(?<![&<>|])&(?![&>])|(?:^|[;&|\n(])\s*!\s")
# one command that only reads: no need to ask git whether it changed a file
READ_ONLY = re.compile(r"^\s*(?:ls|cat|grep|rg|head|tail|wc|pwd|echo|squeue|sacct|git\s+(?:status|log|diff|show))\b(?!.*(?:[>;&\n]|\btee\b))")
SECRETS = (
    re.compile(r"(?i)\b([\w-]*(?:token|secret|passwd|password|api[_-]?key)[\w-]*\s*[=:]\s*)([^\s'\"]+)"),
    re.compile(r"(?i)(authorization:\s*(?:bearer|token|basic)\s+)([^\s'\"]+)"),
    re.compile(r"()\b(gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[0-9A-Z]{16})"),
)


def now():
    return datetime.datetime.now()


def stamp():
    return now().strftime("%Y-%m-%d %H:%M")


def redact(text):
    for pattern in SECRETS:
        text = pattern.sub(lambda m: m.group(1) + "<redacted>", text)
    return text


def read(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return default


def read_json(path, default):
    try:
        value = json.loads(read(path))
    except ValueError:
        return default
    return value if isinstance(value, type(default)) else default


def git(root, *args):
    try:
        done = subprocess.run(["git", "-C", root] + list(args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              timeout=5, env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))  # never take index.lock
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else None


def find_root(cwd):
    """The nearest folder holding .git or .living, below the home folder; None elsewhere."""
    home = os.path.realpath(os.path.expanduser("~"))
    folder = os.path.realpath(cwd)
    while folder != home and folder != os.path.dirname(folder):
        if os.path.exists(os.path.join(folder, ".git")) or os.path.isdir(os.path.join(folder, ".living")):
            return folder
        folder = os.path.dirname(folder)
    return None


def state_path(root, *parts):
    return os.path.join(root, STATE, *parts)


def safe(session):
    return re.sub(r"[^\w-]", "_", str(session or "none"))[:80]


def session_state(root, session):
    return read_json(state_path(root, "session-" + safe(session) + ".json"), {})


def save_session(root, session, value):
    write(state_path(root, "session-" + safe(session) + ".json"), value)


def meta(root, slug):
    return read_json(state_path(root, slug + ".json"), {})


def save_meta(root, slug, value):
    write(state_path(root, slug + ".json"), value)


def task_path(root, slug):
    return os.path.join(root, "todo", slug + ".md")


def slugs(root):
    try:
        names = os.listdir(state_path(root))
    except OSError:
        return []
    return sorted(n[:-5] for n in names if n.endswith(".json") and re.match(r"\d{4}-\d{2}-\d{2}-", n))


def status_of(text):
    found = STATUS_LINE.search(text)
    word = found.group(1).lower() if found else "open"
    return word if word in STATUSES else "open"


def dirty(root):
    """{path: mtime_ns} for every changed or untracked file git reports, or {} outside git."""
    out = git(root, "status", "--porcelain", "-z", "--untracked-files=all")
    found, entries = {}, (out or "").split("\0")
    index = 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        if entry[0] in "RC":
            index += 1  # the source path of a rename follows
        path = entry[3:]
        if path.startswith(OWN) or path.endswith(".pyc"):
            continue
        try:
            found[path] = os.lstat(os.path.join(root, path)).st_mtime_ns
        except OSError:
            found[path] = 0
        if len(found) >= 2000:
            break
    return found


def changed_since(before, after):
    return sorted(p for p, mtime in after.items() if before.get(p) != mtime)


def inside(root, path):
    """The path relative to root when it is a project file that can start a task, else None."""
    if not path:
        return None
    full = os.path.realpath(path if os.path.isabs(path) else os.path.join(root, path))
    relative = os.path.relpath(full, root).replace(os.sep, "/")
    if relative.startswith("..") or relative.startswith(OWN):
        return None
    return relative


# ---------------------------------------------------------------- git hygiene

def ensure_folders(root, name):
    """Create todo/ or labbook/. Outside Mycelium a folder we create is kept out of git."""
    folder = os.path.join(root, name)
    fresh = not os.path.isdir(folder)
    os.makedirs(folder, exist_ok=True)
    if fresh and not os.path.isdir(os.path.join(root, ".living")):
        exclude(root, name + "/")
    if fresh and os.path.isfile(os.path.join(root, "DESCRIPTION")):
        add_line(os.path.join(root, ".Rbuildignore"), "^" + name + "$")
    return folder


def add_line(path, line):
    text = read(path)
    if line not in text.splitlines():
        atomic(path, text + ("" if not text or text.endswith("\n") else "\n") + line + "\n")


def exclude(root, entry):
    if git(root, "check-ignore", "-q", entry) is not None:
        return
    out = git(root, "rev-parse", "--git-path", "info/exclude")
    if out and out.strip():
        path = os.path.join(root, out.strip())
        os.makedirs(os.path.dirname(path), exist_ok=True)
        add_line(path, entry)


def ensure_state(root):
    if not os.path.isdir(state_path(root)):
        os.makedirs(state_path(root), exist_ok=True)
        exclude(root, ".mycelium-extra/")


# ---------------------------------------------------------------- task file

TEMPLATE = """# {title}
Status: open · Filed {filed} · Finished —
Branch: {branch} · Commit: —

**Result:**
**Needs you:**
**Next:**

## Checklist

## Not checked

## Did not work

## Choices I made

## Files changed
<!-- files -->
<!-- /files -->

## Figures

## Record
Request: "{request}"
Why:
<!-- log -->
<!-- /log -->
"""


def one_line(text, limit):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def create_task(root, session, state):
    request = redact(state.get("request") or state.get("prompt") or "(no typed request)")
    title = one_line(" ".join(request.split()[:8]), 70).rstrip(".,:;") or "Task"
    word = re.sub(r"[^a-z0-9]+", "-", title.lower())[:50].strip("-") or "task"
    ensure_folders(root, "todo")
    base = now().strftime("%Y-%m-%d") + "-" + word
    slug, number = base, 2
    while os.path.lexists(task_path(root, slug)) or os.path.lexists(state_path(root, slug + ".json")):
        slug, number = "{}-{}".format(base, number), number + 1
    branch = (git(root, "branch", "--show-current") or "").strip() or "—"
    atomic(task_path(root, slug), TEMPLATE.format(title=title, filed=stamp(), branch=branch,
                                                 request=one_line(request, 600).replace('"', "'")))
    save_meta(root, slug, {"title": title, "filed": stamp(), "session": safe(session), "touched": now().timestamp(),
                           "head": (git(root, "rev-parse", "HEAD") or "").strip(),
                           "baseline": state.get("baseline") or {}, "files": [], "accepted": False})
    registry(root, slug, title, "open")
    return slug


def joinable_task(root, session):
    """The newest open task no other session is working on, or None."""
    for slug in reversed(slugs(root)):
        info = meta(root, slug)
        if status_of(read(task_path(root, slug))) not in JOINABLE or not os.path.isfile(task_path(root, slug)):
            continue
        busy = info.get("session") != safe(session) and now().timestamp() - info.get("touched", 0) < BUSY_MINUTES * 60
        if not busy:
            return slug
    return None


def bound_task(root, state):
    slug = state.get("task")
    if slug and os.path.isfile(task_path(root, slug)) and status_of(read(task_path(root, slug))) in JOINABLE:
        return slug
    return None


def checklist(text):
    items, inside_list = [], False
    for line in text.splitlines():
        if line.startswith("## "):
            inside_list = line.strip() == "## Checklist"
            continue
        found = ITEM.match(line) if inside_list else None
        if found:
            cited = CITED.search(found.group(3))
            items.append({"number": found.group(1), "done": found.group(2) != " ",
                          "text": CITED.sub("", found.group(3)).strip(),
                          "cites": re.findall(r"E\d+", cited.group(1)) if cited else []})
    return items


def field(text, name):
    found = re.search(r"^\*\*{}:\*\*[ \t]*(.*)$".format(name), text, re.MULTILINE)
    return found.group(1).strip() if found else ""


def section(text, name):
    found = re.search(r"^## {}\n(.*?)(?=^## |\Z)".format(re.escape(name)), text, re.MULTILINE | re.DOTALL)
    return re.sub(r"<!--.*?-->", "", found.group(1), flags=re.DOTALL).strip() if found else ""


def log_entries(root, slug):
    entries = []
    for line in read(state_path(root, slug + ".log.jsonl")).splitlines():
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    return entries


def append_log(root, slug, kind, what, ok, masked=False):
    path = state_path(root, slug + ".log.jsonl")
    with locked(state_path(root, slug + ".lock")):
        number = len(read(path).splitlines()) + 1
        entry = {"id": "E{}".format(number), "ts": stamp(), "kind": kind, "what": one_line(redact(what), 160),
                 "ok": ok, "masked": masked}
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    return entry["id"]


def succeeded(event):
    """True, False, or None when unknown, by the same rule as the gate's receipts (hooks/exitrule.py)."""
    import exitrule
    status = exitrule.exit_status(event)[0]
    return True if status == 0 else None if status == "unknown" else False


def log_line(entry):
    result = {True: "ok", False: "FAILED", None: "result unknown"}[entry.get("ok")]
    hidden = " (pipeline or chain: this status can hide a failure)" if entry.get("masked") else ""
    return "- {} `{}`, {}{}".format(entry["id"], entry.get("what", "").replace("`", "'"), result, hidden)


def replace_block(text, name, body):
    pattern = r"<!-- {0} -->\n.*?<!-- /{0} -->".format(name)
    block = "<!-- {0} -->\n{1}<!-- /{0} -->".format(name, body)
    return re.sub(pattern, lambda m: block, text, count=1, flags=re.DOTALL)


def refresh(root, slug):
    """Rewrite the parts of the task file the hook owns: file links and the cited or failed log lines."""
    path = task_path(root, slug)
    text, info = read(path), meta(root, slug)
    files = set(info.get("files", []))
    files.update(changed_since(info.get("baseline", {}), dirty(root)))
    if info.get("head"):
        committed = git(root, "diff", "--name-only", info["head"], "HEAD") or ""
        files.update(p for p in committed.splitlines() if p and not p.startswith(OWN))
    files = {f for f in files if not f.endswith(".pyc")}
    notes = dict(re.findall(r"^- \[([^\]]+)\]\([^)]*\):[ \t]*(.+)$", text, re.MULTILINE))
    lines = []
    for name in sorted(files)[:60]:
        if os.path.exists(os.path.join(root, name)):
            link = "- [{}](../{})".format(name, name.replace(" ", "%20"))
        else:
            link = "- {} (removed)".format(name)
        lines.append(link + (": " + notes[name] if name in notes else ""))
    if len(files) > 60:
        lines.append("- and {} more".format(len(files) - 60))
    cited = {c for item in checklist(text) for c in item["cites"]}
    entries = [e for e in log_entries(root, slug) if e["id"] in cited or e.get("ok") is False]
    new = replace_block(text, "files", "".join(l + "\n" for l in lines))
    new = replace_block(new, "log", "".join(log_line(e) + "\n" for e in entries))
    if new != text:
        atomic(path, new)
    return new


def problems(root, slug, text):
    """What stops this turn, as sentences. Empty when nothing does."""
    status = status_of(text)
    if status in ("blocked", "dropped", "done"):
        return []
    items = checklist(text)
    if not items:
        return ["the task has no checklist: add numbered lines `1. [ ] ...` under ## Checklist, and Why under ## Record"]
    ok = {e["id"] for e in log_entries(root, slug) if e.get("ok") is True}
    found = []
    for item in items:
        if item["done"] and not (item["cites"] and all(c in ok for c in item["cites"])):
            found.append("box {} is ticked without a successful log id such as (E3)".format(item["number"]))
    if all(i["done"] for i in items) and not found:
        for name in ("Result", "Needs you"):
            if not field(text, name):
                found.append("every box is ticked but the **{}:** line is empty".format(name))
    elif status == "open" and meta(root, slug).get("accepted") and not all(i["done"] for i in items):
        left = [i["number"] for i in items if not i["done"]]
        found.append("the user accepted this checklist and box {} is open: carry on, or set Status to waiting or "
                     "blocked and say why in **Needs you:**".format(", ".join(left)))
    return found


def complete(root, slug, text):
    items = checklist(text)
    ok = {e["id"] for e in log_entries(root, slug) if e.get("ok") is True}
    return bool(items) and status_of(text) in JOINABLE and bool(field(text, "Result")) and \
        bool(field(text, "Needs you")) and \
        all(i["done"] and i["cites"] and all(c in ok for c in i["cites"]) for i in items)


def close(root, slug, text):
    finished = stamp()
    commit = (git(root, "rev-parse", "--short", "HEAD") or "").strip() or "—"
    if git(root, "status", "--porcelain") not in (None, ""):
        commit += " (with uncommitted changes)"
    text = re.sub(r"^Status:.*$", "Status: done · Filed {} · Finished {}".format(
        meta(root, slug).get("filed", "—"), finished), text, count=1, flags=re.MULTILINE)
    text = re.sub(r"^(Branch:.*?· Commit:).*$", lambda m: m.group(1) + " " + commit, text, count=1,
                  flags=re.MULTILINE)
    text = re.sub(r"^\*\*Next:\*\*[ \t]*\n", "", text, count=1, flags=re.MULTILINE)
    for name in ("Not checked", "Did not work", "Choices I made", "Figures", "Files changed"):
        if not section(text, name):
            text = re.sub(r"^## {}\n.*?(?=^## )".format(re.escape(name)), "", text, count=1,
                          flags=re.MULTILINE | re.DOTALL)
    atomic(task_path(root, slug), text)
    registry(root, slug, meta(root, slug).get("title", slug), "done")
    notebook_entry(root, slug, text)


def registry(root, slug, title, status):
    """Update Mycelium's todo/TODO_REGISTRY.md through Mycelium's own helper, when the project has both."""
    table = os.path.join(root, "todo", "TODO_REGISTRY.md")
    plugin = read(os.path.join(root, ".mycelium", "plugin-root")).strip()
    helper = os.path.join(plugin, "skills", "core", "scripts", "upsert_table_row.py")
    if not plugin or not os.path.isfile(table) or not os.path.isfile(helper):
        return
    name = slug + ".md"
    key = "[{}]({})".format(name, name)
    clean = title.replace("|", "&#124;")
    row = "| {} | task | {} | task | {} | agent | {} |".format(clean, status, slug[:10], key)
    try:
        subprocess.run([sys.executable, helper, table, key, row, "--key-column", "7"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        pass


# ---------------------------------------------------------------- lab notebook

def day_page(root, day=None):
    folder = ensure_folders(root, "labbook")
    day = day or now().strftime("%Y-%m-%d")
    path = os.path.join(folder, day + ".md")
    if not os.path.exists(path):
        atomic(path, "# {}\n".format(day))
    return path


def append_page(path, text):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write("\n" + text.rstrip() + "\n")


def notebook_entry(root, slug, text):
    """Append this task's state to today's page. The same state is written once a day."""
    status = status_of(text)
    lines = ["## {} {} ({})".format(now().strftime("%H:%M"), meta(root, slug).get("title", slug), status), ""]
    why = re.search(r"^Why:[ \t]*(.*)$", text, re.MULTILINE)
    for label, value in (("Why", why.group(1).strip() if why else ""), ("Result", field(text, "Result")),
                         ("Needs you", field(text, "Needs you")), ("Next", field(text, "Next"))):
        if value:
            lines.append("- {}: {}".format(label, value))
    for name in ("Did not work", "Figures"):
        body = section(text, name)
        if body:
            lines += ["", "**{}**".format(name), body]
    commit = re.search(r"^Branch:.*$", text, re.MULTILINE)
    if commit:
        lines.append("- " + commit.group(0))
    lines.append("- Task: [{0}](../todo/{0}.md)".format(slug))
    lines.append("- Versions, parameters and seeds: in the gate receipts for approved runs; otherwise not recorded.")
    body = "\n".join(lines)
    key = "\n".join(lines[1:])
    info = meta(root, slug)
    written = [now().strftime("%Y-%m-%d"), key]
    if info.get("written") != written:
        append_page(day_page(root), body)
        info["written"] = written
        save_meta(root, slug, info)
        index(root)


def index(root):
    folder = os.path.join(root, "labbook")
    days = sorted((n for n in os.listdir(folder) if re.match(r"\d{4}-\d{2}-\d{2}\.md$", n)), reverse=True)
    out = ["# Lab notebook", "", "Written by the Mycelium Extra task tracker. Day pages are only appended to.", "",
           "## Open aims"]
    dead = []
    for slug in slugs(root):
        text = read(task_path(root, slug))
        if not text:
            continue
        if status_of(text) in ("open", "waiting", "blocked"):
            out.append("- [{}](../todo/{}.md) ({})".format(meta(root, slug).get("title", slug), slug, status_of(text)))
        failed = section(text, "Did not work")
        if failed:
            dead.append("- [{}](../todo/{}.md): {}".format(meta(root, slug).get("title", slug), slug,
                                                         one_line(failed.lstrip("- "), 200)))
    out += ["", "## Dead ends"] + dead + ["", "## By date"] + ["- [{}]({})".format(d[:-3], d) for d in days]
    atomic(os.path.join(folder, "README.md"), "\n".join(out) + "\n")


def weekly(root):
    """At the first session of a week, summarise the previous week's day pages."""
    folder = os.path.join(root, "labbook")
    if not os.path.isdir(folder):
        return None
    today = now().date()
    monday = today - datetime.timedelta(days=today.weekday())
    start = monday - datetime.timedelta(days=7)
    year, week = start.isocalendar()[:2]
    name = "week-{}-W{:02d}.md".format(year, week)
    path = os.path.join(folder, name)
    days = [(start + datetime.timedelta(days=i)).isoformat() for i in range(7)]
    days = [d for d in days if os.path.isfile(os.path.join(folder, d + ".md"))]
    if os.path.exists(path) or not days:
        return None
    out = ["# Week {}-W{:02d} (draft for you to read)".format(year, week), ""]
    for day in days:
        out.append("## [{0}]({0}.md)".format(day))
        text = read(os.path.join(folder, day + ".md"))
        out += ["- " + line[3:] for line in text.splitlines() if line.startswith("## ")]
        out += [line for line in text.splitlines() if line.startswith("- Result:")]
        out.append("")
    atomic(path, "\n".join(out))
    return "labbook/" + name


# ---------------------------------------------------------------- events

def context(event_name, text):
    return {"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}}


def on_prompt(root, event):
    prompt = (event.get("prompt") or "").strip()
    session = event.get("session_id")
    toggle = TOGGLE.match(prompt)
    off = state_path(root, "off")
    if toggle:
        ensure_state(root)
        if toggle.group(1).lower() == "off":
            atomic(off, stamp() + "\n")
            return {"systemMessage": "mycelium-extra: task tracker off in this project. Type `tracker on` to resume."}
        if os.path.exists(off):
            os.remove(off)
        return {"systemMessage": "mycelium-extra: task tracker on."}
    if os.path.exists(off) or not prompt or prompt.startswith("<"):
        return None
    note = NOTE.match(prompt)
    if note:
        ensure_state(root)
        page = day_page(root)
        append_page(page, "## {} Note\n\n{}".format(now().strftime("%H:%M"), redact(note.group(1).rstrip())))
        index(root)
        return context("UserPromptSubmit", "The user's note is already saved in labbook/{}. Confirm in one line; do "
                       "no other work for it.".format(os.path.basename(page)))
    state = session_state(root, session)
    accept = ACCEPT.match(prompt)
    if accept:
        wanted = accept.group(1)
        slug = bound_task(root, state) or joinable_task(root, session)
        if wanted:
            matches = [s for s in slugs(root) if wanted.lower() in s]
            slug = matches[-1] if matches else None
        if not slug:
            return {"systemMessage": "mycelium-extra: no open task to accept."}
        info = meta(root, slug)
        info["accepted"], info["session"] = True, safe(session)
        save_meta(root, slug, info)
        state["task"] = slug
        save_session(root, session, state)
        return context("UserPromptSubmit", "The user accepted the checklist in todo/{}.md. Work through it without "
                       "asking to continue. This does not cover permission prompts, a choice that changes an analysis "
                       "result, the analysis gate's approval, or push, merge or delete.".format(slug))
    ensure_state(root)
    state["prompt"] = redact(prompt)[:2000]
    slug = bound_task(root, state)
    request = len(prompt.split()) >= 4 and not prompt.startswith("/")  # "go", "yes", "commit" are not a new request
    if request:
        state["request"] = redact(prompt)[:2000]
        if slug:
            text = read(task_path(root, slug))
            line = 'Also asked: "{}"\n'.format(one_line(redact(prompt), 300).replace('"', "'"))
            atomic(task_path(root, slug), text.replace("<!-- log -->", line + "<!-- log -->", 1))
    if not slug:
        state["task"] = None
        if request or "baseline" not in state:  # git status costs about half a second in a large repository
            state["baseline"] = dirty(root)
    save_session(root, session, state)
    return None


def on_pre(root, event):
    """The log is the hook's own: refuse a recognised write into it."""
    name, data = event.get("tool_name"), event.get("tool_input") or {}
    marker = STATE.replace(os.sep, "/")
    if name in EDITORS:
        path = data.get("file_path") or data.get("notebook_path") or ""
        hit = marker in os.path.realpath(os.path.join(root, path)).replace(os.sep, "/")
    else:
        command = data.get("command") or ""
        folder = re.escape(marker)
        writes = re.compile(r"^\s*(?:(?:sudo|env)\s+)?(?:rm|mv|cp|tee|truncate|dd|sed\s+-i)\b")
        hit = bool(re.search(r">>?\s*[\"']?[^\s\"';|&]*" + folder, command)) or any(
            marker in part and writes.search(part) for part in re.split(r"[;&|\n]+", command))
    if not hit:
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": "mycelium-extra: {} is the task tracker's evidence log; "
                                   "only its hooks write there. Reading it is fine.".format(marker)}}


def on_post(root, event):
    session, name = event.get("session_id"), event.get("tool_name")
    data = event.get("tool_input") or {}
    hook = event.get("hook_event_name") or "PostToolUse"
    failed = hook == "PostToolUseFailure"
    state = session_state(root, session)
    if not state:
        return None
    slug = bound_task(root, state)
    path = None
    if name in EDITORS:
        path = inside(root, data.get("file_path") or data.get("notebook_path"))
        if not path or failed:
            return None
    elif name != "Bash":
        return None
    created = False
    if not slug:
        if name == "Bash" and (READ_ONLY.match(data.get("command") or "")
                               or not changed_since(state.get("baseline") or {}, dirty(root))):
            return None
        slug = joinable_task(root, session)
        if not slug:
            slug, created = create_task(root, session, state), True
        state["task"] = slug
        save_session(root, session, state)
    info = meta(root, slug)
    info["touched"], info["session"] = now().timestamp(), safe(session)
    if path and path not in info.setdefault("files", []):
        info["files"].append(path)
    save_meta(root, slug, info)
    if name == "Bash":
        command = data.get("command") or ""
        ok = succeeded(event)
        bare = re.sub(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", "q", command.strip())  # a ; inside quotes chains nothing
        masked = bool(re.search(r"[|;\n]", bare))
        if ok and UNPROVEN.search(bare):  # `cmd &` only starts it; `! cmd` succeeds when it fails
            ok = None
        number = append_log(root, slug, "command", command, ok, masked)
    else:
        number = append_log(root, slug, "edit", name + " " + path, True)
    proof = name != "Bash" or ok is True
    message = "Task log {} ({}).".format(number, "recorded" if proof else "FAILED" if ok is False else "result unknown")
    if created:
        message += (" A task file was filed: todo/{}.md. Fill in Why and a numbered ## Checklist now. Tick a line only "
                    "with a successful log id, as in `1. [x] Retry on 503 (E4)`. Before you finish, fill **Result:** "
                    "and **Needs you:** (`nothing` is fine), and Next, Not checked, Did not work and Choices I made "
                    "where they apply. Link only figures you opened.".format(slug))
    return context(hook, message)


def on_stop(root, event):
    state = session_state(root, event.get("session_id"))
    slug = state.get("task")
    if not slug or not os.path.isfile(task_path(root, slug)):
        return None
    text = refresh(root, slug)
    if complete(root, slug, text):
        close(root, slug, text)
        state["task"] = None
        state["baseline"] = dirty(root)
        save_session(root, event.get("session_id"), state)
        return {"systemMessage": "mycelium-extra: task done, todo/{}.md".format(slug)}
    status = status_of(text)
    if status in ("waiting", "blocked", "dropped"):
        notebook_entry(root, slug, text)
        registry(root, slug, meta(root, slug).get("title", slug), status)
    found = problems(root, slug, text)
    if not found or event.get("stop_hook_active"):
        return None
    info = meta(root, slug)
    if info.get("reported") == found:
        return None
    info["reported"] = found
    save_meta(root, slug, info)
    return {"decision": "block", "reason": "mycelium-extra task tracker, todo/{}.md: {}. This is said once.".format(
        slug, "; ".join(found))}


def on_start(root, event):
    if not os.path.isdir(state_path(root)):
        return None
    lines = []
    handoff = read_json(os.path.join(root, ".mycelium-extra", "resume.json"), {}).get("state") == "armed"
    for slug in [] if handoff else reversed(slugs(root)):  # an armed HANDOFF.md already says what is next
        text = read(task_path(root, slug))
        if not text or status_of(text) not in ("open", "waiting", "blocked"):
            continue
        waiting = [i for i in checklist(text) if not i["done"]]
        step = "next: {} {}".format(waiting[0]["number"], waiting[0]["text"]) if waiting else "no open box"
        needs = field(text, "Needs you")
        lines.append("- todo/{}.md ({}), {}{}".format(slug, status_of(text), step,
                                                     "; needs the user: " + needs if needs else ""))
        if len(lines) == 3:
            break
    summary = weekly(root)
    if summary:
        lines.append("- Last week's draft summary is in {}.".format(summary))
    if not lines:
        return None
    return context("SessionStart", "Open tasks (mycelium-extra task tracker):\n" + "\n".join(lines))


def on_end(root, event):
    slug = session_state(root, event.get("session_id")).get("task")
    if slug and os.path.isfile(task_path(root, slug)):
        notebook_entry(root, slug, refresh(root, slug))
    return None


ACTIONS = {"prompt": on_prompt, "pre": on_pre, "post": on_post, "stop": on_stop, "start": on_start, "end": on_end}


def main(argv):
    action = argv[-1] if argv else ""
    try:
        event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
        if not isinstance(event, dict) or action not in ACTIONS:
            return 0
        root = find_root(event.get("cwd") or os.getcwd())
        if not root or (action != "prompt" and os.path.exists(state_path(root, "off"))):
            return 0
        reply = ACTIONS[action](root, event)
    except Exception as err:  # the tracker records; it must never stop work
        print("task tracker: {}: {}".format(type(err).__name__, err), file=sys.stderr)
        return 0
    if reply:
        print(json.dumps(reply))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

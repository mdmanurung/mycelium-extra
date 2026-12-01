"""mycelium-extra plan-approval gate for Claude Code, Codex, and OpenCode hooks.

Usage (from hooks/hooks.json): gate.py stop | prompt | tool | post
Reads the hook JSON on stdin. Stdlib-only; runs on Python 3.12+.

Active only in a repository with .mycelium-extra/gate.json. It never emits
"allow": a command passes by the hook staying silent, so the user's own
permission prompts still apply. It catches mistakes; it is not security.

The Stop hook also pins the files on a plan's `Inputs:` line; the tool hook
blocks a launch whose pinned inputs changed; the post hook appends one run
receipt per gated run to .mycelium-extra/receipts.jsonl.

After `hints on`, the prompt and Stop hooks also suggest the command to run next.
`gate off` silences every hook in the repository until `gate on`; `/goal <condition>` silences them for
that session until Claude Code reports the goal met or failed, or `/goal clear`.
"""

import ast
import collections
import contextlib
import fnmatch
import functools
import glob
import importlib.util
import json
import math
import os
import posixpath
import re
import sys
import textwrap
import time

# Sibling modules resolve even when this file is loaded by path.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

# The shell tokenizer and the plan-table reader live in their own modules; every public name is re-exported
# here, so `gate.tokenize`, `gate.plan_table` and the rest keep working for tests and other modules.
from shellwords import (  # noqa: F401
    CD_LEAD, COMPOUND_CLOSE, COMPOUND_OPEN, CONTAINERS, DIRECT_LAUNCHERS, DURATION, HEAD_SKIP, LAUNCHERS, LOADS_FOLDER,
    MYCELIUM_SEES, NON_EXEC, PATHLIKE, PAYLOAD_FLAGS, PIPES, PLUGIN_ROOT_VAR, PY_IMPORT, RUNNERS,
    SBATCH_FLAGS, SCRIPT_EXT, SHELL_C, SHELLS, STRING_IMPORT, VALUE_FLAGS, WRAPPER_FLAGS, WRAPPER_OPERANDS, WRAPPER_OPTIONS,
    WRAPPER_PAIRS, WRAPPERS,
    FunctionScopes, UnknownFolder, Word, ansi_literal, bundled_option, cd_target, command_words, definition_name,
    expand_user, fed_segments, gated_rel, imported_modules, is_assignment, is_separator, lead_end, module_files,
    move_folder, moved, operand_exists, option_width, paths_in_text, physical_join, pipe_stage, read_scripts,
    reads_code, repo_relative,
    sbatch_script_named, scoped_segments, script_chdir, segments, shell_payload, split_option, substitutions, tokenize,
    wrapper_text)
from plantable import (  # noqa: F401
    MAX_SCRIPT_PINS, SOURCE_CITATION, TABLE_ROW, TABLE_RULE, covered_scripts, names_command, path_in_plan,
    plan_grants, plan_paths, plan_paths_in, plan_rows, plan_table, table_cells)

STATE_DIR = ".mycelium-extra"
SCHEMA_VERSION = 1  # integer marker on the frozen records this file writes (RC-23); readers never require it
# the folder name as a whole word: `.mycelium-extra-artifacts/` (UD-08) and `.mycelium-extras` are other folders
STATE_WORD = re.compile(re.escape(STATE_DIR) + r"(?![\w-])")
DEFAULTS = {
    "gated_paths": ["analysis/**", "nbs/**"],
    "gated_commands": ["sbatch", "snakemake", "nextflow"],
    "approval_hours": 24,
    "pin_hash_mb": 200,
    "pin_seconds": 5,
    "pin_scripts": True,
    "lint_before_run": False,
    "lint_before_stop": False,
    "card_coverage": True,
    "confirm_writes": False,
    "dev_packages": [],
    "scan_seconds": 5,
    "scan_mtime_filter": False,
    "planning_line": True,
    "where_mycelium": False,
}
SCAN_SECONDS = 5  # reading approvals; the PreToolUse hook is killed at 10 s. gate.json `scan_seconds` sets it
SCAN_SECONDS_DEFAULT = 5
SCAN_SECONDS_MAX = 8  # the hook is killed at 10 s; leave room to answer
TOOL_HASH_SECONDS = 8  # pin re-checks in one PreToolUse call, whatever `pin_seconds` says: a killed hook lets the call through
SCAN_MEMO = {}  # one approvals scan per process and folder state; every approval write path clears it
SCAN_NOTE = {}  # what the last timed-out scan saw, for the SCAN_TIMEOUT message
LAUNCH_SECONDS = 24 * 3600  # a launch record older than this belongs to a call that never reported back
EXPLORE_VAR = "MYCELIUM_EXTRA_EXPLORE"
APPROVE = re.compile(r"^\s*approve(?:\s+(?:plan|amendment|freeze))?(?:\s+([0-9a-f]{8}))?(?:\s+(\d{1,4}))?\s*[.!]?\s*$", re.IGNORECASE)
EXPLORE_GRANT = re.compile(r"^\s*(allow|stop)\s+explore(?:\s+([0-9a-f]{8}))?\s*[.!]?\s*$", re.IGNORECASE)
SEND_PACKET = re.compile(r"send packet ([0-9a-f]{12,64})")  # no looser than review_packet.py's consent check
CONFIRM_WRITE = re.compile(r"confirm write ([0-9a-f]{8})")
WRITE_CONSENT_HOURS = 1
VERIFY_WRITE = re.compile(r"scripts/verify\.py")
HINTS_TOGGLE = re.compile(r"^\s*hints (on|off)\s*[.!]?\s*$", re.IGNORECASE)
GATE_TOGGLE = re.compile(r"^\s*gate (on|off)\s*[.!]?\s*$", re.IGNORECASE)
GOAL = re.compile(r"^\s*/goal(?:\s+(.*\S))?\s*$", re.DOTALL)  # Claude Code's built-in /goal
GOAL_CLEAR = {"clear", "stop", "off", "reset", "none", "cancel"}
GOAL_TAIL_BYTES = 2 * 1024 * 1024
NEAR_COMMAND = re.compile(r"^\s*(approve|allow\s+explore|stop\s+explore|send\s+packet|hints|gate|card)\b",
                          re.IGNORECASE)  # a prompt that starts like a command but did not parse as one
HANDOFF_TOKENS = 120000  # context size at which the Stop hint suggests a handoff
# (pattern, command, condition); first match wins. "living": only where .living/ exists;
# "unplanned": only with no active approval. Specific rules go before the broad analysis one.
PROMPT_HINTS = [(re.compile(pattern, re.IGNORECASE), command, condition) for pattern, command, condition in (
    (r"\b(wrap up|hand ?off|new session|fresh session|continue later)\b", "/mycelium-extra:handoff", None),
    (r"\bnew analysis\b|\bscaffold", "/mycelium-extra:new-analysis", None),
    (r"\bwhich decisions?\b|\bconflicting decisions?\b|\bdecisions? (still )?binds?\b",
     "/mycelium-extra:decision-status", None),
    (r"\bsample (table|sheet)\b|\bcohort counts?\b", "/mycelium-extra:data-contract-check", None),
    (r"\b(brainstorm|ideas|what are we missing)\b", "/mycelium:ideas", "living"),
    (r"\bingest\b|\bregister (the |a )?data(set)?\b|\bnew data\b", "/mycelium:ingest", "living"),
    (r"\b(write[- ]?up|report)\b", "/mycelium:report", "living"),
    (r"\b(review|audit|sanity[- ]check)\b", "/mycelium:review", "living"),
    (r"\b(analy[sz]e|analysis|differential|pseudobulk|clustering|regression|enrichment|re-?run)\b",
     "/mycelium-extra:grill", "unplanned"),
)]
PLAN_STATUS = re.compile(
    r"^[\s>*_`]*plan status[\s*_`]*:[\s*_`]*(READY_WITH_ASSUMPTIONS|READY|DECISION_REQUIRED)[\s*_`.]*$",
    re.IGNORECASE | re.MULTILINE)
WRITE_ALL = {"rm", "rmdir", "mv", "tee", "touch", "truncate", "mkdir", "chmod", "chown", "shred",
             "unlink"}  # every path argument is written
WRITE_LAST = {"cp", "ln", "install", "rsync", "scp"}  # only the destination is written
WRITE_CODE = re.compile(
    r"""open\s*\([^)]*,\s*(mode\s*=\s*)?['"][^'"]*[wax+]|\.write(_text|_bytes|lines)?\s*\("""
    r"|\b(json|pickle)\.dump\s*\(|\bshutil\.\w+\s*\(|\bsubprocess\.|\bos\.system\s*\("
    r"|\bos\.(remove|unlink|rename|renames|replace|makedirs|mkdir|rmdir|removedirs|truncate|symlink"
    r"|link|chmod|mknod|open)\s*\(|\.(unlink|touch|mkdir|rmdir|rename|symlink_to|chmod)\s*\(|\bPath\s*\([^)]*\)\.replace\s*\("
    # ponytail: a bare `.replace(` is str.replace in most code, so only `Path(...).replace(` and os.replace count;
    # a Path held in a variable and replaced is missed
    r"|\b(writeLines|saveRDS|save|write\.(csv|table|delim)|write_(csv|tsv|delim|lines|json|rds)"
    r"|file\.(remove|rename|create|copy|append)|unlink|dir\.create|sink|system2?)\s*\("
    r"|\bcat\s*\([^)]*\bfile\s*=")
INPUTS_LINE = re.compile(r"^[\s>*_`-]*inputs[\s*_`]*:(.*)$", re.IGNORECASE | re.MULTILINE)
OUTPUTS_LINE = re.compile(r"^[\s>*_`-]*outputs[\s*_`]*:(.*)$", re.IGNORECASE | re.MULTILINE)
OUTPUT_WORD = re.compile(r"[\w./~*?\[\]-]+")
OUTPUT_SHORTHAND = re.compile(r"(?<![^\s`(,])(?:\u2026|\.\.\.)[^\s`,;()]*")  # `…_x.csv`: a prefix left out
OUTPUT_BRACES = re.compile(r"[^\s`,;()]*\{[^\s`;()]*")
MAX_OUTPUT_WORDS = 200
MAX_FOLDER_FILES = 5000
MAX_OBSERVED_OUTPUTS = 200  # declared output files watched around one launch; more and the observation is skipped
MAX_SNAPSHOT = 256 * 1024  # bytes; a larger script is pinned, but a change shows hashes only
DIFF_LINES = 30  # lines of diff on one approval card
LOCKFILES = ("renv.lock", "pixi.lock", "uv.lock", "poetry.lock", "Pipfile.lock", "conda-lock.yml",
             "environment.yml", "environment.yaml", "requirements.txt", "Manifest.toml")
ENV_LINE = re.compile(
    r"^\s*(module\s+(load|add|purge|use|restore)\b|(conda|mamba|micromamba)\s+activate\b"
    r"|(source|\.)\s+\S*activate\b|pixi\s+(run|shell)\b|(apptainer|singularity)\s+(exec|run|shell)\b"
    r"|export\s+(PATH|PYTHONPATH|R_LIBS\w*|CONDA_\w+)=)")
HOOK_ENV = ("CONDA_DEFAULT_ENV", "CONDA_PREFIX", "VIRTUAL_ENV", "PIXI_ENVIRONMENT_NAME")
JOB_ID = re.compile(r"Submitted batch job (\d+)")
PARSABLE_ID = re.compile(r"^[ \t]*(\d+)(?:;[\w.-]+)?[ \t\r]*$", re.MULTILINE)  # never `\s`: a run of newlines is quadratic
NF_RUN_NAME = re.compile(r"Launching [^\n]{0,300}?\[([a-z]+_[a-z]+)\]")  # bounded: a long line of `Launching` is quadratic
GIT_TIMEOUT = 3
# ---------------------------------------------------------------- setup

def find_root(cwd):
    path = os.path.abspath(cwd or ".")
    while True:
        if os.path.isfile(os.path.join(path, STATE_DIR, "gate.json")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def _number(value):  # 0 is allowed: `approval_hours: 0` expires every approval, `pin_seconds: 0` skips hashing
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return False
    try:  # a huge integer is finite but cannot be converted to a float
        return math.isfinite(value) and value >= 0
    except OverflowError:
        return False


# numeric key -> (what it accepts, test); an invalid value is replaced by its default and named in a notice, as
# `max_runs_per_approval` is, instead of aborting the hook. Mirrors CONFIG_RULES in skills/init/scripts/gate_init.py.
CONFIG_CHECKS = (
    ("gated_paths", "a list of strings", lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v)),
    ("gated_commands", "a list of strings", lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v)),
    ("confirm_writes", "true or false", lambda v: isinstance(v, bool)),
    ("dev_packages", "a list of strings", lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v)),
    ("approval_hours", "a number of 0 or more", _number),
    ("pin_hash_mb", "a number of 0 or more", _number),
    ("pin_seconds", "a number of 0 or more", _number),
    ("scan_seconds", "a number of 0 or more (used between 1 and 8)", _number),
    ("scan_mtime_filter", "true or false", lambda v: isinstance(v, bool)),
    ("planning_line", "true or false", lambda v: isinstance(v, bool)),
    ("where_mycelium", "true or false", lambda v: isinstance(v, bool)),
)


def load_config(root):
    """The settings, with defaults; `_notices` lists each invalid value found and what is used instead."""
    with open(os.path.join(root, STATE_DIR, "gate.json"), encoding="utf-8") as handle:
        config = dict(DEFAULTS)
        loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise ValueError("gate.json must be a JSON object")
        config.update(loaded)
    notices = []
    for key, wants, ok in CONFIG_CHECKS:
        if not ok(config[key]):
            notices.append('mycelium-extra gate: "{}" in gate.json must be {}; using the default ({}).'.format(
                key, wants, json.dumps(DEFAULTS[key])))
            config[key] = DEFAULTS[key]
    if config.get("on_error", "allow") not in ("allow", "deny"):
        notices.append('mycelium-extra gate: "on_error" in gate.json must be "allow" or "deny"; allowing.')
    config["_notices"] = notices
    return config


def state_path(root, *parts):
    return os.path.join(root, STATE_DIR, *parts)


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return default


def lint_tools(root):
    """(scilintr, rscript): the paths `gate_init.py --tools` recorded in .mycelium-extra/tools.json,
    else the bare names, looked up on PATH."""
    tools = read_json(state_path(root, "tools.json"), {})
    tools = tools if isinstance(tools, dict) else {}
    return tools.get("scilintr") or "scilintr", tools.get("rscript") or "Rscript"


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "{}.{}.tmp".format(path, os.getpid())  # parallel hooks never share a temp file
    try:
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):  # a failed write leaves no partial temp file
            os.unlink(tmp)


def emit(payload):
    if payload:
        json.dump(payload, sys.stdout)
        sys.stdout.write("\n")


def safe_session(session_id):
    """A state-file name for a session id. Two ids that sanitise to one name must not share one file, so an id
    with a character outside [A-Za-z0-9_-] keeps a short hash of the exact id. A missing id is `unknown`: its
    state is shared by every session without one, which the approval message says rather than imply otherwise."""
    if not session_id:
        return "unknown"
    name = re.sub(r"[^A-Za-z0-9_-]", "_", session_id)
    return name if name == session_id else "{}-{}".format(name, sha256(session_id.encode("utf-8")).hexdigest()[:8])


def append_line(path, record):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    line = json.dumps(record, sort_keys=True) + "\n"
    prefix = ""
    try:  # a crash can leave a half-written last line; start a new one so this record is not swallowed
        with open(path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            if handle.tell():
                handle.seek(-1, os.SEEK_END)
                if handle.read(1) != b"\n":
                    prefix = "\n"
    except OSError:
        pass
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(prefix + line)


def hash_budget(config, most=None):
    """Bytes this hook call may still read to hash files, and when it must stop: `pin_seconds`, or `most`
    seconds when that is shorter. Hooks time out at 10-30 s, and data often sits on a network filesystem."""
    seconds = float(config["pin_seconds"])
    if most is not None:
        seconds = min(seconds, most)
    return {"bytes": float(config["pin_hash_mb"]) * 1024 * 1024, "deadline": time.time() + seconds}


def listing(items, limit=10):
    items = list(items)
    return ", ".join(items[:limit]) + (" ..." if len(items) > limit else "")


# ---------------------------------------------------------------- fingerprints

def sha256(data=b""):
    import hashlib  # here, not at the top: most hook calls never hash
    return hashlib.sha256(data)


def sha256_file(path, deadline=None):
    """The file's sha256, or None if the deadline passes first."""
    digest = sha256()
    import stat
    if not stat.S_ISREG(os.stat(path).st_mode):  # a FIFO or device blocks open() or never ends: not a file to hash
        return None
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            if deadline is not None and time.time() >= deadline:
                return None
            digest.update(block)
    return digest.hexdigest()


def fingerprint(path, budget, pin=None):
    """Fingerprint a file or folder. A file gets a sha256 while the byte and time
    budget last, else size and mtime; given the pin it is compared with, it is
    hashed only if the pin was and the sizes still match. When the budget runs out before such a re-hash,
    the record says so (`unhashed`) and compares by size and mtime in nanoseconds."""
    try:
        info = os.stat(path)
    except OSError:
        return {"missing": True}
    if os.path.isdir(path):
        return folder_fingerprint(path, budget)
    if path.endswith(".ipynb") and info.st_size <= budget["bytes"] and time.time() < budget["deadline"]:
        text = notebook_code(path)  # executing a notebook rewrites its outputs, not its code
        if text is not None:
            return {"size": len(text), "mtime": int(info.st_mtime), "sha256": sha256(text).hexdigest()}
    record = {"size": info.st_size, "mtime": int(info.st_mtime), "mtime_ns": info.st_mtime_ns}
    wanted = pin is None or ("sha256" in pin and pin.get("size") == info.st_size)
    if wanted and info.st_size <= budget["bytes"] and time.time() < budget["deadline"]:
        try:
            digest = sha256_file(path, budget["deadline"])
        except OSError:  # no read permission: the file is real, its content is not pinned
            return {"skipped": "unreadable"}
        if digest:
            record["sha256"] = digest
            budget["bytes"] -= info.st_size
    if pin is not None and wanted and "sha256" not in record:
        record["unhashed"] = "byte limit" if info.st_size > budget["bytes"] else "time limit"
    return record


def notebook_code(path):
    """A notebook's code-cell sources as bytes, or None if it cannot be read as one."""
    try:
        with open(path, encoding="utf-8") as handle:
            cells = json.load(handle)["cells"]
        sources = ["".join(c["source"]) if isinstance(c["source"], list) else c["source"]
                   for c in cells if c.get("cell_type") == "code"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return "\n# ---- cell ----\n".join(sources).encode("utf-8")


def script_text(path):
    """What a script is pinned by: its bytes, or a notebook's code cells. None if unreadable."""
    if path.endswith(".ipynb"):
        text = notebook_code(path)
        if text is not None:
            return text
    try:
        with open(path, "rb") as handle:
            return handle.read(MAX_SNAPSHOT + 1)
    except OSError:
        return None


def folder_fingerprint(path, budget):
    """Names, sizes, and mtimes of the files under a folder; contents are not read.
    Past the deadline the folder is skipped, since a partial listing proves nothing."""
    skipped = {"folder": True, "skipped": "time limit"}
    lines = []
    for folder, dirs, files in os.walk(path):
        dirs.sort()
        for name in sorted(files):
            if time.time() >= budget["deadline"]:
                return skipped
            full = os.path.join(folder, name)
            try:
                info = os.stat(full)
            except OSError:
                continue
            lines.append("{}\t{}\t{}".format(os.path.relpath(full, path), info.st_size, int(info.st_mtime)))
            if len(lines) >= MAX_FOLDER_FILES:
                break
        if len(lines) >= MAX_FOLDER_FILES:
            break
    text = "\n".join(lines).encode("utf-8", "surrogateescape")
    record = {"folder": True, "files": len(lines), "listing_sha256": sha256(text).hexdigest()}
    if len(lines) >= MAX_FOLDER_FILES:
        record["truncated"] = True
    return record


def method(record):
    if record.get("missing"):
        return "missing"
    if record.get("skipped"):
        return "not pinned: " + record["skipped"]
    if record.get("folder"):
        return "folder listing"
    return "sha256" if "sha256" in record else "size+mtime"


def describe(record):
    if record.get("missing"):
        return "missing"
    if record.get("skipped"):
        return "not fingerprinted (" + record["skipped"] + ")"
    if record.get("folder"):
        return "{} files, listing {}".format(record["files"], record["listing_sha256"][:12])
    if "sha256" in record:
        return "sha256 {}".format(record["sha256"][:12])
    return "size {}, mtime {}".format(record["size"], record["mtime"])


def unchanged(pin, now):
    """Whether two fingerprints agree. A skipped one cannot disagree; callers
    that must say so check `skipped` first."""
    if pin.get("skipped") or now.get("skipped"):
        return True
    if pin.get("missing") or now.get("missing"):
        return bool(pin.get("missing")) == bool(now.get("missing"))
    if pin.get("folder") or now.get("folder"):
        return pin.get("listing_sha256") == now.get("listing_sha256")
    if pin.get("size") != now.get("size"):
        return False
    if "sha256" in pin and "sha256" in now:
        return pin["sha256"] == now["sha256"]
    if "mtime_ns" in pin and "mtime_ns" in now:  # pins from before 0.36.3 hold whole seconds only
        return pin["mtime_ns"] == now["mtime_ns"]
    return pin.get("mtime") == now.get("mtime")


# ---------------------------------------------------------------- command parsing

def classify(tokens, root, cwd, config):
    """Return (explore, gated_label or None, [gated repo paths], cwd) for one segment; cwd is the folder the
    command runs in, after any folder option of a wrapper (`env -C DIR`). If that folder cannot be resolved it
    is an UnknownFolder, and a script or gated command in it is read twice (relative to the outer folder and
    to the repo root): `.readings` of the returned folder lists the second reading."""
    result = _classify(tokens, root, cwd, config)
    folder = result[3]
    if not isinstance(folder, UnknownFolder) or result[1] == "recurse":
        return result
    other = _classify(tokens, root, UnknownFolder(root, folder.raw), config)
    found = [(r[1], r[2]) for r in (result, other) if r[1]]
    if not found:
        return result
    if len(found) == 2 and found[0] == found[1]:
        found.pop()
    return (result[0] or other[0], found[0][0], found[0][1], UnknownFolder(folder, folder.raw, found[1:]))


MYCELIUM_POINTER = re.compile(r"^\$\(cat\s+((?:\.\.?/)*)\.mycelium/plugin-root\)(?=/)")


def mycelium_pointer(value, root, cwd):
    """`$(cat .mycelium/plugin-root)/x`: Mycelium 0.10+ runs its own helpers through this pointer file. Read it, and
    return the path it names when that is an absolute folder outside the repository, like `${CLAUDE_PLUGIN_ROOT}/x`;
    otherwise return the word unchanged, so it stays an unresolved expansion."""
    found = MYCELIUM_POINTER.match(value)
    if not found:
        return value
    pointer = os.path.normpath(os.path.join(cwd, found.group(1), ".mycelium", "plugin-root"))
    if pointer != os.path.normpath(os.path.join(root, ".mycelium", "plugin-root")):
        return value
    try:
        with open(pointer, encoding="utf-8") as handle:
            target = handle.read(4096).strip()
    except (OSError, ValueError):
        return value
    if not os.path.isabs(target) or not os.path.isdir(target):
        return value
    inside = os.path.relpath(os.path.realpath(target), os.path.realpath(root))
    if inside == "." or not inside.startswith(".."):
        return value
    return target + value[found.end():]


def _classify(tokens, root, cwd, config, info=None):
    """`info`, if given, gets "head": the index of the program in `tokens` once wrappers and assignments are skipped."""
    explore = False
    i = 0
    while i < len(tokens) and (tokens[i] in HEAD_SKIP or is_assignment(tokens[i])):
        if tokens[i] == EXPLORE_VAR + "=1":
            explore = True
        step = 2 if tokens[i] == "function" else 1  # `function NAME { ...`: the name is not the command
        if is_assignment(tokens[i]) and tokens[i].count("`") % 2:  # x=`cmd args`: the words up to the closing backtick
            step = next((j - i + 1 for j in range(i + 1, len(tokens)) if "`" in tokens[j]), 1)  # are its value
        i += step
    previous, wrapper, unknown = "", None, False
    lead, shell_mode = 0, False  # operands still to skip before the command; `sudo -s CMD`: CMD is shell text
    while i < len(tokens):
        word = os.path.basename(tokens[i])
        if word == "command" and tokens[i + 1:i + 2] in (["-v"], ["-V"]):
            return explore, None, [], cwd  # looks the name up, runs nothing
        if wrapper_text(tokens, i) is not None:  # `su USER -c CMD`, `flock LOCK -c CMD`: CMD is shell text
            return explore, "recurse", [wrapper_text(tokens, i)], cwd
        flag, inline = split_option(tokens[i], WRAPPER_OPTIONS.get(wrapper, ((), ()))[0])
        letters = ""
        if not flag:  # `sudo -nu bob CMD`: flags bundled in front of an option with a value
            letters, flag, inline = bundled_option(tokens[i], wrapper)
        if wrapper in ("mpirun", "mpiexec") and tokens[i] == ":":  # MPMD: `mpirun -n 4 : -n 2 CMD`
            previous, unknown, i = "", False, i + 1
            continue
        if flag:  # a known option of the wrapper: its value is not the command
            step = option_width(wrapper, flag, inline)
            if wrapper == "sudo" and letters and set(letters) & set("si"):
                shell_mode = True  # `sudo -iu bob CMD`: CMD is shell text
            value = inline if inline is not None else (tokens[i + 1] if i + 1 < len(tokens) else None)
            if wrapper == "taskset" and flag in ("-c", "--cpu-list"):
                lead = 0  # `taskset -c LIST CMD`: the list was the option's value, no mask comes before CMD
            if wrapper == "env" and flag in ("-S", "--split-string") and value:
                return explore, "recurse", [" ".join([value] + tokens[i + step:])], cwd
            if value and flag in WRAPPER_OPTIONS[wrapper][1]:
                cwd = move_folder(cwd, value)
            previous, unknown, i = "", False, i + step
            continue
        if shell_mode and not tokens[i].startswith("-") and not is_assignment(tokens[i]):
            return explore, "recurse", [" ".join(tokens[i:])], cwd
        if (lead and not tokens[i].startswith("-") and not is_assignment(tokens[i]) and word not in WRAPPERS
                and not RUNNERS.match(word) and word not in config["gated_commands"]):
            lead, i = lead - 1, i + 1  # `flock LOCK CMD`, `chroot ROOT CMD`: the operand is not the command
            continue
        if word in CONTAINERS:  # `singularity exec --bind a:b IMG python3 x.py`: read the command after the image
            for j in range(i + 1, len(tokens)):
                if RUNNERS.match(os.path.basename(tokens[j])) or os.path.basename(tokens[j]) in config["gated_commands"]:
                    import shlex
                    return explore, "recurse", [" ".join(shlex.quote(t) for t in tokens[j:])], cwd
            return explore, None, [], cwd
        if (RUNNERS.match(word) or word in config["gated_commands"] or word in ("eval", "find", "tmux", "ssh", "trap")
                or re.search(r"[$`]", tokens[i]) and "/" not in tokens[i]):  # `$p x.py`: an unresolved command
            break
        if "/" in tokens[i] and not is_assignment(tokens[i]) and not (
                word in WRAPPERS and gated_rel(root, cwd, tokens[i], config) is None):
            break  # a path, unless it is an assignment value or names a wrapper (`/usr/bin/env`)
        if (word in WRAPPERS or tokens[i].startswith("-") or
                (previous in VALUE_FLAGS and previous not in WRAPPER_FLAGS.get(wrapper, ()))
                or tokens[i].isdigit() or DURATION.match(tokens[i])
                or is_assignment(tokens[i])):
            if tokens[i] == EXPLORE_VAR + "=1":
                explore = True
            if word in WRAPPERS and word != "run":
                wrapper, lead = word, WRAPPER_OPERANDS.get(word, 0)
            if wrapper == "sudo" and tokens[i] in ("-s", "--shell", "-i", "--login"):
                shell_mode = True
            # an option may take the next word as its value; `-oL` carries its own, and `--x=v` too
            unknown = (wrapper is not None and tokens[i].startswith("-") and "=" not in tokens[i]
                       and tokens[i] not in WRAPPER_FLAGS.get(wrapper, ())
                       and (tokens[i].startswith("--") or len(tokens[i]) == 2))
            previous = tokens[i]
            i += 1
            continue
        # a word after an option this reader does not know may be that option's value: skip it
        # when a runner or gated command follows with no other option between (`grep -rn python x/`
        # is a grep, not a hidden python), rather than call the segment ungated
        if unknown:
            later = [j for j, t in enumerate(tokens[i + 1:], i + 1)
                     if RUNNERS.match(os.path.basename(t)) or os.path.basename(t) in config["gated_commands"]]
            if later:  # the wrapper's unknown options held values; the runner after them is the command
                unknown, i = False, later[0]
                continue
        launched = unknown_launcher(tokens, i, config)
        if launched:
            return explore, "recurse", [launched], cwd
        return explore, None, [], cwd
    if i >= len(tokens):
        return explore, None, [], cwd
    head, rest = tokens[i], tokens[i + 1:]
    if info is not None:
        info["head"] = i
    word = os.path.basename(head)
    paths = []
    def script_rel(token, direct=False):
        if not isinstance(cwd, UnknownFolder):
            return gated_rel(root, cwd, token, config)
        # in an unknown folder any script counts, not only one under a gated path: the folder may be one
        return repo_relative(root, cwd, token) if direct or SCRIPT_EXT.search(token) else None
    # the plugin's launcher (`sh <plugin>/hooks/py.sh|mxpy [--hook] ARGS`) runs `python3 ARGS`; a gated py.sh stays a script
    if word in SHELLS and rest and os.path.basename(rest[0]) in LAUNCHERS and not script_rel(rest[0], True):
        word, rest = "python3", rest[2:] if rest[1:2] == ["--hook"] else rest[1:]
    # the same launcher called directly (`<plugin>/hooks/mxpy ARGS`, no `sh`: the form Mycelium's detector ignores)
    elif word == "mxpy" and not script_rel(head, True):
        word, rest = "python3", rest[1:] if rest[:1] == ["--hook"] else rest
    for j, token in enumerate(rest):
        if token == "<" and j + 1 < len(rest):
            rel = gated_rel(root, cwd, rest[j + 1], config)
            if rel:
                paths.append(rel)
    if word in config["gated_commands"]:
        wraps = [t.split("=", 1)[1] for t in rest if t.startswith("--wrap=")]
        wraps += [rest[j + 1] for j, t in enumerate(rest) if t == "--wrap" and j + 1 < len(rest)]
        # sbatch's job folder (`-D DIR`, `--chdir DIR`) is where the job runs, not code it runs.
        folder = [j + 1 for j, t in enumerate(rest) if word == "sbatch" and t in ("-D", "--chdir")]
        # only an operand that names something on disk can be code: option values (`--cores 1`), redirect pieces
        # (`2`, `>&1`), Snakemake rule names and `--config k=v` pairs name none and are not unplanned scripts.
        # An unresolved folder keeps the old reading, as any operand may be a script there.
        paths += [p for p in (gated_rel(root, cwd, t, config) for j, t in enumerate(rest)
                              if not t.startswith("-") and j not in folder
                              and (isinstance(cwd, UnknownFolder) or operand_exists(cwd, t))) if p]
        return explore, word, paths + ["wrap:" + w for w in wraps], cwd
    if word == "eval":  # `eval "python analysis/x.py"`: the arguments are the command, as writes_state reads them
        return explore, "recurse", [" ".join(rest)], cwd
    if word == "trap":  # `trap 'python analysis/x.py' EXIT`: the first operand is a command line the shell runs later
        operands = [t for t in rest if t != "--"]
        while operands and operands[0].startswith("-") and operands[0] != "-":  # `-p`, `-l`: they list traps
            operands.pop(0)
        if operands and operands[0] != "-" and not operands[0].isdigit():
            return explore, "recurse", [operands[0]], cwd
        return explore, None, [], cwd
    if word == "find":  # `find DIR -exec CMD {} \;`: CMD runs once per file; `{}` is an operand the gate cannot resolve
        for k, token in enumerate(rest):
            if token in ("-exec", "-execdir", "-ok", "-okdir"):
                payload = [t for t in rest[k + 1:] if t != "+"]
                return explore, "recurse", [" ".join(payload)], cwd
        return explore, None, [], cwd
    if word == "tmux" and rest:  # the shell command is the last operand of a session, window or pane command
        if rest[0] in ("new", "new-session", "new-window", "neww", "split-window", "splitw", "respawn-pane",
                       "respawn-window", "send-keys", "send"):
            operands, skip = [], False
            for token in rest[1:]:
                if skip:
                    skip = False
                elif token.startswith("-"):
                    skip = token in ("-s", "-n", "-t", "-c", "-x", "-y", "-e", "-F", "-f", "-S", "-N", "-l")
                elif token not in ("Enter", "C-m", "KPEnter"):
                    operands.append(token)
            if operands:
                return explore, "recurse", [" ".join(operands) if rest[0] in ("send-keys", "send") else operands[-1]], cwd
        return explore, None, [], cwd
    if word == "ssh" and rest:  # `ssh HOST CMD...`: on a shared filesystem CMD names this repository's paths
        skip = False
        for k, token in enumerate(rest):
            if skip:
                skip = False
            elif token.startswith("-"):
                skip = len(token) == 2 and token[1] in "pliocJFLRDWbcmeESQB"
            else:  # the host
                return (explore, "recurse", [" ".join(rest[k + 1:])], cwd) if rest[k + 1:] else (explore, None, [], cwd)
        return explore, None, [], cwd
    if re.match(r"^(\$\(.*\)|`.*`)$", head, re.S):  # `$(cat analysis/run.sh)`: what the command prints runs as shell code
        fed = [r for inner in substitutions(head) for r in read_scripts(root, cwd, inner, config)]
        if fed:
            return explore, "bash", fed, cwd
    if re.search(r"[$`]", head) and "/" not in head:  # `$p analysis/x.py`: an unresolved command on a gated script
        named = [r for r in (gated_rel(root, cwd, t, config) for t in rest) if r and SCRIPT_EXT.search(r)]
        if named:
            return explore, head, named, cwd
    if RUNNERS.match(word):
        positional = None
        skip = False
        # `PYTHONPATH=analysis python3 -c 'import a'`: the shell puts those folders on the module search path
        search = [d for t in tokens[:i] if t.startswith("PYTHONPATH=") for d in t.split("=", 1)[1].split(":") if d]
        for j, token in enumerate(rest):
            if skip:
                skip = False
                continue
            if token.startswith("<(") and token.endswith(")"):  # `bash <(cat analysis/run.sh)`: that output is the script
                paths += [r for inner in substitutions(token) for r in read_scripts(root, cwd, inner, config)]
                continue
            if token in ("<", ">", ">>", "<<", "<<-") or re.match(r"^\d?>&?\d*$", token):
                skip = token in ("<", ">", ">>", "<<", "<<-") or token.endswith(">")
                continue
            if word in SHELLS and re.match(r"^-[A-Za-z]*c[A-Za-z]*$", token) and shell_payload(rest, j) is not None:
                return explore, "recurse", [shell_payload(rest, j)], cwd
            if (token in ("-c", "-e", "--eval") or token == "<<<" and word not in SHELLS) and j + 1 < len(rest):
                paths += paths_in_text(root, cwd, rest[j + 1], config, search)
                skip = True
                continue
            if token == "-m" and j + 1 < len(rest):
                module = rest[j + 1]
                dotted = module.replace(".", "/")
                if word.startswith("python") and (module in config["gated_commands"]
                                                 or module.split(".")[0] in config["gated_commands"]):
                    return explore, module.split(".")[0], paths, cwd  # `python -m snakemake` runs the gated tool
                rel = gated_rel(root, cwd, dotted + ".py", config) or gated_rel(root, cwd, dotted, config)
                if rel:
                    paths.append(rel)
                paths += [r for r in module_files(root, cwd, dotted, config, search) if r not in paths]
                skip = True
                continue
            value = token.split("=", 1)[1] if token.startswith("-") and "=" in token else token
            if token.startswith("-") and value == token:
                continue
            first = positional is None and not token.startswith("-")
            if first:
                positional = token
            value = re.sub(r"^~-(?=/|$)", "$OLDPWD", value)  # `~-` is the previous folder, which the gate cannot resolve
            value = mycelium_pointer(value, root, cwd)
            rel = script_rel(value)
            if (rel is None and (first or SCRIPT_EXT.search(value)) and (re.search(r"[$`]", value) or value == "{}")
                    and not PLUGIN_ROOT_VAR.match(value)):
                # an operand the shell expands (`$f`, `$(ls ...)`) is unresolved: it is read as written, which no
                # plan covers, unless the expansion is `$PWD`/`$HOME`, which resolve
                value = re.sub(r"\$(?:\{(PWD|HOME)\}|(PWD|HOME)(?![A-Za-z0-9_]))",
                               lambda m: cwd if "PWD" in m.group(0) else os.path.expanduser("~"), value)
                rel = script_rel(value) if not (re.search(r"[$`]", value) or value == "{}") else (
                    repo_relative(root, cwd, value) or value)
            if rel and (first or SCRIPT_EXT.search(rel) or word in ("jupyter", "papermill", "quarto")):
                paths.append(rel)
        if word == "quarto" and positional in ("render", "preview") and any(r.endswith(".qmd") for r in paths) and all(
                static_quarto(root, r) if r.endswith(".qmd") else not SCRIPT_EXT.search(r) for r in paths):
            paths = []  # every document is markdown-engine (static_quarto) and nothing else is a script: nothing executes
        return explore, (word if paths else None), paths, cwd
    head = mycelium_pointer(head, root, cwd)
    if "/" in head and re.search(r"[$`]", head) and not PLUGIN_ROOT_VAR.match(head):
        # a script run through a variable (`"$PWD/analysis/x/run.sh"`, `$ROOT/analysis/x/run.sh`): `$PWD` and `$HOME`
        # resolve; any other variable is unresolved and is read as written when a gated path follows it
        value = re.sub(r"\$(?:\{(PWD|HOME)\}|(PWD|HOME)(?![A-Za-z0-9_]))",
                       lambda m: cwd if "PWD" in m.group(0) else os.path.expanduser("~"), head)
        rel = script_rel(value, True)
        if rel is None and re.search(r"[$`]", value):
            after = re.sub(r"^(?:\$\{[^}]*\}|\$\w+|`[^`]*`|\$\([^)]*\))", "", value).lstrip("/")
            if after != value and gated_rel(root, root, after, config):
                rel = repo_relative(root, cwd, value) or value
        return explore, (head if rel else None), ([rel] if rel else []), cwd
    rel = script_rel(head, "/" in head)
    return explore, (head if rel else None), ([rel] if rel else []), cwd


def unknown_launcher(tokens, i, config):
    """The command line an unknown program at tokens[i] launches, or None. A runner or gated command later in
    its words (`mpirun -n 4 python x.py`, `git bisect run python x.py`), or a runner inside a payload option's
    value (`su -c 'python x.py'`, `git rebase -x 'python x.py'`), is read as launched; a program in NON_EXEC
    runs none of its operands. This is C3 as the user settled it (roadmap 19, grill Q1 and Q5): a runner word or
    payload follows, or a program in DIRECT_LAUNCHERS names a script before any reader. Any other covered
    script straight after an unknown program is not read as run."""
    import shlex
    word = os.path.basename(tokens[i])
    rest = tokens[i + 1:]
    if word == "git":  # git runs a command only through these forms
        if rest[:2] == ["bisect", "run"]:
            return " ".join(shlex.quote(t) for t in rest[2:]) or None
        if rest[:2] == ["submodule", "foreach"]:
            return rest[-1] if len(rest) > 2 else None
        payload = [rest[k + 1] for k, t in enumerate(rest[:-1]) if t in ("-x", "--exec")]
        payload += [t.split("=", 1)[1] for t in rest if t.startswith("--exec=")]
        return payload[0] if payload and rest[:1] == ["rebase"] else None
    if word in NON_EXEC:
        return None
    for k, token in enumerate(rest):
        flag, inline = split_option(token, PAYLOAD_FLAGS)
        value = inline if inline is not None else (rest[k + 1] if flag and k + 1 < len(rest) else None)
        if value and any(RUNNERS.match(os.path.basename(t)) or os.path.basename(t) in config["gated_commands"]
                         for t in value.split()):
            return value
    for k, token in enumerate(rest):
        name = os.path.basename(token)
        if (RUNNERS.match(name) and name not in ("source", ".")) or name in config["gated_commands"]:
            return " ".join(shlex.quote(t) for t in rest[k:])
    if word in DIRECT_LAUNCHERS:
        if word == "perf" and rest[:1] in (["stat"], ["record"], ["trace"]):
            rest = rest[1:]  # perf's own subcommand, not a reader (`perf stat ./x.sh`)
        for k, token in enumerate(rest):
            if os.path.basename(token) in NON_EXEC:
                return None
            if not token.startswith("-") and SCRIPT_EXT.search(token):
                return " ".join(shlex.quote(t) for t in rest[k:])
    return None


def static_quarto(root, rel):
    """True for a .qmd whose front matter says `engine: markdown` (no cell executes) with no `_quarto.yml`
    between it and the repository root (a project file can add pre-render scripts)."""
    if not rel.endswith(".qmd"):
        return False
    path = os.path.join(root, rel)
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            head = handle.read(4096)
    except OSError:
        return False
    match = re.match(r"\A---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", head, re.S)
    if not match or not re.search(r"^engine:\s*markdown\s*$", match.group(1), re.M):
        return False
    folder = os.path.dirname(path)
    while True:
        if os.path.exists(os.path.join(folder, "_quarto.yml")) or os.path.exists(os.path.join(folder, "_quarto.yaml")):
            return False
        if os.path.realpath(folder) == os.path.realpath(root) or os.path.dirname(folder) == folder:
            return True
        folder = os.path.dirname(folder)


def job_cwd(tokens, cwd):
    """Where an sbatch job runs: its `-D`/`--chdir` folder, relative to where sbatch ran."""
    args = after_word(tokens, "sbatch")
    folders = flag_values(args, ("-D", "--chdir")) + [t[2:] for t in args if t.startswith("-D") and len(t) > 2]
    return move_folder(cwd, folders[-1]) if folders else cwd


def note_copies(tokens, root, cwd, config, copies):
    """Record the gated scripts one segment copies, moves, links or redirects out (`cp analysis/a.py /tmp/b.py`,
    `ln -s ../analysis/a.py scripts/z.py`, `cat analysis/a.py > /tmp/b.py`) in `copies`, keyed by the new path.
    Running the new path later in the same command is a run of the original; nothing tracks it across calls."""
    plain = tokens[next((k for k, t in enumerate(tokens) if not is_assignment(t)), len(tokens) - 1):]
    word = os.path.basename(plain[0])
    if RUNNERS.match(word) or word in config["gated_commands"]:
        return
    sources, dests = [], []
    if word in ("cp", "mv", "ln", "install"):
        operands, folder = [], None
        for k, t in enumerate(plain[1:], 1):
            if t in ("-t", "--target-directory") and k + 1 < len(plain):
                folder = plain[k + 1]
            elif t.startswith("--target-directory="):
                folder = t.split("=", 1)[1]
            elif not t.startswith("-") and (k < 2 or plain[k - 1] not in ("-t", "--target-directory")):
                operands.append(t)
        if folder is not None:
            sources, dests = operands, [folder]
        elif len(operands) >= 2:
            sources, dests = operands[:-1], [operands[-1]]
        symbolic = word == "ln" and any(t == "--symbolic" or re.match(r"^-[A-Za-z]*s[A-Za-z]*$", t) for t in plain[1:])
    else:
        symbolic = False
        for k, t in enumerate(plain[:-1]):
            if t in (">", ">>", ">|"):
                dests.append(plain[k + 1])
        sources = [t for t in plain[1:] if t not in dests]
    for dest in dests:
        target = os.path.normpath(os.path.join(cwd, expand_user(cwd, dest)))
        for source in sources:
            # a symbolic link's text is read from the link's folder; other copies read it from where they ran
            for base in ((os.path.dirname(target), cwd) if symbolic else (cwd,)):
                rel = gated_rel(root, base, source, config)
                if rel and SCRIPT_EXT.search(rel):
                    copies[target] = copies[os.path.join(target, os.path.basename(source))] = rel
                    break


def stdin_cwd(reader, text, cwd):
    """The folder code on stdin runs in: a shell's is the current one; an sbatch job script's is its `-D` or
    `--chdir` option, else its own `#SBATCH -D` line."""
    if os.path.basename(reader[0]) != "sbatch":
        return cwd
    folder = job_cwd(reader, cwd)
    return folder if folder != cwd or not script_chdir(text) else move_folder(cwd, script_chdir(text))


def program_tokens(tokens, root, cwd, config):
    """The segment from its program on, wrappers and assignments skipped (`nohup bash`, `env X=1 sbatch`)."""
    info = {}
    _classify(tokens, root, cwd, config, info)
    return tokens[info["head"]:] if "head" in info else tokens


def analyse_command(command, root, cwd, config):
    """Yield (explore, label, paths, segment, tokens, cwd) for each gated segment."""
    bodies = []
    parts = list(scoped_segments(command, bodies))
    virtual_cwd, stack, dirs = cwd, [], []  # stack: folders saved on `(`; dirs: folders saved on `pushd`
    pythonpath, copies = "", {}  # PYTHONPATH exported so far; gated scripts copied to a path, for a later run of the copy
    feeds, functions = {}, FunctionScopes()  # feeds: segment index -> the texts piped into it
    for index, (tokens, opened, closed, own, before) in enumerate(parts):
        for _ in range(closed):
            virtual_cwd = stack.pop() if stack else virtual_cwd
        for _ in range(opened):
            stack.append(virtual_cwd)
        plain = command_words(tokens)  # `CDPATH=. cd DIR`, `then cd DIR`, `time cd DIR` move like `cd DIR`
        virtual_cwd = functions.visit(parts, index, plain, virtual_cwd)  # a `cd` in a function body stays there
        # `x=$(Rscript analysis/a.R)` runs that script, even in front of a `cd`; so does an unquoted heredoc body's
        for token in list(tokens) + [b for b in own if isinstance(b, Word)]:
            for inner in (token.subs if isinstance(token, Word) else substitutions(token)):
                for result in analyse_command(inner, root, virtual_cwd, config):
                    yield result
        if plain[0] == "cd":
            virtual_cwd = virtual_cwd if pipe_stage(parts, index) else cd_target(virtual_cwd, plain)  # a stage's `cd` stays in it
            continue
        if plain[0] in ("pushd", "popd") and pipe_stage(parts, index):
            continue  # a stage's `pushd` and `popd` stay in its subshell
        if plain[0] == "pushd":
            dirs.append(virtual_cwd)
            virtual_cwd = move_folder(virtual_cwd, "$OLDPWD") if len(plain) == 1 else cd_target(virtual_cwd, plain)
            continue
        if plain[0] == "popd":
            virtual_cwd = dirs.pop() if dirs else move_folder(virtual_cwd, "$OLDPWD")
            continue
        if all(is_assignment(t) for t in tokens) or plain[0] == "export":
            for t in tokens:
                if t.startswith("PYTHONPATH="):
                    pythonpath = t.split("=", 1)[1]
        ctokens = ["PYTHONPATH=" + pythonpath] + tokens if pythonpath else tokens  # what classify reads
        # code that arrives on stdin: a heredoc or a pipe into a shell or a runner reading `-`
        # a later segment reads this one's output only when a pipe joins them (`echo cmd | bash`, not `cat f; bash x`);
        # a subshell or group after the pipe reads it too (`echo cmd | (cd D; bash)`)
        program = program_tokens(tokens, root, virtual_cwd, config)  # `nohup bash <<EOF`, `sudo -u me bash`
        code = [(text, program) for text in own] if reads_code(program, virtual_cwd) else []
        if reads_code(program, virtual_cwd):  # `bash <<< "cmd"`: the here-string is the shell's stdin
            code += [(tokens[k + 1], program) for k, t in enumerate(tokens[:-1]) if t == "<<<"]
        for text in feeds.get(index, []):  # `echo cmd | (cd D; bash)`: the piped text is read in D
            if reads_code(program, virtual_cwd):
                code.append((text, program))
        for k in fed_segments(parts, index):
            feeds.setdefault(k, []).extend([" ".join(tokens[1:])] + list(own))
        for text, reader in code:
            for result in analyse_command(text, root, stdin_cwd(reader, text, virtual_cwd), config):
                yield result
        explore, label, paths, run_cwd = classify(ctokens, root, virtual_cwd, config)
        if label is None and before in ("|", "|&"):
            # a runner that names no script but is piped one (`cat analysis/x.py | python3 -`) is that script's
            # run; a heredoc or echoed text is another language's data, not read (see the tests)
            info = {}
            _classify(ctokens, root, virtual_cwd, config, info)
            head = os.path.basename(ctokens[info["head"]]) if "head" in info else ""
            if RUNNERS.match(head) and head not in SHELLS:
                fed = [r for r in (gated_rel(root, virtual_cwd, t, config) for t in parts[index - 1][0][1:]
                                   if SCRIPT_EXT.search(t)) if r]
                # `echo analysis/x.py | xargs python3 -V`: xargs appends the path, the flag ends the run first
                via_xargs = any(os.path.basename(t) in ("xargs", "parallel") for t in ctokens[:info["head"]])
                if fed and not (via_xargs and info_flag_only(head, runner_args(ctokens[info["head"] + 1:]))):
                    label, paths = head, fed
        if label is None and own:
            # a heredoc into a non-shell runner (`python3 - <<'EOF'`) is inline code, read like its `-c` form
            info = {}
            _classify(ctokens, root, virtual_cwd, config, info)
            head = os.path.basename(ctokens[info["head"]]) if "head" in info else ""
            if RUNNERS.match(head) and head not in SHELLS:
                fed = [r for body in own for r in paths_in_text(root, virtual_cwd, body, config)]
                if fed:
                    label, paths = head, fed
        if label is None:
            # a runner under `xargs`/`parallel` with no operand and no inline code takes its script from stdin,
            # which no plan can cover: read as an unresolved operand (docs/reference/gate.md, "Forms the gate does not trace")
            info = {}
            _classify(ctokens, root, virtual_cwd, config, info)
            if "head" in info:
                head = os.path.basename(ctokens[info["head"]])
                args = runner_args(ctokens[info["head"] + 1:])
                fed = any(os.path.basename(t) in ("xargs", "parallel") for t in ctokens[:info["head"]])
                # `echo analysis.x | xargs python3 -m`: a trailing -m/-c/-e takes its module or code from stdin too
                inline = ("-c", "-e", "-m", "--eval")
                if fed and RUNNERS.match(head) and not info_flag_only(head, args) and (
                        bool(args) and args[-1] in inline
                        or not any(not t.startswith("-") or t in inline for t in args)):
                    label, paths = head, []
        if label is None and copies:
            # a gated script copied, moved, linked or written out earlier in this command, then run from there
            info = {}
            _classify(ctokens, root, virtual_cwd, config, info)
            if "head" in info:
                head_token = ctokens[info["head"]]
                operands = [t for t in ctokens[info["head"] + 1:] if not t.startswith("-")]
                if not RUNNERS.match(os.path.basename(head_token)):
                    operands = [head_token]
                ran = [copies[d] for d in (os.path.normpath(os.path.join(virtual_cwd, expand_user(virtual_cwd, t)))
                                           for t in operands) if d in copies]
                if ran:
                    label, paths = os.path.basename(head_token), ran
        note_copies(tokens, root, virtual_cwd, config, copies)
        if label == "recurse":
            for inner in analyse_command(paths[0], root, run_cwd, config):
                yield (inner[0] or explore,) + inner[1:]
            continue
        wraps = [p[5:] for p in paths if p.startswith("wrap:")]
        paths = [p for p in paths if not p.startswith("wrap:")]
        for payload in wraps:  # an sbatch --wrap payload runs in the job's folder
            inner_cwd = job_cwd(tokens, run_cwd) if label == "sbatch" else run_cwd
            for inner in analyse_command(payload, root, inner_cwd, config):
                yield (inner[0] or explore,) + inner[1:]
        if label:
            yield explore, label, paths, " ".join(tokens), tokens, run_cwd


def runner_args(rest):
    """The arguments after a runner, without redirects: the `2` of `2>`, the operator and its target."""
    args, skip = [], False
    for k, t in enumerate(rest):
        if skip:
            skip = False
        elif re.match(r"^&?[<>]+&?$", t):
            skip = True
        elif not re.match(r"^&?[<>]", t) and not (
                t.isdigit() and k + 1 < len(rest) and re.match(r"^[<>]", rest[k + 1])):
            args.append(t)
    return args


def info_flag_only(head, args):
    """Whether a runner's arguments are one info flag, which ends the run before any script argument that
    `xargs` appends is read (checked: `python3 -V x.py`, `python3 -h x.py`, `bash --version x.sh`). Rscript and
    the other runners are not checked, and bash `-h` is the hashall option, so they stay unmatched."""
    return bool(re.match(r"^python[\d.]*t?$", head) and args in (["-V"], ["-VV"], ["-h"], ["--version"], ["--help"])
                or head == "bash" and args in (["--version"], ["--help"]))


DRY_RUN_TOKEN = re.compile(r"^-[pnrkqFfTa]*n[pnrkqFfTa]*$")  # the `-n` forms skills/new-analysis/templates/run.sh reads
ENV_ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
UNRESOLVED = re.compile(r"[$`*?\[{]")  # `$X`, `${X}`, `$(...)`, backticks, globs, loop variables, find's `{}`
SHELL_OPTIONS = re.compile(r"^-[euxvEB]+$")  # bash/sh options that leave the script it runs unchanged


def dry_run_flag(args):
    """Whether a dry-run token stands among the arguments; after `--` a `-n` is a target, not the flag."""
    if "--" in args:
        args = args[:args.index("--")]
    return any(DRY_RUN_TOKEN.match(t) for t in args)


def dry_run_segment(label, paths, tokens, run_cwd, root, config):
    """Whether a gated segment is a true `-n` dry run the gate lets pass without a plan (UD-10): `snakemake`
    (the program, not a repo script of that name) with a dry-run token after its command word, or one `run.sh`
    (direct, or the first operand of a plain `bash`/`sh`) with a dry-run token after the script path. These
    never pass (the user closed them on 2026-12-01): an environment assignment before the command (run.sh
    execs `${SNAKEMAKE:-snakemake}`), a bash/sh option other than a plain one, and any token holding an
    expansion or glob that cannot be resolved. A wrapper's own `-n` (`srun -n 4 snakemake`) and bash's own `-n`
    (`bash -n run.sh`) do not count. `--dry-run` and `--dryrun` are not dry-run tokens here."""
    if isinstance(run_cwd, UnknownFolder) or any(UNRESOLVED.search(t) for t in tokens):
        return False
    if label == "snakemake":
        words = [j for j, t in enumerate(tokens) if os.path.basename(t) == "snakemake"]
        if not words or tokens[words[0]] != "snakemake" or any(ENV_ASSIGNMENT.match(t) for t in tokens[:words[0]]):
            return False
        return dry_run_flag(tokens[words[0] + 1:])
    if len(paths) != 1 or os.path.basename(paths[0]) != "run.sh":
        return False
    plain = command_words(tokens)
    if any(ENV_ASSIGNMENT.match(t) for t in tokens[:len(tokens) - len(plain)]):
        return False
    if os.path.basename(plain[0]) == "run.sh":
        rest = plain[1:]
    elif os.path.basename(plain[0]) in ("bash", "sh") and label in ("bash", "sh"):
        options = []
        for k, token in enumerate(plain[1:], 1):
            if not token.startswith("-"):
                break
            options.append(token)
        else:
            return False
        if os.path.basename(token) != "run.sh" or not all(SHELL_OPTIONS.match(o) for o in options):
            return False  # `bash -s`, `bash -c`, `bash -n`, `bash -o pipefail run.sh`: not read as a plain run
        rest = plain[k + 1:]
    else:
        return False
    return dry_run_flag(rest)


def single_shell_command(command, root, cwd, config):
    """Whether the shell's status and output belong to one command, including shell wrappers."""
    while True:
        operators = []
        tokenize(command, operators=operators)
        parts = list(segments(command))
        if len(parts) != 1 or "&" in operators:
            return False
        lead = 0
        while lead < len(parts[0]) and (parts[0][lead] in HEAD_SKIP or is_assignment(parts[0][lead])):
            lead += 1
        if {"!", "coproc"} & set(parts[0][:lead]):  # `! cmd` inverts the status, `coproc cmd` returns at once
            return False
        _, label, paths, _ = classify(parts[0], root, cwd, config)
        if label != "recurse":
            return True
        command = paths[0]


INLINE_CODE = {"perl", "node", "nodejs", "ruby", "awk", "gawk", "mawk"}  # a program naming the folder is denied
CHDIR_FLAGS = {"env": ("-C", "--chdir"), "make": ("-C", "--directory"), "gmake": ("-C", "--directory"),
               "sudo": ("-D", "--chdir"), "srun": ("-D", "--chdir"), "unshare": ("-w", "--wd"),
               "mpirun": ("-wdir", "--wdir", "-wd"), "mpiexec": ("-wdir", "--wdir", "-wd")}


def option_cwd(tokens, cwd):
    """The folder `env -C DIR CMD` or `make -C DIR` runs in; `cwd` when the command has no such option."""
    head = os.path.basename(tokens[0])
    flags = CHDIR_FLAGS.get(head, ())
    if not flags:  # `grep -C3`, `tar -C`: only env and make move the folder here
        return cwd
    args = tokens[1:]
    folders = flag_values(args, flags) + [t[2:] for t in args if t.startswith("-C") and len(t) > 2]
    for j, token in enumerate(args):  # `sudo -nD DIR CMD`: the option ends a bundle of flags
        _, flag, inline = bundled_option(token, head)
        if flag in flags and (inline or j + 1 < len(args)):
            folders.append(inline or args[j + 1])
    for folder in folders:
        cwd = move_folder(cwd, folder)
    return cwd


HOST_CLIS = {"claude", "codex", "opencode"}
# words that may stand before a host CLI
HOST_LEADERS = {"env", "sudo", "doas", "command", "exec", "nohup", "timeout", "nice", "time", "stdbuf", "setsid",
                "npx", "bunx", "uvx", "pnpm", "dlx", "{", "!", "then", "do", "else", "elif", "if", "while", "until"}


def consent_phrases():
    """The messages only the user may send: each pattern takes the whole message."""
    return (APPROVE, EXPLORE_GRANT, HINTS_TOGGLE, GATE_TOGGLE, GOAL, CARD_ASK, FREEZE,
            re.compile(r"^\s*" + SEND_PACKET.pattern), re.compile(r"^\s*" + CONFIRM_WRITE.pattern))


def hands_consent_to_host(command, depth=0):
    """The consent phrase a Bash command passes to `claude`, `codex` or `opencode`, or None.

    A host CLI started from the agent's own shell fires the prompt hook (the repository's native evidence), so
    its prompt would read as the user's typing. The prompt may be an argument, a here-string, a heredoc, text piped
    through any number of stages or a brace group, a file the same command wrote and feeds in with `<`, or the
    values of a `for` loop it uses as `$var`. A command inside a quoted payload (`bash -c '...'`, `if`, `do`) is
    read the same way.
    """
    if depth > 3:
        return None
    phrases = consent_phrases()
    texts, piped, written, loop_values = [], [], {}, []
    for tokens, _, _, own, before in scoped_segments(command, texts):
        plain = tokens[next((k for k, t in enumerate(tokens) if not is_assignment(t)), len(tokens)):]
        if before not in ("|", "|&") and plain[:1] not in (["}"], [")"]):  # a new pipeline starts here
            piped = []
        for j, token in enumerate(plain[:-1]):
            if token in (">", ">>"):  # echo approve > f; claude -p < f
                written[plain[j + 1]] = plain[1:j] + list(own)
        if plain[:1] == ["for"] and "in" in plain:
            loop_values += plain[plain.index("in") + 1:]
        for token in plain:
            if re.search(r"\s", token) and token != " ".join(plain):  # a quoted payload that is itself a command
                found = hands_consent_to_host(token, depth + 1)
                if found:
                    return found
        host = next((k for k, t in enumerate(plain) if os.path.basename(t) in HOST_CLIS
                     and all(os.path.basename(u) in HOST_LEADERS or u.startswith("-") or is_assignment(u)
                             or "CLAUDE" in u.upper() for u in plain[:k])), None)
        if host is not None:
            args = plain[host + 1:]
            candidates = args + list(own) + (piped if before in ("|", "|&") else [])
            for j, token in enumerate(args[:-1]):
                if token == "<":
                    candidates += written.get(args[j + 1], [])
            if any("$" in t for t in args):
                candidates += loop_values
            for candidate in candidates:
                for line in re.split(r"\r?\n|\\n", candidate):
                    if any(p.match(line) for p in phrases):
                        return line.strip()
        piped += plain[1:] + list(own)
    return None


def writes_state(command, root, cwd):
    """True if the command visibly writes into the gate's state folder.

    Redirect and file-command targets are resolved against the folder, so a
    command that only mentions it (reading it, or writing text about it
    elsewhere) passes. A runner's code cannot be traced: it counts when it
    gets a path in the folder, or when its code mentions the folder and writes.
    """
    state = os.path.realpath(state_path(root))
    bodies = []
    all_tokens = tokenize(command, bodies)
    bound = binds_state(all_tokens)
    values = literal_values(all_tokens)
    virtual_cwd, used, written = cwd, 0, {}
    parts, feeds, functions = list(scoped_segments(command)), {}, FunctionScopes()  # feeds: segment -> piped texts
    stack = []  # folders saved on `(`
    for index, (tokens, opened, closed, _, _) in enumerate(parts):
        for _ in range(closed):  # `(cd D); cmd` runs cmd in the folder the `(` left
            virtual_cwd = stack.pop() if stack else virtual_cwd
        for _ in range(opened):
            stack.append(virtual_cwd)
        heredocs = sum(1 for t in tokens if t in ("<<", "<<-"))
        own, used = bodies[used:used + heredocs], used + heredocs
        for j, token in enumerate(tokens[:-1]):
            if own and token in (">", ">>"):  # cat > run.py <<EOF: run.py's code is that heredoc
                written[tokens[j + 1]] = "\n".join(own)
        own += [written[t] for t in tokens if t in written]
        plain = command_words(tokens)  # `then cd DIR`, `time cd DIR` move like `cd DIR`
        virtual_cwd = functions.visit(parts, index, plain, virtual_cwd)  # a `cd` in a function body stays there
        # `echo $(rm FILE)`, `cd "$(rm FILE)"` and an unquoted heredoc's `$(...)` run their commands
        for word in list(tokens) + [b for b in own if isinstance(b, Word)]:
            for inner in getattr(word, "subs", ()):  # a loop, not `any(...)`: one stack frame less per nesting level
                if writes_state(inner, root, virtual_cwd):
                    return True
        if plain[0] in ("cd", "pushd"):
            virtual_cwd = virtual_cwd if pipe_stage(parts, index) else cd_target(virtual_cwd, plain)
            continue

        def inside(token):
            if "`" not in token and "$(" not in token:
                token = re.sub(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?",
                               lambda m: values.get(m.group(1), m.group(0)), token)
            if "$" in token or "`" in token:  # unresolvable: may hold a path into the folder
                return bool(STATE_WORD.search(token)) or bound
            path = os.path.realpath(os.path.join(virtual_cwd, os.path.expanduser(token)))
            return path == state or path.startswith(state + os.sep)

        def ancestor(token):
            """Whether token names the state folder or a folder holding it (`.`, `..`, `$PWD`, `*`, `.*`)."""
            token = re.sub(r"\$(?:\{(PWD|HOME)\}|(PWD|HOME)(?![A-Za-z0-9_]))",
                           lambda m: virtual_cwd if "PWD" in m.group(0) else os.path.expanduser("~"), token)
            if "$" in token or "`" in token:  # ponytail: an unresolved expansion is not guessed to be an ancestor
                return False
            path = os.path.join(virtual_cwd, os.path.expanduser(token))
            for found in glob.glob(path) if re.search(r"[*?\[]", token) else [path]:
                found = os.path.realpath(found).rstrip(os.sep) + os.sep
                if (state + os.sep).startswith(found):
                    return True
            return False

        at = state_head(tokens)[0]
        if at < len(tokens) and os.path.basename(tokens[at]) in SHELLS | {"sbatch"}:  # `echo 'rm F' | bash`
            for text in feeds.get(index, []):
                if writes_state(text, root, stdin_cwd(tokens[at:], text, virtual_cwd)):
                    return True
        for k in fed_segments(parts, index):
            feeds.setdefault(k, []).append(" ".join(tokens[1:]))
        saved, virtual_cwd = virtual_cwd, option_cwd(plain, virtual_cwd)  # `inside` reads virtual_cwd
        if segment_writes(tokens, own, command, inside, root, virtual_cwd, ancestor):
            return True
        virtual_cwd = saved
    return False


def literal_values(tokens):
    """Variables the command sets, each exactly once, to a literal value."""
    values, seen = {}, set()
    for token in tokens:
        if is_assignment(token):
            name, value = token.split("=", 1)
            if name in seen or "$" in value or "`" in value:
                values.pop(name, None)
            else:
                values[name] = value
            seen.add(name)
    return values


WRITE_CONTENT = {"write", "writelines", "write_text", "write_bytes"}
PURE_CALLS = {"join", "getcwd", "abspath", "realpath", "normpath", "relpath", "dirname", "basename",
              "expanduser", "str", "repr", "format"}


def names_state(code, root, cwd, python=False):
    """Whether code names the state folder as a target, not as text it writes elsewhere.

    For Python, a string literal counts when it is a path (no whitespace) or a
    shell command that writes the folder; prose and multi-line strings are text
    (a file's new content), and a comment is not code. A literal that only reaches
    a `.write()` call's content, through path-building calls such as `os.path.join`,
    is text too. Python that this interpreter cannot parse (3.8+ syntax on 3.6) is
    scanned token by token for the same literals; other code (R, perl) counts on
    any mention.
    """
    # ponytail: a state path split across pieces or hidden in a multi-line string passes;
    # data-flow tracking if that ever shows up in real use
    def target(value):
        return isinstance(value, str) and STATE_WORD.search(value) is not None and (
            not value.split(None, 1)[1:] or "\n" not in value and writes_state(value, root, cwd))
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        values = string_literals(code) if python else None
        return STATE_WORD.search(code) is not None if values is None else any(target(value) for value in values)
    text = written_text(tree)
    for node in ast.walk(tree):
        kind = type(node).__name__
        value = node.value if kind == "Constant" else node.s if kind == "Str" else None
        if id(node) not in text and target(value):
            return True
    return False


def written_text(tree):
    """ids of the string literals that are only content handed to a `.write()` call."""
    found = set()

    def descend(node):
        kind = type(node).__name__
        if kind == "Call":
            name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            if name not in PURE_CALLS:
                return  # its result is not plain text: open(...).read(), a write, a delete
            children = list(node.args) + [keyword.value for keyword in node.keywords]
            children += [node.func.value] if type(node.func).__name__ == "Attribute" else []
        else:
            if kind in ("Constant", "Str"):
                found.add(id(node))
            children = ast.iter_child_nodes(node)
        for child in children:
            descend(child)

    for node in ast.walk(tree):
        if type(node).__name__ == "Call" and getattr(node.func, "attr", None) in WRITE_CONTENT:
            for arg in node.args:
                descend(arg)
    return found


def string_literals(code):
    """The string literals of Python source, read by its tokens; None if it does not tokenize."""
    import io
    import tokenize as pytokenize  # local: this module has its own tokenize()
    values = []
    try:
        for token in pytokenize.generate_tokens(io.StringIO(code).readline):
            if pytokenize.tok_name.get(token[0]) in ("STRING", "FSTRING_MIDDLE"):
                try:
                    values.append(ast.literal_eval(token[1]))
                except (SyntaxError, ValueError):
                    values.append(token[1])  # an f-string: its raw text
    except (pytokenize.TokenError, SyntaxError):
        return None
    return values


def binds_state(tokens):
    """Whether a variable in the command may hold a path into the state folder."""
    for j, token in enumerate(tokens):
        if is_assignment(token) and STATE_WORD.search(token):
            return True
        if token == "in" and j >= 2 and tokens[j - 2] == "for":
            for item in tokens[j + 1:]:
                if is_separator(item):
                    break
                if STATE_WORD.search(item):
                    return True
    return False


def git_wipes_state(args, ancestor):
    """`git clean` with -x/-X and `git stash` with -a/--all remove the state folder (untracked or ignored) unless
    a pathspec or an exclude names a folder that does not hold it."""
    rest, j = [], 0
    while j < len(args):  # skip git's own options (`-C DIR`, `-c k=v`)
        if args[j] in ("-C", "-c"):
            j += 2
        elif args[j].startswith("-"):
            j += 1
        else:
            rest = args[j:]
            break
    if not rest or rest[0] not in ("clean", "stash"):
        return False
    sub, flags = rest[0], rest[1:]
    shorts = "".join(t[1:] for t in flags if re.match(r"^-[A-Za-z]+$", t))
    if sub == "clean":
        if not re.search(r"[xX]", shorts) or "n" in shorts or "--dry-run" in flags:
            return False
    elif not (re.search(r"a", shorts) or "--all" in flags) or flags[:1] in (["pop"], ["apply"], ["list"], ["drop"],
                                                                            ["show"]):
        return False
    if any(STATE_WORD.search(t) for t in flags):  # `-e .mycelium-extra`, `:(exclude).mycelium-extra`
        return False
    values = {flags[k + 1] for k, t in enumerate(flags[:-1]) if t in ("-e", "--exclude", "-m", "--message")}
    pathspecs = [t for t in flags if not t.startswith("-") and t not in values and t not in ("push", "save")]
    return not pathspecs or any(ancestor(t) for t in pathspecs)


def state_head(tokens):
    """(index of the program in `tokens`, whether it is shell text, the shell text of its wrappers): wrappers,
    their options and values are skipped (`sudo -nu me rm F`, `su -c CMD`, `sudo -s CMD`, `mpirun --mca a b CMD`)."""
    i, previous, wrapper, lead, shell_mode, texts = 0, "", None, 0, False, []
    while i < len(tokens) and (tokens[i] in WRAPPERS - {"xargs", "parallel"} or tokens[i] in HEAD_SKIP
                               or is_assignment(tokens[i]) or tokens[i].startswith("-")
                               or wrapper in ("mpirun", "mpiexec") and tokens[i] == ":"
                               or previous in VALUE_FLAGS and previous not in WRAPPER_FLAGS.get(wrapper, ())
                               or re.match(r"^\d+[smhd]?$", tokens[i])
                               or lead and not tokens[i].startswith("-")):  # xargs/parallel: targets come on stdin, read below
        step = 2 if tokens[i] == "function" else 1
        if lead and tokens[i] not in WRAPPERS and not tokens[i].startswith("-"):
            lead -= 1  # `flock LOCK CMD`: the operand is not the command
        elif tokens[i] in WRAPPERS:
            wrapper, lead = tokens[i], WRAPPER_OPERANDS.get(tokens[i], 0)
            if wrapper_text(tokens, i) is not None:
                texts.append(wrapper_text(tokens, i))  # `su -c CMD`, `flock LOCK -c CMD`: CMD is shell text
        flag, inline = split_option(tokens[i], WRAPPER_OPTIONS.get(wrapper, ((), ()))[0])
        letters = ""
        if not flag:  # `sudo -nu me CMD`: flags bundled in front of an option with a value
            letters, flag, inline = bundled_option(tokens[i], wrapper)
        if wrapper == "sudo" and (tokens[i] in ("-s", "--shell", "-i", "--login") or letters and set(letters) & set("si")):
            shell_mode = True
        if flag and inline is None:  # `sudo -u USER CMD`: the option's value is not the command
            step = option_width(wrapper, flag, inline)
            lead = 0 if wrapper == "taskset" and flag in ("-c", "--cpu-list") else lead
        previous = tokens[min(i + step, len(tokens)) - 1]  # the last word taken
        i += step
    return i, shell_mode, texts


def segment_writes(tokens, bodies, command, inside, root, cwd, ancestor=lambda token: False):
    for j, token in enumerate(tokens[:-1]):
        if (token.startswith(">") or token == "&>") and inside(tokens[j + 1]):  # >, >>, >|, >&, &>, 1>&2
            return True
    i, shell_mode, texts = state_head(tokens)
    if any(writes_state(text, root, cwd) for text in texts):
        return True
    if i >= len(tokens):
        return False
    if shell_mode:  # `sudo -s 'rm F'`, `sudo -i rm F`: the rest is shell text
        return writes_state(" ".join(tokens[i:]), root, cwd)
    head, args = os.path.basename(tokens[i]), tokens[i + 1:]
    code = [args[j + 1] for j, t in enumerate(args[:-1]) if t in ("-c", "-e", "--eval", "<<<")]
    if head in SHELLS and any(SHELL_C.match(t) for t in args):
        # `-lc`, `-ec`, `-ce`, `-c -l CMD`: the payload is the first word that is not an option, and later
        # words (`$0`, arguments) are read too, so a reordering cannot hide the code
        code = [t for j, t in enumerate(args) if not t.startswith("-") and (j == 0 or args[j - 1] not in (
            ">", ">>", "<", "<<", "<<-"))] + code
    stdin = [args[j + 1] for j, t in enumerate(args[:-1]) if t == "<"]
    positional, skip = [], False
    for token in args:
        if skip or token in code:
            skip = False
            continue
        skip = token in (">", ">>", "<", "<<", "<<-", "<<<")
        if not skip and not token.startswith("-") and not token.startswith(">"):
            positional.append(token)
        elif token.startswith("-") and "=" in token:  # `--out=.mycelium-extra/x`: the value is a path
            positional.append(token.split("=", 1)[1])
    if head in SHELLS:
        if any(writes_state(payload, root, cwd) for payload in code + bodies):
            return True
        if code:
            return False
    if head == "sbatch" and any(writes_state(payload, root, stdin_cwd(tokens[i:], payload, cwd))
                                for payload in code + bodies):
        return True  # the job script on stdin
    if head == "eval":
        return writes_state(" ".join(args), root, cwd)
    if head in ("xargs", "parallel"):  # its targets arrive on stdin
        return (any(os.path.basename(t) in WRITE_ALL | WRITE_LAST for t in args)
                and any(inside(t) for part in segments(command) for t in part))
    if head in WRITE_ALL:
        if any(inside(t) for t in positional):
            return True
        # a folder that holds the state folder, removed or moved whole (`rm -rf .`, `mv . /tmp/x`); the
        # destination of a move is not moved itself
        if head == "rm" and any(t == "--recursive" or re.match(r"^-[A-Za-z]*[rR]", t) for t in args):
            return any(ancestor(t) for t in positional)
        if head == "mv":
            return any(ancestor(t) for t in (positional if "-t" in args else positional[:-1]))
        return False
    if head in WRITE_LAST:
        targets = positional[-1:] + [t.split("=", 1)[1] for t in args if t.startswith("--target-directory=")]
        targets += [args[j + 1] for j, t in enumerate(args[:-1]) if t == "-t"]
        if any(inside(t) for t in targets):
            return True
        return (head == "rsync" and any(t == "--del" or t.startswith("--delete") for t in args)
                and STATE_DIR not in " ".join(args) and any(ancestor(t) for t in positional[-1:]))
    if head == "dd":
        return any(t.startswith("of=") and inside(t[3:]) for t in args)
    if head in ("sed", "perl") and any(re.match(r"^(--in-place|-\w*i)", t) for t in args):
        if head == "sed" and not any(t in ("-f", "--expression", "--file") or t.startswith(
                ("--expression=", "--file=")) for t in args + code):
            positional = positional[1:] if not code else positional  # the first word is the script
        return any(inside(t) for t in positional)
    if head == "find" and any(t in ("-delete", "-exec", "-execdir", "-ok", "-okdir") for t in args):
        if any(inside(t) for t in positional):
            return True
        named = ("-name", "-iname", "-path", "-ipath", "-wholename", "-regex", "-iregex", "-prune")
        return "-delete" in args and not any(t in named for t in args) and any(
            ancestor(t) for t in args if not t.startswith(("-", "!", "(")))
    if head == "git":
        return git_wipes_state(args, ancestor)
    if head in ("make", "gmake"):  # runs in the folder (`make -C .mycelium-extra x`) or builds a target in it
        return inside(".") or any(inside(t) for t in positional)
    if head in INLINE_CODE and any(STATE_WORD.search(text) for text in code + bodies + positional[:1 if head.endswith("awk") else 0]):
        return True  # such a program cannot be traced; any mention of the folder counts as a write
    if RUNNERS.match(head):
        if any(inside(t) for t in positional + stdin):
            return True
        if not (code or bodies or positional or stdin):  # code piped in from another segment
            return STATE_WORD.search(command) is not None and WRITE_CODE.search(command) is not None
        return any(names_state(text, root, cwd, head.startswith("python")) and WRITE_CODE.search(text)
                   for text in code + bodies)
    return False


# ---------------------------------------------------------------- approvals

class InvalidApproval(ValueError):
    pass


def valid_fingerprint(pin):
    if not isinstance(pin, dict):
        return False
    if pin.get("missing") is True or isinstance(pin.get("skipped"), str):
        return True
    if pin.get("folder") is True:
        return (isinstance(pin.get("files"), int) and pin["files"] >= 0
                and isinstance(pin.get("listing_sha256"), str)
                and re.fullmatch(r"[0-9a-f]{64}", pin["listing_sha256"]) is not None)
    return (isinstance(pin.get("size"), int) and pin["size"] >= 0
            and isinstance(pin.get("mtime"), (int, float))
            and (not isinstance(pin["mtime"], float) or math.isfinite(pin["mtime"]))
            and ("mtime_ns" not in pin or isinstance(pin["mtime_ns"], int) and not isinstance(pin["mtime_ns"], bool))
            and ("sha256" not in pin or isinstance(pin["sha256"], str)
                 and re.fullmatch(r"[0-9a-f]{64}", pin["sha256"]) is not None))


def valid_pins(pins):
    return isinstance(pins, dict) and all(valid_fingerprint(pin) for pin in pins.values())


def read_approval(path):
    record = read_json(path, None)
    if (not isinstance(record, dict) or not isinstance(record.get("hash"), str)
            or not re.fullmatch(r"[0-9a-f]{8}", record["hash"])
            or not isinstance(record.get("plan"), str)
            or not isinstance(record.get("approved_at"), (int, float))
            or isinstance(record.get("approved_at"), bool)
            or record["approved_at"] < 0
            or isinstance(record["approved_at"], float) and not math.isfinite(record["approved_at"])
            or any(record.get(key) is not None and not valid_pins(record[key]) for key in ("pins", "scripts"))):
        raise InvalidApproval("mycelium-extra gate: invalid approval state in {}. Restore the record "
                              "or move it aside before running; do not work around this block.".format(path))
    try:
        if not 1 <= time.localtime(record["approved_at"]).tm_year <= 9999:
            raise ValueError("year outside the supported calendar")
    except (OverflowError, OSError, ValueError):
        raise InvalidApproval("mycelium-extra gate: invalid approval state in {}: timestamp outside the "
                              "supported calendar. Restore the record before running.".format(path))
    return record


def read_script_pins(root, digest):
    path = state_path(root, "script-pins", digest + ".json")
    pins = read_json(path, None) if os.path.isfile(path) else {}
    if not valid_pins(pins):
        raise InvalidApproval("mycelium-extra gate: invalid approval state in {}. Restore the script pins "
                              "before running; do not work around this block.".format(path))
    return pins


def scan_limit(root, config=None):
    """Seconds one approvals scan may take. A patched `SCAN_SECONDS` wins (tests); else gate.json `scan_seconds`,
    clamped to 1..8 because the hook is killed at 10 s; else 5."""
    if SCAN_SECONDS != SCAN_SECONDS_DEFAULT:
        return SCAN_SECONDS
    if config is None:
        try:
            config = load_config(root)
        except (OSError, ValueError):
            config = {}
    value = config.get("scan_seconds", SCAN_SECONDS_DEFAULT)
    if not _number(value):
        value = SCAN_SECONDS_DEFAULT
    return min(max(float(value), 1.0), float(SCAN_SECONDS_MAX))


def clear_scan_memo():
    SCAN_MEMO.clear()


def scan_approvals(root, config, min_mtime=None):
    """The approval records in file-name order, or None when the time limit ran out (listing or reading).
    The limit covers the directory listing too. A corrupt file raises InvalidApproval. `min_mtime` skips files
    last written before it (`scan_mtime_filter`); None skips nothing. Memoized per process while the folder is
    unchanged; every approval write path clears the memo. Records are shared: do not change them."""
    folder = state_path(root, "approvals")
    limit = scan_limit(root, config)
    key = (root, min_mtime is not None)
    try:
        stamp = os.stat(folder).st_mtime_ns
    except OSError:
        stamp = None
    if limit > 0 and key in SCAN_MEMO and SCAN_MEMO[key][0] == stamp:
        return SCAN_MEMO[key][1]
    SCAN_NOTE.clear()  # only a scan that times out leaves a note
    start = time.time()
    deadline = start + limit
    seen, records = 0, []
    if os.path.isdir(folder):
        entries = []
        with os.scandir(folder) as listed:
            for entry in listed:
                if not entry.name.endswith(".json"):
                    continue
                seen += 1
                if time.time() >= deadline:
                    return scan_timed_out(root, config, seen, start)
                entries.append(entry)
        for entry in sorted(entries, key=lambda e: e.name):
            if time.time() >= deadline:
                return scan_timed_out(root, config, seen, start)
            if min_mtime is not None:
                try:
                    if entry.stat().st_mtime < min_mtime:
                        continue
                except OSError:
                    pass  # cannot tell its age: read it, so a bad file still denies
            records.append(read_approval(entry.path))
    if limit > 0:
        SCAN_MEMO[key] = (stamp, records)
    return records


def scan_timed_out(root, config, seen, start):
    hours = float((config or {}).get("approval_hours", DEFAULTS["approval_hours"]))
    SCAN_NOTE.update(root=root, files=seen, seconds=time.time() - start, hours=hours)
    return None


def active_approvals(root, config, session_id=None):
    """Approvals from the last `approval_hours`, or None if reading them ran out of time.
    Approval files are kept (verify reads old ones), so the folder only grows."""
    horizon = time.time() - float(config["approval_hours"]) * 3600
    # opt-in: a file untouched since well before the horizon cannot hold an active approval
    min_mtime = horizon - 86400 if config.get("scan_mtime_filter") is True else None
    records = scan_approvals(root, config, min_mtime)
    if records is None:
        return None
    return [record for record in records
            if record and record.get("approved_at", 0) >= horizon
            and (session_id is None or bool(session_id) and record.get("session_id") == session_id)]


def call_id(event):
    """The host's id for this tool call, or None (older hosts, synthetic callers)."""
    return event.get("tool_use_id") or event.get("tool_call_id") or event.get("call_id") or None


def launch_path(root, event):
    """Where one tool call's launch record lives: keyed by the host's call id, else by session and command."""
    call = call_id(event) or (event.get("tool_input") or {}).get("command", "")
    key = sha256(json.dumps([event.get("session_id"), call]).encode("utf-8")).hexdigest()[:16]
    return state_path(root, "launches", key + ".json")


def abandon_launch(folder, name, stamp):
    """Move a launch record that never reported back to launches/abandoned/: an incomplete attempt, kept."""
    kept = os.path.join(folder, "abandoned")
    os.makedirs(kept, exist_ok=True)
    target = os.path.join(kept, "{}-{}".format(int(stamp), name))
    os.replace(os.path.join(folder, name), target)
    record = read_json(target, None)  # the kept copy carries the marker too; an unreadable one stays as it was
    if isinstance(record, dict) and "schema_version" not in record:
        write_json(target, dict(record, schema_version=SCHEMA_VERSION))


def create_exclusive(path, data):
    """Write `data` at `path` only if nothing is there yet; False when a record already is."""
    clear_scan_memo()
    tmp = "{}.{}.{}.tmp".format(path, os.getpid(), os.urandom(4).hex())
    write_json(tmp, data)
    try:
        os.link(tmp, path)
        return True
    except FileExistsError:
        return False
    except OSError:  # no hard links on this filesystem: fall back to a plain (racy) check
        if os.path.exists(path):
            return False
        os.replace(tmp, path)
        return True
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def write_launch(root, event, runs, attempt_id=None, pins_unchecked=None):
    """Save this call's attempt: the approvals that let it launch and the pins checked, so its receipt keeps them
    after expiry. `pins_unchecked` names the pins the time limit kept from being re-checked, so the receipt does
    not report them as checked. Without a call id, a second identical launch while the first record exists makes
    the key ambiguous: both attempts are stored and no Post is matched to either."""
    folder = state_path(root, "launches")
    if os.path.isdir(folder):  # records of calls that never reported back
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            try:
                if name.endswith(".json") and os.path.getmtime(path) < time.time() - LAUNCH_SECONDS:
                    abandon_launch(folder, name, os.path.getmtime(path))
            except OSError:  # a parallel call's hook got there first
                pass
    now = time.time()
    attempt = {"ts": now, "started": now, "attempt_id": attempt_id or os.urandom(8).hex(), "call_id": call_id(event),
               "cwd": repo_relative(root, root, event.get("cwd") or root) or ".", "runs": runs,
               "pins_unchecked": list(pins_unchecked or []), "schema_version": SCHEMA_VERSION}
    focus = open_focus(root, event)
    if focus:  # what the session said at launch; the receipt copies it, never today's focus
        attempt.update(focus_id=focus[0], focus_folder=focus[1])
    path = launch_path(root, event)
    # ponytail: three simultaneous identical launches can lose one attempt from the ambiguous list
    if call_id(event) is None and not create_exclusive(path, attempt):
        existing = read_json(path, {})
        attempts = existing.get("attempts") if existing.get("ambiguous") else [existing]
        write_json(path, {"ts": now, "ambiguous": True, "attempts": (attempts or []) + [attempt],
                          "schema_version": SCHEMA_VERSION})
    elif call_id(event) is not None:
        write_json(path, attempt)


def open_focus(root, event):
    """(focus_id, folder) of this session's open focus, or None. One directory test when no focus was ever
    opened; an unreadable or malformed record, or a missing session id, counts as none."""
    if not os.path.isdir(state_path(root, "focus")):
        return None
    try:
        module = focus_module()
        episode = module.open_episode(module.read(root, event.get("session_id")))
        return (episode["focus_id"], episode["analysis_path"]) if episode else None
    except Exception:
        return None


def pins_of(launch, record):
    """The pins a launch checked for this plan, else the approval's own."""
    checked = (launch or {}).get("pins") or {}
    return (checked[record["hash"]] if record["hash"] in checked else record.get("pins")) or {}


def reported_call(root, event):
    """Whether a receipt of this session already names this call id (a duplicate Post callback)."""
    call = call_id(event)
    if not call:
        return False
    try:
        with open(state_path(root, "receipts.jsonl"), "rb") as handle:
            handle.seek(0, os.SEEK_END)
            end = handle.tell()
            carry = b""
            # Scan backwards in 1 MB chunks: one receipt can be larger than the old single-chunk window.
            while end > 0:
                step = min(1 << 20, end)
                handle.seek(end - step)
                block = handle.read(step) + carry
                end -= step
                lines = block.split(b"\n")
                carry = lines.pop(0)  # may continue into the earlier chunk
                for line in lines:
                    text = line.decode("utf-8", "replace")
                    if '"call_id": ' + json.dumps(call) in text and json.dumps(event.get("session_id")) in text:
                        return True
            text = carry.decode("utf-8", "replace")
            return '"call_id": ' + json.dumps(call) in text and json.dumps(event.get("session_id")) in text
    except OSError:
        return False


def take_attempt(root, event):
    """This call's launch record, removed once read: {"match": matched | unmatched | ambiguous, "attempt": the
    record or None, "note": why not matched, "candidates": attempt ids when ambiguous}. Taking is one atomic
    rename, so two callbacks for one record cannot both match it."""
    path = launch_path(root, event)
    claim = "{}.{}.{}.taken".format(path, os.getpid(), os.urandom(4).hex())
    try:
        os.rename(path, claim)
    except OSError:
        note = ("duplicate callback: this call id already reported" if reported_call(root, event)
                else "no launch record for this call")
        return {"match": "unmatched", "attempt": None, "note": note, "candidates": []}
    try:
        with open(claim, encoding="utf-8") as handle:
            raw = handle.read()
        loaded = json.loads(raw)
    except (OSError, ValueError):
        loaded = None
    if not isinstance(loaded, dict) or not isinstance(loaded.get("ts"), (int, float)) or isinstance(loaded.get("ts"), bool):
        # A truncated or malformed record is not an old one: keep its bytes and say it could not be read,
        # instead of reporting "older than 24 h" and losing what it said.
        folder = os.path.dirname(path)
        os.makedirs(os.path.join(folder, "abandoned"), exist_ok=True)
        try:
            os.replace(claim, os.path.join(folder, "abandoned", "unreadable-" + os.path.basename(path)))
        except OSError:
            pass
        return {"match": "unmatched", "attempt": None, "candidates": [],
                "note": "launch record unreadable (kept in launches/abandoned/)"}
    record = loaded
    try:
        os.remove(claim)
    except OSError:
        pass
    if record.get("ts", 0) < time.time() - LAUNCH_SECONDS:  # a very late report: the attempt stays incomplete
        folder = os.path.dirname(path)
        os.makedirs(os.path.join(folder, "abandoned"), exist_ok=True)
        write_json(os.path.join(folder, "abandoned", "{}-{}".format(int(record.get("ts", 0)), os.path.basename(path))),
                   dict(record, schema_version=record.get("schema_version", SCHEMA_VERSION)))
        return {"match": "unmatched", "attempt": None, "candidates": [],
                "note": "launch record older than {} h".format(LAUNCH_SECONDS // 3600)}
    if record.get("ambiguous"):
        attempts = [a for a in record.get("attempts") or [] if isinstance(a, dict)]
        ids = record.get("candidates") or [a.get("attempt_id") for a in attempts]
        if len(attempts) > 1:  # which attempt this Post belongs to is not known: one is consumed, never named
            create_exclusive(path, dict(record, attempts=attempts[1:], candidates=ids,
                                        schema_version=record.get("schema_version", SCHEMA_VERSION)))
        return {"match": "ambiguous", "attempt": None, "candidates": ids,
                "note": "{} identical launches without a call id".format(len(ids))}
    if not record.get("attempt_id"):
        return {"match": "unmatched", "attempt": record, "candidates": [],
                "note": "launch record predates attempt ids"}
    return {"match": "matched", "attempt": record, "note": None, "candidates": []}


def open_launches(root, digest, since):
    """How many runs under approval `digest` the gate let through since `since` whose Post has not arrived: a
    receipt is written only at Post, so parallel calls would otherwise all pass a run limit. A call's launch
    record is removed when its Post is read, so a run is never counted as a launch and as a receipt."""
    folder, found = state_path(root, "launches"), 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        record = read_json(os.path.join(folder, name), {}) if name.endswith(".json") else {}
        attempts = record.get("attempts") if isinstance(record, dict) and record.get("ambiguous") else [record]
        for attempt in attempts if isinstance(attempts, list) else []:
            if not isinstance(attempt, dict) or not isinstance(attempt.get("ts"), (int, float)) or attempt["ts"] < since:
                continue
            for entries in (attempt.get("runs") or {}).values():
                found += sum(1 for e in entries if isinstance(e, dict) and digest in (e.get("plans") or []))
    return found


def stat_pair(path):
    """[size, mtime_ns] of a path, or None when it does not exist."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return [info.st_size, info.st_mtime_ns]


def folder_files(folder, room, deadline):
    """(files under `folder`, recursively, None), or (None, reason) when there are more than `room` or time ran out."""
    files, seen = [], set()
    for here, dirs, names in os.walk(folder, followlinks=True):  # a symlinked sub-folder holds output files too
        real = os.path.realpath(here)
        if real in seen:  # a link back into a folder already listed
            dirs[:] = []
            continue
        seen.add(real)
        dirs.sort()
        files += [os.path.join(here, name) for name in sorted(names)]
        if len(files) > room:
            return None, "cap reached ({} files)".format(MAX_OBSERVED_OUTPUTS)
        if time.time() >= deadline:
            return None, "time limit"
    return files, None


def expand_outputs(root, words, deadline):
    """(paths, None) for the declared output paths of a plan, repo-relative where they are inside it, or
    (None, reason) when they cannot be watched: a `**` pattern, more than MAX_OBSERVED_OUTPUTS files, or time
    ran out. Literal paths and one-level globs; a declared folder (or a glob hit that is one) stands for the
    files inside it, recursively, within the same cap, so nothing is ever listed partially."""
    paths = []
    for word in words:
        word = os.path.expanduser(word)
        full = word if os.path.isabs(word) else os.path.join(root, word)
        hits = [full]
        if re.search(r"[*?\[]", word):
            if "**" in word:
                return None, "pattern with ** not expanded: " + word
            hits = []
            # ponytail: glob lists a whole folder before matching; a folder of millions of files is slow here
            for hit in glob.iglob(full):
                hits.append(hit)
                if len(paths) + len(hits) > MAX_OBSERVED_OUTPUTS:
                    break
                if time.time() >= deadline:
                    return None, "time limit"
        for hit in hits:
            found = [hit]
            if os.path.isdir(hit):
                found, reason = folder_files(hit, MAX_OBSERVED_OUTPUTS - len(paths), deadline)
                if reason:
                    return None, reason
            for item in found:
                rel = os.path.relpath(item, root)
                rel = item if rel == ".." or rel.startswith(".." + os.sep) else rel
                if rel not in paths:
                    paths.append(rel)
        if len(paths) > MAX_OBSERVED_OUTPUTS:
            return None, "cap reached ({} files)".format(MAX_OBSERVED_OUTPUTS)
    return paths, None


def snapshot_outputs(root, plan, budget):
    """The launch-entry fields that record the plan's declared outputs before the run."""
    words = (output_words(plan) or [])[:MAX_OUTPUT_WORDS]
    if not words:
        return {"outputs_skipped": "no declared outputs"}
    paths, reason = expand_outputs(root, words, budget["deadline"])
    if reason:
        return {"outputs_skipped": reason}
    return {"outputs_declared": words, "outputs_before": dict((p, stat_pair(os.path.join(root, p))) for p in paths)}


def observe_outputs(root, launch, budget):
    """(outputs_changed, outputs_observation) for one matched launch entry, compared with its snapshot."""
    if launch.get("outputs_skipped"):
        return None, "skipped: " + launch["outputs_skipped"]
    before = launch.get("outputs_before")
    if not isinstance(before, dict):
        return None, "skipped: no output snapshot in the launch record"
    paths, reason = expand_outputs(root, launch.get("outputs_declared") or [], budget["deadline"])
    if reason:
        return None, "skipped: {} when the run ended".format(reason)
    now = dict((p, stat_pair(os.path.join(root, p))) for p in set(paths) | set(before)
               if not os.path.isdir(os.path.join(root, p)))  # a folder stands for its files
    created = sorted(p for p in now if before.get(p) is None and now[p] is not None)
    changed = sorted(p for p in before if before[p] is not None and now.get(p) is not None
                     and list(before[p]) != now[p])
    return {"created": created, "changed": changed,
            "deleted": sorted(p for p in before if before[p] is not None and now.get(p) is None),
            # [size, mtime_ns] at the Post, so verify can tell a later write from this run's own
            "after": dict((p, now[p]) for p in created + changed)}, "observed"


def pin_limitations(pins, what):
    """Why a pin identifies its file less strongly than a content hash, one string per weak pin."""
    found = []
    for rel in sorted(pins or {}):
        pin = pins[rel]
        if isinstance(pin.get("skipped"), str):
            found.append("{} {}: not fingerprinted ({})".format(what, rel, pin["skipped"]))
        elif pin.get("missing") is True:
            found.append("{} {}: did not exist when approved".format(what, rel))
        elif pin.get("folder") is True:
            found.append("{} {}: folder pinned by its file listing, not by content".format(what, rel))
        elif "sha256" not in pin:
            found.append("{} {}: pinned by size and modification time only".format(what, rel))
    return found


def write_instance(root, record, complete):
    """Write the approval instance (the frozen contract of this approval) under approval-instances/<hash>/ unless
    that exact freeze is already there, and return its id. The id covers the frozen content (plan, pins, scripts,
    preparation, limitations) but not the approval time or session, so approving the same freeze again reuses the
    instance; different pins under the same prose make a second one. Instances are never rewritten."""
    clear_scan_memo()
    limitations = []
    if not complete:
        limitations.append("prepared before readiness was recorded (legacy entry without `ready`): that pinning "
                           "and the card finished is not established")
    limitations += pin_limitations(record.get("pins"), "input") + pin_limitations(record.get("scripts"), "script")
    body = {"schema": "mycelium-extra.approval-instance.v1", "hash": record["hash"],
            "plan_sha256": sha256(record["plan"].encode("utf-8")).hexdigest(),
            "pins": record.get("pins") or {}, "scripts": record.get("scripts") or {},
            "limitations": limitations, "prepared": "complete" if complete else "legacy-no-ready"}
    for key in ("validation", "execution"):  # only when declared, so a plan without the blocks keeps its id
        if record.get(key):
            body[key] = record[key]
    instance_id = sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]
    path = state_path(root, "approval-instances", record["hash"], instance_id + ".json")
    if not os.path.isfile(path):
        write_json(path, dict(body, instance_id=instance_id, approved_at=record["approved_at"],
                              session_id=record.get("session_id")))
    return instance_id


def blocks_module():
    """hooks/validation.py (the plan's two optional comment blocks), imported only when a plan has one."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import validation
    return validation


BLOCK_START = re.compile(r"<!--\s*(validation-bindings|exact-execution)\b")


def prepare_blocks(root, text):
    """({"validation": ..., "execution": ...}, errors) for a plan: only the blocks it has, each checked and, for
    bindings, with its test files pinned. Without a block: ({}, [])."""
    if not BLOCK_START.search(text):
        return {}, []
    module = blocks_module()
    rows = [row["num"] for row in plan_rows(text) or []]
    found, errors = {}, []
    for key, read in (("validation", module.read_bindings), ("execution", module.read_exact)):
        value, problems = read(text, rows, root)
        errors += problems
        if value:
            found[key] = value
    return ({}, errors) if errors else (found, [])


def invalid_card(digest, errors):
    """The card of a plan whose blocks are invalid: the problems, and no offer to approve."""
    lines = ["mycelium-extra \u00b7 plan {} cannot be approved: its validation-bindings or exact-execution "
             "block is invalid".format(digest)]
    lines += ["  - " + clean(error, 300) for error in errors[:12]]
    lines += ["  \u2026 and {} more".format(len(errors) - 12)] * (len(errors) > 12)
    lines.append("Fix the block and show the plan again; nothing here can be approved as written.")
    return "\n".join(lines)


def cwd_rel(root, cwd):
    """The folder a run starts in, repo-relative ("." for the root); outside the repository it stays absolute."""
    rel = os.path.relpath(os.path.realpath(cwd), os.path.realpath(root))
    return "." if rel == "." else str(cwd) if rel.startswith("..") else rel.replace(os.sep, "/")


def launch_argv(tokens, root, cwd, config):
    """(argv, inline variables) of one run: the words from the program on (wrappers such as `conda run`, `srun`
    or `timeout` and leading `VAR=value` words are not part of it) and the `VAR=value` words before it."""
    info = {}
    _classify(tokens, root, cwd, config, info)
    head = info.get("head")
    if head is None:
        return None, {}
    inline = dict(t.split("=", 1) for t in tokens[:head] if is_assignment(t) and not t.startswith(EXPLORE_VAR + "="))
    return tokens[head:], inline


def step_names_run(step, label, paths):
    """Whether an exact-execution step is about this run: its argv names one of the run's gated scripts (a
    path as written in the step's folder, or `-m` module), else, for a command with no script, its program."""
    argv = step["argv"]
    named = set()
    for j, word in enumerate(argv):
        if j and word.startswith("-"):
            continue
        for candidate in [word] + ([word.replace(".", "/") + ".py"] if j and argv[j - 1] == "-m" else []):
            named.add(posixpath.normpath(posixpath.join(step["cwd"], candidate)))
    if paths:
        return any(path in named for path in paths)
    return os.path.basename(argv[0]) == label


def exact_step_check(root, config, record, label, paths, tokens, cwd):
    """(launch-entry fields, deny lines) for one covered run against its plan's exact-execution steps. A plan
    without the block: ({}, []), a broad grant. A run no step is about: exact_match False. A run a step is
    about must equal one declared argv, in its folder, but for the operational flags."""
    execution = record.get("execution")
    if not execution:
        return {}, []
    steps = [step for step in execution["steps"] if step_names_run(step, label, paths)]
    if not steps:
        return {"exact_match": False}, []
    head = "mycelium-extra gate: blocked because plan {} froze the command of row {} (exact-execution) and this run ".format(
        record["hash"], steps[0]["row"])
    if isinstance(cwd, UnknownFolder):
        return {}, [head + "starts in an unresolved folder (`{}`, a shell expansion the gate cannot resolve), which "
                    "cannot satisfy an exact step. Write the folder literally (`env -C analysis/x ...`) or `cd` there first.".format(cwd.raw)]
    argv, inline = launch_argv(tokens, root, cwd, config)
    module, where, reasons = blocks_module(), cwd_rel(root, cwd), []
    for step in steps:
        ok, why = module.argv_matches(step["argv"], argv, where, step["cwd"], step["operational"], step["env"], inline)
        if ok:
            return {"exact_match": True, "exact_step": step["row"]}, []
        reasons.append((step, why))
    lines = [head + "differs: {}.".format(reasons[0][1])]
    for step, _ in reasons[:3]:
        env = "".join(" {}={}".format(k, v) for k, v in sorted(step["env"].items()))
        lines.append("  declared: {}   (folder {}{})".format(" ".join(step["argv"]), step["cwd"],
                                                              ", env" + env if env else ""))
    lines.append("  actual:   {}   (folder {}{})".format(
        " ".join(argv or tokens), where, ", inline" + "".join(" {}={}".format(k, v) for k, v in sorted(inline.items()))
        if inline else ""))
    flags = sorted(set(f for step, _ in reasons for f in step["operational"]))
    lines.append("An operational retry may differ only in the flags the plan lists as operational ({}). A changed "
                 "analytical argument (model, contrast, threshold, input, seed) changes the approved computation: "
                 "go back to the researcher, who approves a revised plan with `approve`. Do not work "
                 "around this block.".format(", ".join(flags) or "none"))
    return {}, lines


def invocation_note(root, config, check, plan):
    """Whether a check's invocation would be seen by the gate, and covered by this plan's table."""
    import shlex
    command = " ".join(shlex.quote(word) for word in check["invocation"])
    runs = list(analyse_command(command, root, root, config))
    if not runs:
        return ("not gated, so its runs are not recorded: put the test under a gated path or add its folder to "
                "`gated_paths` in gate.json")
    if all(covering(root, run[1], run[2], [{"plan": plan}]) for run in runs):
        return "gated, named in the plan table"
    return "gated but not named in the plan table, so a run would be denied"


def validation_lines(root, config, plan, validation):
    """The card's lines for a plan's validation bindings: one per check."""
    if not validation:
        return []
    lines = ["Validation bindings (the gate pins the files; `declared by` is the plan's own claim, not verified)"]
    for check in validation["checks"]:
        lines.append("  " + clean("{} \u00b7 row {} \u00b7 {} \u00b7 declared by {} \u00b7 {} test file{} pinned \u00b7 runs "
                           "`{}`: {}".format(
                               check["id"], check["plan_row"], "required" if check["required"] else "optional",
                               check["defined_by"], len(check["files"]), "" if len(check["files"]) == 1 else "s",
                               " ".join(check["invocation"]), invocation_note(root, config, check, plan)), CARD_WIDTH - 2))
    return lines


def validation_denial(stale):
    """The deny text for pinned validation files that changed: [(plan hash, [(check id, path, state)])]."""
    lines = []
    for digest, changes in stale:
        lines.append("mycelium-extra gate: blocked because a validation file pinned by plan {} is no longer as "
                     "approved:".format(digest))
        lines.extend("  - check {}: {} {}".format(check, path, state) for check, path, state in changes)
        lines.append("An approved acceptance expectation is frozen with the plan, and a changed expectation does "
                     "not carry the old acceptance evidence. The plan must be shown and approved again: present "
                     "it, and the user approves the new files with `approve`. Do not work around this "
                     "block.")
    return lines


def covering_any(root, label, paths, cwd, approvals):
    """(approvals covering a run, the paths they cover). Run in an unknown folder, the run counts as covered
    if a plan covers any one of its readings."""
    records = covering(root, label, paths, approvals)
    for other_label, other_paths in getattr(cwd, "readings", ()):
        if records:
            break
        records, paths = covering(root, other_label, other_paths, approvals), other_paths
    return records, paths


def wrapped_gated_paths(root, config, tokens, cwd, paths):
    """The gated paths an `sbatch --wrap` payload runs, from the job's folder (first reading only)."""
    found = []
    for payload in flag_values(after_word(tokens, "sbatch"), ("--wrap",)):
        for inner in analyse_command(payload, root, job_cwd(tokens, cwd), config):
            found += [p for p in inner[2] if p not in paths + found]
    return found


def names_all(root, record, paths):
    table = plan_table(record.get("plan", ""))
    return all(path_in_plan(root, p, table) for p in paths)


def covering(root, label, paths, approvals):
    """The approvals whose plan table covers a run, oldest first."""
    found = []
    for record in approvals:
        table = plan_table(record.get("plan", ""))
        if paths:
            if all(path_in_plan(root, path, table) for path in paths):
                found.append(record)
        elif names_command(label, table):
            found.append(record)
    return sorted(found, key=lambda record: record.get("approved_at", 0))


def bullets(items, limit=10):
    items = list(items)
    return ["    \u2022 " + item for item in items[:limit]] + (
        ["    \u2026 and {} more".format(len(items) - limit)] if len(items) > limit else [])


def scope_lines(root, plan, config):
    """Which gated runs approving this plan would let through."""
    if not plan_table(plan).strip():
        return ["  Runs allowed: none (the plan has no plan table; only its paths and commands count)"]
    paths, commands = plan_grants(root, plan, config)
    runs = paths + commands
    if not runs:
        return ["  Runs allowed: none (the plan table names no gated script, folder, or command)"]
    return ["  Runs allowed \u00b7 broad grant: any arguments"] + bullets(runs)


def expand_braces(word, limit=MAX_OUTPUT_WORDS):
    """`a_{x,y}.csv` -> `a_x.csv`, `a_y.csv`, every group in turn; `{sample}` (no comma) -> `*`.
    At most `limit` words: a longer expansion is cut, so ask for one more than you accept."""
    match = re.search(r"\{([^{}]*)\}", word)
    if not match:
        return [word]
    head, tail = word[:match.start()], word[match.end():]
    parts = match.group(1).split(",") if "," in match.group(1) else ["*"]
    return [w for part in parts for w in expand_braces(head + part + tail, limit)][:limit]


# What an `Inputs:` or `Outputs:` line names, read as literal paths. Nothing is evaluated: a shell
# expression, a pattern an Inputs line cannot use, a quote left open, or an expansion cut short is
# reported in `notes` and its text is never read as paths, so a fragment cannot stand for the file.
MAX_PATH_LINE = 4000   # characters of one line that are read
MAX_PATHS = 500        # paths read from one kind of line
EXPRESSION = re.compile(r"\S*\$(?:\([^)]*\)|[\w({])\S*")   # $VAR, ${VAR}, $(command ...)
PATTERN = re.compile(r"[{}*]|\?(?=[\w./])")           # a glob or brace pattern
LISTED = re.compile(r",\s+\S")                         # `a.tsv, b.tsv` inside one pair of quotes
QUOTE_END = " \t,;:)].`"                                # what may follow a closing single quote


def path_note(item, reason):
    return "`{}` {}".format(clean(item, 60), reason)


def closing_quote(line, start):
    """Index of the quote that closes the one at `start`, or -1. A single quote closes only before
    a space or punctuation, so `'data/o'brien.tsv'` is one path."""
    if line[start] != "'":
        return line.find(line[start], start + 1)
    for k in range(start + 1, len(line)):
        if line[k] == "'" and (k + 1 == len(line) or line[k + 1] in QUOTE_END):
            return k
    return -1


def split_quoted(line):
    """(pieces, notes): `line` as ("text", unquoted run) and ("quoted", literal) pieces. A backtick
    or a double quote opens anywhere; a single quote only after a space or an opening mark, so an
    apostrophe in prose is not one. Nothing after a quote left open is read."""
    pieces, notes, start, i = [], [], 0, 0
    while i < len(line):
        mark = line[i]
        if mark == "`" or (mark in "'\"" and (i == 0 or line[i - 1] in " \t(,;:=[")):
            end = closing_quote(line, i)
            if end < 0:
                notes.append(path_note(line[i:], "opens a quote that is never closed; nothing after it is read"))
                return pieces + [("text", line[start:i])], notes
            pieces += [("text", line[start:i]), ("quoted", line[i + 1:end])]
            start = i = end + 1
        else:
            i += 1
    return pieces + [("text", line[start:])], notes


def quoted_problem(item, root=None, pattern=True):
    """Why the text between quotes is not one literal path, or None. A name that exists is always
    taken as written (`root` known); a pattern is an error only where `pattern` is true."""
    if not item.strip():
        return "an empty quotation names no path"
    if re.search(r"\$(?:\(|[\w{])", item):
        return "is a shell expression; it is not evaluated, so name the literal path"
    if root is not None and os.path.exists(os.path.join(root, os.path.expanduser(item.strip()))):
        return None
    if pattern and PATTERN.search(item):
        return "is a pattern, not a path; name each file"
    if LISTED.search(re.sub(r"\{[^{}]*\}", "", item)):
        return "holds more than one path; put each in its own quotes"
    return None


def read_inputs(text, root=None):
    """(words, notes) for the plan's `Inputs:` lines; words is None without one. Quoted paths are
    kept whole (a quoted name that exists as written is taken even when it looks like a pattern,
    which needs `root`); unquoted words are the simple paths read since 0.9.x."""
    lines = INPUTS_LINE.findall(text)
    if not lines:
        return None, []
    words, notes = [], []

    def add(word):
        if word and word not in words and len(words) < MAX_PATHS:
            words.append(word)
        elif len(words) == MAX_PATHS and word not in words:
            notes.append("more than {} paths on the `Inputs:` lines; the rest are not read".format(MAX_PATHS))

    for line in lines:
        if len(line) > MAX_PATH_LINE:
            notes.append(path_note(line[:30], "starts a line longer than {} characters; the rest is not read".format(MAX_PATH_LINE)))
        pieces, found = split_quoted(line[:MAX_PATH_LINE])
        notes += found
        for kind, piece in pieces:
            if kind == "quoted":
                problem = quoted_problem(piece, root)
                if problem:
                    notes.append(path_note(piece, problem) if piece.strip() else problem)
                else:
                    add(piece.strip()[2:] if piece.strip().startswith("./") else piece.strip())
                continue
            piece = EXPRESSION.sub(lambda m: notes.append(path_note(
                m.group(0), "is a shell expression; it is not evaluated, so name the literal path")) or " ", piece)
            tokens, skip = piece.split(), False
            for token in tokens:
                core = re.sub(r"^(\*+|_+)(.+?)\1$", r"\2", token)
                if skip:
                    skip = False
                elif core.endswith("\\"):
                    notes.append(path_note(core, "ends in a backslash; quote a path that has a space"))
                    skip = True  # the rest of the name is the next word
                elif PATTERN.search(core) and ("/" in core or re.search(r"\.\w", core)):
                    folder = core[:PATTERN.search(core).start()].rpartition("/")[0]
                    notes.append(path_note(core, "is a pattern, not a path; name each file" + (
                        " (its folder `{}` is pinned instead)".format(folder) if folder else "")))
                    add(folder[2:] if folder.startswith("./") else folder)
                else:
                    for word in PATHLIKE.findall(token):
                        word = word.rstrip(".,;:")
                        add(word[2:] if word.startswith("./") else word)
    return words, notes


def read_outputs_notes(text):
    """(words, shorthand, notes) on the plan's `Outputs:` lines, or (None, [], []) without one. A
    `{a,b}` list is expanded and a `<name>` placeholder read as `*`; a word starting with `…` or
    `...` names no path, so it is set aside as shorthand for the card and verify to flag. A quoted
    path is kept whole, spaces and all."""
    lines = OUTPUTS_LINE.findall(text)
    if not lines:
        return None, [], []
    words, shorthand, notes = [], [], []

    def expand(item):
        found = expand_braces(item, MAX_OUTPUT_WORDS + 1)
        if len(found) > MAX_OUTPUT_WORDS:
            notes.append(path_note(item, "expands to more than {} paths; name them".format(MAX_OUTPUT_WORDS)))
        elif any("{" in w or "}" in w for w in found):
            notes.append(path_note(item, "has unbalanced braces"))
        else:
            return found
        return []

    for line in lines:
        if len(line) > MAX_PATH_LINE:
            notes.append(path_note(line[:30], "starts a line longer than {} characters; the rest is not read".format(MAX_PATH_LINE)))
        pieces, found = split_quoted(line[:MAX_PATH_LINE])
        notes += found
        for kind, piece in pieces:
            if kind == "quoted":
                problem = quoted_problem(piece, pattern=False)
                if problem:
                    notes.append(path_note(piece, problem) if piece.strip() else problem)
                elif piece.strip().startswith(("\u2026", "...")):
                    shorthand += [piece.strip()] * (piece.strip() not in shorthand)
                else:
                    words += expand(re.sub(r"<[\w-]+>", "*", piece.strip()))
                continue
            piece = EXPRESSION.sub(lambda m: notes.append(path_note(
                m.group(0), "is a shell expression; it is not evaluated, so name the literal path")) or " ", piece)
            shorthand += [w for w in OUTPUT_SHORTHAND.findall(piece) if w not in shorthand]
            piece = re.sub(r"<[\w-]+>", "*", OUTPUT_SHORTHAND.sub(" ", piece))
            piece = OUTPUT_BRACES.sub(lambda m: " ".join(expand(m.group(0))) or " ", piece)
            words += OUTPUT_WORD.findall(piece)
    for word in plain_output_words(words):
        notes.append(path_note(word, "has no `/` or `.`, so it names no path; name the full path"))
    return words, shorthand, notes


def plain_output_words(words):
    """The words from an `Outputs:` line that name no path (no `/` and no `.`), `none` aside."""
    plain = []
    for word in words:
        word = word.rstrip(".,;:")
        if word and word.lower() != "none" and "/" not in word and "." not in word and word not in plain:
            plain.append(word)
    return plain


def read_outputs(text):
    """(words, shorthand) on the plan's `Outputs:` lines, or (None, []) without one; see read_outputs_notes."""
    return read_outputs_notes(text)[:2]


def output_words(text):
    """The paths on the plan's `Outputs:` lines, or None when it has none."""
    found = read_outputs(text)[0]
    if found is None:
        return None
    words = []
    for word in found:
        word = word.rstrip(".,;:")
        if ("/" in word or re.search(r"\.\w+$", word)) and word not in words:
            words.append(word)
    return words


def shorthand_line(text):
    shorthand = read_outputs(text)[1]
    return ["Shorthand, not read: {}; name the full path".format(", ".join(shorthand))] if shorthand else []


def output_lines(text):
    """The paths on the plan's `Outputs:` lines, which verify checks after the runs."""
    words = output_words(text)
    if words is None:
        return ["  Outputs: none named (no `Outputs:` line)"]
    return (["  Outputs"] + bullets(words) if words else ["  Outputs: none"]) + [
        "  " + line for line in shorthand_line(text)]


UNIGNORED = ("Warning: `{0}/` is not in .gitignore, so Mycelium's stop check counts the gate's receipts "
             "as session changes. Fix: add `{0}/` to .gitignore (mycelium-extra init does this).").format(STATE_DIR)


def state_unignored(root):
    """True when Mycelium (`.living/`) shares this git repository and the state folder is not ignored."""
    if not os.path.isdir(os.path.join(root, ".living")) or not git(root, "rev-parse", "--is-inside-work-tree"):
        return False
    return git(root, "check-ignore", "-q", STATE_DIR + "/gate.json") is None


def approval_card(root, text, config, digest, pins, outside, previous, scripts=None, blocks=None, session_id=None):
    """(the card to show, the parts `card <hash> checks|diff|full` shows on request)."""
    card, details = procedure_card(root, text, config, digest, pins, outside, previous, scripts or {}, blocks or {},
                                   session_id=session_id)
    if not card:
        card = "\n".join(["mycelium-extra \u00b7 plan ready for approval",
                          "  \u25b6 approve  (or approve plan {})".format(digest), ""]
                         + scope_lines(root, text, config) + pin_lines(pins, outside, previous)
                         + script_lines(root, scripts, config) + output_lines(text)
                         + ["  " + line for line in unread_lines(root, text)])
    if state_unignored(root):
        def warn(text):
            head, _, rest = text.partition("\n")
            return "\n".join([head, UNIGNORED, rest])
        card = warn(card)
        if details:
            details["full"] = warn(details["full"])
    return card, details


# ---------------------------------------------------------------- the procedure card
# What the user reads to check a plan: its question, goal, steps with their choices and checks,
# and everything the gate would let run. Display only: the gate still approves from plan_table,
# and nothing quoted here is read back as a path or a command.

CARD_STEPS = 15    # steps shown at all; the plan above lists the rest
CARD_CELL = 200   # a choice or a check is quoted up to this many characters
CARD_PREFIX = 12   # a shared path prefix is stripped when it is at least this long
LINT_EXT = (".py", ".R", ".r", ".ipynb", ".qmd", ".Rmd", ".rmd")  # what verify's lint reads
LINT_SECONDS = 8   # each language's linter gets this long on the card; verify's own check gets longer
CARD_WIDTH = 250   # no line of the card, except a grant or a diff line, is longer
CARD_WRAP = 72     # the compact card wraps its question and checks at this width
CARD_ASK = re.compile(r"^\s*card ([0-9a-f]{8})(?:\s+(checks|diff|full))?\s*[.!]?\s*$", re.IGNORECASE)
ABS_PATH = re.compile(r"(?<![\w./~-])/[^\s`|'\"]+")
CONTROL = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|[\x00-\x1f\x7f]")
APPROVE_WORDS = re.compile(r"approve\s+(?:plan|amendment|freeze)", re.IGNORECASE)
DONE_MARK = re.compile(r"\s*\(done\)", re.IGNORECASE)
FLAG_WORDS = re.compile(r"\b(fail\w*|flag\w*|warn\w*|error\w*|diverg\w*|mismatch\w*|unverified)\b",
                        re.IGNORECASE)
QUESTION_LINE = re.compile(r"^>\s*Question[^:]*:\s*(.*)$", re.MULTILINE)
OBJECTIVE_LINE = re.compile(r"^[\s>*_`-]*objective[\s*_`]*[.:]?[\s*_`]*(.*)$", re.IGNORECASE)
EVIDENCE_HEAD = re.compile(r"^[\s>*_`-]*evidence\b", re.IGNORECASE)
FACTS_LINE = re.compile(r"^Facts:.*$", re.MULTILINE)
EVIDENCE_TAG = re.compile(r"\s*\[(agent-derived|agent-asserted|human-stated)[^\]]*\]\s*$")
TAG_WORD = {"agent-derived": "derived", "agent-asserted": "asserted", "human-stated": "stated"}


def cut_words(text, limit):
    """`text` shortened to `limit` characters with a closing ellipsis, cut at a space when that keeps at least half
    of the room: `record its path with the init skill` never ends `record its pat`. One long word is cut hard."""
    if len(text) <= limit:
        return text
    head = text[:limit - 1]
    if text[limit - 1:limit] != " " and " " in head and len(head.rsplit(" ", 1)[0]) >= limit // 2:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip() + "\u2026"


def clean(text, limit=CARD_CELL):
    """Plan text made safe to quote: no control or ANSI characters, no markup, no `approve plan`
    phrase (only the card's last line may offer one), one line, shortened."""
    text = " ".join(CONTROL.sub(" ", text).replace("`", "").replace("**", "").split())
    text = APPROVE_WORDS.sub("approve-plan", text)
    return cut_words(text, limit)


def comparison_text(text):
    """Plan text as it is compared between plans: control and ANSI characters become spaces and
    whitespace is collapsed; nothing else is changed and nothing is shortened. clean() is for display."""
    return " ".join(CONTROL.sub(" ", text).split())


def short_runs(root, cell):
    """Absolute paths in a step cell: inside the project, root-relative; outside, the program's name."""
    def fix(match):
        path = match.group(0)
        return path[len(root) + 1:] if path.startswith(root + "/") else os.path.basename(path) or path
    return ABS_PATH.sub(fix, cell)


def first_sentence(text):
    return re.split(r"(?<=[.;])\s", text, 1)[0]


def needs_confirm(source):
    """A default or an inherited choice is the agent's, so the card marks it for the user to confirm."""
    return source.lower().startswith(("default", "inherited"))


def source_tag(cell):
    cell = " ".join(CONTROL.sub(" ", cell).replace("`", "").split())
    low = cell.lower()
    if low.startswith("user"):
        return "you"
    if low.startswith(("default", "repo", "inherited")):
        return clean(cell.split(";")[0], 48)
    return clean(cell, 24)


def card_question(text):
    found = QUESTION_LINE.search(text)
    return clean(found.group(1), 200) if found and found.group(1).strip() else "none in the plan"


def objective_text(text):
    """The plan's objective as written, or None without one."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        found = OBJECTIVE_LINE.match(line)
        if found:
            return found.group(1).strip() or next((l.strip() for l in lines[i + 1:] if l.strip()), "")
    return None


def card_goal(text):
    goal = objective_text(text)
    return "none in the plan" if goal is None else clean(goal, 240)


def evidence_flags(text):
    """The Evidence bullets that name a failure or a flag, tagged by how the fact was established."""
    found, inside = [], False
    for line in text.splitlines():
        if EVIDENCE_HEAD.match(line):
            inside = True
            continue
        if not inside:
            continue
        bullet = re.match(r"^\s*[-*]\s+(.*)$", line)
        if not bullet:
            if line.strip() and not line.startswith(" "):
                break
            continue
        body = bullet.group(1)
        if FLAG_WORDS.search(body):
            tag = EVIDENCE_TAG.search(body)
            found.append(clean(EVIDENCE_TAG.sub("", body), 150) + (" [{}]".format(TAG_WORD[tag.group(1)]) if tag else ""))
    return found


def shared_prefix(paths):
    paths = sorted(set(p for p in paths if p and not os.path.isabs(p)))
    if len(paths) < 2:
        return ""
    prefix = os.path.commonpath(paths)
    return prefix if len(prefix) >= CARD_PREFIX else ""


def prose_only(root, text, config, listed):
    """Scripts the plan mentions outside its Step cells (and outside Inputs and Outputs), which approve nothing."""
    table, found = plan_table(text), []
    for word in PATHLIKE.findall(text):
        word = word.rstrip(".,;:").rstrip("/")
        if word.startswith("./"):
            word = word[2:]
        if "/" not in word or not SCRIPT_EXT.search(word) or word in listed:
            continue
        rel = gated_rel(root, root, word, config)
        if rel and rel not in found and not path_in_plan(root, rel, table):
            found.append(rel)
    return found


def names(items, short):
    """The first three paths; with more than one, the folder they share is named once."""
    items = sorted(items)
    base = os.path.commonpath(items) if len(items) > 1 and not any(os.path.isabs(i) for i in items) else ""
    shown = [i[len(base) + 1:] if base and i.startswith(base + "/") else short(i) for i in items[:3]]
    more = ", \u2026 and {} more".format(len(items) - 3) if len(items) > 3 else ""
    lead = " under {}/: ".format(short(base)) if base and all(i.startswith(base + "/") for i in items) else ": "
    return lead + ", ".join(shown) + more


def all_approvals(root, config=None):
    """Every approval on record, newest first, or None when reading them ran out of time."""
    records = scan_approvals(root, config)
    if records is None:
        return None
    found = [record for record in records if record and record.get("plan")]
    return sorted(found, key=lambda record: record.get("approved_at", 0), reverse=True)


def read_receipts_checked(root):
    """(receipts, number of non-blank lines that did not parse). A torn line (two machines appending to one file
    on a network drive) loses a receipt, so a count taken from the rest may be low."""
    receipts, unread = [], 0
    try:
        with open(state_path(root, "receipts.jsonl"), encoding="utf-8", errors="replace") as handle:
            for line in handle:
                try:
                    record = json.loads(line)
                except ValueError:
                    record = None
                if isinstance(record, dict):
                    receipts.append(record)
                else:
                    unread += bool(line.strip())
    except OSError:
        pass
    return receipts, unread


def read_receipts(root):
    return read_receipts_checked(root)[0]


def baseline_plan(root, config, digest, text, paths, outputs):
    """(the newest earlier approval whose plan covers a path this one covers or writes, why not).
    Any age: this is the frozen plan history, not the last 24 hours."""
    approvals = all_approvals(root, config)
    if approvals is None:
        return None, "time limit"
    table = plan_table(text)
    mine = set(paths) | set(outputs or [])
    for record in approvals:  # an approval of this very text counts: the plan is being shown again
        theirs_table = plan_table(record["plan"])
        theirs = set(plan_grants(root, record["plan"], config)[0]) | set(output_words(record["plan"]) or [])
        if any(path_in_plan(root, p, theirs_table) for p in mine) or any(path_in_plan(root, q, table) for q in theirs):
            return record, ""
    return None, "no earlier approval names these paths"


def row_key(row):
    """What names a plan row across plans: its ID, else its step text."""
    return ("ID", comparison_text(row["id"])) if row["id"] else ("step", comparison_text(row["step"]))


def compare_rows(old, new):
    """How the plan table `new` differs from `old`, by whole cells (nothing shortened): a dict of
    same, changed, added, removed (the old rows' numbers), reordered, columns (the headers differ)
    and cannot (rows whose ID, else step text, is repeated in either table; they are not compared)."""
    def index(rows):
        found, repeated = collections.OrderedDict(), set()
        for row in rows:
            repeated.update([row_key(row)] * (row_key(row) in found))
            found[row_key(row)] = row
        return found, repeated

    before, twice_before = index(old)
    after, twice_after = index(new)
    repeated = twice_before | twice_after
    cells = lambda row: tuple(comparison_text(cell) for cell in row["cells"])
    found = {"same": 0, "changed": 0, "added": 0, "removed": [], "cannot": 0, "kind": "step",
             "columns": [comparison_text(c) for c in old[0]["head"]] != [comparison_text(c) for c in new[0]["head"]]
             if old and new else False}
    for row in new:
        key = row_key(row)
        if key in repeated:
            found["cannot"] += 1
        elif key not in before:
            found["added"] += 1
        else:
            found["same" if cells(row) == cells(before[key]) else "changed"] += 1
    for row in old:
        key = row_key(row)
        if key in repeated:
            found["cannot"] += key not in after  # a repeated row that is gone cannot be matched either
        elif key not in after:
            found["removed"].append(row["num"])
    found["kind"] = "ID" if any(key[0] == "ID" for key in repeated) else "step"
    shared = [key for key in before if key in after and key not in repeated]
    found["reordered"] = shared != [key for key in after if key in before and key not in repeated]
    return found


def plan_blocks(text):
    """The text of each `<!-- validation-bindings ... -->` and `<!-- exact-execution ... -->` block, compared
    as text (the blocks are parsed elsewhere)."""
    return collections.OrderedDict((name, [comparison_text(block) for block in re.findall(
        r"<!--\s*{}\b(.*?)-->".format(name), text, re.DOTALL)]) for name in ("validation-bindings", "exact-execution"))


def recorded_script(root, record, rel, receipts):
    """The pin of `rel` that approval `record` froze, else the script as the newest run under it saw it; None when
    neither exists. `receipts` is a list filled on first use."""
    pin = (record.get("scripts") or {}).get(rel) or read_json(
        state_path(root, "script-pins", record["hash"] + ".json"), {}).get(rel)
    if pin:
        return pin
    if not receipts:
        receipts.extend(read_receipts(root))
    for r in reversed(receipts):
        seen = r.get("script") or {}
        if (seen.get("path") == rel and record["hash"] in (r.get("plans") or []) and not r.get("explore")
                and not seen.get("missing")):
            return seen
    return None


def baseline_lines(root, config, digest, text, paths, outputs, pins, scripts, rows, short, found=None):
    """What is new since the baseline plan, measured by the hook: scripts and inputs by fingerprint,
    the plan by its objective and table rows. Says "no baseline" rather than imply nothing changed.
    `found` is the (record, why) of `baseline_plan`, when the caller already has it."""
    record, why = found or baseline_plan(root, config, digest, text, paths, outputs)
    if record is None:
        return ["Since earlier plans: no baseline ({})".format(why)]
    receipts = []
    recorded = lambda rel: recorded_script(root, record, rel, receipts)

    states = collections.OrderedDict((name, []) for name in ("CHANGED", "NEW", "SAME"))
    for rel, now in sorted(scripts.items()):
        before = recorded(rel)
        states["NEW" if before is None else "SAME" if unchanged(before, now) else "CHANGED"].append(rel)
    lines = ["Since {} (approved {})".format(record["hash"], time.strftime("%Y-%m-%d %H:%M",
                                                                           time.localtime(record.get("approved_at", 0))))]
    lines.append("  scripts  " + (" \u00b7 ".join("{}: {}".format(name, ", ".join(short(r) for r in rels))
                                                  for name, rels in states.items() if rels) or "none pinned"))
    old_pins = record.get("pins") or {}
    pinned = collections.OrderedDict((name, []) for name in ("CHANGED", "NEW"))
    same = 0
    for rel, now in sorted((pins or {}).items()):
        if rel not in old_pins:
            pinned["NEW"].append(rel)
        elif unchanged(old_pins[rel], now):
            same += 1
        else:
            pinned["CHANGED"].append(rel)
    parts = ["{}: {}".format(name, names_plain(rels, short)) for name, rels in pinned.items() if rels]
    gone = sorted(rel for rel in old_pins if rel not in (pins or {}))
    parts += ["REMOVED: " + names_plain(gone, short)] * bool(gone)
    lines.append("  inputs   " + (", ".join(["{} SAME".format(same)] * bool(same) + parts) if same or parts
                                  else "none pinned"))
    before_rows = plan_rows(record["plan"])
    if before_rows is None:
        lines.append("  plan     the earlier plan has no step table")
    else:
        diff = compare_rows(before_rows, rows)
        gone = diff["removed"]
        goals = [None if goal is None else comparison_text(goal) for goal in map(objective_text, (record["plan"], text))]
        lines.append("  plan     objective {} \u00b7 steps: {} same, {} new or changed{}{}{}{}".format(
            "SAME" if goals[0] == goals[1] else "CHANGED",
            diff["same"], diff["added"] + diff["changed"],
            ", {} removed ({})".format(len(gone), ", ".join(gone[:5]) + (", \u2026" if len(gone) > 5 else "")) if gone else "",
            ", order changed" if diff["reordered"] else "", ", columns changed" if diff["columns"] else "",
            "; cannot compare: {} rows with a repeated {}".format(diff["cannot"], diff["kind"]) if diff["cannot"] else ""))
    was, now = output_words(record["plan"]) or [], outputs or []
    moved = ["{}: {}".format(name, names_plain(items, short)) for name, items in
             (("NEW", [w for w in now if w not in was]), ("REMOVED", [w for w in was if w not in now])) if items]
    if moved:
        lines.append("  outputs  " + " \u00b7 ".join(moved))
    was, now = (set(a + b) for a, b in (plan_grants(root, record["plan"], config), plan_grants(root, text, config)))
    moved = ["{}: {}".format(name, names_plain(sorted(items), short)) for name, items in
             (("NEW", now - was), ("REMOVED", was - now)) if items]
    if moved:
        lines.append("  scope    " + " \u00b7 ".join(moved))
    blocks, earlier = plan_blocks(text), plan_blocks(record["plan"])
    states = ["{} {}".format(name, "SAME" if earlier[name] == blocks[name] else "ADDED" if not earlier[name]
                             else "REMOVED" if not blocks[name] else "CHANGED")
              for name in blocks if earlier[name] or blocks[name]]
    if states:
        lines.append("  blocks   " + " \u00b7 ".join(states))
    return lines


def names_plain(items, short):
    shown = [short(item) for item in items[:3]]
    return ", ".join(shown) + (", \u2026 and {} more".format(len(items) - 3) if len(items) > 3 else "")


def fit(line):
    return cut_words(line, CARD_WIDTH)


def load_verify():
    """skills/verify/scripts/verify.py as a module, wired to this gate (it is otherwise run from stdin)."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills", "verify", "scripts",
                        "verify.py")
    spec = importlib.util.spec_from_file_location("mycelium_extra_verify", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.gate = sys.modules[__name__]
    return module


def lint_gap_applies(gap, names):
    """A gap tagged `scilintr (R)` or `(Python)` concerns only steps whose code is that language; a step that
    names notebooks or documents (either language), or a gap with no tag, takes it."""
    match = re.match(r"scilintr \((\w+)\)", gap)
    kinds = set("Python" if n.endswith(".py") else "R" if n.endswith((".R", ".r")) else None for n in names)
    return not match or None in kinds or match.group(1) in kinds


def lint_bullets(root, rows, config):
    """{step number: one-line scilintr verdict} for the planned code each step names, by running verify's
    lint once on all of it: `clean`, `2 open (R002 2)`, or `not checked (...)`, each with `; N approved
    threshold(s)` when a Choice cell the plan approved states the number. Show only, never blocks;
    {} when the plan names no code, `card_lint` is false in gate.json, or the linter cannot be run."""
    if config.get("card_lint", True) is False:
        return {}
    files = {row["num"]: sorted(p for p in plan_paths_in(root, DONE_MARK.sub("", row["step"]))
                                if p.endswith(LINT_EXT) and os.path.isfile(os.path.join(root, p))) for row in rows}
    every = sorted(set(p for names in files.values() for p in names))
    if not every:
        return {}
    try:
        verify = load_verify()
        report = verify.Report()
        linted = verify.lint(root, every, report, *lint_tools(root), seconds=LINT_SECONDS,
                             choices=[(" ".join((row["step"], row["check"])), row["choice"]) for row in rows])
        found, approved = linted["findings"], linted.get("approved", [])
    except Exception:  # ANALYSIS_OK[card-best-effort]: the card still shows the plan; verify lints in full later
        return {}
    gaps = [text for level, text in report.findings if level == "gap"]
    out = {}
    for num, names in files.items():
        if not names:
            continue
        def of_step(f):
            return re.sub(r"\[code cell \d+\]$", "", f[0]) in names
        mine = collections.Counter(f[3] for f in found if of_step(f) and f not in approved)
        agreed = sum(1 for f in approved if of_step(f))
        extra = "; {} approved threshold(s)".format(agreed) if agreed else ""
        unchecked = [g for g in gaps if any("`{}`".format(n) in g or "`{}:".format(n) in g for n in names)
                     or (not re.search(r"`[^`]*\.\w+[:`]", g) and lint_gap_applies(g, names))]  # no file named: the language's
        if mine:
            out[num] = "{} open ({}){}".format(sum(mine.values()), ", ".join(
                "{} {}".format(r, n) if n > 1 else r for r, n in mine.most_common(3)), extra)
        elif unchecked:
            out[num] = "not checked ({}){}".format(lint_gap_text(unchecked[0]), extra)
        else:
            out[num] = "clean" + extra
    return out


def lint_gap_text(gap):
    """A lint gap as one short clause: its first sentence, and where the way out is. The gap's full text is in the
    verify report; cutting it at a fixed length used to drop the action (`or record its pat`)."""
    text = re.sub(r"^scilintr(?: \(\w+\))? (?:not checked:? ?)?", "", gap)
    first = re.split(r"(?<=\.)\s", text, 1)[0]
    return first + (" See init --tools." if "--tools" in text else "")


def lint_summary(lint):
    """The compact card's lint line from {step number: note}: `clean`, or each step's note, with one note shared by
    several steps printed once."""
    notes = collections.OrderedDict((num, value) for num, value in lint.items() if value != "clean")
    if not notes:
        return "clean"
    if len(notes) > 1 and len(set(notes.values())) == 1:
        return "steps {}: {}".format(", ".join(str(num) for num in notes), next(iter(notes.values())))
    return "; ".join("step {}: {}".format(num, value) for num, value in notes.items())


def amendment_card(root, config, digest, text, record, paths, commands, outputs, pins, scripts, rows, short, quote,
                   session_id=None):
    """The change-only card for a plan that adds to an earlier approval and changes nothing else, else None. A
    changed, removed or reordered row, another objective or question, a new or changed input, an edited script,
    a folder or command grant, or other blocks all give the normal card, so the delta never hides a change. A
    baseline that is no longer active in this session (expired, or approved in another session) also gives the
    normal card: "unchanged ... as approved" would otherwise present steps an approval no longer covers."""
    if record is None or record["hash"] == digest:
        return None
    if record.get("approved_at", 0) < time.time() - float(config["approval_hours"]) * 3600:
        return None
    if session_id != record.get("session_id"):
        return None
    before = plan_rows(record["plan"])
    diff = compare_rows(before, rows) if before else None
    if (not diff or not diff["added"] or diff["changed"] or diff["removed"] or diff["reordered"] or diff["columns"]
            or diff["cannot"]):
        return None
    goals = [None if objective_text(t) is None else comparison_text(objective_text(t)) for t in (record["plan"], text)]
    asked = [QUESTION_LINE.search(t) and comparison_text(QUESTION_LINE.search(t).group(1)) for t in (record["plan"], text)]
    if goals[0] != goals[1] or asked[0] != asked[1] or plan_blocks(record["plan"]) != plan_blocks(text):
        return None
    old_pins = record.get("pins") or {}
    if set(old_pins) != set(pins or {}) or any(not unchanged(old_pins[r], now) for r, now in (pins or {}).items()):
        return None
    was_paths, was_commands = plan_grants(root, record["plan"], config)
    added = sorted(set(paths) - set(was_paths))
    was_outputs = output_words(record["plan"]) or []
    if (set(commands) != set(was_commands) or set(was_paths) - set(paths)
            or any(not (SCRIPT_EXT.search(p) or os.path.isfile(os.path.join(root, p))) for p in added)
            or any(word not in (outputs or []) for word in was_outputs)):
        return None
    receipts, same_scripts = [], 0
    for rel, now in sorted(scripts.items()):
        pin = recorded_script(root, record, rel, receipts)
        if pin is not None and not unchanged(pin, now):
            return None
        same_scripts += pin is not None
    keys = set(row_key(r) for r in before)
    new_rows = [r for r in rows if row_key(r) not in keys]
    lines = ["mycelium-extra \u00b7 plan {} \u00b7 amendment to {} \u00b7 +{} step{}{}".format(
        digest, record["hash"], len(new_rows), "" if len(new_rows) == 1 else "s",
        ", +{} script{}".format(len(added), "" if len(added) == 1 else "s") if added else "")]
    for rel in added:
        path = os.path.join(root, rel)
        data = script_text(path) if os.path.isfile(path) else None
        lines.append("Adds".ljust(10) + "{}   ({})".format(short(rel), "new, {} lines".format(len(data.splitlines()))
                     if data is not None else "not written yet; pinned at its first run"))
    for row in new_rows:
        is_default = needs_confirm(row["source"])
        who = "  [{}]{}".format(source_tag(row["source"]), "*" if is_default else "") if row["source"].strip() else (
            "*" if is_default else "")
        label = quote(DONE_MARK.sub("", row["choice"]), 120) or quote(clean(row["step"]), 120)
        check = quote(DONE_MARK.sub("", row["check"]), 80)
        lines.append("Row".ljust(10) + "{}  {}{}   check: {}".format(row["num"], label, who, check or "none written"))
    fresh = [w for w in (outputs or []) if w not in was_outputs]
    lines.append("Reads".ljust(10) + ("{} pinned input{}, none new or changed".format(len(old_pins), "" if len(old_pins) == 1 else "s")
                                       if old_pins else "no pinned inputs"))
    lines.append("Writes".ljust(10) + ("new: " + names_plain(fresh, short) if fresh else "nothing new"))
    lines += [fit(line) for line in overlap_lines(overlap_findings(root, text))]
    lines.append("Grant".ljust(10) + ("{}; any arguments; no folder or command grant added".format(
        ", ".join("script {}".format(short(p)) if SCRIPT_EXT.search(p) else "file " + short(p) for p in added))
        if added else "nothing added"))
    lines.append("Unchanged".ljust(10) + "{} step{}, {} script{} pinned, {} input{}, validation and exact-execution "
                 "blocks as approved".format(diff["same"], "" if diff["same"] == 1 else "s", same_scripts,
                                             "" if same_scripts == 1 else "s", len(old_pins), "" if len(old_pins) == 1 else "s"))
    lines.append("More: `card {0} full` (the whole plan's card)".format(digest))
    lines.append("\u25b6 approve amendment {0}  (or approve)".format(digest))
    return "\n".join(fit(line) if not line.startswith("Grant") else line for line in lines)


def coverage_text(rows, blocks):
    """The text of the opt-in `Coverage` row of the compact card: which of the plan's checks are bound to a pinned test and which
    are prose, and how many steps freeze their command. Counted from the parsed plan only; a declared check is not a
    passed check, and a prose check is one nothing runs."""
    bound = sorted(set(check["plan_row"] for check in (blocks.get("validation") or {}).get("checks", [])),
                   key=lambda num: (len(num), num))
    prose = [row["num"] for row in rows if row["check"].strip() and row["num"] not in bound]
    exact = len((blocks.get("execution") or {}).get("steps", []))
    named = lambda nums: " (row{} {})".format("" if len(nums) == 1 else "s", ", ".join(nums)) if nums else ""
    checks = "{} step{} with a bound check{}, {} prose only{}".format(
        len(bound), "" if len(bound) == 1 else "s", named(bound), len(prose), named(prose))
    freeze = "{} exact step{}".format(exact, "" if exact == 1 else "s")
    return checks + " \u00b7 " + freeze + (" \u00b7 any arguments elsewhere" if exact < len(rows) else "")


def prose_check(cell):
    """Whether a Validation cell is a written check: not empty, `none`, `n/a` or `na` once markdown and dashes around it
    are stripped (the test verify's report applies). Only the full card's prose line uses it: the released Coverage row
    still counts every non-empty cell, so a `none` step stays named there."""
    return cell.strip(" -\u2013\u2014*_").lower() not in ("", "none", "n/a", "na")


def coverage_gaps(rows, pins, scripts, blocks):
    """What the card can say, from the parsed plan and the pins alone, was not established before a run:
    (compact items, full items). An input or script pin that is `missing` or `not pinned` is on both cards; any other pin
    weaker than a content hash (size+mtime, folder listing), and Validation prose in a plan with no bindings block, on the
    full card only. Empty means none of these was found, never that the plan is covered."""
    compact, full = [], []
    for what, found in (("input", pins), ("script", scripts)):
        for rel, pin in sorted((found or {}).items()):
            label = method(pin)
            if label != "sha256":
                item = "{} {} ({})".format(what, rel, label)
                full.append(item)
                if label == "missing" or label.startswith("not pinned"):
                    compact.append(item)
    if not (blocks or {}).get("validation"):
        prose = list(dict.fromkeys(row["num"] for row in rows if prose_check(row["check"])))
        if prose:
            full.append("Validation on row{} {} is prose: no validation-bindings check is bound to it".format(
                "" if len(prose) == 1 else "s", names_plain(prose, str)))
    return compact, full


def overlap_findings(root, text):
    """[(severity, kind, input, output, what)] for each way a plan's declared `Outputs:` meet its declared
    `Inputs:`. Names only: no file is read, no pattern is expanded, and a path outside the repository or
    given as a pattern on the input side is left alone. HIGH is one canonical path, REVIEW a folder or
    pattern that could cover an input, INFO an output nested under an input folder. No finding is not a
    safety claim: the code the plan runs can write anywhere."""
    inputs, outputs = read_inputs(text, root)[0] or [], output_words(text) or []
    found = []
    for out in outputs:
        if PATTERN.search(out):
            hit = [w for w in inputs if fnmatch.fnmatch(w, out)]
            if hit:
                found.append(("REVIEW", "pattern", hit[0], out, "the output pattern could match this input"))
            continue
        out_rel = repo_relative(root, root, out)
        for word in inputs:
            in_rel = None if PATTERN.search(word) else repo_relative(root, root, word)
            if out_rel is None or in_rel is None:
                continue
            if in_rel == out_rel:
                alias = word != out
                found.append(("HIGH", "same_path", word, out, "both declarations resolve to the same path" + (
                    " (after resolving `..` or a link)" if alias else "")))
            elif in_rel.startswith(out_rel + "/"):
                found.append(("REVIEW", "folder_contains_input", word, out, "the output folder contains this input"))
            elif out_rel.startswith(in_rel + "/"):
                found.append(("INFO", "nested", word, out, "the output sits inside the input folder"))
    return found[:MAX_PATHS]


def overlap_lines(findings):
    """The full-card block for overlap_findings, one entry per finding; empty without any."""
    lines = []
    for severity, kind, word, out, what in findings:
        lines += ["Data writes  {}: {}".format(severity, what), "  Input:   " + word, "  Output:  " + out,
                  "  Not established: whether the launched code would overwrite it"
                  if kind != "nested" else "  Not a finding of overwrite: only the declared paths were compared"]
    return lines


def overlap_summary(findings):
    """The compact-card line: only HIGH and REVIEW findings count, and never a verdict on safety."""
    counts = collections.Counter(f[0] for f in findings if f[0] != "INFO")
    return ", ".join("{} {}".format(k, counts[k]) for k in ("HIGH", "REVIEW") if counts[k])


def procedure_card(root, text, config, digest, pins, outside, previous, scripts, blocks=None, session_id=None):
    """The card for a plan whose table has Step and Choice or Validation columns, else None."""
    rows = plan_rows(text)
    if not rows:
        return None, None
    paths, commands = plan_grants(root, text, config)
    outputs = output_words(text)
    reads = sorted(pins) if pins else []
    words = set(plan_inputs(text) or []) | set(outputs or [])
    outside_prose = prose_only(root, text, config, words)
    prefix = shared_prefix(paths + (outputs or []) + reads + outside_prose)

    def short(path):
        if prefix and path == prefix:
            return "P"
        return "P/" + path[len(prefix) + 1:] if prefix and path.startswith(prefix + "/") else path

    def quote(cell, limit=CARD_CELL):
        return clean(prefix and cell.replace(prefix + "/", "P/") or cell, limit)

    pinned_lines, script_changes, script_diff_lines = script_state(root, scripts, config)
    changes = pin_changes(pins, previous) + script_changes
    defaults = [row["num"] for row in rows if needs_confirm(row["source"])]
    lines = ["mycelium-extra \u00b7 plan {} ready for approval".format(digest)]
    found = baseline_plan(root, config, digest, text, paths, outputs)
    baseline = baseline_lines(root, config, digest, text, paths, outputs, pins, scripts, rows, short, found)
    lines += baseline
    lines += changes
    lines += ["Question   " + card_question(text), "Goal       " + card_goal(text),
              "To confirm: " + ("step " + ", ".join(defaults) if defaults else "none")]
    facts = FACTS_LINE.search(text)
    if facts:
        lines.append(clean(facts.group(0), 160))
    procedure_at = len(lines)
    lint = lint_bullets(root, rows[:CARD_STEPS], config)
    legend = "   (* = a default or inherited choice; confirm it)" if defaults else ""
    lines += ["", "Sequence" + legend]
    for row in rows[:CARD_STEPS]:
        cells = " ".join((row["step"], row["choice"], row["check"]))
        done = "  (agent says: done)" if DONE_MARK.search(cells) else ""
        is_default = needs_confirm(row["source"])
        name = quote(re.sub(r"/?(?:[^\s/]+/)+(?=[\w.-])", "", re.sub(r"^run\s+", "", short_runs(root, DONE_MARK.sub(
            "", row["step"])).replace("`", ""), flags=re.IGNORECASE)), 70)
        head = "{} {} {}{}{}".format("  \u2193" if len(lines) > procedure_at + 2 else "   ", row["num"], name,
                                    "*" if is_default else "", done)
        why = "assumed: " + quote(re.sub(r"^default\s*:?\s*", "", row["source"], flags=re.IGNORECASE)) if is_default else ""
        who = "  [{}]".format(source_tag(row["source"])) if row["source"].strip() and not is_default else ""
        choice, check = (quote(DONE_MARK.sub("", row[key])) for key in ("choice", "check"))
        lines.append(head)
        if choice:
            lines.append("        - choice: " + choice + who)
        if why:
            lines.append("        - " + why)
        if check:
            lines.append("        - check: " + check)
        if row["num"] in lint:
            lines.append("        - lint: " + lint[row["num"]])
    if len(rows) > CARD_STEPS:
        lines.append("\u2026 and {} more steps in the plan above".format(len(rows) - CARD_STEPS))
    steps_end = len(lines)
    flags = evidence_flags(text)
    if flags:
        lines += ["", "From Evidence (flagged)"] + ["  - " + flag for flag in flags[:3]]
        if len(flags) > 3:
            lines.append("  (+{} more flagged in Evidence)".format(len(flags) - 3))
    can_run_at = len(lines) + 1
    execution = (blocks or {}).get("execution")
    lines += ["", "CAN RUN (in full)" + (" \u00b7 " + ("exact where listed below, otherwise broad grant: any arguments"
                                                  if execution else "broad grant: any arguments")
                                         if paths or commands else "")]
    for path in paths:
        if os.path.isfile(os.path.join(root, path)) or SCRIPT_EXT.search(path):
            kind, note = ("script" if SCRIPT_EXT.search(path) else "file"), ("  pinned" if path in scripts else "")
        else:
            kind, note = "folder", "  (every gated file below it)"
        lines.append("  {:<9}{}{}".format(kind, short(path), note))
    lines += ["  {:<9}{}  (any invocation)".format("command", command) for command in commands]
    if not paths and not commands:
        lines.append("  nothing: the plan table names no gated script, folder, or command")
    for step in (execution or {}).get("steps") or []:
        lines.append("  " + clean("exact: row {}: {}   (folder {}{}{})".format(
            step["row"], " ".join(step["argv"]), step["cwd"],
            ", free flags: " + " ".join(step["operational"]) if step["operational"] else "",
            "; env " + " ".join("{}={}".format(k, v) for k, v in sorted(step["env"].items())) if step["env"] else ""),
            1000))
    reads_at = len(lines)
    lines.append("Reads " + ("{} pinned{}".format(len(reads), names(reads, short)) if reads else
                             ("none (no `Inputs:` line)" if pins is None else "none (the `Inputs:` line names no files)")))
    lines.append("Writes " + ("{}{}".format(len(outputs), names(outputs, short)) if outputs else
                              "none named (no `Outputs:` line)"))
    lines += shorthand_line(text)
    lines += unread_lines(root, text)
    if outside:
        lines.append("Outside the repository, not pinned" + names(outside, str))
    if prefix:
        lines.append("P = " + prefix)
    if outside_prose:
        lines.append("Outside the Step column, not authorised" + names(outside_prose, short))
    lines += validation_lines(root, config, text, (blocks or {}).get("validation"))
    cover_at = len(lines)  # the compact card stops copying here; its own short block comes after the Coverage row
    overlaps = overlap_findings(root, text)
    lines += overlap_lines(overlaps)  # full card only; the compact card carries one summary line
    gaps, detail = [], []
    if config.get("card_coverage", True) is True:
        try:
            gaps, detail = coverage_gaps(rows, pins, scripts, blocks)
        except Exception as error:  # ANALYSIS_OK[card-best-effort]: the plan stays approvable; the card claims no coverage
            gaps = detail = ["not computed ({})".format(type(error).__name__)]
        if detail:
            lines += ["Not established before running"] + ["  - " + item for item in detail] + [
                "  Out of scope here: whether the science is right, and runs the gate's hooks do not see"]
    diff_at = len(lines)
    if script_diff_lines:
        lines += ["Diff of changed scripts"] + script_diff_lines
    lines.append("\u25b6 approve  (or approve plan {})".format(digest))
    # A grant line and a diff line are never cut: what the gate allows and what changed are shown whole.
    lines = [line if can_run_at <= i < reads_at or i >= diff_at else fit(line) for i, line in enumerate(lines)]
    full = "\n".join(lines)
    checks = ["Checks of plan {}".format(digest)] + ["{:>2}  {}".format(row["num"], quote(DONE_MARK.sub(
        "", row["check"]))) for row in rows if row["check"].strip()]
    details = {"full": full, "checks": "\n".join(checks), "diff": "\n".join(
        ["Diff of changed scripts"] + script_diff_lines) if script_diff_lines else "No script diff on this card."}
    amended = amendment_card(root, config, digest, text, found[0], paths, commands, outputs, pins, scripts, rows,
                             short, quote, session_id=session_id)
    if amended:  # an amendment shows only its delta; the whole card stays behind `card <hash> full`
        return amended, details
    # The compact card: what a researcher checks first (the question, each choice and who made it, the
    # checks), then only what could surprise. A grant broader than named scripts, a changed script or
    # input, flagged Evidence and every warning stay on it; file lists and diffs are behind `card <hash>`.
    def labelled(label, text_):
        body = textwrap.wrap(text_, CARD_WRAP) or [""]
        return [label.ljust(10) + body[0]] + [" " * 10 + more_ for more_ in body[1:]]

    compact = ["mycelium-extra \u00b7 plan {} \u00b7 {} step{} \u00b7 ready for approval".format(
        digest, len(rows), "" if len(rows) == 1 else "s")]
    compact += changes
    asked = QUESTION_LINE.search(text)
    if asked and asked.group(1).strip():
        compact += labelled("Question", card_question(text))
    else:
        compact += labelled("Goal" if objective_text(text) is not None else "Question", card_goal(text))
    choices = []
    for row in rows[:CARD_STEPS]:
        is_default = needs_confirm(row["source"])
        done = "  (agent says: done)" if DONE_MARK.search(" ".join((row["step"], row["choice"], row["check"]))) else ""
        said = quote(DONE_MARK.sub("", row["choice"]), 160) or quote(re.sub(
            r"/?(?:[^\s/]+/)+(?=[\w.-])", "", re.sub(r"^run\s+", "", short_runs(root, DONE_MARK.sub("", row["step"])).replace(
                "`", ""), flags=re.IGNORECASE)), 70)
        who = "  [{}]{}".format(source_tag(row["source"]), "*" if is_default else "") if row["source"].strip() else (
            "*" if is_default else "")
        choices.append("{} {}{}{}".format(row["num"], said, who, done))
    if len(rows) > CARD_STEPS:
        choices.append("\u2026 and {} more steps in the plan above".format(len(rows) - CARD_STEPS))
    compact += ["Choices".ljust(10) + choices[0]] + [" " * 10 + line for line in choices[1:]]
    if defaults:
        compact.append("To confirm: step " + ", ".join(defaults) + "  (* = a default or inherited choice)")
    written = [quote(DONE_MARK.sub("", row["check"]), 80) for row in rows if row["check"].strip()]
    compact += labelled("Checks", " \u00b7 ".join(written) if written else "none written in the plan")
    if config.get("card_coverage", True) is True:
        compact += labelled("Coverage", coverage_text(rows, blocks or {}))
        if gaps:
            compact += ["Not established before running"] + ["  - " + item for item in gaps[:3]] + (
                ["  (+{} more: `card {} full`)".format(len(gaps) - 3, digest)] if len(gaps) > 3 else [])
    compact += baseline
    summary = overlap_summary(overlaps)
    if summary:
        compact += labelled("Data writes", "input/output overlap: {} (`card {} full`)".format(summary, digest))
    kinds = collections.Counter(
        ("script" if SCRIPT_EXT.search(path) else "file") if os.path.isfile(os.path.join(root, path)) or SCRIPT_EXT.search(path)
        else "folder" for path in paths)
    broad = bool(kinds["folder"] or commands or execution or not (paths or commands))
    counts = "{} \u00b7 {}".format(
        "reads {} pinned".format(len(reads)) if reads else ("reads none (no `Inputs:` line)" if pins is None else "reads none"),
        "writes {}".format(len(outputs)) if outputs else "writes none named")
    grant_lines = range(0)  # the grant lines are never cut
    if broad:
        grant_lines = range(len(compact), len(compact) + reads_at - can_run_at + 1)
        compact += lines[can_run_at - 1:reads_at] + ["Runs".ljust(10) + counts]
    else:
        grants = ", ".join(filter(None, [
            "{} script{} ({} pinned)".format(kinds["script"], "" if kinds["script"] == 1 else "s",
                                             sum(1 for path in paths if path in scripts)) if kinds["script"] else "",
            "{} file{}".format(kinds["file"], "" if kinds["file"] == 1 else "s") if kinds["file"] else ""]))
        compact.append("Runs".ljust(10) + grants + " \u00b7 any arguments \u00b7 " + counts)
    if lint:
        compact.append(" " * 10 + "lint: " + lint_summary(lint))
    compact += lines[steps_end:can_run_at - 1]
    compact += [line for line in lines[reads_at + 2:cover_at] if broad or not line.startswith("P = ")]
    if script_diff_lines:
        compact.append("{} changed-script diff line(s): `card {} diff`".format(len(script_diff_lines), digest))
    compact.append("More: `card {0} full` (every grant, file and check)".format(digest))
    compact.append("\u25b6 approve  (or approve plan {})".format(digest))
    compact = [line if i in grant_lines else fit(line) for i, line in enumerate(compact)]
    return "\n".join(compact), details


# ---------------------------------------------------------------- pinned inputs

def plan_inputs(text):
    """The words on a plan's `Inputs:` lines, or None when it has none; read_inputs says what it could not read."""
    return read_inputs(text)[0]


def unread_lines(root, text):
    """One line for each `Inputs:` or `Outputs:` entry that could not be read as a literal path (at most
    five of each kind), so the card never lets a fragment stand for the intended file."""
    lines = []
    for label, notes in (("Inputs", read_inputs(text, root)[1]), ("Outputs", read_outputs_notes(text)[2])):
        lines += ["{} not read: {}".format(label, note) for note in notes[:5]]
        lines += ["{} not read: \u2026 and {} more".format(label, len(notes) - 5)] * (len(notes) > 5)
    return lines


def pin_inputs(root, text, config):
    """Return (pins, outside). pins maps repo paths to fingerprints; it is None
    when the plan has no `Inputs:` line. A word without a slash counts only if
    it names an existing file, so prose on the line is skipped. What read_inputs
    could not read as a literal path is pinned as nothing; the card lists it."""
    words = read_inputs(text, root)[0]
    if words is None:
        return None, []
    budget = hash_budget(config)
    pins, outside = {}, []
    for word in words:
        rel = repo_relative(root, root, word)
        if rel is None:
            if "/" in word:
                outside.append(word)
            continue
        path = os.path.join(root, rel)
        if "/" not in word and not os.path.exists(path):
            continue
        pins[rel] = fingerprint(path, budget)
    return pins, outside


def pin_lines(pins, outside, previous):
    if pins is None:
        return ["  Inputs pinned: none (no `Inputs:` line)"]
    if pins:
        lines = ["  Inputs pinned"] + bullets("{} ({})".format(rel, method(pin)) for rel, pin in pins.items())
    else:
        lines = ["  Inputs pinned: none (the `Inputs:` line names no files)"]
    if outside:
        lines += ["  Outside the repository, not pinned"] + bullets(outside)
    return lines + pin_changes(pins, previous)


def pin_changes(pins, previous):
    old = (previous or {}).get("pins") or {}
    changed = [rel for rel, pin in (pins or {}).items() if rel in old and not unchanged(old[rel], pin)]
    return ["  Changed since this plan was last shown"] + bullets(changed) if changed else []


def changed_pins(root, pins, budget, cache):
    """Return (changes, unchecked) for one approval's pins."""
    changes, unchecked = [], []
    for rel, pin in pins.items():
        key = (rel, "sha256" in pin, pin.get("size"))
        if key not in cache:
            cache[key] = fingerprint(os.path.join(root, rel), budget, pin)
        now = cache[key]
        if pin.get("skipped") or now.get("skipped"):
            unchecked.append(rel)
        elif not unchanged(pin, now):
            was, is_now = describe(pin), describe(now)
            if was == is_now and "mtime_ns" in pin and "mtime_ns" in now:  # an edit within the same second
                was, is_now = ("{} (+{} ns)".format(d, r["mtime_ns"] % 10 ** 9) for d, r in ((was, pin), (is_now, now)))
            changes.append("{}: {} -> {}".format(rel, was, is_now))
        elif now.get("unhashed"):  # same size and mtime, but its sha256 was not re-read: say so
            unchecked.append(rel)
    return changes, unchecked


# ---------------------------------------------------------------- pinned scripts

def run_limit(config):
    """(limit, notice) from `max_runs_per_approval` in gate.json: a whole number of 1 or more. Unset means no
    limit; any other value is ignored, with a notice."""
    value = config.get("max_runs_per_approval")
    if value is None:
        return None, None
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value, None
    return None, ('mycelium-extra gate: "max_runs_per_approval" in gate.json must be a whole number of 1 or '
                  "more; no limit applies.")


def checkpoint_steps(config):
    """(steps, notice) from `checkpoint_steps` in gate.json: a whole number of 1 or more. Unset or 0 is off;
    any other value is ignored, with a notice."""
    value = config.get("checkpoint_steps")
    whole = isinstance(value, int) and not isinstance(value, bool)
    if value is None or (whole and value == 0):
        return None, None
    if whole and value >= 1:
        return value, None
    return None, ('mycelium-extra gate: "checkpoint_steps" in gate.json must be a whole number of 1 or '
                  "more; no comprehension checkpoint applies.")


def checkpoint_question(rows, digest):
    """(row, right, question) for the one comprehension question about a plan table: which step number makes a
    Choice (the row picked from the hash, so asking twice gives the same question); with no Choice cell, which
    step number names the first script or path. `right` is the set of step numbers that answer it. None when
    neither is possible."""
    numbered = [(int(re.sub(r"\D", "", row["num"])), row) for row in rows if re.sub(r"\D", "", row["num"])]
    choice = lambda row: "" if clean(row["choice"], 120).lower() in ("-", "\u2014", "n/a", "none") else clean(
        row["choice"], 120)
    with_choice = [(n, row) for n, row in numbered if choice(row)]
    if with_choice:
        text = choice(with_choice[int(digest, 16) % len(with_choice)][1])
        row = next(row for n, row in with_choice if choice(row) == text)
        right = set(n for n, other in with_choice if choice(other) == text)
        return row, right, 'which step number makes this Choice: "{}"?'.format(text)
    for _, row in numbered:
        word = next((w.rstrip(".,;:") for w in clean(row["step"], 200).split()
                     if SCRIPT_EXT.search(w.rstrip(".,;:"))
                     or (re.search(r"\w/\w|^\.{0,2}/|/$", w) and not re.match(r"^[A-Za-z]+/[A-Za-z]+$", w))), None)
        if word:
            right = set(n for n, other in numbered if word in clean(other["step"], 200))
            return row, right, 'which step number names "{}"?'.format(word)
    return None


def log_approval(root, event, plan, approved_ts, checkpoint):
    """One line per approval in approvals.jsonl: when the plan was shown, when it was approved, its size, and
    the checkpoint result when one ran. Only logged: never shown, and never allowed to fail the approval."""
    clear_scan_memo()
    shown = plan.get("ts")
    record = {"hash": plan["hash"], "session_id": event.get("session_id"), "shown_ts": shown,
              "approved_ts": approved_ts,
              "latency_s": round(max(approved_ts - shown, 0), 1) if isinstance(shown, (int, float)) else None,
              "plan_rows": len(plan_rows(plan["text"]) or []), "plan_chars": len(plan["text"])}
    if checkpoint:
        record["checkpoint"] = checkpoint
    try:
        append_line(state_path(root, "approvals.jsonl"), record)
    except OSError:
        pass


PLANNING_PENDING = re.compile(r"^(\s*(?:[-*+]\s+)?)\*\*Planning\*\*:[ \t]*pending[ \t]*$")


def has_pending_planning(doc):
    try:
        with open(doc, "rb") as handle:
            lines = handle.read().decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    return any(PLANNING_PENDING.match(line) for line in lines)


def plan_analysis_docs(root, text):
    """Analysis docs of the folders the plan table names: for each named path, the nearest folder at or above
    it (below the repository root) that holds a doc found as hooks/analysis_paths.find_doc finds it."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    from analysis_paths import find_doc
    real_root = os.path.realpath(root)
    docs = []
    for named in sorted(plan_paths_in(root, plan_table(text))):
        folder = os.path.join(root, named)
        if not os.path.isdir(folder):
            folder = os.path.dirname(folder)
        while os.path.realpath(folder).startswith(real_root + os.sep):
            doc = find_doc(folder)
            if doc and has_pending_planning(doc):  # a README without the line must not hide the real doc
                if doc not in docs:
                    docs.append(doc)
                break
            folder = os.path.dirname(folder)
    return docs


def set_planning_line(root, text, digest, approved_at, config):
    """At approval, mark Mycelium's analysis doc `**Planning**: discussed <date> (approved plan <hash>)`, so
    Mycelium's `analyze` does not offer a second planning discussion. Only in a repository with `.living/`, only
    in a doc inside the repository that is not a link, only when it holds exactly one `**Planning**: pending`
    line. Atomic write; silent on any failure (a line goes to gate-errors.jsonl when that file exists)."""
    if config.get("planning_line") is not True or not os.path.isdir(os.path.join(root, ".living")):
        return
    try:
        real_root = os.path.realpath(root)
        for doc in plan_analysis_docs(root, text):
            if os.path.islink(doc) or not os.path.realpath(doc).startswith(real_root + os.sep):
                continue
            with open(doc, "rb") as handle:
                lines = handle.read().decode("utf-8").splitlines(keepends=True)
            hits = [i for i, line in enumerate(lines) if PLANNING_PENDING.match(line.rstrip("\r\n"))]
            if len(hits) != 1:
                continue
            ending = lines[hits[0]][len(lines[hits[0]].rstrip("\r\n")):]
            prefix = PLANNING_PENDING.match(lines[hits[0]].rstrip("\r\n")).group(1)
            lines[hits[0]] = "{}**Planning**: discussed {} (approved plan {}){}".format(
                prefix, time.strftime("%Y-%m-%d", time.localtime(approved_at)), digest, ending)
            tmp = "{}.{}.{}.tmp".format(doc, os.getpid(), os.urandom(4).hex())
            try:
                with open(tmp, "wb") as handle:
                    handle.write("".join(lines).encode("utf-8"))
                os.chmod(tmp, os.stat(doc).st_mode & 0o7777)  # keep the doc's mode
                os.replace(tmp, doc)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
    except Exception as error:
        log = state_path(root, "gate-errors.jsonl")
        if os.path.isfile(log):
            try:
                append_line(log, {"ts": time.time(), "event": "planning_line", "schema_version": SCHEMA_VERSION,
                                  "error": clean(repr(error), 200)})
            except OSError:
                pass


def log_deny(root, event, result):
    """One line per denied tool call in denies.jsonl (time, session, the reason's first sentence), to count the
    friction the gate adds. Only logged: never shown, and never allowed to change the decision."""
    specific = (result or {}).get("hookSpecificOutput") or {}
    if specific.get("permissionDecision") != "deny":
        return
    reason = re.split(r"(?<=[.;])\s", str(specific.get("permissionDecisionReason", "")), 1)[0]
    try:
        append_line(state_path(root, "denies.jsonl"), {"ts": time.time(), "session_id": event.get("session_id"),
                                                       "tool": event.get("tool_name"), "reason": clean(reason, 160)})
    except (OSError, ValueError):
        pass


def checkpoint_reply(root, session, plan, steps, answer):
    """(reply, checkpoint): a reply asking the question (again) when the checkpoint holds back this
    `approve plan`; otherwise None and the checkpoint's result for the log (None when none ran). Wrong attempts
    are counted in a side file, so the pending plan itself never changes."""
    rows = plan_rows(plan["text"]) if steps else None
    asked = checkpoint_question(rows, plan["hash"]) if rows and len(rows) > steps else None
    if asked is None:
        return None, None
    row, right, question = asked
    path = state_path(root, "pending", session + ".checkpoint")
    state = read_json(path, {})
    state = state if isinstance(state, dict) else {}
    wrong = state.get(plan["hash"], 0)
    wrong = wrong if isinstance(wrong, int) else 0
    passed = answer is not None and int(answer) in right
    shown = ""
    if passed:
        state.pop(plan["hash"], None)
    else:
        state[plan["hash"]] = wrong + (answer is not None)
        if answer is not None:
            shown = "Not step {}. Step {}: {} | Choice: {} | Source: {}. ".format(
                answer, clean(row["num"], 10), clean(row["step"], 160), clean(row["choice"], 120) or "none",
                clean(row["source"], 60) or "none")
    try:
        write_json(path, state)
    except OSError:
        pass
    if passed:
        return None, {"asked": True, "passed": True, "wrong_attempts": wrong}
    return ("mycelium-extra: plan {h} is not approved yet. {shown}One question first: {q} Answer with "
            "`approve <number>` (or `approve plan {h} <number>`).".format(h=plan["hash"], shown=shown, q=question)), None


def limit_changes(root, runs, budget, cache):
    """What differs now from the first run counted under an approval: the commit, and each script's content
    (shown even with `pin_scripts` off). The approval's changed inputs already block; a changed pinned script is re-pinned."""
    if not runs:  # only launches still open: no first run to compare with
        return []
    first, lines = runs[0], []
    now, before = git_state(root), first.get("git")
    if before and now and before.get("head") != now["head"]:
        lines.append("HEAD {} -> {}".format(before["head"][:12], now["head"][:12]))
    elif before and now and before.get("dirty") is False and now.get("dirty"):  # null is unknown, not clean
        lines.append("uncommitted changes now; the first run was on a clean tree")
    seen = {}
    for receipt in runs:
        record = receipt.get("script") or {}
        if record.get("in_repo") and record.get("path") and record["path"] not in seen:
            seen[record["path"]] = record
    for rel, record in sorted(seen.items()):
        change, _ = script_change(root, rel, record, budget, cache)
        if change:
            lines.append(change)
    return lines or ["nothing recorded differs: the same commit and scripts"]


def script_pinning(config):
    """(on, notice). Scripts are pinned unless gate.json sets `pin_scripts` to false;
    any other non-boolean value is ignored, with a notice."""
    value = config.get("pin_scripts", True)
    if isinstance(value, bool):
        return value, None
    return True, ('mycelium-extra gate: "pin_scripts" in gate.json must be true or false; '
                  "pinning scripts.")


def keep_snapshot(root, rel, pin):
    """Copy a pinned script under its sha256, so a later change can be shown as a diff."""
    digest = pin.get("sha256")
    target = state_path(root, "scripts", digest or "-")
    if not digest or pin.get("size", 0) > MAX_SNAPSHOT or os.path.exists(target):
        return
    data = script_text(os.path.join(root, rel))
    if data is not None and len(data) <= MAX_SNAPSHOT and sha256(data).hexdigest() == digest:
        # (the file may have changed since it was hashed)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        tmp = "{}.{}.{}.tmp".format(target, os.getpid(), os.urandom(4).hex())  # parallel hooks never share one
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, target)


def pin_scripts(root, text, config):
    """Fingerprint (and snapshot) each existing script the plan covers."""
    budget = hash_budget(config)
    pins = {}
    for rel in covered_scripts(root, text, config):
        pins[rel] = fingerprint(os.path.join(root, rel), budget)
        keep_snapshot(root, rel, pins[rel])
    return pins


def script_diff(root, rel, pin):
    """The diff from a pinned script to the file now, as a list of lines; None when
    the pinned version was not kept (over the size limit, or only size and mtime were pinned)."""
    try:
        with open(state_path(root, "scripts", pin.get("sha256") or "-"), "rb") as handle:
            old = handle.read()
    except OSError:
        return None
    new = script_text(os.path.join(root, rel))
    if new is None or len(new) > MAX_SNAPSHOT:
        return None
    import difflib  # here, not at the top: most hook calls never diff
    return list(difflib.unified_diff(old.decode("utf-8", "replace").splitlines(),
                                     new.decode("utf-8", "replace").splitlines(),
                                     "pinned", "now", lineterm="", n=0))


def diff_counts(diff):
    return (sum(1 for line in diff if line.startswith("+") and not line.startswith("+++")),
            sum(1 for line in diff if line.startswith("-") and not line.startswith("---")))


def script_change(root, rel, pin, budget, cache):
    """Return (change, skipped): how a pinned script differs now, as text with its diff size."""
    changes, skipped = changed_pins(root, {rel: pin}, budget, cache)
    if not changes:
        return None, bool(skipped)
    diff = script_diff(root, rel, pin)
    return changes[0] + (" (+{} -{} lines)".format(*diff_counts(diff)) if diff is not None else ""), False


def approved_script(root, approvals, rel):
    """The pin of a script in the newest active approval that has one."""
    for record in sorted(approvals or [], key=lambda r: r.get("approved_at", 0), reverse=True):
        pin = (record.get("scripts") or {}).get(rel) or read_script_pins(root, record["hash"]).get(rel)
        if pin:
            return pin
    return None


NUMBER = re.compile(r"(?<![\w.])-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def read_repins(root, digest):
    """The re-pin journal of one plan, oldest first (`repins/<hash>.jsonl`); a line that does not parse is skipped."""
    entries = []
    try:
        with open(state_path(root, "repins", digest + ".jsonl"), encoding="utf-8") as handle:
            for line in handle:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if isinstance(entry, dict) and isinstance(entry.get("rel"), str) and valid_fingerprint(entry.get("pin")):
                    entries.append(entry)
    except OSError:
        pass
    return entries


def current_script_pin(root, record, rel):
    """The pin a run of `rel` is checked against: the newest re-pin made since the approval, else the
    approved (or first-run) pin. The approval and its instance are never rewritten."""
    for entry in reversed(read_repins(root, record["hash"])):
        if entry["rel"] == rel and entry.get("ts", 0) >= record.get("approved_at", 0):
            return entry["pin"]
    return (record.get("scripts") or {}).get(rel) or read_script_pins(root, record["hash"]).get(rel)


def diff_numbers(diff):
    """(dropped, new, other): the numbers only the removed lines hold, the numbers only the added lines hold, and
    how many changed lines hold neither. A comment-only line is skipped.
    ponytail: a literal scan, so a number in a string or an index counts; a parser per language if that misleads."""
    removed, added, values = collections.Counter(), collections.Counter(), {}
    rows = []
    for line in diff:
        if line[:1] not in "+-" or line.startswith(("---", "+++")) or line[1:].lstrip().startswith(("#", "//")):
            continue
        found = NUMBER.findall(line[1:])
        for text in found:
            values.setdefault(float(text), text)
        (added if line[0] == "+" else removed).update(float(text) for text in found)
        rows.append([float(text) for text in found])
    moved = set((removed - added) + (added - removed))
    other = sum(1 for nums in rows if not any(n in moved for n in nums))
    return ([values[n] for n in sorted(removed - added)], [values[n] for n in sorted(added - removed)], other)


def plan_numbers(text, rel):
    """(the numbers in the plan rows that name the script, else every row; the first such row's number)."""
    rows = plan_rows(text) or []
    named = [r for r in rows if os.path.basename(rel) in " ".join((r["step"], r["choice"]))]
    cells = " ".join(" ".join((r["step"], r["choice"])) for r in (named or rows))
    return set(float(n) for n in NUMBER.findall(cells)), (named[0]["num"] if named else None)


def repin_notice(root, record, rel, old, new):
    """(the notice lines, counts) for one script re-pinned at a run: its size of change, the numbers that moved
    and whether the plan's rows hold them. A pin without a kept snapshot says so instead of guessing."""
    diff = script_diff(root, rel, old)
    head = "mycelium-extra: {} re-pinned under plan {}".format(rel, record["hash"])
    if diff is None:
        return [head + " (diff not kept).", "  Runs now use the new version; numeric changes were not checked "
                "(pinned by size and time, or over {} KiB). `freeze {}` shows what it can.".format(
                    MAX_SNAPSHOT // 1024, record["hash"])], None
    added, removed = diff_counts(diff)
    lines = [head + " (+{} -{} lines). Runs now use the new version; `freeze {}` shows the diff.".format(
        added, removed, record["hash"])] + number_lines(diff, record.get("plan") or "", rel)
    return lines, (added, removed)


def number_lines(diff, plan, rel):
    """The lines that say which numbers a script diff moved and whether the plan's rows hold them, then how many
    other lines changed."""
    dropped, fresh, other = diff_numbers(diff)
    lines = []
    if dropped or fresh:
        known, row = plan_numbers(plan, rel)
        said = lambda text: "{}{}".format(text, "" if float(text) in known else " (not in the plan)")
        lines.append("  \u26a0 numbers changed: " + " \u00b7 ".join(filter(None, [
            "dropped " + ", ".join(dropped) if dropped else "", "new " + ", ".join(map(said, fresh)) if fresh else ""])))
        lines.append("  If this is another choice than {} states, say so; the plan is not edited for you.".format(
            "step " + row if row else "the plan"))
    else:
        lines.append("  Numbers: none changed.")
    lines.append("  Other changed lines: {}".format(other or "none"))
    return lines


def repin_scripts(root, repins, budget, session_id):
    """Re-pin the scripts whose edit a run just passed, journal each, and return the notice lines. Called only
    for a run the gate lets through; the journal is append-only, so a verify reading it sees every step."""
    notes, entries = [], []
    for record, rel, old in repins:
        pin = fingerprint(os.path.join(root, rel), budget)
        if pin.get("missing") or pin.get("skipped") or not valid_fingerprint(pin):
            continue
        keep_snapshot(root, rel, pin)
        lines, counts = repin_notice(root, record, rel, old, pin)
        notes += lines
        entries.append((record, {"ts": time.time(), "hash": record["hash"], "instance_id": record.get("instance_id"),
                                 "rel": rel, "pin": pin, "old": old.get("sha256"), "session_id": session_id,
                                 "added": counts and counts[0], "removed": counts and counts[1],
                                 "schema_version": SCHEMA_VERSION}))
    if entries:
        with state_lock(root, "repins"):
            for record, entry in entries:
                append_line(state_path(root, "repins", record["hash"] + ".jsonl"), entry)
    return notes


def script_lines(root, scripts, config):
    """The approval card's script section: what is pinned and what changed since a plan approved it."""
    pinned, changed, diff = script_state(root, scripts, config)
    return pinned + changed + diff


def script_state(root, scripts, config):
    """(pinned lines, changed summary, diff lines) of the scripts section."""
    approvals = active_approvals(root, config)
    now_all = dict(scripts or {})
    for record in approvals or []:  # scripts pinned at a first run, still on disk
        for rel in read_script_pins(root, record["hash"]):
            if rel not in now_all and os.path.isfile(os.path.join(root, rel)):
                now_all[rel] = fingerprint(os.path.join(root, rel), hash_budget(config))
    if not now_all:
        return [], [], []
    lines = (["  Scripts pinned"] + bullets("{} ({})".format(rel, method(pin))
                                           for rel, pin in scripts.items())) if scripts else []
    changed, diff_text = [], []
    for rel, now in now_all.items():
        old = approved_script(root, approvals, rel)
        if old and not unchanged(old, now):
            diff = script_diff(root, rel, old)
            counts = " (+{} -{} lines)".format(*diff_counts(diff)) if diff is not None else ""
            changed.append("{}: {} -> {}{}".format(rel, describe(old), describe(now), counts))
            diff_text += ["      " + line for line in (diff or []) if not line.startswith(("---", "+++"))]
    after = ["  Scripts changed since last approved"] + bullets(changed) if changed else []
    diff = diff_text[:DIFF_LINES]
    if len(diff_text) > DIFF_LINES:
        diff.append("      \u2026 and {} more diff lines".format(len(diff_text) - DIFF_LINES))
    return lines, after, diff


@contextlib.contextmanager
def state_lock(root, name):
    """Serialize a read-modify-write of one state file across parallel hooks, with the repository's existing
    flock helper (stateio.locked). Best effort: where it cannot lock (no fcntl, a symlinked path, 2 s busy) the
    update goes ahead unlocked, as it always did. Never hold it while hashing or running a tool."""
    guard = None
    try:
        import stateio
        guard = stateio.locked(state_path(root, "locks", name + ".lock"))
        guard.__enter__()
    except Exception as error:  # the update goes ahead unlocked; the journal says so
        guard = None
        try:
            append_line(state_path(root, "gate-errors.jsonl"), {"ts": int(time.time()), "event": "state_lock", "schema_version": SCHEMA_VERSION,
                        "error": "lock {} not taken ({}); the update went ahead without it".format(name, clean(str(error), 120)),
                        "decision": "allow"})
        except (OSError, ValueError):
            pass
    try:
        yield
    finally:
        if guard is not None:
            guard.__exit__(None, None, None)


def note_first_runs(root, firsts, budget):
    """Pin scripts that did not exist when their plan was shown, at the run that first uses them."""
    found = collections.OrderedDict()
    for digest, rel in firsts:  # hashing happens before the lock is taken
        if rel not in read_script_pins(root, digest) and (digest, rel) not in found:
            found[(digest, rel)] = fingerprint(os.path.join(root, rel), budget)
            keep_snapshot(root, rel, found[(digest, rel)])
    if not found:
        return
    with state_lock(root, "script-pins"):  # a parallel hook may have added its own pin since
        ledgers = {}
        for (digest, rel), pin in found.items():
            ledgers.setdefault(digest, read_script_pins(root, digest)).setdefault(rel, pin)
        for digest, ledger in ledgers.items():
            write_json(state_path(root, "script-pins", digest + ".json"), ledger)


# ---------------------------------------------------------------- events

def on_tool(event, root, config):
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}
    state = os.path.realpath(state_path(root))
    denial = confirm_denial(root, event, config)
    if denial:
        return denial
    if tool == "apply_patch":
        for _, target in PATCH_TARGET.findall(tool_input.get("command", "")):
            target = os.path.realpath(os.path.join(event.get("cwd") or root, target.strip()))
            if target == state or target.startswith(state + os.sep):
                return deny("mycelium-extra: {} is gate state. Only the user's approval "
                            "and the gate's hooks write there.".format(
                                os.path.relpath(target, os.path.realpath(root))))
        return None
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        target = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        target = os.path.realpath(os.path.join(event.get("cwd") or root, target))
        if target == state or target.startswith(state + os.sep):
            return deny("mycelium-extra: {} is gate state. Only the user's approval "
                        "(typing `approve`) and the gate's hooks write there.".format(
                            os.path.relpath(target, os.path.realpath(root))))
        return protected_write_notice(root, event, target)
    if tool != "Bash":
        return None
    command = tool_input.get("command", "")
    if writes_state(command, root, event.get("cwd") or root) or shell_patch_writes_state(
            command, root, event.get("cwd") or root):
        return deny("mycelium-extra: this command appears to modify {}/, which holds gate state. "
                    "Reading it is fine; changing it is the user's call.".format(STATE_DIR))
    phrase = hands_consent_to_host(command)
    if phrase:
        return deny("mycelium-extra: this command sends `{}` to a host CLI (claude, codex or opencode). That "
                    "text is the user's consent word, and a host reads it as the user's own message. Ask the "
                    "user to type it.".format(phrase))
    approvals = None
    blocked, stale, unchecked = [], [], []
    repins, firsts = [], []
    scripts_on, notice = script_pinning(config)
    budget, cache = hash_budget(config, TOOL_HASH_SECONDS), {}
    limit, limit_notice = run_limit(config)
    capped = []
    granted = explore_granted(root, event.get("session_id"))
    scope = explore_scope_of(root, event.get("session_id")) if granted else None
    attempt_id, scope_notes = os.urandom(8).hex(), []
    run_scripts, launched = [], {}
    explore_logs = []  # logged only once the whole command is allowed, so a denied run leaves no entry
    unresolved, wrap_blocked = [], []
    stale_validation, exact_refused = [], []
    for explore, label, paths, segment, tokens, run_cwd in analyse_command(command, root,
                                                                            event.get("cwd") or root, config):
        run_scripts += [p for p in paths if p.endswith(LINT_EXT) and p not in run_scripts]
        if explore and granted:
            extra = {}
            if scope:  # bounded exploration: the plan's analysis paths, and its declared protected files
                reason, notes = scoped_explore(root, config, scope, label, paths, tokens, run_cwd)
                if reason:
                    return deny(reason)
                scope_notes += [n for n in notes if n not in scope_notes]
                extra = {"explore_scope": scope.get("instance_id") or scope["hash"], "attempt_id": attempt_id}
                pins = dict((rel, fingerprint(os.path.join(root, rel), budget)) for rel in paths
                            if not rel.startswith("wrap:") and os.path.isfile(os.path.join(root, rel)))
                extra["explore_script_pins"] = pins
                # one launch entry, so the receipt names the attempt; no plan pins are checked, no output snapshot
                launched.setdefault(segment, []).append(dict(
                    extra, paths=paths, plans=[scope["hash"]], pins={}, outputs_skipped="exploratory run"))
            explore_logs.append((segment, paths, extra))
            continue
        if explore:
            return deny("mycelium-extra gate: the exploratory-run prefix works only after the user "
                        "types `allow explore` in this session, and they have not. Do not work "
                        "around this block; ask the user.")
        if approvals is None:
            approvals = active_approvals(root, config, event.get("session_id") or "")
            if approvals is None:
                return deny(scan_timeout_message(root))
        records, used = covering_any(root, label, paths, run_cwd, approvals)
        wrapped = wrapped_gated_paths(root, config, tokens, run_cwd, paths) if label == "sbatch" else []
        if wrapped:  # one plan must name sbatch and what its --wrap payload runs, as the receipt requires
            records = [r for r in records if names_all(root, r, wrapped)]
        if not records:
            if dry_run_segment(label, paths, tokens, run_cwd, root, config):
                continue  # a `-n` dry run needs no plan (UD-10); a covered one takes the path below
            blocked.append((label, paths))
            if wrapped:
                wrap_blocked.append(wrapped)
            if isinstance(run_cwd, UnknownFolder) and run_cwd.raw not in unresolved:
                unresolved.append(run_cwd.raw)
            continue
        # The newest covering plan is the current intent: an older approval that pinned
        # less (or nothing) must not let a run through after the newer plan's pins changed.
        newest = records[-1]
        # one entry per (segment, paths): the same text in two folders is two runs with their own plans
        entry = {"paths": paths, "plans": [r["hash"] for r in records],
                 "pins": dict((r["hash"], r.get("pins") or {}) for r in records)}
        instances = dict((r["hash"], r["instance_id"]) for r in records if r.get("instance_id"))
        if instances:
            entry["instance_ids"] = instances
        if isinstance(run_cwd, UnknownFolder):  # allowed by one of its readings, not by a resolved folder
            entry["limitations"] = ["cwd unresolved: " + run_cwd.raw]
        fields, refused = exact_step_check(root, config, newest, label, paths, tokens, run_cwd)
        if refused:
            exact_refused += refused
            continue
        entry.update(fields)
        if newest.get("validation"):
            changed = blocks_module().changes(root, newest["validation"])
            if changed and all(newest["hash"] != h for h, _ in stale_validation):
                stale_validation.append((newest["hash"], changed))
            argv, inline = launch_argv(tokens, root, run_cwd, config) if not isinstance(run_cwd, UnknownFolder) else (None, {})
            for check in newest["validation"]["checks"]:  # the check this very command is, by exact argv
                if argv and blocks_module().argv_matches(check["invocation"], argv, cwd_rel(root, run_cwd), ".",
                                                         actual_env=inline)[0]:
                    entry["validation_check"] = check["id"]
        if not any(all(e.get(key) == value for key, value in entry.items()) for e in launched.setdefault(segment, [])):
            entry.update(snapshot_outputs(root, newest.get("plan", ""), budget))
            launched[segment].append(entry)
        changes, skipped = changed_pins(root, newest.get("pins") or {}, budget, cache)
        if changes:
            stale.append((newest["hash"], changes))
        else:
            unchecked += [rel for rel in skipped if rel not in unchecked]
        for rel in used if scripts_on else []:
            if not os.path.isfile(os.path.join(root, rel)):
                continue
            pin = current_script_pin(root, newest, rel)
            if not pin:
                firsts.append((newest["hash"], rel))
                continue
            change, skipped_script = script_change(root, rel, pin, budget, cache)
            if change:  # an edit to a script the plan lists: re-pinned below, once the run is let through
                if all((newest["hash"], rel) != (r["hash"], x) for r, x, _ in repins):
                    repins.append((newest, rel, pin))
            elif skipped_script and rel not in unchecked:
                unchecked.append(rel)
        if limit and all(newest["hash"] != h for h, _, _ in capped):
            try:
                receipts, unread = read_receipts_checked(root)
                runs = load_verify().approval_runs(root, config, newest["hash"], newest.get("approved_at", 0), receipts)
                waiting = open_launches(root, newest["hash"], newest.get("approved_at", 0))
                if unread and not (limit_notice and "receipt line(s)" in limit_notice):
                    limit_notice = ((limit_notice + " ") if limit_notice else "") + (
                        "mycelium-extra gate: {} receipt line(s) in receipts.jsonl could not be read, so the run count "
                        "under max_runs_per_approval may be low.".format(unread))
            except Exception as error:  # fail open on the limit alone, and say so
                limit_notice = ("mycelium-extra gate: max_runs_per_approval not checked ({}: {})."
                                .format(type(error).__name__, error))
                limit = None
            else:
                if len(runs) + waiting >= limit:  # runs still open count: their receipts come at Post
                    capped.append((newest["hash"], len(runs) + waiting, limit_changes(root, runs, budget, cache)))
    if exact_refused:
        return deny("\n".join(exact_refused))
    if stale_validation and not blocked:  # a pinned test or expectation file changed: checked before the pins below
        return deny("\n".join(validation_denial(stale_validation)))
    if (stale or capped) and not blocked:
        lines = []
        for digest, changes in stale:
            lines.append("mycelium-extra gate: blocked because inputs pinned by plan {} changed after "
                         "the plan was written:".format(digest))
            lines.extend("  - " + change for change in changes)
        if stale:
            lines.append("Re-check these inputs (for example, re-run the plan's data-contract check) and "
                         "present the plan again; the user approves the new pins with `approve`. "
                         "Do not work around this block.")
        for digest, used, changes in capped:
            lines.append("mycelium-extra gate: blocked because plan {} has been used for {} run(s), its limit "
                         "(`max_runs_per_approval` in gate.json). Changes since its first run:".format(digest, used))
            lines.extend("  - " + change for change in changes)
            lines.append("The user reviews this and re-approves: present the plan again, and they approve it "
                         "with `approve`, which restarts the count. Do not work around this "
                         "block.")
        return deny("\n".join(lines))
    if not blocked:
        note_first_runs(root, firsts, budget)
        messages = []
        if unchecked:  # fail open, but say so
            messages.append("mycelium-extra gate: pinned inputs not re-checked before this run "
                            "(time or size limit, `pin_seconds` up to {} s, `pin_hash_mb`; an unhashed file "
                            "matched by size and mtime): {}.".format(TOOL_HASH_SECONDS, listing(unchecked)))
        if notice and approvals is not None:  # a gated run was checked
            messages.append(notice)
        if limit_notice and approvals is not None:
            messages.append(limit_notice)
        denied, user_note, agent_note = lint_before_run(root, run_scripts, config)
        if denied:
            return denied
        repinned = repin_scripts(root, repins, budget, event.get("session_id")) if repins else []  # a denied run re-pins nothing
        messages = repinned + messages
        if user_note:
            messages.append(user_note)
        if repinned:  # the agent reads it too: the plan row is not edited for it
            agent_note = "\n".join(repinned + [agent_note] * bool(agent_note))
        if scope_notes:
            messages += scope_notes
            agent_note = "\n".join([agent_note] * bool(agent_note) + scope_notes)
        for segment, paths, extra in explore_logs:
            log_explore(root, event, segment, paths, extra)
        if launched:
            write_launch(root, event, launched, attempt_id, unchecked)
        result = {"systemMessage": "\n".join(messages)} if messages else None
        if agent_note:
            result = result or {}
            result["hookSpecificOutput"] = {"hookEventName": "PreToolUse", "additionalContext": agent_note}
        return result
    hashes = ", ".join(r["hash"] for r in approvals) or "none"
    lines = ["mycelium-extra gate: blocked because no active approved plan covers this run."]
    for label, paths in blocked:
        lines.append("  - {}".format(", ".join(paths) if label in paths else
                                     label + ((" " + ", ".join(paths)) if paths else "")))
    for wrapped in wrap_blocked:
        lines.append("An `sbatch --wrap` payload is covered only when one approved plan names both sbatch and "
                     "what the payload runs ({}); plans that cover them separately do not count.".format(
                         ", ".join(wrapped)))
    for raw in unresolved:
        lines.append("The folder `{}` given to `cd`, `pushd` or a wrapper's folder option is a shell expansion the gate cannot "
                     "resolve, so it read the run relative to the repo root and to the current folder, and "
                     "no approved plan covers either. Write a literal path (`env -C analysis/demo ...`) or "
                     "`cd` there first.".format(raw))
    if any(re.search(r"[$`]", p) or p == "{}" for _, paths in blocked for p in paths):
        lines.append("A script path that holds a shell expansion (`$VAR`, `$(...)`, a loop variable, find's `{}`) cannot be "
                     "resolved by the gate, so it is read as written and no plan covers it. Write each script "
                     "path literally.")
    lines.append("Active approved plans (last {} h): {}.".format(config["approval_hours"], hashes))
    session = event.get("session_id") or ""
    elsewhere = [r["hash"] for r in (active_approvals(root, config) or []) if r.get("session_id") != session and (
        r["hash"] not in [a["hash"] for a in approvals])]
    if elsewhere:  # approvals stay session-bound (UD-09): say where the missing one is, and the way out
        lines.append("Approved in another session (last {} h): {}. An approval holds only in the session that gave it. "
                     "Ask the agent to show the plan again, and the user types `approve` in this session.".format(
                         config["approval_hours"], ", ".join(sorted(set(elsewhere)))))
    lines.append("Present a plan whose plan table names these paths (prose, Evidence, and Source "
                 "citations do not count) and that ends with the grill status line; "
                 "the user approves it by typing `approve`. Do not work around this "
                 "block; if the user wants an exploratory run instead, they will say so.")
    return deny("\n".join(lines))


LINT_RUN_MODES = ("warn", "block")
VERIFY_ON_FINDINGS = ("`verify` blocks on a finding left open, except a threshold finding (`magic-threshold`, `R002`) "
                      "whose numbers a plan row's Choice cell states, which it reports as info.")


def open_findings_before_run(root, rels):
    """{script: [finding lines]} for the scripts a run uses that lint-on-write recorded with open findings and
    that have not been edited since, from any session's record. A script never linted by the hook, or edited
    since, is unknown and not listed; `verify` still checks it."""
    found = {}
    for rel in rels:
        try:
            mtime = os.path.getmtime(os.path.join(root, rel))
        except OSError:
            continue
        name = sha256(rel.encode("utf-8")).hexdigest()[:16] + ".json"
        for path in sorted(glob.glob(state_path(root, "pending", "*.lint", name))):
            entry = read_json(path, {})
            if entry.get("file") == rel and entry.get("mtime") == mtime and entry.get("rows"):
                found[rel] = entry["rows"]
                break
    return found


def lint_before_run(root, rels, config):
    """(deny or None, message for the user, message for the agent) from `lint_before_run` in gate.json: false
    (default) does nothing, "warn" tells both, "block" denies the run. Other values are ignored with a notice."""
    mode = config.get("lint_before_run", False)
    if mode is False:
        return None, None, None
    if mode not in LINT_RUN_MODES:
        return None, 'mycelium-extra gate: "lint_before_run" in gate.json must be "warn" or "block"; it is off.', None
    open_ = open_findings_before_run(root, rels)
    if not open_:
        return None, None, None
    lines = ["mycelium-extra: scilintr findings recorded at write time are still open in a script this run uses:"]
    for rel, rows in sorted(open_.items()):
        lines.append("  {}:".format(rel))
        lines += ["    " + row for row in rows[:5]] + (["    ..."] if len(rows) > 5 else [])
    if mode == "block":
        lines.append("Blocked because gate.json sets lint_before_run to block. Fix each finding, or waive it with "
                     "`ANALYSIS_OK[rule]: <what is done, why it is valid, where it is checked>` where the choice is "
                     "deliberate, then run again. The user can set it to warn. Do not work around this block.")
        return deny("\n".join(lines)), None, None
    lines.append("Running anyway (lint_before_run is warn). " + VERIFY_ON_FINDINGS)
    return None, "\n".join(lines), "\n".join(lines)


def scan_timeout_message(root=None):
    """The deny text for an approvals scan that ran out of time: the limit, what it saw, and the exact command
    that moves approvals nobody needs any more out of the folder (verify reads the moved files from there)."""
    import shlex
    note = SCAN_NOTE if root is None or SCAN_NOTE.get("root") == root else {}
    base = root if root is not None else note.get("root")
    limit = scan_limit(base) if base is not None else SCAN_SECONDS
    folder = state_path(base, "approvals") if base is not None else "{}/approvals".format(STATE_DIR)
    # approval_hours plus one day of margin; -mmin is exact where -mtime +N would match only files N+1 days old
    old_hours = int(math.ceil(note.get("hours", DEFAULTS["approval_hours"]))) + 24
    move = "mkdir -p {dest} && find {src} -maxdepth 1 -name '*.json' -mmin +{minutes} -exec mv -t {dest} {{}} +".format(
        dest=shlex.quote(folder + "-old"), src=shlex.quote(folder), minutes=old_hours * 60)
    seen = ""
    if note:
        seen = " (it had seen {} files after {:.1f} s)".format(note.get("files", 0), note.get("seconds", 0.0))
    return ("mycelium-extra gate: blocked because reading {}/approvals/ took longer than {:g} s{}, so the gate "
            "cannot tell whether an approved plan covers this run. This happens when that folder holds very "
            "many files or sits on a slow filesystem. The user can move approvals older than {} hours out of "
            "it with `{}`, or raise `scan_seconds` in gate.json (at most 8). Do not work around this "
            "block.".format(STATE_DIR, limit, seen, old_hours, move))


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def grant_path(root, session_id):
    return state_path(root, "explore-grants", safe_session(session_id) + ".json")


def explore_granted(root, session_id):
    return os.path.isfile(grant_path(root, session_id))


def log_explore(root, event, segment, paths, extra=None):
    append_line(state_path(root, "explore.log"), dict(extra or {}, ts=time.time(), session_id=event.get("session_id"),
                                                      command=segment, paths=paths))


def explore_scope_of(root, session_id):
    """The scope of this session's grant (`allow explore <hash>`), or None for a plain session grant."""
    scope = (read_json(grant_path(root, session_id), {}) or {}).get("scope")
    return scope if isinstance(scope, dict) and scope.get("hash") else None


def make_explore_scope(root, config, session_id, digest):
    """(scope, None) from an active approval of this session, else (None, why not). The scope keeps that approval's
    instance, the analysis paths and commands its plan grants, and its declared protected files and steps."""
    approvals = active_approvals(root, config, session_id or "")
    if approvals is None:
        return None, scan_timeout_message(root)
    record = next((r for r in approvals if r["hash"] == digest), None)
    if record is None:
        return None, ("mycelium-extra: no active approved plan {} in this session (active: {}), so no scoped "
                      "exploration was allowed. Approve it first (`approve plan {}`), or type `allow explore` "
                      "alone for the broader session-wide development grant.".format(
                          digest, ", ".join(r["hash"] for r in approvals) or "none", digest))
    paths, commands = plan_grants(root, record.get("plan", ""), config)
    scope = {"hash": digest, "instance_id": record.get("instance_id"), "analysis_paths": paths,
             "commands": commands}
    scope.update((key, record[key]) for key in ("validation", "execution") if record.get(key))
    return scope, None


def scoped_explore(root, config, scope, label, paths, tokens, cwd):
    """(deny reason or None, notices) for one explore-prefixed run under a scoped grant. Denied only for a gated
    path (or command) outside the scope's analysis paths. A protected test or expectation file that changed, a run of
    a protected check's invocation, or a run that differs from a frozen exact step is surfaced, not denied. This
    is path-and-declared-file based; nothing here judges the science of a change."""
    def outside(label, paths):
        paths = [p for p in paths if not p.startswith("wrap:")]
        if label == "sbatch":
            paths += wrapped_gated_paths(root, config, tokens, cwd, paths)
        if not paths:
            return [] if label in scope.get("commands", []) else [label]
        return [p for p in paths if not any(p == g or p.startswith(g.rstrip("/") + "/")
                                            for g in scope.get("analysis_paths", []))]
    found = outside(label, paths)
    for other_label, other_paths in getattr(cwd, "readings", ()) if found else ():
        found = found and outside(other_label, other_paths)  # an unresolved folder counts if any reading is in scope
    if found:
        return ("mycelium-extra gate: blocked because exploration is scoped to approved plan {} and this run touches "
                "{}, outside the analysis paths that plan grants ({}). The user decides: they can approve a plan "
                "that names it (widening the scope), or type `allow explore` for the broader session-wide grant. Do "
                "not work around this block.".format(scope["hash"], ", ".join(found),
                                                     ", ".join(scope.get("analysis_paths") or []) or "none"), [])
    notes, blocks = [], blocks_module() if scope.get("validation") or scope.get("execution") else None
    if scope.get("validation"):
        notes += ["protected file {} ({}, check {}) is not as approved".format(path, state, check)
                  for check, path, state in blocks.changes(root, scope["validation"])]
        argv, inline = launch_argv(tokens, root, cwd, config) if not isinstance(cwd, UnknownFolder) else (None, {})
        notes += ["this run is the declared invocation of protected check {}; run under explore it is not validation "
                  "evidence".format(check["id"]) for check in scope["validation"]["checks"]
                  if argv and blocks.argv_matches(check["invocation"], argv, cwd_rel(root, cwd), ".", actual_env=inline)[0]]
    if scope.get("execution"):
        steps = [step for step in scope["execution"]["steps"] if step_names_run(step, label, paths)]
        refused = exact_step_check(root, config, {"hash": scope["hash"], "execution": scope["execution"]},
                                           label, paths, tokens, cwd)[1]
        if refused and steps:
            notes.append("this run differs from the frozen exact-execution command of row {}".format(steps[0]["row"]))
    if not notes:
        return None, []
    return None, ["mycelium-extra: exploration under plan {} (scoped): {}. Exploration continues, but reportable "
                  "runs will need re-approval: the plan is shown and approved again with `approve`, then "
                  "re-run with fresh outputs. Exploratory runs never count as validation or as a reportable run; "
                  "this check is path-and-declared-file based, advisory beyond that.".format(
                      scope["hash"], "; ".join(notes))]


def protected_write_notice(root, event, target):
    """A PreToolUse notice when a scoped grant is active and `target` is a protected test or expectation file."""
    scope = explore_scope_of(root, event.get("session_id"))
    rel = os.path.relpath(target, os.path.realpath(root)).replace(os.sep, "/")
    files = [path for check in ((scope or {}).get("validation") or {}).get("checks") or []
             for path in check.get("files") or {}]
    if rel not in files:
        return None
    message = ("mycelium-extra: {} is a protected test or expectation file of plan {} (the scoped exploration "
               "grant). Editing it changes the approved contract: reportable runs will need re-approval "
               "(`approve`).".format(rel, scope["hash"]))
    return {"systemMessage": message,
            "hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": message}}


def goal_ended(event, since=0):
    """True when the transcript's last /goal check, written after byte `since` (where the transcript ended when
    this /goal was set), says met or failed (Claude Code 2.1.316 writes a `goal_status` attachment at each
    check: `met`, or `failed` when judged impossible)."""
    # ponytail: reads the last 2 MB only; a status further back counts as still running. Each check writes one,
    # so the newest is near the end at the next prompt or Stop.
    try:
        with open(event.get("transcript_path"), "rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(since, handle.tell() - GOAL_TAIL_BYTES))
            lines = handle.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return False
    for line in reversed(lines):
        if '"goal_status"' not in line:
            continue
        try:
            status = json.loads(line).get("attachment") or {}
        except (ValueError, AttributeError):
            continue
        if isinstance(status, dict) and status.get("type") == "goal_status":
            return bool(status.get("met") or status.get("failed"))
    return False


def goal_pause(argv, event, root):
    """(skip, notice). `/goal <condition>` pauses the gate for this session; `/goal clear`, or the goal met or
    failed, ends the pause. While paused every hook is silent, as with `gate off`."""
    path = state_path(root, "goal", safe_session(event.get("session_id")) + ".json")
    match = GOAL.match(event.get("prompt") or "") if argv[1] == "prompt" else None
    if match and match.group(1) and match.group(1).lower() not in GOAL_CLEAR:
        if not event.get("transcript_path"):  # Codex and OpenCode send none, so nothing would say the goal ended
            return False, None
        try:
            offset = os.path.getsize(event["transcript_path"])
        except (OSError, TypeError):
            offset = 0
        write_json(path, {"set_at": time.time(), "condition": match.group(1)[:200], "transcript_offset": offset})
        return True, ("mycelium-extra: gate paused for this goal. Runs need no approved plan and no receipts are "
                      "written until the goal is met or fails, or `/goal clear`.")
    if not os.path.isfile(path):
        return False, None
    if match and match.group(1):
        os.remove(path)
        return True, "mycelium-extra: goal cleared, so the gate's pause ends."
    record = read_json(path, None)
    since = record.get("transcript_offset") if isinstance(record, dict) else None
    since = since if isinstance(since, int) else 0  # absent in files from before 0.22.2: count from 0
    if argv[1] in ("prompt", "stop") and goal_ended(event, since):
        os.remove(path)
        return False, "mycelium-extra: the goal ended, so the gate applies again."
    return True, None


def hints_on(root):
    return os.path.isfile(state_path(root, "hints.json"))


def prompt_hint(prompt, root, config):
    if not hints_on(root) or prompt.lstrip().startswith("/") or "mycelium" in prompt.lower():
        return None
    for pattern, command, condition in PROMPT_HINTS:
        if not pattern.search(prompt):
            continue
        if condition == "living" and not os.path.isdir(os.path.join(root, ".living")):
            continue
        if condition == "unplanned" and active_approvals(root, config) != []:
            continue
        return {"systemMessage": "mycelium-extra hint: this fits {}".format(command),
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": (
                    "mycelium-extra hint: this request fits `{}`. Name it to the user in one line and ask "
                    "before switching to it; do not invoke it unasked.".format(command))}}
    return None


def context_tokens(transcript):
    """Context size from the last main-thread usage record in the transcript, or 0."""
    try:
        with open(transcript, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            handle.seek(max(0, handle.tell() - 262144))
            lines = handle.read().decode("utf-8", "replace").splitlines()
    except (OSError, TypeError):
        return 0
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        usage = (record.get("message") or {}).get("usage") if isinstance(record, dict) else None
        if usage and not record.get("isSidechain"):
            total = sum(usage.get(key) or 0 for key in (
                "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
            if total:  # some records carry all-zero usage
                return total
    return 0


def stop_hints(root, event):
    """Next-command hints at turn end, each shown once per session; user-only."""
    session_id = event.get("session_id")
    marker = state_path(root, "pending", safe_session(session_id) + ".hints.json")
    shown = read_json(marker, {"verify": [], "handoff": False})
    hints = []
    log = state_path(root, "receipts.jsonl")
    needle = json.dumps(session_id)[1:-1] if isinstance(session_id, str) else ""
    plans = []
    if os.path.isfile(log):
        with open(log, encoding="utf-8", errors="replace") as handle:  # a damaged byte must not stop every Stop
            for line in handle:
                if needle not in line:
                    continue
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if isinstance(record, dict) and record.get("session_id") == session_id and not record.get("explore"):
                    plans += [p for p in record.get("plans") or [] if isinstance(p, str) and p not in plans]
    for digest in plans:
        if digest not in shown["verify"]:
            shown["verify"].append(digest)
            hints.append("mycelium-extra hint: next, `/mycelium-extra:verify {}`".format(digest))
    if not shown["handoff"] and context_tokens(event.get("transcript_path")) >= HANDOFF_TOKENS:
        shown["handoff"] = True
        hints.append("mycelium-extra hint: context is large; next, `/mycelium-extra:handoff`, then /clear")
    if hints:
        write_json(marker, shown)
    return hints


SCRIPTS_PINNED_FROM = 1791289996  # 2026-10-06 12:33 UTC: 0.9.44 first wrote `scripts` to a pending entry


def plan_ready(entry):
    """Whether a pending plan was fully prepared. Entries from 0.9.44 to 0.9.70 have no `ready` field, but
    wrote `scripts` only after pinning finished (the first save held hash, ts, text and pins), so an entry
    without `ready` counts as ready only with `scripts`. Before 0.9.44 nothing marked completion: those
    entries (older than that release) stay approvable."""
    if "ready" in entry:
        return bool(entry["ready"])
    return "scripts" in entry or entry.get("ts", 0) < SCRIPTS_PINNED_FROM


def packet_consent(event, root, prefix):
    """Record the user's consent to send one prepared review packet (`review-consent/<digest>.json`), the only
    place consent is written. The prefix must name exactly one prepared packet folder that has its manifest."""
    folder = state_path(root, "review-packets")
    digests = [name for name in (os.listdir(folder) if os.path.isdir(folder) else [])
               if re.fullmatch(r"[0-9a-f]{64}", name) and name.startswith(prefix)
               and os.path.isfile(os.path.join(folder, name, "manifest.json"))]
    if not digests:
        return ("mycelium-extra: no consent recorded: no prepared review packet matches `{}`. Prepare it with "
                "`review_packet.py prepare` and type the exact line `review_packet.py preview` prints.".format(prefix))
    if len(digests) > 1:
        return ("mycelium-extra: no consent recorded: {} prepared packets match `{}`, so nothing was recorded; "
                "type a longer prefix.".format(len(digests), prefix))
    digest = digests[0]
    write_json(state_path(root, "review-consent", digest + ".json"),
               {"schema": "mycelium-extra.review-consent.v1", "digest": digest,
                "session_id": event.get("session_id") or "unknown", "ts": time.time(), "prompt": event.get("prompt")})
    return ("mycelium-extra: consent recorded for review packet {}. Next: run `review_packet.py verify --digest {}` "
            "immediately before sending, and send exactly the files it lists.".format(digest, digest[:12]))


def pending_writes(root, consented):
    """Unexpired write-pending records (`hooks/confirm_write.py prepare`) whose consent is (not) recorded."""
    folder = state_path(root, "write-pending")
    found = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        record = read_json(os.path.join(folder, name), {})
        if not isinstance(record, dict) or time.time() - record.get("ts", 0) > WRITE_CONSENT_HOURS * 3600:
            continue
        given = os.path.isfile(state_path(root, "write-consent", str(record.get("id")) + ".json"))
        if given == consented:
            found.append(record)
    return found


def write_consent(event, root, ident):
    """Record the user's consent to one pending write (`write-consent/<id>.json`), the only place it is written."""
    record = read_json(state_path(root, "write-pending", ident + ".json"), None)
    if not isinstance(record, dict) or time.time() - record.get("ts", 0) > WRITE_CONSENT_HOURS * 3600:
        return ("mycelium-extra: no consent recorded: no unexpired pending write `{}`. The skill prepares it with "
                "`confirm_write.py prepare` and prints the exact line to type.".format(ident))
    write_json(state_path(root, "write-consent", ident + ".json"),
               {"schema": "mycelium-extra.write-consent.v1", "id": ident, "kind": record.get("kind"),
                "session_id": event.get("session_id") or "unknown", "ts": time.time(), "prompt": event.get("prompt")})
    return ("mycelium-extra: consent recorded for the {} write to {}. It is valid for {} hour; the agent may "
            "write now.".format(record.get("kind"), ", ".join(record.get("targets") or []), WRITE_CONSENT_HOURS))


def confirm_denial(root, event, config):
    """A deny for a write the user has not confirmed, or None. Only with `confirm_writes` on. A path write is
    stopped when a pending record names its target and no consent exists; `verify.py write` needs a consent of
    kind verify-write. Cooperative: a skill that never prepares a pending write is not stopped, except verify."""
    if config.get("confirm_writes") is not True:
        return None
    tool, tool_input = event.get("tool_name", ""), event.get("tool_input") or {}
    cwd = event.get("cwd") or root
    if tool == "apply_patch":
        names = [name.strip() for _, name in PATCH_TARGET.findall(tool_input.get("command", ""))]
    elif tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        names = [tool_input.get("file_path") or tool_input.get("notebook_path") or ""]
    elif tool == "Bash":
        names = []
    else:
        return None
    rels = [repo_relative(root, cwd, name) for name in names if name]
    command = tool_input.get("command", "") if tool == "Bash" else ""
    if tool == "Bash" and VERIFY_WRITE.search(command) and re.search(r"(?:^|\s)write(?:\s|$)", command):
        if not any(r.get("kind") == "verify-write" for r in pending_writes(root, True)):
            return deny("mycelium-extra: confirm_writes is on, so `verify write` needs your confirmation. Run "
                        "`hooks/confirm_write.py prepare --kind verify-write --target <analysis folder>`, "
                        "show the user the line it prints, and wait for them to type it.")
    for record in pending_writes(root, False):
        hit = [t for t in record.get("targets") or []
               if (command and t in command) or any(r and (r == t or r.startswith(t + "/")) for r in rels)]
        if hit:
            return deny("mycelium-extra: confirm_writes is on and the {} write to {} is not confirmed. Ask the "
                        "user to type exactly `confirm write {}`, then write.".format(
                            record.get("kind"), ", ".join(hit), record.get("id")))
    return None


FREEZE = re.compile(r"^\s*freeze ([0-9a-f]{8})\s*[.!]?\s*$", re.IGNORECASE)
FREEZE_MAX_SCRIPTS = 20  # more changed scripts than this are listed without diffs
FREEZE_DIFF_LINES = 40  # diff lines shown per script
FREEZE_DIFF_TOTAL = 200
GAPS_SECONDS = 4  # the freeze card's look at `verify report` must leave the 10 s prompt hook room


def gaps_now(root, digest):
    """One line: the gaps and blocks `verify report` finds now, apart from the unfrozen code this freeze settles
    and the linter (not run here). Read-only; "not computed" when it cannot finish in GAPS_SECONDS."""
    import subprocess  # here, not at the top: most prompt hooks never run it
    home = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    again = "`verify report {}` after the rerun shows them".format(digest)
    try:
        with open(os.path.join(home, "skills", "verify", "scripts", "verify.py"), "rb") as source:
            done = subprocess.run([sys.executable, "-I", "-", "--plugin-root", home, "--repo", root, "--scilintr",
                                   os.devnull, "report", digest], stdin=source, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=GAPS_SECONDS, cwd=root)
    except (OSError, subprocess.SubprocessError) as error:
        return "Gaps now   not computed ({}); {}".format(
            "over {} s".format(GAPS_SECONDS) if isinstance(error, subprocess.TimeoutExpired) else type(error).__name__, again)
    found = [line for line in done.stdout.decode("utf-8", "replace").splitlines() if line.startswith(("- **gap**", "- **block**"))
             and "no approval froze" not in line and "scilintr" not in line]
    blocks = sum(line.startswith("- **block**") for line in found)
    if done.returncode or not found and b"Verify status" not in done.stdout:
        return "Gaps now   not computed (verify exited {}); {}".format(done.returncode, again)
    return "Gaps now   {} gap{} and {} block{} besides unfrozen code (before any rerun; {})".format(
        len(found) - blocks, "" if len(found) - blocks == 1 else "s", blocks, "" if blocks == 1 else "s", again)


def freeze_state(root, config, record, budget):
    """(scripts, changed, new, deleted) for a freeze of approval `record`: the pins a freeze would approve (the
    approved pin where the file is unchanged, else the file now), the scripts whose bytes differ from the approved
    pin as (rel, approved pin, pin now), the scripts the approval never pinned, and the deleted ones."""
    rels = set(record.get("scripts") or {}) | set(read_script_pins(root, record["hash"]))
    rels |= set(e["rel"] for e in read_repins(root, record["hash"]) if e.get("ts", 0) >= record.get("approved_at", 0))
    scripts, changed, new, deleted = {}, [], [], []
    for rel in sorted(rels):
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            deleted.append(rel)
            continue
        now = fingerprint(path, budget)
        approved = (record.get("scripts") or {}).get(rel)
        if approved is None:  # pinned at a first run, or by a re-pin of a script the plan did not name
            scripts[rel] = now
            new.append(rel)
        elif unchanged(approved, now):
            scripts[rel] = approved
        else:
            scripts[rel] = now
            changed.append((rel, approved, now))
        keep_snapshot(root, rel, scripts[rel])
    return scripts, changed, new, deleted


def freeze_card(root, config, record, scripts, changed, new, deleted):
    """The card `freeze <hash>` shows: each changed script's diff with the numbers that moved, the scripts new
    since the approval, what to rerun and what a rerun replaces."""
    digest, plan = record["hash"], record.get("plan") or ""
    journal = collections.defaultdict(list)
    for entry in read_repins(root, digest):
        if entry.get("ts", 0) >= record.get("approved_at", 0):
            journal[entry["rel"]].append(entry["ts"])
    stamp = lambda ts: time.strftime("%m-%d %H:%M", time.localtime(ts))
    lines = ["mycelium-extra · freeze {} · {} script{} changed, {} new since approval {}".format(
        digest, len(changed), "" if len(changed) == 1 else "s", len(new), stamp(record.get("approved_at", 0)))]
    shown, budget_left = 0, FREEZE_DIFF_TOTAL
    for rel, approved, now in changed:
        diff = script_diff(root, rel, approved)
        counts = " +{} -{}".format(*diff_counts(diff)) if diff is not None else " diff not kept"
        times = journal.get(rel) or []
        lines.append("  {:<28}{}{}".format(rel, counts, "   (re-pinned {}x, last {})".format(len(times), stamp(max(times)))
                                           if times else ""))
        if diff is None or len(changed) > FREEZE_MAX_SCRIPTS:
            continue
        body = ["      " + line for line in diff if not line.startswith(("---", "+++"))]
        keep = body[:min(FREEZE_DIFF_LINES, budget_left)]
        lines += keep + (["      … and {} more diff lines".format(len(body) - len(keep))] if len(body) > len(keep) else [])
        budget_left -= len(keep)
        lines += ["    " + line.strip() if line.strip().startswith("⚠") else line for line in number_lines(diff, plan, rel)]
    for rel in new:
        path = os.path.join(root, rel)
        data = script_text(path)
        lines.append("  {:<28} new since approval{}".format(
            rel, ", {} lines".format(len(data.splitlines())) if data is not None else ""))
    if deleted:
        lines.append("  deleted since approval, not pinned: " + ", ".join(deleted))
    rows = plan_rows(plan) or []
    named = [i for i, row in enumerate(rows) if any(
        rel in plan_paths_in(root, DONE_MARK.sub("", row["step"])) for rel in [c[0] for c in changed] + new)]
    if named:
        rerun = rows[named[0]:]
        lines.append("Rerun      step{} {} (step {} names a changed script{})".format(
            "" if len(rerun) == 1 else "s", ", ".join(r["num"] for r in rerun), rows[named[0]]["num"],
            "; later steps may read its outputs" if len(rerun) > 1 else ""))
    elif not rows:
        lines.append("Rerun      every step of the plan (its table has no Step column to say which)")
    else:
        lines.append("Rerun      every step: none names a changed script, so it runs inside a folder or command grant")
    outputs = output_words(plan) or []
    lines += [fit(line) for line in overlap_lines(overlap_findings(root, plan))]
    lines.append("Stale      " + ("declared outputs may be out of date until the rerun: " + names_plain(outputs, str)
                                  if outputs else "the plan declares no outputs"))
    receipts = [r for r in read_receipts(root) if digest in (r.get("plans") or []) and not r.get("explore")
                and r.get("ts", 0) >= record.get("approved_at", 0)]
    lines.append("Runs       {} under this approval so far".format(len(receipts)))
    lines.append(gaps_now(root, digest))
    lines.append("▶ approve  (or approve freeze {})   then: run the plan again, then verify".format(digest))
    return "\n".join(lines)


def freeze_moved(root, config, plan):
    """The scripts of a pending freeze whose bytes are no longer the ones the card showed."""
    budget = hash_budget(config)
    return [rel for rel, pin in sorted((plan.get("scripts") or {}).items())
            if os.path.isfile(os.path.join(root, rel)) and not unchanged(pin, fingerprint(os.path.join(root, rel), budget))]


def freeze_entry(root, config, digest):
    """(a pending entry that approves the freeze of plan `digest`, or None) and the message when none."""
    path = state_path(root, "approvals", digest + ".json")
    try:
        record = read_approval(path) if os.path.isfile(path) else None
    except InvalidApproval as error:
        return None, str(error)
    if not record or not record.get("plan"):
        return None, "mycelium-extra: no approved plan {}; nothing to freeze.".format(digest)
    budget, cache = hash_budget(config), {}
    moved, skipped = changed_pins(root, record.get("pins") or {}, budget, cache)
    if moved:
        return None, ("mycelium-extra: inputs pinned by plan {} changed ({}). A freeze covers scripts only: show the "
                      "plan again so the user approves the new pins with `approve`.".format(
                          digest, "; ".join(moved[:3])))
    if record.get("validation"):
        stale = blocks_module().changes(root, record["validation"])
        if stale:
            return None, ("mycelium-extra: a test or expectation file pinned by plan {} changed. A freeze covers "
                          "scripts only: show the plan again.".format(digest))
    scripts, changed, new, deleted = freeze_state(root, config, record, budget)
    if not changed and not new:
        return None, ("mycelium-extra: nothing to freeze: the scripts of plan {} are as approved{}.".format(
            digest, " ({} deleted)".format(len(deleted)) if deleted else ""))
    card = freeze_card(root, config, record, scripts, changed, new, deleted)
    entry = {"hash": digest, "ts": time.time(), "text": record["plan"], "pins": record.get("pins") or {},
             "scripts": scripts, "ready": True, "freeze": True, "card": {"full": card, "diff": card},
             "schema_version": SCHEMA_VERSION}
    entry.update((key, record[key]) for key in ("validation", "execution") if record.get(key))
    return entry, card


def focus_module():
    """hooks/focus.py (which analysis a session says it works on; advisory), imported only for a focus prompt
    or while a focus is open."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import focus
    return focus


def where_card(event, root, config, prompt):
    """The typed `where`, `where short` or `where all` card (hooks/whereami.py), or None when the prompt is
    anything else. A card that cannot be built comes back as a one-line error block, never as None, so the
    typed word is not passed to the model unexplained. Reads files; grants nothing."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        import whereami
        verb = whereami.VERB.match(prompt)
        if not verb:
            return None
        mode = (verb.group(1) or "").lower() or None
    except Exception as error:
        return "where: could not load the card ({}: {}).".format(type(error).__name__, error)
    cwd = event.get("cwd") or os.getcwd()
    try:
        return whereami.answer(root, cwd, mode, event.get("session_id"), config)
    except Exception as error:
        name = None
        try:
            name = whereami.locate(root, cwd, event.get("session_id"))
        except Exception:
            pass
        return "where: could not build the card for {} ({}: {}). Run /mycelium-extra:where to see the full error.".format(
            name or "this folder", type(error).__name__, error)


def on_prompt(event, root, config):
    """Typed `focus` commands first; every other prompt goes to the existing handler, and while this session
    has an open focus a bare hint (or nothing) also carries the one advisory focus line."""
    prompt = event.get("prompt") or ""
    if re.match(r"\s*focus\b", prompt, re.IGNORECASE):
        module = focus_module()
        verb = module.VERB.match(prompt)
        if verb:
            try:
                if verb.group(1).lower() == "status":
                    return {"decision": "block", "reason": module.status(sys.modules[__name__], root, config, event)}
                if verb.group(1).lower() == "end":
                    command = ("end", None, None)
                else:
                    command = ("switch" if verb.group(2) else "start", verb.group(3), (verb.group(4) or "").lower() or None)
                message = module.change(sys.modules[__name__], root, config, event, command)
            except module.FocusError as error:
                return {"decision": "block", "reason": str(error)}
            return {"systemMessage": message,
                    "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
    bare = re.match(r"^\s*focus(?:\s+(?:switch\s+)?(\S+))?\s*[.!]?\s*$", prompt, re.IGNORECASE)
    if bare and not focus_module().VERB.match(prompt):  # `focus demo`, `focus`: say the shape instead of nothing
        module = focus_module()
        word = (bare.group(1) or "").rstrip(".!")
        near = ["{}/{}".format(top, word) for top in module.roots_of(config)
                if word and re.fullmatch(module.PART, word) and os.path.isdir(os.path.join(root, top, word))]
        reason = ("mycelium-extra: nothing changed. `focus` needs a folder with a slash, such as `focus analysis/<name>` "
                  "(also `focus status`, `focus end`, `focus switch <folder>`).")
        if near:
            reason += " Did you mean `focus {}`?".format(near[0])
        return {"decision": "block", "reason": reason}
    if re.match(r"\s*where\b", prompt, re.IGNORECASE):
        card = where_card(event, root, config, prompt)
        if card:
            return {"decision": "block", "reason": card}
    result = prompt_commands(event, root, config)
    if os.path.isdir(state_path(root, "focus")) and (
            result is None or str(result.get("systemMessage", "")).startswith("mycelium-extra hint")):
        line = focus_module().context_line(root, event.get("session_id"))
        if line:
            extra = ((result or {}).get("hookSpecificOutput") or {}).get("additionalContext")
            result = dict(result or {}, hookSpecificOutput={
                "hookEventName": "UserPromptSubmit", "additionalContext": (extra + "\n" if extra else "") + line})
    return result


def prompt_commands(event, root, config):
    prompt = event.get("prompt") or ""
    confirm = CONFIRM_WRITE.fullmatch(prompt.strip().lower())
    if confirm:
        message = write_consent(event, root, confirm.group(1))
        return {"systemMessage": message,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
    consent = SEND_PACKET.fullmatch(prompt.strip().lower())
    if consent:
        message = packet_consent(event, root, consent.group(1))
        return {"systemMessage": message,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
    toggle = HINTS_TOGGLE.match(prompt)
    if toggle:
        path = state_path(root, "hints.json")
        if toggle.group(1).lower() == "on":
            write_json(path, {"on_at": time.time()})
            message = ("mycelium-extra: command hints on for this repository. "
                       "`hints off` turns them off.")
        else:
            if os.path.isfile(path):
                os.remove(path)
            message = "mycelium-extra: command hints off for this repository."
        return {"systemMessage": message,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
    toggle = GATE_TOGGLE.match(prompt)
    if toggle:  # main() lets this through while the gate is off
        path = state_path(root, "off.json")
        if toggle.group(1).lower() == "off":
            write_json(path, {"off_at": time.time()})
            message = ("mycelium-extra: gate off for this repository. Runs need no approved plan; no plans are "
                       "pinned and no receipts are written. Approvals already given are kept. `gate on` turns it "
                       "back on.")
        else:
            goal = state_path(root, "goal", safe_session(event.get("session_id")) + ".json")
            for done in (path, goal):  # `gate on` also ends this session's /goal pause
                if os.path.isfile(done):
                    os.remove(done)
            message = "mycelium-extra: gate on for this repository. Gated runs need an approved plan again."
        return {"systemMessage": message,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
    grant = EXPLORE_GRANT.match(prompt)
    if grant:
        path = grant_path(root, event.get("session_id"))
        if grant.group(1).lower() == "allow":
            scope, problem = (None, None) if not grant.group(2) else make_explore_scope(
                root, config, event.get("session_id"), grant.group(2).lower())
            record = {"granted_at": time.time(), "session_id": event.get("session_id")}
            if problem:
                message = problem
            elif scope:
                write_json(path, dict(record, scope=scope))
                message = ("mycelium-extra: exploratory runs allowed for this session, scoped to approved plan {} "
                           "(approval instance {}). Prefix a gated run with {}=1; runs on {} need no further "
                           "approval, a run outside them is denied, and a change to the plan's protected test or "
                           "exact-execution files is reported (reportable runs then need re-approval). Scope "
                           "checks are path and declared-file based, advisory beyond that. Each run is logged and "
                           "never counts as validation. `stop explore` ends this.".format(
                               scope["hash"], scope.get("instance_id") or "unknown", EXPLORE_VAR,
                               ", ".join(scope["analysis_paths"]) or "no gated path"))
            else:
                write_json(path, record)
                message = ("mycelium-extra: exploratory runs allowed for this session. Prefix a gated run "
                           "with {}=1; each one is logged and listed as not reportable. This is the broader, "
                           "session-wide development grant (any gated path); `allow explore <plan hash>` "
                           "limits it to an approved plan. `stop explore` ends this.".format(EXPLORE_VAR))
        else:
            if os.path.isfile(path):
                os.remove(path)
            message = "mycelium-extra: exploratory runs are no longer allowed in this session."
        return {"systemMessage": message,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
    freeze = FREEZE.match(prompt)
    if freeze:  # answered here, like `card`: the user reads the card, the agent does not
        entry, shown = freeze_entry(root, config, freeze.group(1).lower())
        if entry:
            session = safe_session(event.get("session_id"))
            path = state_path(root, "pending", session + ".json")
            with state_lock(root, "pending-" + session):  # the lock on_stop holds: a parallel stop's plan is kept
                kept = [p for p in read_json(path, []) if isinstance(p, dict) and p.get("hash") != entry["hash"]]
                write_json(path, (kept + [entry])[-10:])
        return {"decision": "block", "reason": shown}
    match = APPROVE.match(prompt)
    steps, steps_notice = checkpoint_steps(config)
    if match and match.group(2) and not steps:  # a step number answers a checkpoint question; none is open
        match = None
    session = safe_session(event.get("session_id"))
    pending = [p for p in read_json(state_path(root, "pending", session + ".json"), [])
               if isinstance(p, dict) and isinstance(p.get("hash"), str)]  # a hand-edited file holds no plan
    ask = CARD_ASK.match(prompt)
    if ask:  # answered here, so the agent never sees it
        plan = next((p for p in pending if p["hash"] == ask.group(1).lower()), None)
        part = (ask.group(2) or "full").lower()
        if plan is None:
            shown = "mycelium-extra: no pending plan {} in this session.".format(ask.group(1))
        elif plan.get("invalid"):  # it has no approvable card: do not claim it showed one
            shown = ("mycelium-extra: plan {} has an invalid validation-bindings or exact-execution block ({}), so "
                     "it has no full card. Nothing was approved.".format(
                         plan["hash"], clean(plan["invalid"][0], 160)))
        else:
            shown = (plan.get("card") or {}).get(part) or "mycelium-extra: plan {} showed its full card.".format(
                plan["hash"])
            path = state_path(root, "pending", session + ".json")
            with state_lock(root, "pending-" + session):  # the card just shown is the plan a bare `approve` takes
                now = [p for p in read_json(path, []) if isinstance(p, dict) and isinstance(p.get("hash"), str)]
                write_json(path, [p for p in now if p["hash"] != plan["hash"]] + [p for p in now if p["hash"] == plan["hash"]])
        return {"decision": "block", "reason": shown}
    known = ", ".join(p["hash"] + ("" if plan_ready(p) else " (invalid block)" if p.get("invalid") else " (preparing)")
                      for p in pending) or "none"
    if not match:
        if re.search(r"\bapprove (?:plan|amendment|freeze)\b", prompt, re.IGNORECASE) and len(prompt) < 200:
            message = ("mycelium-extra: nothing approved. To approve, send only `approve` "
                       "(pending in this session: {}).".format(known))
            return {"systemMessage": message}
        near = NEAR_COMMAND.match(prompt)
        if near and len(prompt.split()) <= 4:  # a near-miss command must not be ignored in silence; longer is prose
            message = ("mycelium-extra: `{}` did not parse as a command, so nothing changed. Use `approve` "
                       "(or `approve plan <8-hex>`, `approve amendment <hash>`, `approve freeze <hash>`), `allow explore` "
                       "or `allow explore <8-hex>`, `stop explore`, `send packet <hash>`, `hints on|off`, `gate on|off`, or `card "
                       "<hash> [full|checks|diff]`.".format(clean(prompt.strip(), 40)))
            return {"systemMessage": message,
                    "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
        return prompt_hint(prompt, root, config)
    # Without a hash, `approve` takes the card shown last in this session, if it is still waiting.
    def approved_since_shown(p):
        record = read_json(state_path(root, "approvals", p["hash"] + ".json"), {})
        at = record.get("approved_at") if isinstance(record, dict) else None
        return isinstance(at, (int, float)) and not isinstance(at, bool) and at >= (p.get("ts") or 0)
    waiting = [p for p in pending if plan_ready(p) and not p.get("invalid") and not approved_since_shown(p)]
    if match.group(1) is None and pending and pending[-1] not in waiting and plan_ready(pending[-1]) and (
            not pending[-1].get("invalid") and approved_since_shown(pending[-1])):
        message = "mycelium-extra: plan {} is already approved; nothing to do.{}".format(
            pending[-1]["hash"], " Other plans still waiting in this session: {}.".format(
                ", ".join(p["hash"] for p in waiting)) if waiting else "")
        return {"systemMessage": message,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
    if match.group(1) is None and not (pending and pending[-1] in waiting):
        message = ("mycelium-extra: nothing approved. `approve` takes the plan shown last, and it is not waiting "
                   "(pending in this session: {}). Show the plan again, or send `approve plan <hash>`.".format(known))
        return {"systemMessage": message,
                "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}
    wanted = (match.group(1) or pending[-1]["hash"]).lower()
    plan = next((p for p in pending if p["hash"] == wanted), None)
    said = re.match(r"^\s*approve (plan|amendment|freeze)\b", prompt, re.IGNORECASE)
    verb = said.group(1).lower() if said else None
    kind = "freeze" if plan and plan.get("freeze") else plan.get("kind") if plan else None
    if plan is None:
        message = ("mycelium-extra: no pending plan {} in this session (pending: {}). "
                   "Nothing was approved.".format(wanted, known))
    elif verb and kind and verb != kind:  # the verb names a narrower or different consent than the card shows
        message = ("mycelium-extra: plan {} is {} {} card, so approve it with `approve {} {}`; nothing was "
                   "approved.".format(wanted, "an" if kind == "amendment" else "a", kind, kind, wanted))
    elif plan.get("invalid"):  # its validation-bindings or exact-execution block did not pass
        message = ("mycelium-extra: plan {} has an invalid validation-bindings or exact-execution block ({}). "
                   "Nothing was approved. Fix the block and show the plan again.".format(
                       wanted, clean(plan["invalid"][0], 160)))
    elif plan.get("freeze") and freeze_moved(root, config, plan):  # a script changed after the card was shown
        message = ("mycelium-extra: {} changed after the freeze card for plan {} was shown ({}). Nothing was "
                   "approved: send `freeze {}` to review the current code.".format(
                       "a script" if len(freeze_moved(root, config, plan)) == 1 else "scripts", wanted,
                       ", ".join(freeze_moved(root, config, plan)[:3]), wanted))
    elif not plan_ready(plan):  # preparation was interrupted; approving would drop the pins
        message = ("mycelium-extra: plan {} was not fully prepared (inputs, scripts or card). Nothing was "
                   "approved. Show the plan again so it is prepared, then approve it.".format(wanted))
    else:
        reply, checkpoint = checkpoint_reply(root, session, plan, 0 if plan.get("freeze") else steps, match.group(2))
        if reply:
            return {"systemMessage": reply,
                    "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": reply}}
        pins = plan.get("pins") or {}
        scripts = plan.get("scripts") or {}
        record = {"hash": wanted, "approved_at": time.time(), "session_id": event.get("session_id"),
                  "plan": plan["text"], "pins": pins, "scripts": scripts, "schema_version": SCHEMA_VERSION}
        record.update((key, plan[key]) for key in ("validation", "execution") if plan.get(key))
        record["instance_id"] = write_instance(root, record, bool(plan.get("ready")))
        clear_scan_memo()
        write_json(state_path(root, "approvals", wanted + ".json"), record)
        clear_scan_memo()
        log_approval(root, event, plan, record["approved_at"], checkpoint)
        if not plan.get("freeze") and plan.get("kind") != "amendment":
            set_planning_line(root, plan["text"], wanted, record["approved_at"], config)
        ledger = state_path(root, "script-pins", wanted + ".json")  # approving again re-baselines
        if os.path.isfile(ledger):
            os.remove(ledger)
        message = ("mycelium-extra: plan {} approved. Gated runs whose paths appear in that plan "
                   "may run for {} h. {}{}".format(
                       wanted, config["approval_hours"],
                       "Pinned inputs: {}.".format(listing(pins)) if pins else "No inputs pinned.",
                       " Pinned scripts: {}.".format(listing(scripts)) if scripts else ""))
        if plan.get("freeze"):
            message = ("mycelium-extra: plan {} frozen: the scripts as reviewed are pinned ({}). Run the plan's "
                       "steps again under this approval, then verify. Edits after this re-pin with a notice, as "
                       "before.".format(wanted, listing(scripts)))
        if not event.get("session_id"):  # runs are matched by session, so this approval cannot authorize one
            message = ("mycelium-extra: plan {} is recorded, but this event carried no session id, so no gated run "
                       "can be authorized by it: a run is matched to its approval by session. Approve again from a "
                       "session that carries one.".format(wanted))
        if steps_notice:
            message += " " + steps_notice
    return {"systemMessage": message,
            "hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": message}}


def on_stop(event, root, config):
    notices = []
    text = (event.get("last_assistant_message") or "").strip()
    # The reply's own status governs: a READY quoted mid-message does not outrank a closing
    # DECISION_REQUIRED, and a READY that closes the reply outranks an earlier DECISION_REQUIRED.
    statuses = list(PLAN_STATUS.finditer(text))
    status = statuses[-1] if statuses else None
    if status and status.group(1).upper() != "DECISION_REQUIRED":
        digest = sha256(text.encode("utf-8")).hexdigest()[:8]
        session = safe_session(event.get("session_id"))
        path = state_path(root, "pending", session + ".json")
        with state_lock(root, "pending-" + session):  # parallel stops of one session must not drop each other's plan
            pending = [p for p in read_json(path, []) if isinstance(p, dict) and isinstance(p.get("hash"), str)]
            previous = next((p for p in pending if p["hash"] == digest and plan_ready(p)), None)
            pending = [p for p in pending if p["hash"] != digest]
            entry = {"hash": digest, "ts": time.time(), "text": text, "pins": {}, "ready": False,
                     "schema_version": SCHEMA_VERSION}
            pending.append(entry)
            write_json(path, pending[-10:])  # a timeout while pinning keeps the text, but it is not approvable yet
        pins, outside = pin_inputs(root, text, config)
        entry["pins"] = pins or {}
        scripts_on, notice = script_pinning(config)
        entry["scripts"] = pin_scripts(root, text, config) if scripts_on else {}
        blocks, errors = prepare_blocks(root, text)
        if errors:  # an invalid block is shown, never offered for approval; `ready` stays False
            entry["invalid"] = errors
            card, details = invalid_card(digest, errors), None
        else:
            entry.update(blocks)
            card, details = approval_card(root, text, config, digest, pins, outside, previous, entry["scripts"], blocks,
                                          session_id=event.get("session_id"))
        if details:
            entry["card"] = details
        entry["kind"] = "amendment" if "approve amendment {}".format(digest) in card else "plan"
        entry["ready"] = not errors  # pins, scripts and card are done: now the hash can be approved
        with state_lock(root, "pending-" + session):  # re-read: another stop may have added a plan meanwhile
            others = [p for p in read_json(path, []) if isinstance(p, dict) and isinstance(p.get("hash"), str)
                      and p["hash"] != digest]
            write_json(path, (others + [entry])[-10:])
        notices.append(card)
        if notice:
            notices.append(notice)
    fresh = new_explore_runs(root, event.get("session_id"))
    if fresh:
        counts = collections.OrderedDict()
        for command in fresh:
            counts[command] = counts.get(command, 0) + 1
        listed = [c + (" ({} runs)".format(n) if n > 1 else "") for c, n in counts.items()]
        notices.append("mycelium-extra: {} exploratory run(s) this session are not reportable: {}. "
                       "Say \"promote explore runs\" to plan a reportable re-run.".format(
                           len(fresh), "; ".join(listed[:5]) + (" ..." if len(listed) > 5 else "")))
    open_lint = open_lint_notice(root, event, config)
    if open_lint:
        notices.append(open_lint)
    if hints_on(root):
        notices += stop_hints(root, event)
    drift = focus_notice(root, event, config)
    if drift:
        notices.append(drift)
    result = {"systemMessage": "\n\n".join(notices)} if notices else {}
    block = lint_stop_block(root, event, config)
    if block:
        result.update(decision="block", reason=block)
    return result or None


def focus_notice(root, event, config):
    """Opt-in (`focus_notices`: true): one plain line at turn end naming analysis folders whose scripts ran
    under this session's open focus, read from receipts already written (the last MiB; no scan, no model).
    Each (focus, folder) is told once per session. Advisory: any failure is no notice, never a decision."""
    if config.get("focus_notices") is not True:
        return None
    try:
        focus = open_focus(root, event)
        if not focus:
            return None
        focus_id, folder = focus
        roots = focus_module().roots_of(config)
        try:
            with open(state_path(root, "receipts.jsonl"), "rb") as handle:
                handle.seek(0, os.SEEK_END)
                handle.seek(max(0, handle.tell() - (1 << 20)))
                tail = handle.read().decode("utf-8", "replace")
        except OSError:
            return None
        marker = state_path(root, "pending", safe_session(event.get("session_id")) + ".focus-notices.json")
        told = read_json(marker, [])
        found = []
        for line in tail.splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict) or record.get("focus_id") != focus_id:
                continue  # a run launched under no focus or another one is never assigned to this one
            for path in record.get("paths") or []:
                parts = str(path).split("/")
                other = "/".join(parts[:2])
                if (len(parts) < 3 or parts[0] not in roots or path.startswith(folder + "/")
                        or folder.startswith(other + "/") or other in found
                        or focus_id + "|" + other in told):
                    continue
                found.append(other)
        if not found:
            return None
        write_json(marker, (told + [focus_id + "|" + other for other in found])[-200:])
        return ("mycelium-extra \u00b7 focus {}: observed run of scripts under {} while this focus was open. "
                "This may be a supporting dependency or a different analysis; the relationship is not "
                "established. /mycelium-extra:track-changes shows details.".format(
                    folder, ", ".join(sorted(found)[:3]) + (" (+{} more)".format(len(found) - 3) if len(found) > 3 else "")))
    except Exception:
        return None


def new_explore_runs(root, session_id):
    log = state_path(root, "explore.log")
    if not os.path.isfile(log):
        return []
    marker = state_path(root, "pending", safe_session(session_id) + ".explore-seen")
    seen = read_json(marker, 0)
    runs = []
    # Skip other sessions' lines unparsed; the id is matched as JSON writes it.
    needle = json.dumps(session_id)[1:-1] if isinstance(session_id, str) else ""
    with open(log, encoding="utf-8", errors="replace") as handle:  # a damaged byte must not stop every Stop
        for line in handle:
            if needle not in line:
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if isinstance(record, dict) and record.get("session_id") == session_id and isinstance(record.get("command"), str):
                runs.append(record["command"])
    if len(runs) > seen:
        write_json(marker, len(runs))
    return runs[seen:]


# ---------------------------------------------------------------- run receipts

WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit", "apply_patch")
WRITE_LINT_SECONDS = 8  # per subprocess; all passes share 16 s, leaving room for the 20 s hook limit
WRITE_LINT_FILES = 5    # files of one apply_patch that are linted
LINT_ROW = 240          # characters of a finding shown to the agent: scilintr echoes the code it flags
PATCH_TARGET = re.compile(r"^\*\*\* (Add File|Update File|Delete File|Move to): (.+)$", re.M)
SHELL_PATCH_TARGET = re.compile(r"^[ \t'\"]*\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)['\"]?[ \t]*$", re.M)


def shell_patch_writes_state(command, root, cwd):
    """True if a shell command runs `apply_patch` with a patch that names a path inside the gate's state folder.
    Codex runs apply_patch from a shell too (`apply_patch <<'EOF'`, `["apply_patch", patch]`, `bash -lc ...`), where
    the patch text sits inside the command. A `cd` in the command may move the patch's base, so each `cd` target
    is tried as well as the event cwd."""
    if not re.search(r"\bapply_?patch\b", command):
        return False
    state = os.path.realpath(state_path(root))
    bases = [cwd] + [os.path.join(cwd, os.path.expanduser(m.strip("'\"")))
                     for m in re.findall(r"\bcd\s+(\S+)", command)]
    for target in SHELL_PATCH_TARGET.findall(command):
        for base in bases:
            path = os.path.realpath(os.path.join(base, os.path.expanduser(target.strip())))
            if path == state or path.startswith(state + os.sep):
                return True
    return False


def lint_dir(root, session_id):
    """One state file per linted script, so parallel writes in one turn never overwrite each other:
    {"file", "rows": [finding lines], "mtime"}. The session's `.lint-shown` holds what the
    user was already told; separate `.lint-note-*` markers deduplicate gaps for the agent."""
    return state_path(root, "pending", safe_session(session_id) + ".lint")


def lint_entry_path(root, session_id, rel):
    return os.path.join(lint_dir(root, session_id), sha256(rel.encode("utf-8")).hexdigest()[:16] + ".json")


def written_scripts(event, root, config):
    """Gated code files this write touched, as repository paths (a deleted file is not one)."""
    tool_input = event.get("tool_input") or {}
    if event.get("tool_name") == "apply_patch":
        names = [name.strip() for kind, name in PATCH_TARGET.findall(tool_input.get("command", "")) if kind != "Delete File"]
    else:
        names = [tool_input.get("file_path") or tool_input.get("notebook_path") or ""]
    found = []
    for name in names:
        rel = gated_rel(root, event.get("cwd") or root, name, config) if name else None
        if rel and rel.endswith(LINT_EXT) and rel not in found and os.path.isfile(os.path.join(root, rel)):
            found.append(rel)
    return found


def lint_on_write(event, root, config):
    """After a script is written or edited, hand the agent scilintr's open findings on the touched files, once
    per change. Advisory: never blocks. The files go through one `verify.lint` call, so at most two passes per
    language. R may check cross-file rules among those files; `verify` checks the wider analysis.
    What scilintr could not check is said once per session, never shown as clean, and leaves that file's
    recorded findings as they were. Stop later tells the user what is still open."""
    if config.get("lint_on_write", True) is False:
        return None
    rels = written_scripts(event, root, config)
    if not rels:
        return None
    session = event.get("session_id")
    skipped, rels = rels[WRITE_LINT_FILES:], rels[:WRITE_LINT_FILES]
    mtimes = {rel: os.path.getmtime(os.path.join(root, rel)) for rel in rels}
    try:
        verify = load_verify()
        report = verify.Report()
        linted = verify.lint(root, rels, report, *lint_tools(root), seconds=WRITE_LINT_SECONDS,
                             deadline=time.monotonic() + 16)
        found = linted["findings"]
        findings = report.findings + [("gap", "scilintr not checked: `{}` has no readable code for a supported language.".format(rel))
                                      for rel in linted.get("notebooks", [])]
    except Exception as error:  # ANALYSIS_OK[lint-best-effort]: advisory hook; verify checks in full later
        found, findings = [], [("gap", "scilintr not checked: lint hook failed ({}).".format(type(error).__name__))]
    findings += [("gap", "scilintr not checked: `{}` exceeds the five-file write limit.".format(rel)) for rel in skipped]
    clean = lambda text: re.sub(r"[\x00-\x1f\x7f]", " ", text)[:LINT_ROW]
    gaps = [text for level, text in findings if level == "gap"]
    names_file = lambda gap, rel: "`{}`".format(rel) in gap or "`{}:".format(rel) in gap
    whole = any(not any(names_file(g, rel) for rel in rels + skipped) for g in gaps)
    unknown = set(rels) if whole else set(
        rel for rel in rels if any(names_file(g, rel) for g in gaps))
    lines = []
    for rel in rels:
        if rel in unknown:
            continue
        rows = ["{}:{}: [{}] {}".format(f[0], f[1], f[3], clean(f[4]))
                for f in sorted(found, key=lambda f: (f[0], int(f[1])))
                if re.sub(r"\[code cell \d+\]$", "", f[0]) == rel]
        rows += ["[waiver-reason] " + clean(text) for level, text in findings
                 if level == "block" and "`{}:".format(rel) in text]
        path = lint_entry_path(root, session, rel)
        previous = read_json(path, {}).get("rows", [])
        if rows:
            write_json(path, {"file": rel, "rows": rows, "mtime": mtimes[rel]})
        elif os.path.isfile(path):
            os.remove(path)
        shown = state_path(root, "pending", safe_session(session) + ".lint-shown")
        if rows != previous:
            for marker in (shown, state_path(root, "pending", safe_session(session) + ".lint-stop-blocked")):
                try:
                    os.remove(marker)
                except FileNotFoundError:
                    pass
        if rows and rows != previous:
            lines.append("{} open finding(s) in `{}`:\n{}".format(
                len(rows), rel, "\n".join("  " + r for r in rows[:8]) + ("\n  ..." if len(rows) > 8 else "")))
    notes = []
    for gap in dict.fromkeys(gaps):
        marker = state_path(root, "pending", safe_session(session) + ".lint-note-" +
                            sha256(gap.encode("utf-8")).hexdigest()[:16])
        os.makedirs(os.path.dirname(marker), exist_ok=True)
        try:
            with open(marker, "x"):
                pass
        except FileExistsError:
            continue
        notes.append(clean(gap))
    if not lines and not notes:
        return None
    text = ""
    if lines:
        text += ("mycelium-extra: scilintr reports after this write:\n{}\nFix each one, or waive it with "
                 "`ANALYSIS_OK[rule]: <what is done, why it is valid, where it is checked>` where the choice is "
                 "deliberate. {}".format("\n".join(lines), VERIFY_ON_FINDINGS))
    if notes:
        text += ("\n" if text else "mycelium-extra: ") + (
            "scilintr could not check everything just written, so this is not a clean result:\n{}\n`verify` "
            "reports it as a gap until it can be checked.".format("\n".join("  " + n for n in notes[:4])))
    return {"hookSpecificOutput": {"hookEventName": event.get("hook_event_name") or "PostToolUse",
                                   "additionalContext": text}}


def open_lint_scripts(root, session_id):
    """{script: [finding lines]} for scripts written this session whose findings are still open. A script edited
    since its lint (say by `sed` through Bash) is skipped: nothing is known."""
    folder = lint_dir(root, session_id)
    still = {}
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        entry = read_json(os.path.join(folder, name), {})
        try:
            if os.path.getmtime(os.path.join(root, entry["file"])) == entry["mtime"]:
                still[entry["file"]] = list(entry["rows"])
        except (OSError, KeyError, AttributeError, TypeError):
            continue
    return still


def open_lint_notice(root, event, config):
    """User-only Stop line for scripts written this session that still have open scilintr findings, shown once
    per change."""
    if config.get("lint_on_write", True) is False:
        return None
    still = open_lint_scripts(root, event.get("session_id"))
    marker = state_path(root, "pending", safe_session(event.get("session_id")) + ".lint-shown")
    if not still:
        if os.path.isfile(marker):
            os.remove(marker)
        return None
    counts = {rel: collections.Counter(re.search(r"\[([\w-]+)\]", r).group(1) for r in rows if "[" in r)
              for rel, rows in still.items()}
    message = ("mycelium-extra: scilintr findings are still open in script(s) written this session: {}. "
               "`verify` blocks on them unless they are fixed or waived with `ANALYSIS_OK[rule]: reason`.".format(
                   listing(("{} ({})".format(os.path.basename(rel), ", ".join(
                       "{} {}".format(r, n) if n > 1 else r for r, n in rules.most_common(3)))
                       for rel, rules in sorted(counts.items())), 5)))
    if read_json(marker, "") == message:
        return None
    write_json(marker, message)
    return message


def lint_stop_block(root, event, config):
    """With `lint_before_stop`, the reason that sends the agent back to fix or waive open findings, once per
    change. Never twice in a row: the host sets `stop_hook_active` when it is already continuing because
    of a Stop hook. Off by default; the user-only Stop line is the default backstop."""
    if config.get("lint_before_stop") is not True or config.get("lint_on_write", True) is False:
        return None
    counter = state_path(root, "pending", safe_session(event.get("session_id")) + ".lint-stop-count")
    still = open_lint_scripts(root, event.get("session_id"))
    if not still:  # a clean stop: the next findings are a new change, so the cap and the same-text marker start over
        for stale in (counter, state_path(root, "pending", safe_session(event.get("session_id")) + ".lint-stop-blocked")):
            try:
                os.remove(stale)
            except FileNotFoundError:
                pass
        return None
    if event.get("stop_hook_active"):  # the host is already continuing because of a Stop hook
        return None
    streak = read_json(counter, {})  # hosts that send no stop_hook_active: cap blocks in a row
    if isinstance(streak, dict) and streak.get("n", 0) >= 2 and time.time() - streak.get("ts", 0) < 600:
        return None
    lines = []
    for rel, rows in sorted(still.items())[:5]:
        lines.append("  {}:".format(rel))
        lines += ["    " + row for row in rows[:5]] + (["    ..."] if len(rows) > 5 else [])
    reason = ("mycelium-extra: scilintr findings are still open in script(s) you wrote this session:\n{}\n"
              "Fix each one, or waive it with `ANALYSIS_OK[rule]: <what is done, why it is valid, where it is "
              "checked>` where the choice is deliberate, then finish. {} "
              "This stop is blocked once per change (gate.json `lint_before_stop`).".format("\n".join(lines), VERIFY_ON_FINDINGS))
    marker = state_path(root, "pending", safe_session(event.get("session_id")) + ".lint-stop-blocked")
    if read_json(marker, "") == reason:
        return None
    write_json(marker, reason)
    prior = read_json(counter, {})
    recent = isinstance(prior, dict) and time.time() - prior.get("ts", 0) < 600
    write_json(counter, {"n": (prior.get("n", 0) if recent else 0) + 1, "ts": time.time()})
    return reason


def on_post(event, root, config):
    if event.get("tool_name") in WRITE_TOOLS:
        return lint_on_write(event, root, config)
    if event.get("tool_name") != "Bash":
        return None
    command = (event.get("tool_input") or {}).get("command", "")
    runs = list(analyse_command(command, root, event.get("cwd") or root, config))
    if not runs:
        return None
    taken = take_attempt(root, event)  # the approvals this launch was checked against, not today's
    attempt = taken["attempt"]
    launched = (attempt or {}).get("runs") or {}
    wrapped = set()  # an `sbatch --wrap` payload was submitted, not run here
    for run in runs:
        if run[1] == "sbatch":
            for payload in flag_values(after_word(run[4], "sbatch"), ("--wrap",)):
                wrapped.update(" ".join(tokens) for tokens in segments(payload))
    runs = [run for run in runs if run[1] == "sbatch" or run[3] not in wrapped]
    response = event.get("tool_response")
    output = response_text(response)
    status, source, extra = exit_status(event)
    compound = not single_shell_command(command, root, event.get("cwd") or root, config)
    if compound:
        extra.update(command_exit_status=status, command_exit_source=source)
        status, source, output = "unknown", None, ""
    budget = hash_budget(config)
    git = git_state(root)
    dev = dev_package_states(root, config)
    approvals, unread = False, False  # approvals: read only for a run with no launch record
    notes = ["compound shell command: per-run execution, exit status, and output attribution unknown"] if compound else []
    planned, coverage = [], []
    for explore, label, paths, segment, tokens, cwd in runs:
        entries = launched.get(segment)  # a record in the older shape is a dict: no match, covering decides
        launch = next((e for e in entries if e.get("paths") == paths), None) if isinstance(entries, list) else None
        if launch is not None:  # expired or replaced since, the launch's own approvals are credited
            records = [r for r in (read_json(state_path(root, "approvals", h + ".json"), None)
                                   for h in launch.get("plans", [])) if r]
        else:
            if approvals is False:
                approvals = active_approvals(root, config, event.get("session_id") or "")
                unread = approvals is None
                approvals = approvals or []
                if unread:
                    notes.append("approvals not read (time limit), so no plan is credited")
            records, paths = covering_any(root, label, paths, cwd, approvals)
        # the gated scripts an `sbatch --wrap` payload runs, from the job's folder
        wrapped_paths = wrapped_gated_paths(root, config, tokens, cwd, paths) if label == "sbatch" else []
        if wrapped_paths:  # a plan is credited with the job only if it also names what the job runs
            records = [r for r in records if names_all(root, r, wrapped_paths)]
        paths = paths + wrapped_paths
        # a run counts as launched only when this call's own launch record names this segment
        launch_match, note = taken["match"], taken["note"]
        if launch_match == "matched" and launch is None:
            launch_match, note = "unmatched", "no launch entry for this run in the call's launch record"
        limitations = list((launch or {}).get("limitations") or [])
        if isinstance(cwd, UnknownFolder) and "cwd unresolved: " + cwd.raw not in limitations:
            limitations.append("cwd unresolved: " + cwd.raw)
        for limitation in limitations:
            if limitation.startswith("cwd unresolved: "):
                coverage.append("{} (matched by reading it from the outer folder or the repo root)".format(limitation))
        if records and not explore and records[-1]["hash"] not in planned:
            planned.append(records[-1]["hash"])
        receipt = {
            "schema": "mycelium-extra.receipt.v1",
            "ts": time.time(),
            "session_id": event.get("session_id"),
            "cwd": repo_relative(root, root, cwd) or ".",
            "command": segment,
            "kind": label,
            "paths": paths,
            "explore": explore,
            "plans": [record["hash"] for record in records],
            "pins": pins_of(launch, records[-1]) if records else {},
            "pins_checked": (launch_match == "matched" and bool(records) and not explore
                             and not (attempt or {}).get("pins_unchecked")),
            "pins_unchecked": list((attempt or {}).get("pins_unchecked") or []),
            "launch_match": launch_match,
            "attempt_id": attempt["attempt_id"] if launch_match == "matched" else None,
            "started": attempt.get("started") if launch_match == "matched" else None,  # when the launch began
            "call_id": call_id(event),
            # the freeze this launch was checked against, not the approval file as it reads now
            "approval_instance": (None if not records else (launch.get("instance_ids") or {}).get(
                records[-1]["hash"]) if launch is not None else records[-1].get("instance_id")),
            "git": git,
            "hook_env": {key: os.environ[key] for key in HOOK_ENV if os.environ.get(key)},
            "command_env": command_env(tokens),
            "exit_status": status,
            "exit_source": source,
            "response_keys": sorted(response) if isinstance(response, dict) else type(response).__name__,
        }
        if limitations:
            receipt["limitations"] = limitations
        if dev:
            receipt["dev_packages"] = dev
        if launch_match == "matched" and attempt.get("focus_id"):  # the focus at launch, never at completion
            receipt["focus_id"], receipt["focus_folder"] = attempt["focus_id"], attempt["focus_folder"]
        for key in ("validation_check", "exact_match", "exact_step", "explore_scope", "explore_script_pins"):
            if launch and key in launch:  # what the launch recorded about the plan's blocks, or a scoped explore
                receipt[key] = launch[key]
        if launch_match != "matched":
            receipt["outputs_observation"] = "skipped: {} launch".format(launch_match)
        elif compound:
            receipt["outputs_observation"] = "skipped: compound shell command"
        elif label == "sbatch":
            receipt["outputs_observation"] = "skipped: job submission (outputs are written after the call returns)"
        elif is_background(event):
            receipt["outputs_observation"] = "skipped: background run (still running when the call returned)"
        else:
            changed, receipt["outputs_observation"] = observe_outputs(root, launch, budget)
            if changed is not None:
                receipt["outputs_after"] = changed.pop("after")  # [size, mtime_ns] of each file this run wrote
                receipt["outputs_changed"] = changed
        if launch_match != "matched" and note:
            receipt["launch_note"] = note
        if launch_match == "ambiguous":
            receipt["attempt_candidates"] = taken["candidates"]
        receipt.update(extra)
        if event.get("host"):
            receipt["host"] = event["host"]
        if unread and launch is None:
            receipt["approvals_unread"] = True
        receipt.update(launch_details(root, cwd, label, paths, tokens, output, budget))
        add_git_states(root, receipt, git is not None)
        append_line(state_path(root, "receipts.jsonl"), receipt)
        what = "{} job {}".format(label, receipt["job_id"]) if receipt.get("job_id") else label
        failed = ", failed (exit {})".format(status) if isinstance(status, int) and not isinstance(status, bool) and status else ""
        notes.append("{} ({}){}".format(what, "plan " + receipt["plans"][-1] if records
                                        else "explore run" if explore else "no approved plan", failed))
    result = {"systemMessage": "mycelium-extra: run receipt recorded: {}.".format("; ".join(notes))}
    if coverage:
        result["systemMessage"] += "\nmycelium-extra: coverage: " + "; ".join(sorted(set(coverage))) + "."
    context = []
    unseen = sorted({run[1] for run in runs if not MYCELIUM_SEES.match(run[1])})
    if unseen and os.path.isdir(os.path.join(root, ".living")):
        # Mycelium's hooks do not detect these runners (python, R, jupyter, bash/sh scripts, snakemake, sbatch
        # and nextflow are detected since 0.8.2), so they stay silent here.
        context.append(
            "mycelium-extra: Mycelium's post-action protocol did not fire for this {} run (its hooks "
            "do not detect it). Once the run has finished (check its log or job "
            "status), follow that protocol: learnings, decisions, findings, the manifest, and the "
            "analysis doc.".format(", ".join(unseen)))
    if any(run[1] == "sbatch" for run in runs) and os.path.isdir(os.path.join(root, ".living")):
        # Mycelium opens its cycle at submission, but a submitted job has produced nothing yet.
        context.append(
            "mycelium-extra: the sbatch job may not have finished. Record no result before it has (check "
            "the job status). If Mycelium opened its post-action protocol for this submission, follow it "
            "then: learnings, decisions, findings, the manifest, and the analysis doc.")
    if any(run[0] for run in runs):
        # Mycelium's post-action protocol asks for findings after any run; keep this one out of results.
        context.append(
            "mycelium-extra: that was an exploratory run, not reportable. If you record a learning or "
            "finding from it (for example under Mycelium's post-action protocol), label it "
            "`Exploratory run (not reportable)`, and do not cite its outputs as results.")
    if planned and os.path.isdir(os.path.join(root, ".living")):
        # Mycelium parses only the ledger's date cell, so the Run/Session and Result cells can carry
        # the plan and the provenance tag (D7).
        context.append(
            "mycelium-extra: if you record a finding from this run, write its Evidence Ledger "
            "Run/Session cell as {}, so `verify stale` can link the finding to its plan, and end its "
            "Result cell with `[agent-derived: <output path>]`.".format(
                " or ".join("`{}; plan {}`".format(event.get("session_id"), digest) for digest in planned)))
    if context:
        result["hookSpecificOutput"] = {"hookEventName": event.get("hook_event_name") or "PostToolUse",
                                        "additionalContext": "\n\n".join(context)}
    return result


def response_text(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return "\n".join(response_text(v) for v in value.values())
    if isinstance(value, list):
        return "\n".join(response_text(v) for v in value)
    return ""


EXIT_LINE = re.compile(r"Exit code (-?[0-9]+)\s*$")
FAILED_LINE_MAX = 200  # the receipt keeps the error's first line only, cut to this length


def exit_status(event):
    """(status, source, extra receipt fields) for a Bash hook event. A missing status is never
    read as success.

    An integer exit code in the tool response wins (source "response"); the OpenCode launcher
    maps the shell result's `metadata.exit` to `exit_code` for this. Otherwise Codex and
    OpenCode post events can name no exit status, so without a code they are "unknown". Then
    the event decides: PostToolUse runs only after a tool completes successfully, so a
    foreground run gets 0 (source "event"), but a run started with run_in_background has only
    started, and an interrupted result was cut off. PostToolUseFailure's `error` starts with
    `Exit code N` when the command ran and exited (source "error"); with no such line the
    shell did not start or Claude Code stopped it ("failed"), and is_interrupt marks an abort
    ("interrupted"). Only the error's first line is kept, never its output. Any other payload
    (no hook_event_name, an older Claude Code or another host) is "unknown"."""
    response = event.get("tool_response")
    found = exit_code_in(response)
    if found is not None:
        return found, "response", {}
    if event.get("host") in ("codex", "opencode"):
        # A post event whose response carries no code (a background task, a tool error) is a
        # gap, never an inferred success. The launcher maps OpenCode's `metadata.exit` in.
        return "unknown", None, {}
    name = event.get("hook_event_name")
    if name == "PostToolUse":
        tool_input = event.get("tool_input") or {}
        if tool_input.get("run_in_background") is True or (
                isinstance(response, dict) and response.get("backgroundTaskId")):
            return "unknown", None, {"background": True}
        if isinstance(response, dict) and response.get("interrupted") is True:
            return "interrupted", "event", {}
        return 0, "event", {}
    if name == "PostToolUseFailure":
        error = event.get("error")
        first = error.strip().split("\n", 1)[0].strip() if isinstance(error, str) else ""
        extra = {"error_line": first[:FAILED_LINE_MAX]} if first else {}
        if event.get("is_interrupt") is True:
            return "interrupted", "event", extra
        match = EXIT_LINE.match(first)
        if match and int(match.group(1)) != 0:  # a failure event is never read as success
            return int(match.group(1)), "error", extra
        return "failed", "event", extra
    return "unknown", None, {}


def is_background(event):
    """Whether the Bash call only started its command: it runs on after the tool call returns."""
    tool_input, response = event.get("tool_input"), event.get("tool_response")
    return bool((isinstance(tool_input, dict) and tool_input.get("run_in_background") is True)
                or (isinstance(response, dict) and response.get("backgroundTaskId")))


def exit_code_in(response):
    """Best effort: Claude Code's Bash result shape is not documented."""
    if isinstance(response, dict):
        for key in ("exit_code", "exitCode", "return_code", "returncode"):
            if isinstance(response.get(key), int) and not isinstance(response.get(key), bool):
                return response[key]
        for value in response.values():
            found = exit_code_in(value) if isinstance(value, dict) else None
            if found is not None:
                return found
    return None


def git(root, *args):
    import subprocess  # here, not at the top (~20 ms); outside the try, which names it
    try:
        proc = subprocess.run(("git", "-C", root) + args, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace", timeout=GIT_TIMEOUT,
                              env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout if proc.returncode == 0 else None


def git_state(root, package=False):
    """HEAD and dirty flag of the repository at `root`. A `package` must be a repository of its own (a folder
    inside another repository would report that one's state) and counts a new untracked file as dirty."""
    top = git(root, "rev-parse", "--show-toplevel") if package else None
    if package and (top is None or os.path.realpath(top.strip()) != os.path.realpath(root)):
        return None
    head = git(root, "rev-parse", "HEAD")
    if head is None:
        return None
    status = git(root, "status", "--porcelain", "--untracked-files=" + ("normal" if package else "no"))
    return {"head": head.strip(), "dirty": None if status is None else bool(status.strip())}


def dev_package_states(root, config):
    """The commit and dirty flag of each working-copy package named in gate.json's `dev_packages`."""
    # ponytail: two git calls per package at GIT_TIMEOUT each inside a 20 s hook, so only the first three
    return [dict(git_state(os.path.join(root, os.path.expanduser(path)), True) or {"head": None, "dirty": None}, path=path)
            for path in config["dev_packages"][:3]]


def add_git_states(root, receipt, in_git):
    """Mark each file record inside the repository committed, modified, untracked, or ignored."""
    records = [receipt.get("script")] + receipt.get("lockfiles", [])
    records += (receipt.get("engine") or {}).get("files", [])
    records = [r for r in records if r and r.get("in_repo") and not r.get("missing")]
    if not in_git or not records:
        return
    out = git(root, "status", "--porcelain", "--ignored", "--", *[r["path"] for r in records])
    if out is None:
        return
    states = []
    for line in out.splitlines():
        name = line[3:].strip('"').split(" -> ")[-1]
        states.append((name, {"??": "untracked", "!!": "ignored"}.get(line[:2], "modified")))
    for record in records:
        record["git"] = "committed"
        for name, state in states:
            if record["path"] == name.rstrip("/") or (name.endswith("/") and record["path"].startswith(name)):
                record["git"] = state


def file_record(root, cwd, token, budget):
    path = os.path.normpath(os.path.join(cwd, os.path.expanduser(token)))
    rel = repo_relative(root, cwd, token)
    record = {"path": rel or path, "in_repo": rel is not None}
    record.update(fingerprint(path, budget))
    return record


def flag_values(args, flags, many=False):
    values = []
    for j, token in enumerate(args):
        if token in flags and j + 1 < len(args) and not args[j + 1].startswith("-"):
            values.append(args[j + 1])
            k = j + 2
            while many and k < len(args) and not args[k].startswith("-"):
                values.append(args[k])
                k += 1
        elif "=" in token and token.split("=", 1)[0] in flags:
            values.append(token.split("=", 1)[1])
    return values


def optional_flag(args, flag):
    """A flag with an optional value: its value, True if bare, or None if absent."""
    if flag not in args:
        return None
    j = args.index(flag)
    return args[j + 1] if j + 1 < len(args) and not args[j + 1].startswith("-") else True


def after_word(tokens, word):
    for j, token in enumerate(tokens):
        if os.path.basename(token) == word:
            return tokens[j + 1:]
    return []


def command_env(tokens):
    for j, token in enumerate(tokens[:-1]):
        manager = os.path.basename(token)
        if manager in ("conda", "mamba", "micromamba", "pixi") and tokens[j + 1] == "run":
            names = flag_values(tokens[j + 2:], ("-n", "--name", "-p", "--prefix", "-e", "--environment"))
            return {"manager": manager, "env": names[0] if names else None}
    return None


def job_lines(text):
    env, sbatch = [], []
    for line in text.replace(";", "\n").splitlines():
        if line.startswith("#SBATCH") and len(sbatch) < 20:
            sbatch.append(line.strip()[:200])
        elif ENV_LINE.match(line) and len(env) < 20:
            env.append(line.strip()[:200])
    return env, sbatch


def launch_details(root, cwd, label, paths, tokens, output, budget):
    """The script, declared environment, lockfiles, and engine record of one run."""
    args = after_word(tokens, label) if label in ("sbatch", "snakemake", "nextflow") else tokens
    details, script, base, job_text = {}, None, cwd, ""
    if label == "sbatch":
        wraps = flag_values(args, ("--wrap",))
        if wraps:
            job_text = wraps[0]
            details["wrap_sha256"] = sha256(job_text.encode("utf-8")).hexdigest()
        if job_cwd(tokens, cwd) != cwd:
            details["job_cwd"] = repo_relative(root, root, job_cwd(tokens, cwd)) or job_cwd(tokens, cwd)
        else:
            takes_path = ("-o", "-e", "-i", "--output", "--error", "--input", "-D", "--chdir")
            for j, token in enumerate(args):
                if not token.startswith("-") and (j == 0 or args[j - 1] not in takes_path) \
                        and os.path.isfile(os.path.join(cwd, os.path.expanduser(token))):
                    script = token
                    break
        match = JOB_ID.search(output) or ("--parsable" in args and PARSABLE_ID.search(output)) or None
        details["job_id"] = match.group(1) if match else None
    elif label == "snakemake":
        given = flag_values(args, ("-s", "--snakefile"))
        workdir = (flag_values(args, ("-d", "--directory")) or ["."])[0]
        defaults = [p for p in ("Snakefile", "workflow/Snakefile")
                    if os.path.isfile(os.path.join(cwd, workdir, p))]
        script = given[0] if given else (os.path.join(workdir, defaults[0]) if defaults else None)
        files = [file_record(root, cwd, value, budget)
                 for value in flag_values(args, ("--configfile", "--configfiles"), many=True)]
        details["engine"] = {"configfiles": [f["path"] for f in files], "files": files,
                             "report": (flag_values(args, ("--report",)) or [None])[0],
                             "profile": (flag_values(args, ("--profile",)) or [None])[0],
                             "record": os.path.normpath(os.path.join(workdir, ".snakemake", "metadata"))}
    elif label == "nextflow":
        run_args = after_word(args, "run")
        pipeline = next((t for t in run_args if not t.startswith("-")), None)
        if pipeline and os.path.isfile(os.path.join(cwd, pipeline)):
            script = pipeline
        files = [file_record(root, cwd, value, budget)
                 for value in flag_values(args, ("-params-file", "-c", "-config"))]
        named = NF_RUN_NAME.search(output)
        details["engine"] = {"pipeline": pipeline, "files": files,
                             "revision": (flag_values(args, ("-r", "-revision")) or [None])[0],
                             "profile": (flag_values(args, ("-profile",)) or [None])[0],
                             "resume": "-resume" in args,
                             "run_name": named.group(1) if named else (flag_values(args, ("-name",)) or [None])[0],
                             "trace": optional_flag(args, "-with-trace"),
                             "report": optional_flag(args, "-with-report"),
                             "record": ".nextflow/history"}
    elif paths:
        script, base = paths[0], root
    if script:
        record = details["script"] = file_record(root, base, script, budget)
        full = os.path.join(root, record["path"]) if record["in_repo"] else record["path"]
        try:
            if os.path.isfile(full) and os.path.getsize(full) <= 1 << 20:
                with open(full, encoding="utf-8", errors="replace") as handle:
                    job_text = handle.read()
        except OSError:
            pass
    details["env_lines"], details["sbatch_lines"] = job_lines(job_text)
    folders = [root, cwd]
    if details.get("script", {}).get("in_repo"):
        folders.append(os.path.dirname(os.path.join(root, details["script"]["path"])))
    seen, lockfiles = set(), []
    for folder in folders:
        for name in LOCKFILES:
            full = os.path.realpath(os.path.join(folder, name))
            if full not in seen and os.path.isfile(full):
                seen.add(full)
                lockfiles.append(file_record(root, root, os.path.join(folder, name), budget))
    details["lockfiles"] = lockfiles
    return details


HANDLERS = {"tool": on_tool, "prompt": on_prompt, "stop": on_stop, "post": on_post}


def main(argv, text=None, root=None):
    """`text` is the event when gate_run.py has already read stdin; `root` is the gate root it found, which may
    differ from the event cwd when the call names a repository the cwd is outside."""
    if len(argv) != 2 or argv[1] not in HANDLERS:
        print("usage: gate.py stop|prompt|tool|post", file=sys.stderr)
        return 0
    from gate_run import safe_cwd
    cwd, event = safe_cwd(), None
    try:
        event = json.loads(text if text is not None else sys.stdin.buffer.read().decode("utf-8", "replace"))
        cwd = event.get("cwd") or cwd
        root = root or find_root(cwd)
        if root is None:
            return 0
        toggle = argv[1] == "prompt" and GATE_TOGGLE.match(event.get("prompt") or "")
        skip, notice = (False, None) if toggle else goal_pause(argv, event, root)
        if skip or (not toggle and os.path.isfile(state_path(root, "off.json"))):
            # `gate off` or a `/goal` pause: behave as if the repository never ran init
            emit(notice and {"systemMessage": notice, "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit", "additionalContext": notice}})
            return 0
        try:
            config = load_config(root)
        except Exception:
            if not toggle:
                raise
            config = dict(DEFAULTS, _notices=[])  # `gate on|off` must work when gate.json is broken: it uses no setting
        result = HANDLERS[argv[1]](event, root, config)
        if notice:  # the goal just ended; the gate ran again
            result = dict(result or {})
            result["systemMessage"] = "\n\n".join([notice] + (
                [result["systemMessage"]] if result.get("systemMessage") else []))
        if config["_notices"] and argv[1] in ("prompt", "stop"):  # where the user is reading: each turn, not each call
            result = dict(result or {})
            result["systemMessage"] = "\n\n".join(config["_notices"] + (
                [result["systemMessage"]] if result.get("systemMessage") else []))  # a reply may carry context only
        if argv[1] == "tool":
            log_deny(root, event, result)
        emit(result)
    except InvalidApproval as error:
        result = deny(str(error)) if argv[1] == "tool" else {"systemMessage": str(error)}
        log_deny(root, event, result)
        emit(result)
    except Exception as error:  # fail open, but tell the user the gate broke; on_error "deny" blocks
        from gate_run import error_output
        emit(error_output(argv[1], error, cwd, event, root=root))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

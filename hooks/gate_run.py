"""Hook entry point: load the gate only in a repository that turned it on.

Most repositories never run init, yet every prompt, tool call, and turn end runs this hook,
and loading gate.py is most of its cost. This reads the event, looks for
.mycelium-extra/gate.json the way gate.find_root does, and imports the gate only when the
file is there, or when the event cannot be read, so gate.py reports it as it always has.
"""

import json
import math
import os
import sys
import tempfile
import time


def safe_cwd():
    """os.getcwd(), or "/" when the process folder was deleted (it would raise on every call)."""
    try:
        return os.getcwd()
    except OSError:
        return "/"

sys.dont_write_bytecode = True  # leave no __pycache__ in the plugin folder
STATE_DIR = ".mycelium-extra"
EVENT = {}
HOOK_EVENT = {"prompt": "UserPromptSubmit", "tool": "PreToolUse", "post": "PostToolUse", "stop": "Stop"}


class Unreadable(Exception):
    """The event cannot be decoded, so the gate did not run; error_output decides what that means."""


def find_root(cwd):  # gate.find_root, copied so the gate need not load; a test checks they agree
    path = os.path.abspath(cwd or ".")
    while True:
        if os.path.isfile(os.path.join(path, STATE_DIR, "gate.json")):
            return path
        parent = os.path.dirname(path)
        if parent == path:
            return None
        path = parent


def targets(event):
    """The paths a tool call names, so its gate root can be found when the event cwd has none."""
    data = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    found = []
    for key in ("file_path", "path", "notebook_path"):
        value = data.get(key)
        if isinstance(value, str) and value:
            found.append(value)
    command = data.get("command") or data.get("cmd") or ""
    if isinstance(command, list):
        command = " ".join(str(word) for word in command)
    if isinstance(command, str):
        for word in command.replace("'", " ").replace('"', " ").split():
            if "/" in word and not word.startswith("-"):
                found.append(word)
    return found


def leading_cd_folder(event, cwd):
    """The folder a leading `cd X` / `pushd X` of a Bash command moves to, or None when it has none.

    `cd proj && python3 analysis/a.py` from the folder above the repository names no path with a
    slash, so only this move shows which repository the call runs in.
    """
    data = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    command = data.get("command") or data.get("cmd") or ""
    if isinstance(command, list):
        command = " ".join(str(word) for word in command)
    if not isinstance(command, str) or not ("cd" in command or "pushd" in command):
        return None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from shellwords import cd_target, segments
        folder = None
        for tokens in segments(command):
            if tokens[0] not in ("cd", "pushd"):
                break
            folder = cd_target(folder or cwd, tokens)
        return str(folder) if folder else None
    except Exception:  # an unreadable command, or an interpreter too old for shellwords: no move is followed
        return None


def event_root(event):
    """The gate root for this event: the event cwd's, else the root of a path the call names.

    An agent whose shell sits outside the repository but runs `/repo/analysis/a.R` is still
    checked: the gate loads from the repository the run aims at, and relative paths keep
    resolving against the event's own cwd.
    """
    cwd = event.get("cwd") or safe_cwd()
    root = find_root(cwd)
    if root is not None:
        return root
    moved = leading_cd_folder(event, cwd)
    if moved:
        root = find_root(moved)
        if root is not None:
            return root
    for target in targets(event):
        target = os.path.expanduser(target)
        path = target if os.path.isabs(target) else os.path.join(cwd, target)
        root = find_root(path if os.path.isdir(path) else os.path.dirname(path))
        if root is not None:
            return root
    return None


def identity(event, host=None):
    """Who and which call an error belongs to, as far as the event can be decoded; None for what it cannot."""
    event = event if isinstance(event, dict) else {}
    found = {"host": host or event.get("host"), "session_id": event.get("session_id") or event.get("thread_id"),
             "call_id": event.get("tool_use_id") or event.get("tool_call_id") or event.get("call_id")}
    return dict((key, value if isinstance(value, (str, int)) and not isinstance(value, bool) else None)
                for key, value in found.items())


SEEN = "gate-errors.seen.json"
SEEN_CAP = 40  # stamps kept across all sessions
REPEAT_SECONDS = 3600  # a broken gate is said again after this long, so a fix that broke again is not silent


def already_reported(root, session, name, error, outcome=""):
    """True when this session already saw this error for this event, with the same outcome (allow or deny, and
    the note), within the last hour: a broken gate says so once per event kind, not on every tool call. This
    dedupes the shown message only; the journal line is always written. Remembers a few sessions at once in
    `gate-errors.seen.json` ({"sessions": {session: {key: stamp}}}, at most SEEN_CAP stamps, oldest evicted
    first) and writes it through a temp file and os.replace. Best effort; with no session id or no state
    folder nothing is ever a repeat."""
    if not root or not isinstance(session, str) or not session:
        return False
    folder = os.path.join(root, STATE_DIR)
    path, now = os.path.join(folder, SEEN), time.time()
    key = "{}\t{}\t{}".format(name, error, outcome)
    try:
        with open(path, encoding="utf-8") as handle:
            loaded = json.load(handle).get("sessions", {})
        sessions = dict((sid, dict((k, v) for k, v in keys.items() if isinstance(v, (int, float))))
                        for sid, keys in loaded.items() if isinstance(keys, dict))
    except Exception:
        sessions = {}
    stamp = sessions.get(session, {}).get(key)
    if isinstance(stamp, (int, float)) and 0 <= now - stamp < REPEAT_SECONDS:
        return True
    sessions.setdefault(session, {})[key] = now
    entries = sorted(((v, sid, k) for sid, keys in sessions.items() for k, v in keys.items()), reverse=True)
    sessions = {}
    for stamp, sid, k in entries[:SEEN_CAP]:  # the newest stamps survive, whoever wrote them
        sessions.setdefault(sid, {})[k] = stamp
    temp = None
    try:
        handle, temp = tempfile.mkstemp(prefix=SEEN + ".", dir=folder)
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            json.dump({"sessions": sessions}, out)
        os.replace(temp, path)
    except Exception:
        if temp:
            try:
                os.remove(temp)
            except OSError:
                pass
    return False


def error_output(name, error, cwd, event=None, host=None, root=None):
    """The hook's reply when the gate itself broke. It fails open unless gate.json sets
    "on_error": "deny", which blocks every tool call the gate could not check. It reads gate.json on
    its own, so it works when gate.py cannot even be imported; an unreadable file cannot opt in. The error is
    logged with the event, decision, host, session and call id when the event could be decoded."""
    note, policy = "", "allow"
    try:
        root = root or find_root(cwd)  # the root the event named, when gate.main found one the cwd does not
        with open(os.path.join(root, STATE_DIR, "gate.json"), encoding="utf-8") as config:
            loaded = json.load(config)
            if not isinstance(loaded, dict):
                raise TypeError("gate.json must be a JSON object")
            value = loaded.get("on_error", "allow")
        if value in ("allow", "deny"):
            policy = value
        else:
            note = ' "on_error" in gate.json must be "allow" or "deny"; allowing.'
    except Exception as problem:
        what = "must be a JSON object" if isinstance(problem, TypeError) else "is unreadable"
        note = " gate.json {}, so it cannot say what to do on an error; allowing.".format(what) if root else ""
    repeat = already_reported(root, identity(event, host).get("session_id"), name, error,
                               "{}|{}|{}".format(policy, note, host or ""))
    try:  # best-effort record, always written: verify counts the journal, so a repeat must leave a line
        line = json.dumps(dict(identity(event, host), ts=int(time.time()), schema_version=1, event=name, error=str(error),
                               decision="deny" if policy == "deny" and name == "tool" else "allow")) + "\n"
        with open(os.path.join(root, STATE_DIR, "gate-errors.jsonl"), "a", encoding="utf-8") as log:
            log.write(line)
    except Exception:
        if root:
            note += " The error could not be recorded in gate-errors.jsonl."
    message = "mycelium-extra gate error ({}): {}; the gate did not run.".format(name, error)
    if repeat and not (policy == "deny" and name == "tool"):
        return {}  # told once this session; a repeat is journaled but its message is not shown again
    if name == "post":  # the tool call already ran; only its receipt is missing
        message = message.replace("the gate did not run.", "the tool call ran, but no receipt was recorded for it.")
    if policy == "deny" and name == "tool":
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": message.replace("the gate did not run.",
                "blocked because gate.json sets on_error to deny. Do not work around this block; "
                "the user can fix the gate or set on_error to allow.") + note}}
    return {"systemMessage": message + note}


def opencode_exit_code(response):
    """The exit code from an OpenCode shell tool result, or None.

    The shell tool reports the outcome `completed` even for a nonzero exit and puts the code
    in `metadata.exit`, mirrored in `output.exit`; the gate reads `exit_code`/`exitCode` keys.
    A boolean is not a code. Anything else (a background task, a tool error) is a gap.
    """
    if not isinstance(response, dict):
        return None
    for holder in (response, response.get("metadata"), response.get("output")):
        if isinstance(holder, dict):
            code = holder.get("exit")
            if isinstance(code, int) and not isinstance(code, bool):
                return code
    return None


def opencode_event(event):
    """Normalize one OpenCode V2 plugin payload into the gate's hook vocabulary.

    The plugin sends OpenCode's own tool names (`shell`, `edit`, `write`, `patch`) and inputs;
    the gate handles Bash, Edit, Write and apply_patch. A failed post event becomes
    PostToolUseFailure with the error's message and metadata, so no exit status is read from a
    path it does not describe; a shell result's `metadata.exit` becomes `exit_code`. Like the
    rest of this file, it stays parseable by Python 3.6.
    """
    data = event.get("tool_input") if isinstance(event.get("tool_input"), dict) else {}
    if event.get("tool_input") is not None and not isinstance(event.get("tool_input"), dict):
        raise Unreadable("the OpenCode tool_input is not an object, so the tool call cannot be read")
    name = event.get("tool_name", "")
    if name == "shell":
        event["tool_name"] = "Bash"
        command = data.get("command", data.get("cmd", ""))
        if isinstance(command, list):  # a list argv, quoted like the Codex path
            import shlex
            command = " ".join(shlex.quote(word) for word in command)
        event["tool_input"] = dict(data, command=command)
        if data.get("background") is True:
            event["tool_input"]["run_in_background"] = True
    elif name in ("edit", "write"):
        event["tool_name"] = "Write" if name == "write" else "Edit"
        target = data.get("filePath", data.get("path", data.get("file_path", "")))
        if not isinstance(target, str) or not target:
            raise Unreadable("the OpenCode {} call names no file path, so the write cannot be read".format(name))
        event["tool_input"] = dict(data, file_path=target)
    elif name == "patch":
        event["tool_name"] = "apply_patch"
        event["tool_input"] = dict(data, command=data.get("patchText", data.get("patch", "")))
    if event.get("hook_event_name") == "PostToolUse" and event.get("status") == "error":
        event["hook_event_name"] = "PostToolUseFailure"
        error = event.get("error")
        if isinstance(error, dict):
            metadata = error.get("metadata")
            event["tool_response"] = metadata if isinstance(metadata, dict) else {}
            event["error"] = error.get("message") if isinstance(error.get("message"), str) else ""
        elif error is not None:
            event["error"] = str(error)
    if event.get("hook_event_name") in ("PostToolUse", "PostToolUseFailure"):
        code = opencode_exit_code(event.get("tool_response"))
        if code is not None:
            response = event.get("tool_response")
            event["tool_response"] = dict(response, exit_code=code)
    event.pop("status", None)
    return event


def run(argv):
    host = None
    original = list(argv)
    if len(argv) == 4 and argv[1] == "--host" and argv[2] in ("codex", "opencode"):
        host = EVENT["host"] = argv[2]
        argv = [argv[0], argv[3]]
    text = sys.stdin.buffer.read().decode("utf-8", "replace")  # Claude Code sends UTF-8, whatever the locale
    EVENT["text"] = text
    try:
        event = json.loads(text)
        if host:
            event["host"] = host
            text = json.dumps(event)
    except Exception:
        pass  # an unreadable event: gate.py fails open and says so
    # Everything up to here stays parseable by Python 3.6, so an old interpreter is reported, not a SyntaxError.
    if sys.version_info < (3, 12):
        try:
            decoded = json.loads(text)
        except Exception:
            decoded = None
        if find_root((decoded.get("cwd") if isinstance(decoded, dict) else None) or safe_cwd()) is None and not (
                isinstance(decoded, dict) and event_root(decoded)):
            return 0
        # A hooks.json registered before 0.9.76 runs python3 directly, and a directory marketplace keeps that
        # registration until the plugin is updated: hand the event to py.sh once instead of failing open.
        if not os.environ.get("MYCELIUM_EXTRA_REEXEC"):
            import subprocess
            here = os.path.dirname(os.path.abspath(__file__))
            child = subprocess.run(["/bin/sh", os.path.join(here, "py.sh"), "--hook", os.path.join(here, "gate_run.py")]
                                   + original[1:], input=EVENT["text"].encode("utf-8"), stdout=subprocess.PIPE,
                                   env=dict(os.environ, MYCELIUM_EXTRA_REEXEC="1"))
            if child.returncode == 0:  # its reply stands, including its own report if py.sh found nothing newer
                sys.stdout.write(child.stdout.decode("utf-8", "replace"))
                return 0
        raise RuntimeError("mycelium-extra needs Python 3.12 or later, but the hook ran {} {}; install python3.12 "
                           "or later, or set MYCELIUM_EXTRA_PYTHON".format(sys.executable, sys.version.split()[0]))
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    # Host payload decoding belongs at the launcher boundary.
    try:
        decoded = json.loads(text)
        if isinstance(decoded, dict):
            monitor = decoded.get("tool_input")
            if decoded.get("tool_name") == "Monitor" and isinstance(monitor, dict) and isinstance(monitor.get("command"), str):
                decoded["tool_name"] = "Bash"  # Claude Code's Monitor runs a shell command like Bash: gate it the same way
                monitor["run_in_background"] = True  # and it only starts it, so no receipt may call it finished
            if host == "codex":
                decoded.setdefault("session_id", decoded.get("thread_id"))
                import re
                tool_name = re.split(r"__|[./]", decoded.get("tool_name", ""))[-1]
                if tool_name:
                    decoded["tool_name"] = tool_name
                if tool_name in ("exec_command", "shell_command", "shell"):
                    data = decoded.get("tool_input") or {}
                    command = data.get("cmd", data.get("command", ""))
                    if isinstance(command, list):
                        import shlex
                        command = " ".join(shlex.quote(word) for word in command)
                    decoded["tool_name"] = "Bash"
                    decoded["tool_input"] = dict(data, command=command)
            if host == "opencode":
                # The event name decides how a post event is read, and the plugin does not send
                # it; derive it from the action before normalizing.
                decoded.setdefault("hook_event_name", HOOK_EVENT.get(argv[-1]))
                decoded = opencode_event(decoded)
            text = json.dumps(decoded)
    except Unreadable:
        raise
    except (ValueError, TypeError, AttributeError):
        pass
    root = None
    try:
        decoded = json.loads(text)
        if isinstance(decoded, dict):
            root = event_root(decoded)
            if len(argv) == 2 and root is None:
                return 0
    except (ValueError, TypeError):
        pass
    if len(argv) == 2 and argv[1] not in ("prompt", "tool", "post", "stop"):
        return 0
    import gate
    return gate.main(argv, text, root)


LIMITS = {"prompt": 8, "tool": 8, "post": 17, "stop": 27}  # seconds: under hooks.json's 10, 10, 20 and 30


def limit(event_name):
    """Watchdog seconds for this hook. The test runner sets MYCELIUM_EXTRA_TEST_HOOK_SCALE (a number of at
    least 1) so a loaded test machine does not trip the limit; a real host session never sets it."""
    try:
        scale = max(1.0, float(os.environ.get("MYCELIUM_EXTRA_TEST_HOOK_SCALE", "1")))
    except ValueError:
        scale = 1.0
    return int(math.ceil(LIMITS[event_name] * scale))


class Overrun(BaseException):  # not Exception: gate.py's best-effort handlers must not swallow it
    """The hook used its time; main reports it through error_output so the host sees a reply, not a timeout."""


def arm_watchdog(event_name):
    """Raise Overrun in the main thread shortly before the host would kill the hook. A hook that the host
    kills reads as a failed hook on every call; this one answers (fails open unless on_error is deny)."""
    import signal
    if not hasattr(signal, "SIGALRM") or event_name not in LIMITS:
        return

    seconds = limit(event_name)

    def expire(signum, frame):
        raise Overrun("the {} hook ran past {} s and was stopped".format(event_name, seconds))
    signal.signal(signal.SIGALRM, expire)
    signal.alarm(seconds)


def main(argv):
    try:
        arm_watchdog(argv[-1])
        return run(argv)
    except (Exception, Overrun) as error:  # the gate would not load: still honour on_error
        try:
            event = json.loads(EVENT.get("text", ""))
            cwd = event.get("cwd")
        except Exception:
            event, cwd = None, None
        try:
            import signal
            signal.alarm(0)
        except Exception:
            pass
        print(json.dumps(error_output(argv[-1], error, cwd or safe_cwd(), event, EVENT.get("host"))))
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

"""Did a shell command succeed? One rule for the gate's receipts and the task tracker.

A zero counts only when nothing says the call failed, was cut off or only started. A missing status is never
read as success. Standard library only.
"""

import re

EXIT_LINE = re.compile(r"Exit code (-?[0-9]+)\s*$")
FAILED_LINE_MAX = 200  # the receipt keeps the error's first line only, cut to this length


def exit_status(event):
    """(status, source, extra receipt fields) for a Bash hook event.

    A non-zero integer exit code in the tool response wins (source "response"); the OpenCode launcher maps the
    shell result's `metadata.exit` to `exit_code` for this. A zero there is believed unless the event is a failure,
    was interrupted or only started a background command. Codex and OpenCode post events can name no exit status,
    so without a code they are "unknown". Then the event decides: PostToolUse runs only after a tool completes
    successfully, so a foreground run gets 0 (source "event"). PostToolUseFailure's `error` starts with
    `Exit code N` when the command ran and exited (source "error"); with no such line the shell did not start or
    Claude Code stopped it ("failed"), and is_interrupt marks an abort ("interrupted"). Only the error's first line
    is kept, never its output. Any other payload (no hook_event_name, an older Claude Code or another host) is
    "unknown"."""
    response = event.get("tool_response")
    found = exit_code_in(response)
    if found:
        return found, "response", {}
    name = event.get("hook_event_name")
    if found == 0 and name != "PostToolUseFailure":
        if interrupted(event):
            return "interrupted", "event", {}
        if is_background(event):
            return "unknown", None, {"background": True}
        return 0, "response", {}
    if found is None and event.get("host") in ("codex", "opencode"):
        # A post event whose response carries no code (a background task, a tool error) is a gap, never an
        # inferred success. The launcher maps OpenCode's `metadata.exit` in.
        return "unknown", None, {}
    if name == "PostToolUse":
        if is_background(event):
            return "unknown", None, {"background": True}
        if interrupted(event):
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


def interrupted(event):
    response = event.get("tool_response")
    return event.get("is_interrupt") is True or (isinstance(response, dict) and response.get("interrupted") is True)


def is_background(event):
    """Whether the Bash call only started its command: it runs on after the tool call returns."""
    tool_input, response = event.get("tool_input"), event.get("tool_response")
    return bool((isinstance(tool_input, dict) and tool_input.get("run_in_background") not in (None, False))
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

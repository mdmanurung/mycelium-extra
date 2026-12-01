"""Run: python3 tests/test_frozen_surface.py

docs/reference/compatibility.md declares tables of surfaces: tokens, commands, actions, names. This
test pins each table to the code that defines it. Each check takes the page text and the code text and
returns a list of problems, so a planted rename in a copy of either one fails the check.

The test states no promise. What 1.x keeps is decided on the page (UD-62, UD-65), not here.

Standard library only; runs on Python 3.12.
"""

import json
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(REPO, "docs", "reference", "compatibility.md")
STATE_PAGE = os.path.join(REPO, "docs", "reference", "state-files.md")
QUESTIONS_PAGE = os.path.join(REPO, "skills", "grill-visual", "references", "questions-schema.md")
ENV_VARS = ("MYCELIUM_EXTRA_PYTHON", "MYCELIUM_EXTRA_EXPLORE", "MYCELIUM_EXTRA_REEXEC")
PROMPT_FILES = ("hooks/gate.py", "hooks/focus.py", "hooks/whereami.py")


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as handle:
        return handle.read()


def read_path(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def section(page, tag):
    """Lines under the heading `### (<tag>) ...`, up to the next heading."""
    lines, inside = [], False
    for line in page.splitlines():
        if re.match(r"^#{1,6} ", line):
            inside = line.startswith("### (" + tag + ")")
            continue
        if inside:
            lines.append(line)
    return lines


def split_row(line):
    return [cell.strip().replace("\\|", "|") for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def rows(page, tag):
    """Table rows of one section whose first cell holds a code span (header and rule rows do not)."""
    found = []
    for line in section(page, tag):
        if line.startswith("|"):
            cells = split_row(line)
            if "`" in cells[0]:
                found.append(cells)
    return found


def spans(cell):
    return re.findall(r"`([^`]+)`", cell)


def first_cells(page, tag):
    return [spans(cells[0])[0] for cells in rows(page, tag)]


def diff(label, page_set, code_set):
    problems = []
    if page_set - code_set:
        problems.append("{}: on the page, not in the code: {}".format(label, sorted(page_set - code_set)))
    if code_set - page_set:
        problems.append("{}: in the code, not on the page: {}".format(label, sorted(code_set - page_set)))
    return problems


def check_verify_actions(page, verify_text):
    match = re.search(r'add_argument\("action",\s*choices=\[(.*?)\]', verify_text, re.DOTALL)
    if not match:
        return ["verify.py: no argparse choices for `action`"]
    choices = re.findall(r'"([^"]+)"', match.group(1))
    listed = first_cells(page, "d")
    problems = diff("verify actions", set(listed), set(choices))
    stated = re.search(r"\b(\d+) actions\b", "\n".join(section(page, "d")))
    if not stated or int(stated.group(1)) != len(choices):
        problems.append("verify actions: the page states {} and the code has {}".format(stated and stated.group(1), len(choices)))
    return problems


def check_plan_status(page, gate_text):
    match = re.search(r"PLAN_STATUS = re\.compile\(\s*r\"[^\"]*\(([A-Z_|]+)\)", gate_text)
    if not match:
        return ["gate.py: no PLAN_STATUS"]
    problems = diff("plan status words", {w for w in first_cells(page, "b") if re.fullmatch(r"[A-Z_]+", w)},
                    set(match.group(1).split("|")))
    if "Plan status:" not in first_cells(page, "b"):
        problems.append("plan status: the page has no `Plan status:` row")
    if not re.search(r"plan status\[", gate_text, re.IGNORECASE):
        problems.append("gate.py: PLAN_STATUS does not read a `plan status` line")
    return problems


def check_verify_status_literal(page, verify_text, gate_text):
    problems = []
    if 'print("Verify status: " + result["status"])' not in verify_text and '"Verify status: " + result["status"]' not in verify_text:
        problems.append('verify.py does not print "Verify status: "')
    if 'b"Verify status"' not in gate_text:
        problems.append('gate.py does not look for b"Verify status"')
    if "Verify status:" not in first_cells(page, "c"):
        problems.append("the page has no `Verify status:` row")
    return problems


def check_verdict_words(page, verify_text):
    words = [w for w in first_cells(page, "c") if re.fullmatch(r"[A-Z_]+", w)]
    problems = ["verdict word not in verify.py: " + w for w in words if '"' + w + '"' not in verify_text]
    if not words:
        problems.append("the page lists no verdict words")
    return problems


def check_skills(page, folders):
    return diff("skills", set(first_cells(page, "g")), set(folders))


def check_hook_events(page, hooks_text, codex_text):
    actual = set()
    for source, text in (("hooks/hooks.json", hooks_text), ("hooks/codex.json", codex_text)):
        for event, groups in json.loads(text)["hooks"].items():
            for group in groups:
                actual.add((source, event, group.get("matcher", "(none)")))
    listed = {(spans(c[0])[0], spans(c[1])[0], spans(c[2])[0] if spans(c[2]) else c[2]) for c in rows(page, "h")}
    return diff("hook events", listed, actual)


def check_env_vars(page, hooks_text):
    listed = first_cells(page, "f")
    problems = diff("environment variables", set(listed), set(ENV_VARS))
    problems += ["not found under hooks/: " + v for v in listed if v not in hooks_text]
    return problems


def check_typed_commands(page, pattern_text):
    problems = []
    listed = rows(page, "a")
    if not listed:
        problems.append("the page lists no typed commands")
    for cells in listed:
        word = spans(cells[0])[0].split()[0]
        if not re.search(r"re\.compile\(.*(?<![\w-])" + re.escape(word) + r"(?![\w-])", pattern_text):
            problems.append("no prompt pattern for the typed command `{}`".format(word))
    return problems


def check_next_action(page, resume_text):
    problems = []
    if "## Next action" not in first_cells(page, "k"):
        problems.append("the page has no `## Next action` row")
    if '"## Next action" not in text' not in resume_text:
        problems.append("hooks/resume_run.py does not look for `## Next action`")
    return problems


def check_required_keys(schema_text, deck_text):
    problems, required = [], []
    for line in schema_text.splitlines():
        cells = split_row(line) if line.startswith("|") else []
        if len(cells) >= 2 and cells[0].startswith("`") and cells[1] == "yes":
            required.extend(spans(cells[0]))
    if not required:
        return ["the questions-schema page marks no key as required"]
    for key in sorted(set(required)):
        if not re.search(r"""["']""" + re.escape(key) + r"""["']""", deck_text):
            problems.append("build_deck.py never reads the required key `{}`".format(key))
    return problems


def check_opencode(page, index_text):
    match = re.search(r"const TOOLS = new Set\(\[(.*?)\]\)", index_text)
    if not match:
        return ["opencode/index.js: no TOOLS"]
    tools = set(re.findall(r'"([^"]+)"', match.group(1)))
    listed = rows(page, "i")
    problems = diff("OpenCode tools", {spans(c[0])[0] for c in listed if c[1] == "tool"}, tools)
    code_events = set(re.findall(r'event\.type !== "(session\.[\w.]+)"', index_text))
    for alts in re.findall(r"\^session\\\.execution\\\.\(([^)]*)\)", index_text):
        code_events |= {"session.execution." + alt for alt in alts.split("|")}
    for cells in listed:
        name = spans(cells[0])[0]
        if cells[1] not in ("tool", "event") and name not in index_text:
            problems.append("OpenCode {} `{}` is not in index.js".format(cells[1], name))
    page_events = {spans(c[0])[0] for c in listed if c[1] == "event"}
    problems += diff("OpenCode events", page_events, code_events)
    return problems


def check_entry_args(page, scripts):
    problems = []
    listed = {spans(c[0])[0]: spans(c[1]) for c in rows(page, "e")}
    problems += diff("entry scripts", set(listed), set(scripts))
    for script, args in listed.items():
        for arg in args:
            if script in scripts and not re.search(r"""["']""" + re.escape(arg) + r"""["']""", scripts[script]):
                problems.append("{}: argument `{}` not found".format(script, arg))
    return problems


def check_quoted_sentence(page, state_text):
    sentence = "a file marked Yes stays readable by every 1.x release"
    problems = []
    if sentence not in state_text:
        problems.append("state-files.md lacks the sentence: " + sentence)
    if sentence not in page:
        problems.append("compatibility.md does not quote the state-files.md sentence")
    return problems


def code_text(folder):
    parts = []
    for base, dirs, files in os.walk(os.path.join(REPO, folder)):
        dirs[:] = [d for d in dirs if d != "tests"]
        for name in sorted(files):
            try:
                with open(os.path.join(base, name), encoding="utf-8") as handle:
                    parts.append(handle.read())
            except (OSError, UnicodeDecodeError):
                continue
    return "\n".join(parts)


def planted(text, old, new):
    assert old in text, "planted string not found: " + old
    return text.replace(old, new, 1)


class FrozenSurfaceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PAGE, encoding="utf-8") as handle:
            cls.page = handle.read()
        cls.gate = read("hooks/gate.py")
        cls.verify = read("skills/verify/scripts/verify.py")
        cls.resume = read("hooks/resume_run.py")
        cls.index = read("opencode/index.js")
        cls.deck = read("skills/grill-visual/scripts/build_deck.py")
        cls.schema = read_path(QUESTIONS_PAGE)
        cls.state = read_path(STATE_PAGE)
        cls.hooks_json = read("hooks/hooks.json")
        cls.codex_json = read("hooks/codex.json")
        cls.folders = sorted(n for n in os.listdir(os.path.join(REPO, "skills")) if os.path.isdir(os.path.join(REPO, "skills", n)))
        cls.patterns = "\n".join(line for f in PROMPT_FILES for line in read(f).splitlines() if "re.compile" in line)
        cls.scripts = {f: read(f) for f in ("hooks/gate_run.py", "hooks/loop_guard.py", "hooks/resume_run.py")}

    # verify actions
    def test_verify_actions_control(self):
        self.assertEqual(check_verify_actions(self.page, self.verify), [])

    def test_verify_actions_red(self):
        self.assertTrue(check_verify_actions(planted(self.page, "| `multiplicity` |", "| `multiplicities` |"), self.verify))

    # plan status
    def test_plan_status_control(self):
        self.assertEqual(check_plan_status(self.page, self.gate), [])

    def test_plan_status_red(self):
        self.assertTrue(check_plan_status(planted(self.page, "| `READY_WITH_ASSUMPTIONS` |", "| `READY_WITH_ASSUMPTION` |"), self.gate))

    # verify status literal
    def test_verify_status_literal_control(self):
        self.assertEqual(check_verify_status_literal(self.page, self.verify, self.gate), [])

    def test_verify_status_literal_red(self):
        self.assertTrue(check_verify_status_literal(self.page, self.verify.replace('"Verify status: " + result', '"Verify result: " + result'), self.gate))
        self.assertTrue(check_verify_status_literal(self.page, self.verify, planted(self.gate, 'b"Verify status"', 'b"Verify result"')))

    # verdict words
    def test_verdict_words_control(self):
        self.assertEqual(check_verdict_words(self.page, self.verify), [])

    def test_verdict_words_red(self):
        self.assertTrue(check_verdict_words(planted(self.page, "| `CONFORMS_WITH_GAPS` |", "| `CONFORMS_WITH_GAP` |"), self.verify))

    # skills
    def test_skills_control(self):
        self.assertEqual(check_skills(self.page, self.folders), [])

    def test_skills_red(self):
        self.assertTrue(check_skills(planted(self.page, "| `where` |", "| `wherever` |"), self.folders))

    # hook events and matchers
    def test_hook_events_control(self):
        self.assertEqual(check_hook_events(self.page, self.hooks_json, self.codex_json), [])

    def test_hook_events_red(self):
        planted_page = planted(self.page, "`PostToolUseFailure`", "`PostToolFailure`")
        self.assertTrue(check_hook_events(planted_page, self.hooks_json, self.codex_json))
        self.assertTrue(check_hook_events(self.page, planted(self.hooks_json, "Bash|Monitor|Write", "Bash|Write"), self.codex_json))

    # environment variables
    def test_env_vars_control(self):
        self.assertEqual(check_env_vars(self.page, code_text("hooks")), [])

    def test_env_vars_red(self):
        self.assertTrue(check_env_vars(planted(self.page, "| `MYCELIUM_EXTRA_REEXEC` |", "| `MYCELIUM_EXTRA_RE_EXEC` |"), code_text("hooks")))

    # typed commands
    def test_typed_commands_control(self):
        self.assertEqual(check_typed_commands(self.page, self.patterns), [])

    def test_typed_commands_red(self):
        self.assertTrue(check_typed_commands(planted(self.page, "| `hints on`, `hints off` |", "| `tips on`, `tips off` |"), self.patterns))

    # next action
    def test_next_action_control(self):
        self.assertEqual(check_next_action(self.page, self.resume), [])

    def test_next_action_red(self):
        self.assertTrue(check_next_action(planted(self.page, "| `## Next action` |", "| `## Next step` |"), self.resume))
        self.assertTrue(check_next_action(self.page, self.resume.replace("## Next action", "## Next step")))

    # required keys of the questions file
    def test_required_keys_control(self):
        self.assertEqual(check_required_keys(self.schema, self.deck), [])

    def test_required_keys_checks_every_span_of_a_cell(self):
        schema = "| `name`, `gist`, `full` | yes | x |\n"
        self.assertEqual(check_required_keys(schema, '"name" "gist" "full"'), [])
        self.assertTrue(check_required_keys(schema, '"name" "full"'))
        self.assertTrue(check_required_keys(schema, '"name" "gist"'))

    def test_required_keys_red(self):
        self.assertTrue(check_required_keys(self.schema, self.deck.replace('"unknowns"', '"unknown"').replace("'unknowns'", "'unknown'")))

    def test_page_links_the_questions_file(self):
        self.assertIn("skills/grill-visual/references/questions-schema.md", self.page)

    # OpenCode
    def test_opencode_control(self):
        self.assertEqual(check_opencode(self.page, self.index), [])

    def test_opencode_red(self):
        self.assertTrue(check_opencode(self.page, planted(self.index, '"shell", "edit"', '"shell", "bash", "edit"')))
        self.assertTrue(check_opencode(planted(self.page, "| `patch` | tool |", "| `diff` | tool |"), self.index))

    def test_opencode_events_red(self):
        row = "| `session.execution.failed` | event |\n"
        self.assertIn(row, self.page)
        self.assertTrue(check_opencode(planted(self.page, row, ""), self.index))
        self.assertTrue(check_opencode(planted(self.page, "| `session.idle` | event |\n", ""), self.index))
        self.assertTrue(check_opencode(self.page, planted(self.index, "(succeeded|failed|interrupted)", "(succeeded|failed)")))

    # entry arguments
    def test_entry_args_control(self):
        self.assertEqual(check_entry_args(self.page, self.scripts), [])

    def test_entry_args_red(self):
        self.assertTrue(check_entry_args(planted(self.page, "`cancel`", "`cancelx`"), self.scripts))

    # the quoted state-files sentence
    def test_quoted_sentence_control(self):
        self.assertEqual(check_quoted_sentence(self.page, self.state), [])

    def test_quoted_sentence_red(self):
        self.assertTrue(check_quoted_sentence(planted(self.page, "stays readable by every 1.x release", "stays readable by every release"), self.state))


if __name__ == "__main__":
    unittest.main()

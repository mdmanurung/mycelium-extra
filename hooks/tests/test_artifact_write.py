"""Run: python3 hooks/tests/test_artifact_write.py

RB-12 (R7-02): the `analysis-report artifact` page write must work in a gated repo, and the state
folder must stay denied. The page path is read from the skill, so the skill and the gate cannot drift.
"""

import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

import test_gate  # noqa: E402

REPO = os.path.dirname(os.path.dirname(HERE))
SKILL = os.path.join(REPO, "skills", "analysis-report", "SKILL.md")
GRILL_VISUAL = os.path.join(REPO, "skills", "grill-visual", "SKILL.md")


def skill_page_path():
    with open(SKILL, encoding="utf-8") as handle:
        match = re.search(r"Write the page in one pass\*\* to `([^`]+)`", handle.read())
    return match.group(1).replace("<name>", "demo")


def grill_visual_paths():
    """The questions file and the page that grill-visual's steps tell the agent to write."""
    with open(GRILL_VISUAL, encoding="utf-8") as handle:
        text = handle.read()
    found = re.findall(r"`(\.mycelium-extra-artifacts/grill-<slug>\.(?:json|html))`", text)
    return sorted({path.replace("<slug>", "demo") for path in found})


class ArtifactWriteTest(unittest.TestCase):
    # the gate fixture's helpers only: subclassing GateTest would rerun its whole suite
    entry = test_gate.GATE
    setUp, tearDown, config, hook, bash, denied = (
        test_gate.GateTest.setUp, test_gate.GateTest.tearDown, test_gate.GateTest.config,
        test_gate.GateTest.hook, test_gate.GateTest.bash, test_gate.GateTest.denied)

    def write(self, rel, tool="Write"):
        path = os.path.join(self.root, rel)
        return self.hook("tool", {"tool_name": tool, "tool_input": {"file_path": path, "content": "<main></main>"}})

    def test_the_documented_page_path_is_not_gate_state(self):
        page = skill_page_path()
        self.assertFalse(page.startswith(".mycelium-extra/"), page)
        for tool in ("Write", "Edit", "MultiEdit"):
            self.assertFalse(self.denied(self.write(page, tool)), (tool, page))
        for command in ["cat > {0} <<'EOF'\n<main></main>\nEOF".format(page), "echo '<main></main>' > " + page,
                        "cp /tmp/page.html " + page]:
            self.assertFalse(self.denied(self.bash(command)), command)

    def test_grill_visual_files_are_not_gate_state(self):
        paths = grill_visual_paths()
        self.assertEqual([p.rsplit(".", 1)[1] for p in paths], ["html", "json"], paths)
        for page in paths:
            for tool in ("Write", "Edit", "MultiEdit"):
                self.assertFalse(self.denied(self.write(page, tool)), (tool, page))
            for command in ["cat > {0} <<'EOF'\n{{}}\nEOF".format(page), "echo '{{}}' > " + page]:
                self.assertFalse(self.denied(self.bash(command)), command)

    def test_state_folder_writes_stay_denied(self):
        for rel in (".mycelium-extra/artifacts/demo.html", ".mycelium-extra/approvals/x.json"):
            self.assertTrue(self.denied(self.write(rel)), rel)
            self.assertTrue(self.denied(self.bash("cat > {} <<'EOF'\nx\nEOF".format(rel))), rel)

    def test_inline_code_writing_the_page_folder_is_not_gate_state(self):
        # the state folder name counts only as a whole word: `.mycelium-extra-artifacts/` is another folder
        for page in grill_visual_paths() + [skill_page_path()]:
            for command in ["python3 -c \"open('{0}', 'w').write('{{}}')\"".format(page),
                            "Rscript -e \"writeLines('x', '{0}')\"".format(page),
                            "perl -e 'open(F, \">{0}\")'".format(page)]:
                self.assertFalse(self.denied(self.bash(command)), command)
        for command in ["python3 -c \"open('.mycelium-extra/x.json', 'w')\"",
                        "python3 -c \"open('.mycelium-extra', 'w')\"",
                        "python3 -c \"open('.mycelium-extra-artifacts/../.mycelium-extra/x.json', 'w')\"",
                        "Rscript -e \"writeLines('x', '.mycelium-extra/x')\"",
                        "perl -e 'unlink \".mycelium-extra/gate.json\"'"]:
            self.assertTrue(self.denied(self.bash(command)), command)

    def test_init_ignores_the_page_folder(self):
        repo = self.root
        subprocess.run(["git", "init", "-q", repo], check=True)
        init = os.path.join(REPO, "skills", "init", "scripts", "gate_init.py")
        os.remove(os.path.join(repo, ".mycelium-extra", "gate.json"))
        subprocess.run([sys.executable, init, "--root=" + repo], check=True, capture_output=True)
        for page in [skill_page_path(), *grill_visual_paths()]:
            result = subprocess.run(["git", "-C", repo, "check-ignore", "-q", page])
            self.assertEqual(result.returncode, 0, page)


if __name__ == "__main__":
    unittest.main()

"""Behaviour test for the cold-reader staging step, offline.

Run: python3 skills/handoff/tests/test_stage.py
"""

import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
STAGE = os.path.join(os.path.dirname(HERE), "scripts", "stage_cold_reader.py")
PENDING = os.path.join(".mycelium" + "-extra", "pending", "s1.json")

HANDOFF = """# Handoff
## Next action
Open `code/01_fit.R:12` and rerun.

## Pending plan
- `ab12cd34` not approved; stored word for word in `%s`.

## State
- Results: padj of SIGLEC1 is below 0.05 — outputs/figs/volcano.png
- Results: donors separate on PC1 — `outputs/figs/mds_planted_missing.png`
- Results: sample counts — table fallback: a count list
- Results: batch effect is small — unsupported

## Read first
- `code/01_fit.R:12` — the model
- `docs/gone.md:3` — planted missing pointer
""" % PENDING


class Stage(unittest.TestCase):
    def test_results_figures_staged_and_missing_listed(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = os.path.join(tmp, "project")
            for rel in ("code/01_fit.R", "outputs/figs/volcano.png", PENDING):
                os.makedirs(os.path.dirname(os.path.join(project, rel)), exist_ok=True)
                with open(os.path.join(project, rel), "w") as handle:
                    handle.write("x\n")
            doc = os.path.join(project, "HANDOFF.md")
            with open(doc, "w", encoding="utf-8") as handle:
                handle.write(HANDOFF)
            stage = os.path.join(tmp, "stage")
            out = subprocess.run([sys.executable, STAGE, doc, stage, "--root", project],
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(os.path.isfile(os.path.join(stage, "HANDOFF.md")))
            self.assertTrue(os.path.isfile(os.path.join(stage, "outputs/figs/volcano.png")))
            self.assertTrue(os.path.isfile(os.path.join(stage, "code/01_fit.R")))
            with open(os.path.join(stage, "MISSING.txt"), encoding="utf-8") as handle:
                missing = [m for m in handle.read().split("\n") if m]
            self.assertEqual(sorted(missing),
                             ["docs/gone.md", "outputs/figs/mds_planted_missing.png"])

    def test_no_missing_file_when_nothing_is_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc = os.path.join(tmp, "HANDOFF.md")
            with open(doc, "w", encoding="utf-8") as handle:
                handle.write("## State\n- Results: x — unsupported\n")
            stage = os.path.join(tmp, "stage")
            subprocess.run([sys.executable, STAGE, doc, stage, "--root", tmp],
                           capture_output=True, text=True, check=True)
            self.assertFalse(os.path.exists(os.path.join(stage, "MISSING.txt")))


if __name__ == "__main__":
    unittest.main()

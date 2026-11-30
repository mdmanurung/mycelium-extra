"""Every skill folder has a row in docs/reference/index.md that links an existing page."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "docs" / "reference" / "index.md"


def missing_rows(text):
    """Return skill names with no row linking their page, or whose linked file is absent.

    A skill with no reference page (plot-first) links its SKILL.md instead.
    """
    problems = []
    for folder in sorted(p.name for p in (ROOT / "skills").iterdir() if p.is_dir()):
        page = INDEX.parent / "skills" / f"{folder}.md"
        if not page.is_file():
            page = ROOT / "skills" / folder / "SKILL.md"
            link = f"](../../skills/{folder}/SKILL.md)"
        else:
            link = f"](skills/{folder}.md)"
        rows = [ln for ln in text.splitlines() if ln.startswith("|") and link in ln]
        if not rows:
            problems.append(f"{folder}: no row")
        elif not page.is_file():
            problems.append(f"{folder}: page missing")
    return problems


class ReferenceIndexTest(unittest.TestCase):
    def test_every_skill_has_row_and_page(self):
        self.assertEqual(missing_rows(INDEX.read_text()), [])

    def test_removed_row_is_caught(self):
        lines = INDEX.read_text().splitlines()
        kept = [ln for ln in lines if "](skills/handoff-resume.md)" not in ln]
        self.assertEqual(len(kept), len(lines) - 1)
        self.assertEqual(missing_rows("\n".join(kept)), ["handoff-resume: no row"])


if __name__ == "__main__":
    unittest.main()

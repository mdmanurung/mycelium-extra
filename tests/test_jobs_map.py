"""The jobs page maps every skill to a job, and the entry pages carry sentence U.

    python3.12 tests/test_jobs_map.py
"""

import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS = os.path.join("docs", "concepts", "jobs.md")
SENTENCE_U = "Whether researchers decide better or faster with it was not tested."


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as handle:
        return handle.read()


def skill_table_names(page):
    """Skill names from the rows of the table under the '## Skills' heading, in order."""
    section = re.search(r"^## Skills\b.*?(?=^## |\Z)", page, re.M | re.S)
    if section is None:
        return []
    return re.findall(r"^\| `([a-z0-9-]+)` \|", section.group(0), re.M)


def find_map_problems(page, skills):
    """Return (skills with no row, skills with several rows, row names that are no skill)."""
    names = skill_table_names(page)
    missing = sorted(s for s in skills if names.count(s) == 0)
    repeated = sorted(s for s in set(names) if names.count(s) > 1)
    unknown = sorted(n for n in set(names) if n not in skills)
    return missing, repeated, unknown


class JobsMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.skills = sorted(
            d for d in os.listdir(os.path.join(REPO, "skills"))
            if os.path.isdir(os.path.join(REPO, "skills", d))
        )

    def test_every_skill_has_exactly_one_row(self):
        self.assertEqual(find_map_problems(read(JOBS), self.skills), ([], [], []))

    def test_red_case_a_removed_row_is_found(self):
        page = read(JOBS)
        lines = page.splitlines(keepends=True)
        cut = next(i for i, line in enumerate(lines) if line.startswith("| `grill` |"))
        copy = "".join(lines[:cut] + lines[cut + 1:])
        self.assertEqual(find_map_problems(copy, self.skills)[0], ["grill"])

    def test_red_case_a_made_up_row_is_found(self):
        page = re.sub(r"(^\| `grill` \|.*\n)", r"\1| `no-such-skill` | Decide | x |\n", read(JOBS), count=1, flags=re.M)
        self.assertEqual(find_map_problems(page, self.skills)[2], ["no-such-skill"])

    def test_sentence_u_in_entry_pages(self):
        for rel in ("README.md", "index.md", JOBS, os.path.join("docs", "start", "what-it-is.md"),
                    os.path.join("docs", "walkthrough.md")):
            with self.subTest(page=rel):
                self.assertIn(SENTENCE_U, " ".join(read(rel).split()))

    def test_jobs_page_wording(self):
        page = read(JOBS)
        self.assertIn("| `approve <number>` | Decide |", page)
        self.assertIn("An unchecked item is shown as a gap.", page)
        self.assertNotIn("never shown as a pass", page)
        self.assertNotIn("| Control |", page)


if __name__ == "__main__":
    unittest.main()

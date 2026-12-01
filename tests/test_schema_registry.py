"""Run: python3 tests/test_schema_registry.py

docs/reference/schemas.md lists every `mycelium-extra.<name>.v<N>` schema name the code uses. This
test keeps the list and the code in step, in both directions.

What counts as code: every file under hooks/, skills/ and opencode/, except any folder named
`tests`. Test files and test fixtures hold names too, but they follow the code and do not set it.
(Today the names found with and without the tests folders are the same 25.)

The page records what the code writes today. It chooses no marker form and no freeze.

Standard library only; runs on Python 3.9.
"""

import os
import re
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(REPO, "docs", "reference", "schemas.md")
CODE_FOLDERS = ("hooks", "skills", "opencode")
SKIP_FOLDERS = ("tests",)
NAME = re.compile(r"mycelium-extra\.[a-z0-9_-]+\.v[0-9]+")
ROW = re.compile(r"^\|\s*`(" + NAME.pattern + r")`\s*\|")
FILE_IN_CELL = re.compile(r"`([A-Za-z0-9_./-]+\.(?:py|R|js|json|md|sh))`")


def names_in_code(source_root, folders=CODE_FOLDERS):
    """{name: [relative path, ...]} for each schema name found in the code under `source_root`."""
    found = {}
    for folder in folders:
        top = os.path.join(source_root, folder)
        for base, dirs, files in os.walk(top):
            dirs[:] = [d for d in dirs if d not in SKIP_FOLDERS]
            for name in files:
                path = os.path.join(base, name)
                try:
                    with open(path, encoding="utf-8") as handle:
                        text = handle.read()
                except (OSError, UnicodeDecodeError):
                    continue
                for match in NAME.findall(text):
                    found.setdefault(match, set()).add(os.path.relpath(path, source_root))
    return {key: sorted(paths) for key, paths in found.items()}


def table_rows(page_text):
    """{name: [cell, ...]} for each table row whose first cell is one schema name."""
    rows = {}
    for line in page_text.splitlines():
        match = ROW.match(line)
        if match:
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            rows[match.group(1)] = cells
    return rows


def missing_from_table(source_root, page_text):
    """Names in the code that have no row."""
    return sorted(set(names_in_code(source_root)) - set(table_rows(page_text)))


def missing_from_code(source_root, page_text):
    """Rows whose name the code does not use."""
    return sorted(set(table_rows(page_text)) - set(names_in_code(source_root)))


def written_by_files(page_text):
    """{name: [file path in the 'Written by' cell, ...]}."""
    return {name: FILE_IN_CELL.findall(cells[1]) for name, cells in table_rows(page_text).items()}


def read_page():
    with open(PAGE, encoding="utf-8") as handle:
        return handle.read()


class RegistryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = read_page()

    def test_every_name_in_the_code_has_a_row(self):
        self.assertEqual(missing_from_table(REPO, self.page), [])

    def test_every_row_names_a_schema_the_code_uses(self):
        self.assertEqual(missing_from_code(REPO, self.page), [])

    def test_planted_name_fails_and_is_named(self):
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(os.path.join(folder, "hooks"))
            with open(os.path.join(folder, "hooks", "a.py"), "w", encoding="utf-8") as handle:
                handle.write('S = "mycelium-extra.planted-thing.v1"\nT = "mycelium-extra.receipt.v1"\n')
            self.assertEqual(missing_from_table(folder, self.page), ["mycelium-extra.planted-thing.v1"])

    def test_planted_name_in_a_tests_folder_is_ignored(self):
        with tempfile.TemporaryDirectory() as folder:
            os.makedirs(os.path.join(folder, "hooks", "tests"))
            with open(os.path.join(folder, "hooks", "tests", "a.py"), "w", encoding="utf-8") as handle:
                handle.write('S = "mycelium-extra.planted-thing.v1"\n')
            self.assertEqual(missing_from_table(folder, self.page), [])

    def test_removed_row_fails_and_is_named(self):
        kept = [line for line in self.page.splitlines() if not line.startswith("| `mycelium-extra.receipt.v1`")]
        self.assertEqual(len(kept), len(self.page.splitlines()) - 1)
        self.assertEqual(missing_from_table(REPO, "\n".join(kept)), ["mycelium-extra.receipt.v1"])

    def test_written_by_files_exist(self):
        for name, paths in sorted(written_by_files(self.page).items()):
            for rel in paths:
                self.assertTrue(os.path.isfile(os.path.join(REPO, rel)), "{}: written-by file {} is missing".format(name, rel))

    def test_each_row_has_a_writer_cell_and_five_columns(self):
        for name, cells in sorted(table_rows(self.page).items()):
            self.assertEqual(len(cells), 5, name + " does not have five columns")
            self.assertTrue(cells[1].startswith("none found") or written_by_files(self.page)[name],
                            name + ": the 'Written by' cell names no file and does not say `none found`")

    def test_page_states_it_chooses_no_marker_form_and_no_freeze(self):
        text = self.page
        self.assertRegex(text, r"does not choose a marker form")
        self.assertRegex(text, r"no freeze")
        for banned in ("Proposed", "Frozen"):
            self.assertNotIn(banned, text, "the page must not carry a '{}' column or label".format(banned))


if __name__ == "__main__":
    unittest.main()

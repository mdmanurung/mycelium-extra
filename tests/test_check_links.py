"""Run: python3 tests/test_check_links.py

check_links.py gates every Markdown file in CI. These cases plant one broken link each and check
that it returns 1 and says why, so a checker that went quiet would fail here.
"""

import contextlib
import importlib.util
import io
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location("check_links", os.path.join(HERE, "check_links.py"))
check_links = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_links)


def run(files):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        status = check_links.main(files)
    return status, out.getvalue()


class CheckLinksTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = self._tmp.name
        with open(os.path.join(self.root, "target.md"), "w", encoding="utf-8") as handle:
            handle.write("# Target\n\n## Real section\n")

    def page(self, body):
        path = os.path.join(self.root, "page.md")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(body)
        return path

    def test_a_valid_link_with_a_valid_anchor_passes(self):
        status, out = run([self.page("See [it](target.md#real-section).\n")])
        self.assertEqual(status, 0, out)
        self.assertIn("broken: 0", out)

    def test_a_link_to_a_missing_file_fails(self):
        status, out = run([self.page("See [it](nowhere.md).\n")])
        self.assertEqual(status, 1)
        self.assertIn("missing file", out)

    def test_a_missing_anchor_fails(self):
        status, out = run([self.page("See [it](target.md#no-such-section).\n")])
        self.assertEqual(status, 1)
        self.assertIn("missing anchor", out)


if __name__ == "__main__":
    unittest.main()

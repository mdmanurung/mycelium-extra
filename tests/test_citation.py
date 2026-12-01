"""Run: python3 tests/test_citation.py

CITATION.cff carries the manifest version, one human author and the approved abstract.
There is no YAML library, so the file is read by line patterns. TODO marks an open
input and may sit only in a YAML comment.
"""

import json
import os
import re
import shutil
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFESTS = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".claude-plugin/marketplace.json",
             "opencode/package.json")
AI_NAME = re.compile(r"(?i)claude|anthropic|codex|openai|gpt|fable")


def read(rel, root=REPO):
    with open(os.path.join(root, rel), encoding="utf-8") as handle:
        return handle.read()


def manifest_version(rel, root=REPO):
    data = json.loads(read(rel, root))
    return data["metadata"]["version"] if rel.endswith("marketplace.json") else data["version"]


def problems(root):
    """Return what is wrong with CITATION.cff under `root`; an empty list means it is fine."""
    text = read("CITATION.cff", root)
    lines = text.splitlines()
    found = []
    version = re.search(r"^version:\s*\"?([^\s\"#]+)", text, re.M)
    manifests = {manifest_version(rel, root) for rel in MANIFESTS}
    if not version or {version.group(1)} != manifests:
        found.append("version %r differs from the manifests %r" % (version and version.group(1), sorted(manifests)))
    starts = [i for i, line in enumerate(lines) if re.match(r"^authors:", line)]
    authors = []
    if starts:
        for line in lines[starts[0] + 1:]:
            if line and not line.startswith((" ", "-", "#")):
                break
            authors.append(line)
    names = [line for line in authors if re.search(r"(family-names|given-names|name):", line)]
    count = sum(1 for line in authors if re.match(r"^\s*-\s", line))
    if count != 1:
        found.append("expected one author, found %d" % count)
    for line in names:
        if AI_NAME.search(line.split("#")[0]):
            found.append("an author name matches an AI tool: %s" % line.strip())
    if "was not tested" not in text:
        found.append("the abstract lacks 'was not tested'")
    for line in lines:
        if "TODO" in line and "TODO" not in (line.partition("#")[2] if "#" in line else ""):
            found.append("TODO outside a comment: %s" % line.strip())
    for tag in ("TODO-NAME-FORM", "TODO-ORCID", "TODO-DOI"):
        if "# " + tag not in text:
            found.append("missing comment " + tag)
    return found


def make_copy():
    root = tempfile.mkdtemp()
    for rel in MANIFESTS + ("CITATION.cff",):
        os.makedirs(os.path.dirname(os.path.join(root, rel)) or root, exist_ok=True)
        shutil.copy(os.path.join(REPO, rel), os.path.join(root, rel))
    return root


class CitationTest(unittest.TestCase):
    def setUp(self):
        self.root = make_copy()
        self.addCleanup(shutil.rmtree, self.root)

    def edit(self, old, new):
        path = os.path.join(self.root, "CITATION.cff")
        text = read("CITATION.cff", self.root)
        self.assertIn(old, text)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text.replace(old, new, 1))

    def test_the_file_in_the_tree_is_fine(self):
        self.assertEqual(problems(REPO), [])

    def test_a_copy_is_a_faithful_control(self):
        self.assertEqual(problems(self.root), [])

    def test_a_second_author_fails(self):
        self.edit("\nlicense:", "\n  - family-names: Other\n    given-names: Person\nlicense:")
        self.assertTrue(any("one author" in p for p in problems(self.root)), problems(self.root))

    def test_an_ai_author_fails(self):
        self.edit("family-names: Manurung", "family-names: Claude")
        self.assertTrue(any("AI tool" in p for p in problems(self.root)), problems(self.root))

    def test_a_different_version_fails(self):
        current = re.search(r"^version: .*$", read("CITATION.cff"), re.M).group(0)
        self.edit(current, "version: 0.0.1")
        self.assertTrue(any("version" in p for p in problems(self.root)), problems(self.root))

    def test_a_todo_outside_a_comment_fails(self):
        self.edit("license: MIT", "license: MIT TODO")
        self.assertTrue(any("outside a comment" in p for p in problems(self.root)), problems(self.root))

    def test_no_orcid_or_doi_key_yet(self):
        text = read("CITATION.cff")
        self.assertIsNone(re.search(r"^\s*(orcid|doi):", text, re.M))


if __name__ == "__main__":
    unittest.main()

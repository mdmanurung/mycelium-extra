"""Run: python3 tests/test_versions.py

The four plugin manifests carry the same version, and the newest released heading in
CHANGELOG.md names it, so a bump that misses a file fails here.
"""

import json
import os
import re
import shutil
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel, root=REPO):
    with open(os.path.join(root, rel), encoding="utf-8") as handle:
        return handle.read()


def find_version_mismatch(root):
    """Return the versions by file under `root`, and the files that disagree with the manifest majority."""
    versions = {
        ".claude-plugin/plugin.json": json.loads(read(".claude-plugin/plugin.json", root))["version"],
        ".codex-plugin/plugin.json": json.loads(read(".codex-plugin/plugin.json", root))["version"],
        ".claude-plugin/marketplace.json":
            json.loads(read(".claude-plugin/marketplace.json", root))["metadata"]["version"],
        "opencode/package.json": json.loads(read("opencode/package.json", root))["version"],
        "CITATION.cff": re.search(r"^version:\s*\"?([^\s\"#]+)", read("CITATION.cff", root), re.M).group(1),
        # a `## [Unreleased]` heading has no digit first, so the pattern skips it
        "CHANGELOG.md": re.search(r"^## \[(\d[^\]]*)\]", read("CHANGELOG.md", root), re.M).group(1),
    }
    counts = {}
    for value in versions.values():
        counts[value] = counts.get(value, 0) + 1
    common = max(counts, key=counts.get)
    return versions, sorted(name for name, value in versions.items() if value != common)


class VersionsTest(unittest.TestCase):
    def test_manifests_and_changelog_agree(self):
        versions, odd = find_version_mismatch(REPO)
        self.assertEqual(len(set(versions.values())), 1, versions)
        self.assertEqual(odd, [])

    def test_a_planted_version_mismatch_fails_and_names_the_file(self):
        names = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".claude-plugin/marketplace.json",
                 "opencode/package.json", "CITATION.cff", "CHANGELOG.md")
        with tempfile.TemporaryDirectory() as root:
            for rel in names:
                os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                shutil.copy(os.path.join(REPO, rel), os.path.join(root, rel))
            self.assertEqual(find_version_mismatch(root)[1], [])  # the copy is a faithful control
            path = os.path.join(root, ".codex-plugin/plugin.json")
            manifest = json.loads(read(".codex-plugin/plugin.json", root))
            manifest["version"] = "0.0.1-planted"
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(manifest, handle)
            versions, odd = find_version_mismatch(root)
            self.assertGreater(len(set(versions.values())), 1)
            self.assertEqual(odd, [".codex-plugin/plugin.json"])

    def test_a_pre_release_version_is_accepted(self):
        names = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".claude-plugin/marketplace.json",
                 "opencode/package.json", "CITATION.cff", "CHANGELOG.md")
        current = find_version_mismatch(REPO)[0]["CITATION.cff"]
        with tempfile.TemporaryDirectory() as root:
            for rel in names:
                os.makedirs(os.path.dirname(os.path.join(root, rel)) or root, exist_ok=True)
                text = read(rel, REPO)
                if rel == "CHANGELOG.md":
                    text = "## [1.0.0-rc.1] - 2026-12-01\n\n" + text
                else:
                    text = text.replace(current, "1.0.0-rc.1")
                with open(os.path.join(root, rel), "w", encoding="utf-8") as handle:
                    handle.write(text)
            versions, odd = find_version_mismatch(root)
            self.assertEqual(set(versions.values()), {"1.0.0-rc.1"}, versions)
            self.assertEqual(odd, [])
            # red case: one file keeps an older version and is named
            path = os.path.join(root, "CITATION.cff")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(read("CITATION.cff", REPO).replace(current, "0.39.1"))
            self.assertEqual(find_version_mismatch(root)[1], ["CITATION.cff"])

    def test_the_changelog_pattern_skips_an_unreleased_heading(self):
        names = (".claude-plugin/plugin.json", ".codex-plugin/plugin.json", ".claude-plugin/marketplace.json",
                 "opencode/package.json", "CITATION.cff", "CHANGELOG.md")
        with tempfile.TemporaryDirectory() as root:
            for rel in names:
                os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                shutil.copy(os.path.join(REPO, rel), os.path.join(root, rel))
            path = os.path.join(root, "CHANGELOG.md")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("## [Unreleased]\n\n" + read("CHANGELOG.md"))
            self.assertEqual(find_version_mismatch(root)[1], [])

    def test_manifests_share_one_description_and_the_licence(self):
        # RS-12 (1.0 review R6-07): four manifests, one description, one licence
        claude = json.loads(read(".claude-plugin/plugin.json"))
        market = json.loads(read(".claude-plugin/marketplace.json"))
        codex = json.loads(read(".codex-plugin/plugin.json"))
        opencode = json.loads(read("opencode/package.json"))
        entry = market["plugins"][0]
        descriptions = {claude["description"], market["metadata"]["description"], entry["description"],
                        codex["description"]}
        self.assertEqual(len(descriptions), 1, descriptions)
        for name, manifest in (("claude", claude), ("marketplace entry", entry), ("codex", codex), ("opencode", opencode)):
            self.assertEqual(manifest.get("license"), "MIT", name)

    def test_the_third_party_notice_names_every_adapted_skill(self):
        # RS-12 (UD-35): the 13 skills docs/mycelium-integration.md lists as adapting Matt Pocock's skills
        listed = re.search(r"The user-invoked skills (.*?) adapt them\.", read("docs/mycelium-integration.md"), re.S)
        names = re.findall(r"`([a-z-]+)`", listed.group(1))
        self.assertEqual(len(names), 13, names)
        notice = read("THIRD_PARTY_NOTICES.md")
        for name in names:
            self.assertIn("`" + name + "`", notice, name)
        self.assertIn("Copyright (c) 2026 Matt Pocock", notice)
        self.assertIn("Permission is hereby granted, free of charge", notice)
        self.assertIn("THIRD_PARTY_NOTICES.md", read("README.md"))


if __name__ == "__main__":
    unittest.main()

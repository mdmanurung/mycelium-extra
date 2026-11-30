"""Run: python3 tests/test_versions.py

The four plugin manifests carry the same version, and the newest released heading in
CHANGELOG.md names it, so a bump that misses a file fails here.
"""

import json
import os
import re
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as handle:
        return handle.read()


class VersionsTest(unittest.TestCase):
    def test_manifests_and_changelog_agree(self):
        versions = {
            ".claude-plugin/plugin.json": json.loads(read(".claude-plugin/plugin.json"))["version"],
            ".codex-plugin/plugin.json": json.loads(read(".codex-plugin/plugin.json"))["version"],
            ".claude-plugin/marketplace.json":
                json.loads(read(".claude-plugin/marketplace.json"))["metadata"]["version"],
            "opencode/package.json": json.loads(read("opencode/package.json"))["version"],
            "CHANGELOG.md": re.search(r"^## \[(\d[^\]]*)\]", read("CHANGELOG.md"), re.M).group(1),
        }
        self.assertEqual(len(set(versions.values())), 1, versions)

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

"""Run: python3.12 skills/data-contract-check/tests/test_dispatch.py

Which checker runs: Mycelium's (0.11 or later, found through .mycelium/plugin-root) or the bundled one.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "scripts", "data_contract_check.py")
FIXTURES = os.path.join(HERE, "fixtures")
MYCELIUM = "/home/mdmanurung/.claude/plugins/cache/mycelium/mycelium/0.11.0"
UNIQUE = {"schema": "mycelium-extra.data_contract.v1", "table": "samples.tsv",
          "checks": [{"kind": "unique", "columns": ["sample"]}]}
SCHEMA_ONLY = {"schema": "mycelium-extra.data_contract.v1", "table": "samples.tsv",
               "checks": [{"kind": "schema", "columns": ["sample"]}]}


def fake_plugin(parent, version="0.11.0"):
    """A Mycelium folder whose checker only says it ran, to test dispatch without the real plugin."""
    plugin = os.path.join(parent, "plugin")
    os.makedirs(os.path.join(plugin, ".claude-plugin"))
    os.makedirs(os.path.join(plugin, "skills", "core", "scripts"))
    with open(os.path.join(plugin, ".claude-plugin", "plugin.json"), "w") as handle:
        json.dump({"version": version}, handle)
    with open(os.path.join(plugin, "skills", "core", "scripts", "data_contract_check.py"), "w") as handle:
        handle.write("import sys\nprint('STUB-MYCELIUM-CHECKER ' + ' '.join(sys.argv[1:2]))\nsys.exit(0)\n")
    return plugin


class DispatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = os.path.join(self.tmp.name, "project")
        os.makedirs(os.path.join(self.project, ".mycelium"))

    def point_at(self, folder):
        with open(os.path.join(self.project, ".mycelium", "plugin-root"), "w") as handle:
            handle.write(folder + "\n")

    def run_checker(self, contract, *extra):
        path = os.path.join(self.tmp.name, "contract.json")
        with open(path, "w") as handle:
            json.dump(contract, handle)
        with open(SCRIPT) as source:
            return subprocess.run([sys.executable, "-", "--contract", path, "--root", FIXTURES, *extra],
                                  stdin=source, cwd=self.project, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True)

    @unittest.skipUnless(os.path.isfile(MYCELIUM + "/skills/core/scripts/data_contract_check.py"),
                         "Mycelium 0.11.0 is not installed here")
    def test_unique_check_runs_through_mycelium(self):
        self.point_at(MYCELIUM)
        proc = self.run_checker(UNIQUE)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Mycelium", proc.stderr)
        self.assertIn("0.11.0", proc.stderr)
        self.assertIn("PASS", proc.stdout)

    def test_dispatch_hands_the_contract_to_mycelium_checker(self):
        self.point_at(fake_plugin(self.tmp.name))
        proc = self.run_checker(SCHEMA_ONLY)
        self.assertIn("STUB-MYCELIUM-CHECKER", proc.stdout)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1)

    def test_no_mycelium_uses_bundled_checker_and_says_so(self):
        os.rmdir(os.path.join(self.project, ".mycelium"))
        proc = self.run_checker(SCHEMA_ONLY)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("bundled", proc.stderr)
        self.assertIn("no Mycelium", proc.stderr)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1)

    def test_missing_plugin_folder_falls_back_with_reason(self):
        self.point_at(os.path.join(self.tmp.name, "gone"))
        proc = self.run_checker(SCHEMA_ONLY)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("bundled", proc.stderr)
        self.assertIn("no longer exists", proc.stderr)

    def test_older_mycelium_falls_back_with_reason(self):
        self.point_at(fake_plugin(self.tmp.name, "0.9.3"))
        proc = self.run_checker(SCHEMA_ONLY)
        self.assertIn("bundled", proc.stderr)
        self.assertIn("0.9.3", proc.stderr)
        self.assertNotIn("STUB", proc.stdout)

    def test_extra_only_kind_stays_on_bundled_checker(self):
        self.point_at(fake_plugin(self.tmp.name))
        contract = dict(SCHEMA_ONLY, checks=[{"kind": "unique_key", "columns": ["sample"]}])
        proc = self.run_checker(contract)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("unique_key", proc.stderr)
        self.assertNotIn("STUB", proc.stdout)

    def test_result_json_stays_on_bundled_checker(self):
        self.point_at(fake_plugin(self.tmp.name))
        result = os.path.join(self.tmp.name, "result.json")
        proc = self.run_checker(SCHEMA_ONLY, "--result-json", result)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("--result-json", proc.stderr)
        self.assertTrue(os.path.isfile(result))

    def test_fallback_after_mycelium_found_still_reads_a_one_shot_contract(self):
        self.point_at(fake_plugin(self.tmp.name))
        path = os.path.join(self.tmp.name, "pipe")
        os.mkfifo(path)
        with open(SCRIPT) as source:
            proc = subprocess.Popen([sys.executable, "-", "--contract", path, "--root", FIXTURES,
                                     "--result-json", os.path.join(self.tmp.name, "r.json")],
                                    stdin=source, cwd=self.project, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, universal_newlines=True)
            with open(path, "w") as writer:
                json.dump(SCHEMA_ONLY, writer)
            out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, err)
        self.assertIn("bundled", err)

    def test_ledger_without_mycelium_is_a_usage_error(self):
        os.rmdir(os.path.join(self.project, ".mycelium"))
        proc = self.run_checker(SCHEMA_ONLY, "--ledger", "samples.ledger.json")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Mycelium 0.11", proc.stderr)


if __name__ == "__main__":
    unittest.main()

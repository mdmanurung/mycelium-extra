"""Run: python3 tests/test_config_keys.py

Every gate.json key the hooks read must be a key `init --diagnose` checks (CONFIG_RULES in
skills/init/scripts/gate_init.py). A hook that reads a new key without a rule would let a
mistyped value pass the diagnosis silently.

Scan rule: hooks/*.py, not hooks/tests/. A read is `config.get("k")`, `config["k"]`, or the
same on a name that starts with `config` or `cfg`. `_notices` is an internal list the gate
adds to its own config, not a user key.

Two rules keys are read another way, so the scan cannot see them. They are listed in
READ_ELSEWHERE with the file and line of the read.

Standard library only; runs on Python 3.12.
"""

import importlib.util
import os
import re
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GATE_INIT = os.path.join(REPO, "skills", "init", "scripts", "gate_init.py")

READ = re.compile(r"""\b(?:config|cfg)\w*\s*(?:\.get\(\s*|\[\s*)["']([A-Za-z_]+)["']""")
INTERNAL = {"_notices"}

# Keys in CONFIG_RULES that a hook reads without a `config` name: each file reads gate.json itself.
READ_ELSEWHERE = {
    "loops": ("hooks/loop_guard.py", 69),  # json.load(handle).get("loops", "off")
    "where_mycelium": ("hooks/whereami.py", 342),  # json.load(handle).get("where_mycelium") is True
}


def keys_read(hooks_dir):
    """{key: [file:line, ...]} for each gate.json key read in the *.py files directly in `hooks_dir`."""
    found = {}
    for name in sorted(os.listdir(hooks_dir)):
        path = os.path.join(hooks_dir, name)
        if not name.endswith(".py") or not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as handle:
            for number, line in enumerate(handle, 1):
                for key in READ.findall(line):
                    found.setdefault(key, []).append("{}:{}".format(name, number))
    return found


def unknown_keys(hooks_dir, rules):
    """Keys read in `hooks_dir` that `rules` does not name, apart from the internal ones."""
    return sorted(set(keys_read(hooks_dir)) - set(rules) - INTERNAL)


def load_rules():
    spec = importlib.util.spec_from_file_location("gate_init_for_keys_test", GATE_INIT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.CONFIG_RULES


class ConfigKeysTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules = load_rules()
        cls.hooks = os.path.join(REPO, "hooks")

    def test_every_key_the_hooks_read_has_a_rule(self):
        self.assertEqual(unknown_keys(self.hooks, self.rules), [])

    def test_planted_key_fails_and_is_named(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "planted.py"), "w", encoding="utf-8") as handle:
                handle.write('x = config.get("new_key")\ny = config["approval_hours"]\n')
            self.assertEqual(unknown_keys(folder, self.rules), ["new_key"])

    def test_internal_key_is_not_flagged(self):
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "p.py"), "w", encoding="utf-8") as handle:
                handle.write('config["_notices"].append(1)\n')
            self.assertEqual(unknown_keys(folder, self.rules), [])

    def test_tests_folder_is_not_scanned(self):
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(os.path.join(folder, "tests"))
            with open(os.path.join(folder, "tests", "t.py"), "w", encoding="utf-8") as handle:
                handle.write('config.get("new_key")\n')
            self.assertEqual(unknown_keys(folder, self.rules), [])

    def test_read_elsewhere_lines_hold_the_read(self):
        for key, (rel, number) in sorted(READ_ELSEWHERE.items()):
            self.assertIn(key, self.rules, key + " is not in CONFIG_RULES")
            with open(os.path.join(REPO, rel), encoding="utf-8") as handle:
                line = handle.read().splitlines()[number - 1]
            self.assertIn('.get("{}"'.format(key), line, "{}:{} does not read {}".format(rel, number, key))

    def test_every_rule_is_read_somewhere(self):
        seen = set(keys_read(self.hooks)) | set(READ_ELSEWHERE)
        self.assertEqual(sorted(set(self.rules) - seen), [])


if __name__ == "__main__":
    unittest.main()

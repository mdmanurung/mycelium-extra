"""Run: python3 skills/grill-visual/tests/test_build_deck.py"""

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(SKILL / "scripts"))

import build_deck  # noqa: E402

EXAMPLE = SKILL / "references" / "example-questions.json"


def load():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.deck = load()
        out = Path(cls.tmp.name) / "deck.html"
        build_deck.build(cls.deck, REPO, out)
        cls.page = out.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def slides(self):
        return re.findall(r'<section class="slide"[^>]*data-id="([^"]+)" data-col="(\d+)"', self.page)

    def test_slide_hashes_follow_four_per_question(self):
        ids = [i for i, _ in self.slides()]
        want = ["title"]
        for q in self.deck["questions"]:
            want += [q["id"], q["id"] + "-consequences", q["id"] + "-evidence", q["id"] + "-answer"]
        self.assertEqual(ids, want + ["summary"])

    def test_one_column_per_question_plus_title_and_summary(self):
        cols = [int(c) for _, c in self.slides()]
        n = len(self.deck["questions"])
        self.assertEqual(sorted(set(cols)), list(range(n + 2)))
        for q_index in range(1, n + 1):
            self.assertEqual(cols.count(q_index), 4)

    def test_figures_are_embedded_and_a_no_figure_slide_is_honest(self):
        self.assertEqual(self.page.count("data:image/png;base64,"), 3)
        evidence = re.search(r'data-id="q2-evidence".*?</section>', self.page, re.S).group(0)
        self.assertIn("unsupported: no inspected figure", evidence)
        self.assertIn("table fallback", evidence)
        self.assertNotIn("<img", evidence)

    def test_answer_lines_copy_the_decision_label_and_key(self):
        for q in self.deck["questions"]:
            for o in q["options"]:
                self.assertIn(f"{q['ud']}: option {o['key']}", self.page)
        self.assertIn('return q.ud + ": option " + key', self.page)

    def test_title_slide_grants_nothing(self):
        title = re.search(r'data-id="title".*?</section>', self.page, re.S).group(0)
        self.assertIn("grants nothing and approves nothing", title)

    def test_page_is_a_fragment_with_title_viewport_and_both_themes(self):
        head = self.page[:8192]
        self.assertTrue(head.startswith("<title>"))
        self.assertRegex(head, r'<meta name="claude:viewport-fit-sides" content="cover">')
        self.assertNotRegex(self.page, r"(?i)<!doctype|<html[\s>]|<head[\s>]|<body[\s>]")
        self.assertRegex(self.page, r":root\s*\{[^}]*--bg:")
        self.assertIn("@media (prefers-color-scheme: dark)", self.page)
        self.assertIn(':root:not([data-theme="light"])', self.page)
        self.assertIn(':root[data-theme="dark"]', self.page)

    def test_default_output_is_the_artifact_folder_not_gate_state(self):
        with tempfile.TemporaryDirectory() as root:
            deck = load()
            for q in deck["questions"]:
                for f in q["evidence"].get("figures", []):
                    dest = Path(root) / f["path"]
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes((REPO / f["path"]).read_bytes())
            target = build_deck.build(deck, root)
            self.assertEqual(target, Path(root).resolve() / ".mycelium-extra-artifacts" / "grill-example.html")
            self.assertTrue(target.is_file())
            self.assertNotIn(".mycelium-extra/", target.relative_to(Path(root).resolve()).as_posix() + "/")

    def test_text_is_escaped(self):
        deck = load()
        deck["questions"][0]["question"] = "Is <script>alert(1)</script> safe? Use `x < y`."
        out = Path(self.tmp.name) / "esc.html"
        build_deck.build(deck, REPO, out)
        page = out.read_text(encoding="utf-8")
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertIn("<code>x &lt; y</code>", page)

    def test_an_open_row_has_no_confirm_button(self):
        deck = load()
        for q in deck["questions"]:
            del q["recorded"]
        out = Path(self.tmp.name) / "open.html"
        build_deck.build(deck, REPO, out)
        page = out.read_text(encoding="utf-8")
        self.assertNotRegex(page, r"<button[^>]*data-confirm=")
        self.assertIn("Pick an answer", page)


class ValidationTest(unittest.TestCase):
    def fail(self, mutate, message):
        deck = load()
        mutate(deck)
        with self.assertRaises(build_deck.DeckError) as ctx:
            build_deck.build(deck, REPO, os.devnull)
        self.assertIn(message, str(ctx.exception))

    def test_example_is_valid(self):
        self.assertEqual(build_deck.validate(load(), REPO), [])

    def test_consequence_without_a_tag(self):
        self.fail(lambda d: d["questions"][0]["rows"][0]["cells"][0]["items"][0].pop("tag"), "evidence tag must be one of")

    def test_consequence_with_an_unknown_tag(self):
        def mutate(d):
            d["questions"][0]["rows"][0]["cells"][0]["items"][0]["tag"] = "probably"
        self.fail(mutate, "evidence tag must be one of")

    def test_stated_consequence_without_a_source(self):
        def mutate(d):
            item = d["questions"][0]["rows"][0]["cells"][0]["items"][0]
            item["tag"] = "stated"
            item.pop("src", None)
        self.fail(mutate, "needs a source path")

    def test_basis_line_without_a_source(self):
        self.fail(lambda d: d["questions"][0]["options"][0]["basis"][0].pop("src"), "basis[0].src")

    def test_figure_path_that_does_not_exist(self):
        def mutate(d):
            d["questions"][0]["evidence"]["figures"][0]["path"] = "tests/bench/results/nope/missing.png"
        self.fail(mutate, "figure does not exist")

    def test_figure_that_is_a_stub(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root) / "stub.png").write_bytes(b"png\n")
            deck = load()
            deck["questions"][0]["evidence"]["figures"][0]["path"] = "stub.png"
            errors = build_deck.validate(deck, root)
            self.assertTrue(any("stub" in e for e in errors), errors)

    def test_figure_never_opened(self):
        self.fail(lambda d: d["questions"][0]["evidence"]["figures"][0].pop("inspected"), "figures[0].inspected")

    def test_recommended_option_that_is_not_the_package_default(self):
        def mutate(d):
            d["questions"][2]["options"][0].pop("recommendation_evidence")
        self.fail(mutate, "names no recommendation_evidence")

    def test_recommended_package_default_is_accepted(self):
        deck = load()
        o = deck["questions"][2]["options"][0]
        o.pop("recommendation_evidence")
        o["package_default"] = {"package": "verify", "version": "0.36.3", "value": "ROUND_DOWN"}
        self.assertEqual(build_deck.validate(deck, REPO), [])

    def test_package_default_needs_package_version_and_value(self):
        def mutate(d):
            d["questions"][2]["options"][0]["package_default"] = {"package": "verify"}
        self.fail(mutate, "package_default: needs package, version and value")

    def test_seed_question_gets_no_recommendation(self):
        def mutate(d):
            d["questions"][2]["kind"] = "seed"
        self.fail(mutate, "a seed question gets no recommended option")

    def test_two_recommended_options(self):
        def mutate(d):
            o = d["questions"][2]["options"][1]
            o["recommended"] = True
            o["recommendation_evidence"] = "x"
        self.fail(mutate, "at most one option is recommended")

    def test_duplicate_question_id(self):
        def mutate(d):
            d["questions"][1]["id"] = d["questions"][0]["id"]
        self.fail(mutate, "duplicate question id")

    def test_duplicate_decision_label(self):
        def mutate(d):
            d["questions"][1]["ud"] = d["questions"][0]["ud"]
        self.fail(mutate, "duplicate decision label")

    def test_duplicate_option_key(self):
        def mutate(d):
            d["questions"][0]["options"][1]["key"] = d["questions"][0]["options"][0]["key"]
        self.fail(mutate, "duplicate option key")

    def test_cell_count_must_match_option_count(self):
        self.fail(lambda d: d["questions"][0]["rows"][0]["cells"].pop(), "one cell per option")

    def test_recorded_key_must_name_an_option(self):
        def mutate(d):
            d["questions"][0]["recorded"]["key"] = "Z"
        self.fail(mutate, "recorded.key")

    def test_no_figure_form_needs_a_fallback_reason(self):
        self.fail(lambda d: d["questions"][1]["evidence"].pop("fallback"), "evidence.fallback")

    def test_every_problem_is_listed_at_once(self):
        deck = load()
        deck["questions"][0]["rows"][0]["cells"][0]["items"][0].pop("tag")
        deck["questions"][1]["id"] = deck["questions"][0]["id"]
        errors = build_deck.validate(deck, REPO)
        self.assertGreaterEqual(len(errors), 2)


class CommandLineTest(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        return subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / "build_deck.py"), *args],
                              capture_output=True, text=True, stdin=stdin)

    def test_builds_and_prints_the_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "x.html")
            run = self.run_cli(str(EXAMPLE), "--root", str(REPO), "--out", out)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn(out, run.stdout)
            self.assertTrue(os.path.getsize(out) > 1000)

    def test_fails_loudly_on_a_bad_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            deck = load()
            deck["questions"][0]["options"][0]["basis"][0].pop("src")
            bad = os.path.join(tmp, "bad.json")
            Path(bad).write_text(json.dumps(deck), encoding="utf-8")
            run = self.run_cli(bad, "--root", str(REPO), "--out", os.path.join(tmp, "x.html"))
            self.assertEqual(run.returncode, 1)
            self.assertIn("basis[0].src", run.stderr)
            self.assertFalse(os.path.exists(os.path.join(tmp, "x.html")))

    def test_runs_from_stdin_with_the_skill_option(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "x.html")
            with open(SKILL / "scripts" / "build_deck.py", encoding="utf-8") as script:
                run = subprocess.run([sys.executable, "-", f"--questions={EXAMPLE}", f"--skill={SKILL}",
                                      f"--root={REPO}", f"--out={out}"], stdin=script, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue(os.path.isfile(out))


class SkillTextTest(unittest.TestCase):
    def test_skill_names_the_page_folder_the_builder_writes(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(".mycelium-extra-artifacts/grill-<slug>.html", text)
        self.assertIn("grants and approves nothing", text)


if __name__ == "__main__":
    unittest.main()

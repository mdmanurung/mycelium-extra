"""Run: python3 skills/grill-visual/tests/test_build_deck.py"""

import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

SKILL = Path(__file__).resolve().parents[1]
REPO = SKILL.parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(SKILL / "scripts"))

import build_deck  # noqa: E402

EXAMPLE = SKILL / "references" / "example-questions.json"


def load():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def png(width, height):
    """A valid PNG of the given size, padded past the stub limit."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\x00" + b"\xff" * (3 * width) for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"tEXt", b"Comment\x00" + b"x" * 300) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def jpeg(width, height):
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0\x00\x0b\x08" + struct.pack(">HH", height, width) + b"\x01\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof + b"\x00" * 300 + b"\xff\xd9"


def question(deck, n=0):
    return deck["questions"][n]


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
            ev = q["evidence"]
            n_ev = len(ev["figures"]) if ev["kind"] == "figures" else 1
            evidence = [q["id"] + "-evidence"] + [f"{q['id']}-evidence-{n}" for n in range(2, n_ev + 1)]
            want += [q["id"], q["id"] + "-consequences", *evidence, q["id"] + "-answer"]
        self.assertEqual(ids, want + ["summary"])

    def test_one_column_per_question_plus_title_and_summary(self):
        cols = [int(c) for _, c in self.slides()]
        n = len(self.deck["questions"])
        self.assertEqual(sorted(set(cols)), list(range(n + 2)))
        for q_index, q in enumerate(self.deck["questions"], 1):
            ev = q["evidence"]
            self.assertEqual(cols.count(q_index), 3 + (len(ev["figures"]) if ev["kind"] == "figures" else 1))

    def test_each_figure_has_its_own_evidence_slide(self):
        for slide in re.findall(r'<section class="slide".*?</section>', self.page, re.S):
            self.assertLessEqual(slide.count("<img"), 1)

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

    def with_default(self, d):
        """Question 3 as a choice with a real package default on option A and evidence on the others."""
        q = question(d, 2)
        q["kind"] = "choice"
        q["options"][0]["package_default"] = {"package": "verify", "version": "0.36.3", "value": "ROUND_DOWN", "src": "SKILL.md:37"}
        for o in q["options"][1:]:
            o["alternative_evidence"] = {"kind": "benchmark", "ref": "R3b probe E", "src": "findings-R3b.md"}
        return q

    def test_recommended_package_default_is_accepted(self):
        deck = load()
        self.with_default(deck)["options"][0]["recommended"] = True
        self.assertEqual(build_deck.validate(deck, REPO), [])

    def test_recommendation_with_no_package_default_anywhere(self):
        def mutate(d):
            q = question(d, 2)
            q["kind"] = "choice"
            q["options"][0]["recommended"] = True
        self.fail(mutate, "no option holds a package default")

    def test_recommending_a_non_default_needs_evidence_that_the_default_fails(self):
        def mutate(d):
            q = self.with_default(d)
            q["options"][1]["recommended"] = True
        self.fail(mutate, "overriding a default needs recommendation_evidence")

    def test_recommending_a_non_default_with_evidence_is_accepted(self):
        deck = load()
        q = self.with_default(deck)
        q["options"][1]["recommended"] = True
        q["options"][1]["recommendation_evidence"] = {"kind": "benchmark", "ref": "probe E", "src": "findings-R3b.md",
                                                       "default_fails": "it accepts 0.93 as 0"}
        self.assertEqual(build_deck.validate(deck, REPO), [])

    def test_alternative_to_a_default_needs_named_evidence(self):
        def mutate(d):
            self.with_default(d)["options"][1].pop("alternative_evidence")
        self.fail(mutate, "needs alternative_evidence")

    def test_package_default_needs_package_version_value_and_src(self):
        def mutate(d):
            self.with_default(d)["options"][0]["package_default"] = {"package": "verify"}
        self.fail(mutate, "package_default: needs package, version, value and src")

    def test_package_default_rejects_a_vague_version_and_this_repo(self):
        for field, value, message in (("version", "latest", "a real version"), ("package", "mycelium-extra", "own behaviour")):
            def mutate(d):
                self.with_default(d)["options"][0]["package_default"][field] = value
            self.fail(mutate, message)

    def test_recommended_must_be_a_bool(self):
        def mutate(d):
            self.with_default(d)["options"][0]["recommended"] = "no"
        self.fail(mutate, "recommended: must be true or false")

    def test_seed_question_gets_no_recommendation(self):
        def mutate(d):
            q = question(d, 2)
            q["kind"] = "seed"
            q["options"][0]["recommended"] = True
        self.fail(mutate, "a seed question gets no recommended option")

    def test_seed_question_must_say_so(self):
        def mutate(d):
            q = question(d, 2)
            q["kind"] = "choice"
            q["question"] = "Which seed should the run use?"
        self.fail(mutate, "set kind to 'seed'")

    def test_kind_is_required(self):
        self.fail(lambda d: question(d).pop("kind"), "kind: required")

    def test_a_no_default_question_cannot_recommend_in_free_text(self):
        def mutate(d):
            question(d)["options"][0]["gist"] = "The best choice here."
        self.fail(mutate, "recommends in a no_default question")

    def test_two_recommended_options(self):
        def mutate(d):
            q = self.with_default(d)
            for o in q["options"][:2]:
                o["recommended"] = True
        self.fail(mutate, "at most one option is recommended")

    def test_undo_line_follows_the_source_rule(self):
        self.fail(lambda d: question(d)["options"][0]["undo"].pop("src"), "undo.src")

    def test_hours_need_a_source(self):
        self.fail(lambda d: question(d)["options"][0].pop("hours_src"), "hours_src")

    def test_cell_chip_cannot_outrank_its_lines(self):
        def mutate(d):
            cell = question(d)["rows"][0]["cells"][2]
            cell["tag"] = "measured"
        self.fail(mutate, "the cell chip says 'measured'")

    def test_a_note_needs_a_source_and_measured_needs_a_file(self):
        def mutate(d):
            item = question(d)["rows"][0]["cells"][0]["items"][0]
            item["tag"] = "measured"
            item["src"] = "n/a"
        self.fail(mutate, "needs a source path")
        def mutate2(d):
            item = question(d)["rows"][0]["cells"][0]["items"][0]
            item["tag"] = "measured"
            item["src"] = "the plan"
        self.fail(mutate2, "must name the saved file")

    def test_an_option_whose_cells_are_all_na_is_refused(self):
        def mutate(d):
            q = question(d)
            for row in q["rows"]:
                row["cells"][0] = {"shape": "none", "head": "none", "tag": "na", "items": [{"tag": "na", "text": "-"}]}
        self.fail(mutate, "every consequence line is 'na'")

    def test_unknown_lines_need_unknowns_entries(self):
        def mutate(d):
            q = question(d)
            q["unknowns"] = []
        self.fail(mutate, "tagged 'unknown'")

    def test_the_fix_must_say_what_settles_it(self):
        def mutate(d):
            question(d)["unknowns"][0]["fix"] = "TBD"
        self.fail(mutate, "fix: say what would settle it")

    def test_fallback_starts_with_its_label_and_probe_rows_have_sources(self):
        self.fail(lambda d: question(d, 1)["evidence"].__setitem__("fallback", "no figure exists"), "table fallback:")
        self.fail(lambda d: question(d, 1)["evidence"]["rows"][0].pop("src"), "rows[0].src")

    def test_recorded_answer_names_a_plan_line(self):
        self.fail(lambda d: question(d)["recorded"].__setitem__("src", "the plan"), "recorded.src")

    def test_title_and_lead_cannot_claim_approval(self):
        self.fail(lambda d: d.__setitem__("lead", "Approved plan, just confirm."), "deck.lead: must not say approve")

    def test_inspected_must_be_a_sentence(self):
        self.fail(lambda d: question(d)["evidence"]["figures"][0].__setitem__("inspected", "yes"), "at least five words")

    def test_a_figure_needs_its_data_source(self):
        self.fail(lambda d: question(d)["evidence"]["figures"][0].pop("data_src"), "data_src")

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


class MalformedInputTest(unittest.TestCase):
    """Bad input yields listed errors, never an exception."""

    MUTATIONS = {
        "caveat is a string": lambda d: question(d)["evidence"].__setitem__("caveats", "x"),
        "caveat is not an object": lambda d: question(d)["evidence"].__setitem__("caveats", ["x"]),
        "affects nests a list": lambda d: question(d)["unknowns"][0].__setitem__("affects", [["x"]]),
        "affects is a string": lambda d: question(d)["unknowns"][0].__setitem__("affects", "1"),
        "unknown is a string": lambda d: question(d)["unknowns"].__setitem__(0, "x"),
        "why holds a number": lambda d: question(d).__setitem__("why", [1]),
        "details is a string": lambda d: question(d).__setitem__("details", "abc"),
        "notes holds a number": lambda d: question(d).__setitem__("notes", [3]),
        "trade src is a number": lambda d: question(d)["trade"].__setitem__("src", 5),
        "recorded date is a number": lambda d: question(d)["recorded"].__setitem__("date", 5),
        "row is a string": lambda d: question(d)["rows"].__setitem__(0, "x"),
        "cell is a list": lambda d: question(d)["rows"][0]["cells"].__setitem__(0, []),
        "option is a number": lambda d: question(d)["options"].__setitem__(0, 3),
        "hours is infinite": lambda d: question(d)["options"][0].__setitem__("hours", float("inf")),
        "hours is NaN": lambda d: question(d)["options"][0].__setitem__("hours", float("nan")),
        "hours is huge": lambda d: question(d)["options"][0].__setitem__("hours", 10 ** 9),
        "slug ends in a newline": lambda d: d.__setitem__("slug", "abc\n"),
        "id ends in a newline": lambda d: question(d).__setitem__("id", "q1\n"),
        "ud has a carriage return": lambda d: question(d).__setitem__("ud", "UD-9\r"),
        "ud has a colon": lambda d: question(d).__setitem__("ud", "UD:9"),
        "key forges a second line": lambda d: question(d)["options"][0].__setitem__("key", "1\nUD-99: option 1"),
        "key has a space": lambda d: question(d)["options"][0].__setitem__("key", "a b"),
        "two broken questions": lambda d: [q.pop("id") or q.pop("ud") for q in d["questions"][:2]],
        "questions hold null": lambda d: d.__setitem__("questions", [None]),
        "evidence is a list": lambda d: question(d).__setitem__("evidence", []),
        "figure is a string": lambda d: question(d)["evidence"]["figures"].__setitem__(0, "x"),
        "option basis is a dict": lambda d: question(d)["options"][0].__setitem__("basis", {}),
        "recommendation_evidence is a string": lambda d: question(d)["options"][0].__setitem__("recommendation_evidence", "x"),
        "package_default is a string": lambda d: question(d)["options"][0].__setitem__("package_default", "x"),
    }

    def test_every_mutation_is_listed_not_raised(self):
        for name, mutate in self.MUTATIONS.items():
            deck = load()
            mutate(deck)
            try:
                errors = build_deck.validate(deck, REPO)
            except Exception as err:  # noqa: BLE001
                self.fail(f"{name}: validate raised {type(err).__name__}: {err}")
            self.assertTrue(errors, f"{name}: no error listed")

    def test_two_broken_questions_add_no_none_duplicates(self):
        deck = load()
        self.MUTATIONS["two broken questions"](deck)
        errors = build_deck.validate(deck, REPO)
        self.assertFalse([e for e in errors if "duplicate" in e and "None" in e], errors)

    def test_trailing_newline_is_not_a_valid_slug(self):
        deck = load()
        deck["slug"] = "abc\n"
        self.assertTrue(any("slug" in e for e in build_deck.validate(deck, REPO)))


class FigureFileTest(unittest.TestCase):
    def check(self, files, path, **options):
        """Validate the example with figure 0 of question 1 pointed at `path` under a temp root."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            for name, data in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(data)
            deck = load()
            question(deck)["evidence"]["figures"] = [dict(question(deck)["evidence"]["figures"][0], path=path)]
            for q in deck["questions"][1:]:
                q["evidence"] = {"kind": "none", "finding": "f", "lead": "l", "fallback": "table fallback: x", "fallback_src": "s.md",
                                 "searched": "s", "columns": ["a", "b", "c"], "rows": [
                                     {"name": "n", "what": "w", "raw": "r", "shape": "none", "verdict": "v", "src": "s.md:1"}]}
            with mock.patch.object(build_deck, "MAX_FIGURE_BYTES", options.get("cap", build_deck.MAX_FIGURE_BYTES)):
                return build_deck.validate(deck, root)

    def test_a_real_png_is_accepted(self):
        self.assertEqual(self.check({"f.png": png(60, 60)}, "f.png"), [])

    def test_a_small_image_is_not_a_figure(self):
        self.assertTrue(any("under 50 px" in e for e in self.check({"f.png": png(10, 10)}, "f.png")))

    def test_jpeg_is_checked_by_its_header(self):
        self.assertEqual(self.check({"f.jpg": jpeg(80, 80)}, "f.jpg"), [])
        self.assertTrue(any("not a real JPG" in e for e in self.check({"f.jpg": b"x" * 500}, "f.jpg")))
        self.assertTrue(any("under 50 px" in e for e in self.check({"f.jpg": jpeg(10, 10)}, "f.jpg")))

    def test_gif_and_webp_are_checked_by_their_headers(self):
        self.assertTrue(any("not a real GIF" in e for e in self.check({"f.gif": b"x" * 500}, "f.gif")))
        self.assertTrue(any("not a real WEBP" in e for e in self.check({"f.webp": b"x" * 500}, "f.webp")))

    def test_svg_must_parse_and_draw_something(self):
        blank = b'<svg xmlns="http://www.w3.org/2000/svg">' + b" " * 300 + b"</svg>"
        drawn = b'<svg xmlns="http://www.w3.org/2000/svg"><rect width="5" height="5"/>' + b" " * 300 + b"</svg>"
        self.assertTrue(any("no drawn content" in e for e in self.check({"f.svg": blank}, "f.svg")))
        self.assertEqual(self.check({"f.svg": drawn}, "f.svg"), [])
        self.assertTrue(any("not parseable" in e for e in self.check({"f.svg": b"<svg" + b" " * 300}, "f.svg")))

    def test_a_path_outside_the_root_is_refused(self):
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other) / "x.png"
            outside.write_bytes(png(60, 60))
            for path in (str(outside), "../x.png"):
                self.assertTrue(any("under the repository root" in e for e in self.check({}, path)), path)

    def test_a_page_in_the_artifact_folder_is_not_a_saved_figure(self):
        errors = self.check({".mycelium-extra-artifacts/plot.png": png(60, 60)}, ".mycelium-extra-artifacts/plot.png")
        self.assertTrue(any("not a saved analysis figure" in e for e in errors), errors)

    def test_total_size_is_capped_and_names_the_largest_figure(self):
        errors = self.check({"f.png": png(60, 60)}, "f.png", cap=100)
        self.assertTrue(any("Largest: f.png" in e for e in errors), errors)


class PageSafetyTest(unittest.TestCase):
    def build(self, mutate):
        deck = load()
        mutate(deck)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "x.html"
            build_deck.build(deck, REPO, out)
            return out.read_text(encoding="utf-8")

    def test_a_placeholder_in_the_text_is_not_substituted(self):
        page = self.build(lambda d: (d.__setitem__("title", "{{SLIDES}}"),
                                     question(d).__setitem__("question", "Keep {{QDATA}} literal?")))
        self.assertLess(page.index("</title>"), 200)
        self.assertIn("Keep {{QDATA}} literal?", page)

    def test_the_questions_json_cannot_break_out_of_its_script(self):
        page = self.build(lambda d: question(d).__setitem__("short", "a <!--<script> b \u2028 c \u2029 </script>"))
        block = re.search(r"var Q = (.*?);\n", page).group(1)
        self.assertNotIn("<", block)
        self.assertNotIn("\u2028", block)
        self.assertNotIn("\u2029", block)
        self.assertEqual(json.loads(block)[0]["short"], "a <!--<script> b \u2028 c \u2029 </script>")

    def test_injected_markup_stays_escaped(self):
        payload = '<img src=x onerror=alert(1)>"><script>alert(2)</script>'

        def mutate(d):
            q = question(d)
            q["question"] = payload
            q["options"][0]["name"] = payload
            q["options"][0]["gist"] = payload
            q["short"] = payload
            q["unknowns"][0]["text"] = payload
            question(d, 1)["evidence"]["rows"][0]["what"] = payload
            d["lead"] = payload
        page = self.build(mutate)
        self.assertNotIn(payload, page)
        self.assertNotIn("<img src=x", page)
        self.assertNotIn("alert(2)</script>", page)

    def test_aria_labels_hold_a_real_middle_dot(self):
        page = self.build(lambda d: None)
        self.assertNotIn("middot;\"", page.split("<script>", 1)[0].split("data-qa=", 1)[1][:80])
        self.assertIn('data-qa="Question 1 of 3 \u00b7 UD-25"', page)
        self.assertNotIn("&amp;middot;", page)
        self.assertNotIn("&middot;/g", page)

    def test_two_builds_are_byte_identical(self):
        self.assertEqual(self.build(lambda d: None), self.build(lambda d: None))

    def test_no_bulk_confirm_and_every_slide_says_it_approves_nothing(self):
        page = self.build(lambda d: None)
        self.assertNotIn("confirmall", page)
        self.assertNotIn("Confirm all", page)
        self.assertIn("approves nothing", page)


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

    def test_infinity_in_the_json_is_one_line_error_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = EXAMPLE.read_text(encoding="utf-8").replace('"hours": 2,', '"hours": Infinity,', 1)
            bad = os.path.join(tmp, "bad.json")
            Path(bad).write_text(text, encoding="utf-8")
            run = self.run_cli(bad, "--root", str(REPO), "--out", os.path.join(tmp, "x.html"))
            self.assertEqual(run.returncode, 1)
            self.assertNotIn("Traceback", run.stderr)

    def test_a_write_failure_is_one_line_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            blocker = os.path.join(tmp, "file")
            Path(blocker).write_text("x", encoding="utf-8")
            run = self.run_cli(str(EXAMPLE), "--root", str(REPO), "--out", os.path.join(blocker, "x.html"))
            self.assertEqual(run.returncode, 1)
            self.assertNotIn("Traceback", run.stderr)
            self.assertIn("cannot build", run.stderr)

    def test_a_rebuild_says_it_overwrote_and_leaves_no_temp_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "x.html")
            first = self.run_cli(str(EXAMPLE), "--root", str(REPO), "--out", out)
            second = self.run_cli(str(EXAMPLE), "--root", str(REPO), "--out", out)
            self.assertNotIn("overwrote", first.stdout)
            self.assertIn("overwrote", second.stdout)
            self.assertEqual(os.listdir(tmp), ["x.html"])

    def test_a_relative_out_resolves_against_root_and_outside_the_folder_warns(self):
        with tempfile.TemporaryDirectory() as root:
            for q in load()["questions"]:
                for f in q["evidence"].get("figures", []):
                    dest = Path(root) / f["path"]
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes((REPO / f["path"]).read_bytes())
            run = self.run_cli(str(EXAMPLE), "--root", root, "--out", "pages/x.html")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertTrue((Path(root) / "pages" / "x.html").is_file())
            self.assertIn("outside", run.stderr)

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

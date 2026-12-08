"""Run: python3 hooks/tests/test_analysis_paths.py

hooks/analysis_paths.py: the one resolver for an analysis's runs, current run, numbers, figures and doc."""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import analysis_paths as ap  # noqa: E402


def touch(path, text="x", mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)
    if mtime:
        os.utime(path, (mtime, mtime))


RUN_B = """# run
run: run_20261104_baseline
kind: analysis            # analysis | figures | scratch
status: current           # running | current | side | superseded | failed | scratch

# origin
why: paired titre change day 0 to 28, 8 donors
plan: 596f0693
labeled: 2026-11-04 by run.sh

# links
superseded_by:
notes: rerun of the 20261030 run with the corrected donor table
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.repo)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        self.folder = os.path.join(self.repo, "analysis", "my-study")
        os.makedirs(self.folder)

    def path(self, *parts):
        return os.path.join(self.folder, *parts)


class RunLayout(Base):
    def setUp(self):
        super().setUp()
        now = time.time()
        touch(self.path("outputs", "run_20261001_fit", "RUN.txt"),
              "run: run_20261001_fit\nkind: analysis\nstatus: current\n")
        touch(self.path("outputs", "run_20261001_fit", "02_fit.tsv"), mtime=now - 500)
        touch(self.path("outputs", "run_20261002_fit_v02", "RUN.txt"), "run: x\nkind: analysis\nstatus: running\n")
        touch(self.path("outputs", "run_20261002_fit_v02", "02_fit.tsv"), mtime=now - 400)
        touch(self.path("outputs", "run_20261003_try", "RUN.txt"), "kind: scratch\nstatus: scratch\n")
        touch(self.path("outputs", "run_20261003_try", "x.tsv"), mtime=now - 10)

    def test_runs_listed_with_fields(self):
        found = ap.runs(self.folder)
        self.assertEqual([r["name"] for r in found],
                         ["run_20261001_fit", "run_20261002_fit_v02", "run_20261003_try"])
        self.assertTrue(all(r["layout"] == "run" for r in found))
        self.assertEqual(found[0]["status"], "current")
        self.assertEqual(found[2]["kind"], "scratch")
        self.assertEqual(found[0]["run_txt"]["run"], "run_20261001_fit")

    def test_current_link(self):
        os.symlink("run_20261001_fit", self.path("outputs", "current"))
        run, why = ap.current_run(self.folder)
        self.assertEqual((run["name"], why), ("run_20261001_fit", "current link"))

    def test_current_missing_takes_newest_non_scratch(self):
        run, why = ap.current_run(self.folder)
        self.assertEqual((run["name"], why), ("run_20261002_fit_v02", "newest run"))

    def test_newest_uses_file_mtime_not_folder_mtime(self):
        old = self.path("outputs", "run_20261001_fit")
        os.utime(old, (time.time() + 1000, time.time() + 1000))  # folder looks newest
        self.assertEqual(ap.current_run(self.folder)[0]["name"], "run_20261002_fit_v02")

    def test_current_outside_repository(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside)
        os.symlink(outside, self.path("outputs", "current"))
        self.assertEqual(ap.current_run(self.folder), (None, "outside repository"))

    def test_results_dir_override(self):
        touch(self.path("elsewhere", "run_20260901_a", "RUN.txt"), "kind: figures\nstatus: current\n")
        self.assertEqual([r["name"] for r in ap.runs(self.folder, "elsewhere")], ["run_20260901_a"])
        self.assertEqual(ap.current_run(self.folder, "elsewhere")[0]["name"], "run_20260901_a")

    def test_results_folder_preferred_over_outputs(self):
        touch(self.path("results", "run_20260801_r", "RUN.txt"), "kind: analysis\n")
        self.assertEqual([r["name"] for r in ap.runs(self.folder)], ["run_20260801_r"])

    def test_numbers_precedence(self):
        run = ap.runs(self.folder)[0]
        self.assertIsNone(ap.numbers(self.folder, run))
        touch(self.path("outputs", "numbers.json"), "{}")
        self.assertEqual(ap.numbers(self.folder, run), self.path("outputs", "numbers.json"))
        touch(os.path.join(run["path"], "numbers.json"), "{}")
        self.assertEqual(ap.numbers(self.folder, run), os.path.join(run["path"], "numbers.json"))

    def test_figures_source_data_tables_and_stem(self):
        run = ap.runs(self.folder)[0]
        for sub, name in (("figures", "02_fit.png"), ("figures", "01_a.pdf"), ("source_data", "02_fit.tsv"),
                          ("tables", "02_fit.tsv.gz")):
            touch(os.path.join(run["path"], sub, name))
        self.assertEqual([os.path.basename(f) for f in ap.figures(run)], ["01_a.pdf", "02_fit.png"])
        self.assertEqual(ap.stem(ap.figures(run)[1]), ap.stem(ap.source_data(run)[0]))
        self.assertEqual(ap.stem(ap.tables(run)[0]), "02_fit")


class FlatLayout(Base):
    def test_flat(self):
        touch(self.path("outputs", "03_fx.png"))
        touch(self.path("outputs", "numbers.json"), "{}")
        found = ap.runs(self.folder)
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0]["layout"], found[0]["path"]), ("flat", self.path("outputs")))
        run, why = ap.current_run(self.folder)
        self.assertEqual(why, "flat layout")
        self.assertEqual([os.path.basename(f) for f in ap.figures(run)], ["03_fx.png"])
        self.assertEqual(ap.numbers(self.folder), self.path("outputs", "numbers.json"))

    def test_dotfile_only_outputs_is_not_a_flat_layout(self):
        touch(self.path("outputs", ".gitkeep"))
        self.assertEqual(ap.runs(self.folder), [])
        self.assertEqual(ap.current_run(self.folder), (None, "none"))
        self.assertEqual(ap.base(self.folder), self.path("outputs"))

    def test_nothing(self):
        self.assertEqual(ap.runs(self.folder), [])
        self.assertEqual(ap.current_run(self.folder), (None, "none"))


class StepsLayout(Base):
    def make_steps(self):
        touch(self.path("outputs", "01_valid-tags", "figures", "01_tags.png"))
        touch(self.path("outputs", "01_valid-tags", "source_data", "01_tags.tsv"))
        touch(self.path("outputs", "02b_fit", "figures", "02b_fit.pdf"))
        touch(self.path("outputs", "02b_fit", "tables", "02b_fit.tsv"))
        touch(self.path("outputs", "02b_fit", "figures", ".hidden.png"))
        touch(self.path("outputs", "numbers.json"), "{}")

    def test_steps_only(self):
        self.make_steps()
        found = ap.runs(self.folder)
        self.assertEqual(found, [{"path": self.path("outputs"), "name": "outputs", "run_txt": None,
                                  "kind": "analysis", "status": None, "layout": "steps"}])
        self.assertEqual(ap.current_run(self.folder), (found[0], "steps layout"))
        self.assertEqual(ap.numbers(self.folder, found[0]), self.path("outputs", "numbers.json"))

    def test_steps_with_old_runs(self):
        self.make_steps()
        touch(self.path("outputs", "run_20261001_fit", "RUN.txt"), "kind: analysis\nstatus: current\n")
        touch(self.path("outputs", "run_20261001_fit", "x.tsv"), mtime=time.time() + 100)
        found = ap.runs(self.folder)
        self.assertEqual([r["layout"] for r in found], ["steps", "run"])
        run, why = ap.current_run(self.folder)
        self.assertEqual((run["layout"], why), ("steps", "steps layout"))

    def test_current_link_still_wins(self):
        self.make_steps()
        touch(self.path("outputs", "run_20261001_fit", "RUN.txt"), "kind: analysis\n")
        os.symlink("run_20261001_fit", self.path("outputs", "current"))
        run, why = ap.current_run(self.folder)
        self.assertEqual((run["name"], why), ("run_20261001_fit", "current link"))

    def test_gathers_across_steps(self):
        self.make_steps()
        run = ap.runs(self.folder)[0]
        self.assertEqual(ap.figures(run), [self.path("outputs", "01_valid-tags", "figures", "01_tags.png"),
                                           self.path("outputs", "02b_fit", "figures", "02b_fit.pdf")])
        self.assertEqual(ap.source_data(run), [self.path("outputs", "01_valid-tags", "source_data", "01_tags.tsv")])
        self.assertEqual(ap.tables(run), [self.path("outputs", "02b_fit", "tables", "02b_fit.tsv")])

    def test_rds_only_steps_with_logs_are_steps(self):
        touch(self.path("outputs", "01_prep", "01_prep.rds"))
        touch(self.path("outputs", "01_prep", "logs", "01_prep.log"))
        touch(self.path("outputs", "02_fit", "02_fit.rds"))
        touch(self.path("outputs", "02_fit", "logs", "02_fit.log"))
        self.assertEqual([r["layout"] for r in ap.runs(self.folder)], ["steps"])

    def test_data_folder_with_a_step_like_name_stays_flat(self):
        touch(self.path("outputs", "10x_counts", "matrix.mtx"))
        touch(self.path("outputs", "fig.png"))
        self.assertEqual([r["layout"] for r in ap.runs(self.folder)], ["flat"])

    def test_panels_folder_is_gathered(self):
        touch(self.path("outputs", "01_prep", "logs", "01_prep.log"))
        touch(self.path("outputs", "panels", "figures", "Fig1a.pdf"))
        touch(self.path("outputs", "panels", "source_data", "Fig1a.tsv"))
        run = ap.runs(self.folder)[0]
        self.assertEqual(ap.figures(run), [self.path("outputs", "panels", "figures", "Fig1a.pdf")])
        self.assertEqual(ap.source_data(run), [self.path("outputs", "panels", "source_data", "Fig1a.tsv")])

    def test_non_step_folders_are_not_steps(self):
        touch(self.path("outputs", ".gitkeep"))
        touch(self.path("outputs", "numbers.json"), "{}")
        touch(self.path("outputs", "notes", "a.txt"))
        touch(self.path("outputs", "1_bad", "a.txt"))
        self.assertEqual([r["layout"] for r in ap.runs(self.folder)], ["flat"])

    def test_dotfiles_and_numbers_only_is_not_steps(self):
        touch(self.path("outputs", ".gitkeep"))
        touch(self.path("outputs", "numbers.json"), "{}")
        self.assertNotIn("steps", [r["layout"] for r in ap.runs(self.folder)])
        self.assertNotEqual(ap.current_run(self.folder)[1], "steps layout")

    def test_change_log(self):
        self.assertIsNone(ap.change_log(self.folder))
        self.assertIsNone(ap.last_change(self.folder))
        touch(self.path("logs", "CHANGES.md"), "# Changes\n")
        self.assertEqual(ap.change_log(self.folder), self.path("logs", "CHANGES.md"))
        self.assertIsNone(ap.last_change(self.folder))
        touch(self.path("logs", "CHANGES.md"),
              "# Changes\n\n## 2026-11-12 09:30 abc1234 ok\ntext\n\n"
              "## 2026-11-12 10:05 abc1234 dirty failed\ntext\n")
        self.assertEqual(ap.last_change(self.folder), "## 2026-11-12 10:05 abc1234 dirty failed")
        touch(self.path("logs", "CHANGES.md"), "## 2026-11-12 10:05 b ok\n\n## 2026-11-12 09:30 a ok\n")
        self.assertEqual(ap.last_change(self.folder), "## 2026-11-12 10:05 b ok")


class LayoutMarker(Base):
    MARKER = "layout: steps\nversion: 1\n"

    def marker(self, text=None, where="outputs"):
        touch(self.path(where, ".layout"), self.MARKER if text is None else text)

    def test_marker_with_empty_outputs_is_steps(self):
        self.marker()
        found = ap.runs(self.folder)
        self.assertEqual([r["layout"] for r in found], ["steps"])
        self.assertEqual(found[0]["path"], self.path("outputs"))
        self.assertEqual(ap.current_run(self.folder)[1], "steps layout")
        self.assertEqual(ap.step_dirs(found[0]), [])
        self.assertEqual(ap.figures(found[0]), [])

    def test_marker_with_other_files_is_still_steps(self):
        self.marker()
        touch(self.path("outputs", "numbers.json"), "{}")
        touch(self.path("outputs", "stray.tsv"))
        self.assertEqual([r["layout"] for r in ap.runs(self.folder)], ["steps"])

    def test_marker_then_old_runs(self):
        self.marker()
        touch(self.path("outputs", "run_20260101_old", "RUN.txt"), "run: old\n")
        self.assertEqual([r["layout"] for r in ap.runs(self.folder)], ["steps", "run"])

    def test_garbage_marker_falls_back_to_the_folder_names(self):
        for text in ("\x00\xff not a marker", "", "layout: flat\nversion: 1\n", "layout: steps\nversion: 2\n",
                     "layout: steps\n"):
            with self.subTest(text=text):
                os.makedirs(self.path("outputs"), exist_ok=True)
                with open(self.path("outputs", ".layout"), "wb") as handle:
                    handle.write(text.encode("latin-1"))
                self.assertEqual(ap.runs(self.folder), [])
        touch(self.path("outputs", "01_prep", "tables", "t.tsv"))
        self.assertEqual([r["layout"] for r in ap.runs(self.folder)], ["steps"])  # the heuristic still works

    def test_unreadable_marker_is_ignored(self):
        os.makedirs(self.path("outputs", ".layout"))  # a directory, not a file
        self.assertEqual(ap.runs(self.folder), [])

    def test_current_link_still_wins(self):
        self.marker()
        touch(self.path("outputs", "run_20260101_a", "RUN.txt"), "run: a\n")
        os.symlink(self.path("outputs", "run_20260101_a"), self.path("outputs", "current"))
        entry, reason = ap.current_run(self.folder)
        self.assertEqual((entry["name"], reason), ("run_20260101_a", "current link"))

    def test_marker_in_results(self):
        self.marker(where="results")
        os.makedirs(self.path("outputs"))
        found = ap.runs(self.folder)
        self.assertEqual([r["layout"] for r in found], ["steps"])
        self.assertEqual(found[0]["path"], self.path("results"))

    def test_step_dirs_lists_steps_and_panels_only(self):
        self.marker()
        for name in ("02_fit", "01_prep", "01b_x", "panels", "notes", "1_short"):
            os.makedirs(self.path("outputs", name))
        touch(self.path("outputs", "03_file"))  # a file, not a folder
        os.symlink(self.path("outputs", "01_prep"), self.path("outputs", "04_link"))  # a step kept on scratch
        entry = ap.runs(self.folder)[0]
        want = ["01_prep", "01b_x", "02_fit", "04_link", "panels"]
        self.assertEqual(ap.step_dirs(entry), want)
        self.assertEqual(ap.step_dirs(self.path("outputs")), want)
        self.assertEqual(ap.step_dirs(self.path("missing")), [])


class Docs(Base):
    def test_find_doc(self):
        self.assertIsNone(ap.find_doc(self.folder))
        touch(self.path("README.md"))
        self.assertEqual(ap.find_doc(self.folder), self.path("README.md"))
        touch(self.path("MY_STUDY.md"))
        self.assertEqual(ap.find_doc(self.folder), self.path("MY_STUDY.md"))


class Small(Base):
    def test_run_txt_bad_kind(self):
        touch(self.path("RUN.txt"), "run: r\nkind: model\nstatus: current\n")
        meta = ap.parse_run_txt(self.path("RUN.txt"))
        self.assertIn("kind_error", meta)
        self.assertEqual(meta["status"], "current")
        self.assertEqual(ap.parse_run_txt(self.path("none.txt")), {})

    def test_run_txt_shape_b(self):
        touch(self.path("RUN.txt"), RUN_B)
        self.assertEqual(ap.parse_run_txt(self.path("RUN.txt")), {
            "run": "run_20261104_baseline", "kind": "analysis", "status": "current",
            "why": "paired titre change day 0 to 28, 8 donors", "plan": "596f0693",
            "labeled": "2026-11-04 by run.sh", "superseded_by": "",
            "notes": "rerun of the 20261030 run with the corrected donor table"})
        touch(self.path("Q.txt"), 'why: "a # b" # c\n')
        self.assertEqual(ap.parse_run_txt(self.path("Q.txt"))["why"], '"a # b"')

    def test_roots(self):
        self.assertEqual(ap.repo_root(self.folder), self.repo)
        self.assertIsNone(ap.gate_root(self.folder))
        touch(os.path.join(self.repo, ".mycelium-extra", "gate.json"), "{}")
        self.assertEqual(ap.gate_root(self.folder), self.repo)
        self.assertEqual(ap.living_root(self.folder), self.repo)  # the toplevel when no .living
        os.makedirs(self.path(".living"))
        self.assertEqual(ap.living_root(self.path("code")), self.folder)

    def test_is_analysis_and_source_dir(self):
        bare = self.path("bare_thing")
        os.makedirs(bare)
        self.assertFalse(ap.is_analysis(bare))
        os.makedirs(os.path.join(bare, "scripts"))
        self.assertTrue(ap.is_analysis(bare))
        self.assertEqual(ap.source_dir(bare), os.path.join(bare, "scripts"))
        os.makedirs(os.path.join(bare, "code"))
        self.assertEqual(ap.source_dir(bare), os.path.join(bare, "code"))  # code/ wins
        doc_only = self.path("my-doc")
        touch(os.path.join(doc_only, "MY_DOC.md"), "# d\n")
        self.assertFalse(ap.is_analysis(doc_only))  # a doc alone is a container such as analysis/ideas
        os.makedirs(os.path.join(doc_only, "outputs"))
        self.assertTrue(ap.is_analysis(doc_only))
        self.assertIsNone(ap.source_dir(doc_only))
        readme_only = self.path("readme_only")
        touch(os.path.join(readme_only, "README.md"), "# d\n")
        self.assertFalse(ap.is_analysis(readme_only))

    def test_manifest_status_reads_prose_yaml_and_table_forms(self):
        top = os.path.join(self.repo, "analysis")
        touch(os.path.join(top, "ANALYSIS_MANIFEST.md"), (
            "# Manifest\n\n## alpha\n\n**Path**: `analysis/alpha/`\n**Status**: active \u2014 ran 2026-08-07\n\n"
            "### beta\n```yaml\nname: beta\nstatus: archived\n```\n\n"
            "| Path | Status |\n|---|---|\n| analysis/gamma | draft |\n| analysis/delta | |\n\n"
            "## epsilon\n\nText with no status.\n"))
        for name in ("alpha", "beta", "gamma", "delta", "epsilon", "zeta"):
            os.makedirs(os.path.join(top, name), exist_ok=True)
        got = {n: ap.manifest_status(os.path.join(top, n), self.repo)
               for n in ("alpha", "beta", "gamma", "delta", "epsilon", "zeta")}
        self.assertEqual(got, {"alpha": "listed: active", "beta": "listed: archived", "gamma": "listed: draft",
                               "delta": "listed", "epsilon": "listed", "zeta": "not listed"})

    def test_manifest_status_in_progress_and_cross_references(self):
        top = os.path.join(self.repo, "analysis")
        touch(os.path.join(top, "ANALYSIS_MANIFEST.md"), (
            "## alpha\n\n**Path**: `analysis/alpha/`\n**Status**: in progress (since May)\n\n"
            "## beta\n\n**Path**: `analysis/beta/`\n**Status**: active\nSee `analysis/ideas/2026-07-17-x/`.\n"))
        for name in ("alpha", "beta", "ideas"):
            os.makedirs(os.path.join(top, name), exist_ok=True)
        self.assertEqual(ap.manifest_status(os.path.join(top, "alpha"), self.repo), "listed: in progress")
        self.assertEqual(ap.manifest_status(os.path.join(top, "ideas"), self.repo), "not listed")
        self.assertEqual(ap.manifest_status(os.path.join(top, "beta"), self.repo), "listed: active")

    def test_manifest_status_without_a_manifest_or_a_prefix_match(self):
        top = os.path.join(self.repo, "analysis")
        os.makedirs(os.path.join(top, "alpha"))
        self.assertEqual(ap.manifest_status(os.path.join(top, "alpha"), self.repo), "not listed")
        touch(os.path.join(top, "ANALYSIS_MANIFEST.md"), "## alpha-long\n**Status**: active\n")
        self.assertEqual(ap.manifest_status(os.path.join(top, "alpha"), self.repo), "not listed")  # a longer name

    def test_fill_read_sha(self):
        touch(self.path("t.txt"), "a @@X@@ b")
        self.assertEqual(ap.fill(ap.read(self.path("t.txt")), {"X": "1"}), "a 1 b")
        self.assertEqual(ap.sha256_file(self.path("t.txt")), hashlib.sha256(b"a @@X@@ b").hexdigest())


if __name__ == "__main__":
    unittest.main()

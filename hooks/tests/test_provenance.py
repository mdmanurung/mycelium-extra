"""Fault injection checks both saved bytes and independently computed completion hashes."""

import hashlib
import json
import multiprocessing
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import provenance as p


def build(folder, digest, text):
    names = ["{}-{}.{}".format(prefix, digest, ext) for prefix, ext in
             (("plan", "md"), ("receipts", "jsonl"), ("outputs", "tsv"),
              ("verify", "md"), ("lint", "txt"))]
    for name in names:
        p.atomic(os.path.join(folder, name), text)
    index = os.path.join(folder, "PROVENANCE.md")
    previous = ""
    if os.path.exists(index):
        with open(index) as handle:
            previous = "".join(line for line in handle if not line.startswith("| " + digest + " |"))
    p.atomic(index, previous + "| {} | {} |\n".format(digest, text))
    return names + ["PROVENANCE.md"]


def publish(folder, digest, text):
    p.publish(folder, digest, lambda stage: build(stage, digest, text))


class ProvenanceTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.folder)

    def verify_bytes(self, digest, text):
        self.assertEqual(p.bundle_state(self.folder, digest), "complete")
        value = p.load(os.path.join(self.folder, "complete-" + digest + ".json"))
        for name, expected in value["sha256"].items():
            with open(os.path.join(self.folder, name), "rb") as handle:
                data = handle.read()
            self.assertEqual(data, text.encode())
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)

    def test_interrupt_every_publication_stage(self):
        stages = ["staged", "pending", "lint-aaaaaaaa.txt", "outputs-aaaaaaaa.tsv",
                  "plan-aaaaaaaa.md", "receipts-aaaaaaaa.jsonl", "verify-aaaaaaaa.md",
                  "complete-aaaaaaaa.json", "PROVENANCE.md", "done"]
        for stage in stages:
            publish(self.folder, "aaaaaaaa", "old")
            def fault(at):
                if at == stage:
                    raise RuntimeError("interruption")
            with self.assertRaises(RuntimeError):
                p.publish(self.folder, "aaaaaaaa", lambda f: build(f, "aaaaaaaa", "new"), fault)
            expected = "new" if stage in ("PROVENANCE.md", "done") else "old"
            if stage not in ("staged", "done"):
                self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "interrupted")
            with p.locked(os.path.join(self.folder, ".publish.lock")):
                p.recover(self.folder)
                p.recover(self.folder)
            self.verify_bytes("aaaaaaaa", expected)

    def test_first_save_interruption_restores_absence(self):
        def fail(stage):
            if stage == "receipts-aaaaaaaa.jsonl":
                raise RuntimeError()
        with self.assertRaises(RuntimeError):
            p.publish(self.folder, "aaaaaaaa", lambda f: build(f, "aaaaaaaa", "new"), fail)
        p.recover(self.folder)
        self.assertFalse(os.path.exists(os.path.join(self.folder, "receipts-aaaaaaaa.jsonl")))

    def test_legacy_preserved_and_ambiguous_damage_retained(self):
        build(self.folder, "aaaaaaaa", "legacy")
        self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "legacy")
        def fail(stage):
            if stage == "pending":
                raise RuntimeError()
        with self.assertRaises(RuntimeError):
            p.publish(self.folder, "aaaaaaaa", lambda f: build(f, "aaaaaaaa", "new"), fail)
        p.atomic(os.path.join(self.folder, "plan-aaaaaaaa.md"), "external edit")
        with self.assertRaisesRegex(ValueError, "recovery gap"):
            p.recover(self.folder)
        self.assertTrue(os.path.exists(os.path.join(self.folder, ".transactions", "pending.json")))
        self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "interrupted")

    def test_competing_same_and_different_plan_writers(self):
        jobs = [multiprocessing.get_context("fork").Process(target=publish, args=(self.folder, digest, text))
                for digest, text in (("aaaaaaaa", "one"), ("bbbbbbbb", "two"),
                                     ("aaaaaaaa", "three"), ("cccccccc", "four"))]
        for job in jobs:
            job.start()
        for job in jobs:
            job.join(10)
            self.assertEqual(job.exitcode, 0)
        for digest in ("aaaaaaaa", "bbbbbbbb", "cccccccc"):
            self.assertEqual(p.bundle_state(self.folder, digest), "complete")
        with open(os.path.join(self.folder, "PROVENANCE.md")) as handle:
            lines = handle.readlines()
        self.assertEqual(len(lines), 3)

    def test_corrupt_completion_or_member_is_never_complete(self):
        publish(self.folder, "aaaaaaaa", "old")
        p.atomic(os.path.join(self.folder, "plan-aaaaaaaa.md"), "changed")
        self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "interrupted")
        p.atomic(os.path.join(self.folder, "complete-aaaaaaaa.json"), "[]")
        self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "interrupted")

    def test_the_completion_marker_carries_schema_version_1(self):  # UD-63
        publish(self.folder, "aaaaaaaa", "text")
        value = p.load(os.path.join(self.folder, "complete-aaaaaaaa.json"))
        self.assertEqual(value["schema_version"], 1)
        self.assertEqual(sorted(value), ["hash", "index_row", "schema_version", "sha256"])
        self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "complete")

    def test_a_marker_written_before_the_key_is_still_complete(self):  # the 0.39.1 marker has no schema_version
        publish(self.folder, "aaaaaaaa", "text")
        path = os.path.join(self.folder, "complete-aaaaaaaa.json")
        value = p.load(path)
        del value["schema_version"]
        p.record(path, value)
        self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "complete")
        publish(self.folder, "aaaaaaaa", "text")  # a second save over it publishes and gains the key
        self.assertEqual(p.load(path)["schema_version"], 1)

    def test_a_crlf_index_survives_backup_and_recovery(self):
        # RS-03 (R2b-S3): a text-mode copy turned CRLF into LF, so the backup no longer matched its recorded hash
        publish(self.folder, "aaaaaaaa", "one")
        index = os.path.join(self.folder, "PROVENANCE.md")
        with open(index, "rb") as handle:
            lf = handle.read()
        crlf = lf.replace(b"\n", b"\r\n")
        with open(index, "wb") as handle:
            handle.write(crlf)

        class Crash(Exception):
            pass

        def fault(stage):
            if stage == "PROVENANCE.md":  # after the index was replaced, before the pending marker is cleared
                raise Crash(stage)

        with self.assertRaises(Crash):
            p.publish(self.folder, "bbbbbbbb", lambda stage: build(stage, "bbbbbbbb", "two"), fault)
        self.assertEqual(p.bundle_state(self.folder, "bbbbbbbb"), "interrupted")
        p.recover(self.folder)  # raised "damaged staged/previous member" before the fix
        p.publish(self.folder, "cccccccc", lambda stage: build(stage, "cccccccc", "three"))
        self.assertEqual(p.bundle_state(self.folder, "cccccccc"), "complete")
        p.copy(index, index + ".copy")
        with open(index, "rb") as a, open(index + ".copy", "rb") as b:
            self.assertEqual(a.read(), b.read())
    # stress finding 16/38: the bundle is bytes, and a shared file follows the umask

    def raw_build(self, digest, data):
        """A builder that writes members the way verify does (open + write, no temp file), as raw bytes."""
        def build_raw(stage):
            names = ["{}-{}.{}".format(prefix, digest, ext) for prefix, ext in
                     (("plan", "md"), ("receipts", "jsonl"), ("outputs", "tsv"),
                      ("verify", "md"), ("lint", "txt"))]
            for name in names:
                with open(os.path.join(stage, name), "wb") as handle:
                    handle.write(data)
            index = os.path.join(stage, "PROVENANCE.md")  # verify appends its row to the index it was handed
            with open(index, "ab" if os.path.exists(index) else "wb") as handle:
                handle.write(b"| " + digest.encode() + b" | row |\n")
            return names + ["PROVENANCE.md"]
        return build_raw

    def test_crlf_lone_cr_and_non_utf8_bytes_are_published_unchanged(self):
        data = b"line one\r\nline two\rline \xff three\r\n"
        p.publish(self.folder, "aaaaaaaa", self.raw_build("aaaaaaaa", data))
        self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "complete")
        for name in ("plan-aaaaaaaa.md", "outputs-aaaaaaaa.tsv"):
            with open(os.path.join(self.folder, name), "rb") as handle:
                self.assertEqual(handle.read(), data)
        # a second save of the same plan recovers nothing and still matches
        p.publish(self.folder, "aaaaaaaa", self.raw_build("aaaaaaaa", data))
        self.assertEqual(p.bundle_state(self.folder, "aaaaaaaa"), "complete")

    def test_a_non_utf8_index_does_not_stop_a_later_save(self):
        with open(os.path.join(self.folder, "PROVENANCE.md"), "wb") as handle:
            handle.write(b"# Provenance\n| bbbbbbbb | caf\xe9 |\n")
        p.publish(self.folder, "cccccccc", self.raw_build("cccccccc", b"x"))
        self.assertEqual(p.bundle_state(self.folder, "cccccccc"), "complete")
        with open(os.path.join(self.folder, "PROVENANCE.md"), "rb") as handle:
            self.assertIn(b"caf\xe9", handle.read())

    def test_bundle_files_follow_the_umask(self):
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        publish(self.folder, "aaaaaaaa", "text")
        for name in os.listdir(self.folder):
            if os.path.isfile(os.path.join(self.folder, name)) and not name.startswith("."):
                self.assertEqual(os.stat(os.path.join(self.folder, name)).st_mode & 0o777, 0o644, name)

    def test_state_files_stay_private_by_default(self):  # control: only bundle files follow the umask
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        target = os.path.join(self.folder, "state.json")
        p.atomic(target, "{}")
        self.assertEqual(os.stat(target).st_mode & 0o777, 0o600)

    def test_tsv_cells_round_trip_tab_newline_cr_and_backslash(self):
        for name in ("plain.txt", "a\tb", "new\nline", "cr\rhere", "back\\slash", "\\n literal", "m\\\nixed\t"):
            cell = p.tsv_cell(name)
            self.assertNotRegex(cell, r"[\t\n\r]")
            self.assertEqual(p.tsv_value(cell), name)
        self.assertEqual(p.tsv_value("old\\path\\x"), "old\\path\\x")  # a legacy backslash name stays as written


if __name__ == "__main__":
    unittest.main()

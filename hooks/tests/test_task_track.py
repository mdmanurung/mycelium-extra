"""Run: python3 hooks/tests/test_task_track.py

End to end in temporary git repositories: the tracker as the host runs it (event JSON on stdin).
"""

import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TRACK = os.path.join(PLUGIN, "hooks", "task_track.py")
TODAY = datetime.date.today().isoformat()


class TrackerTest(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "init")

    def git(self, *args):
        return subprocess.run(["git", "-C", self.root] + list(args), check=True, stdout=subprocess.PIPE,
                              universal_newlines=True).stdout

    def hook(self, action, **event):
        event.setdefault("cwd", self.root)
        event.setdefault("session_id", "s1")
        out = subprocess.run([sys.executable, TRACK, action], input=json.dumps(event), stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stderr, "")
        return json.loads(out.stdout) if out.stdout.strip() else {}

    def say(self, text, **event):
        return self.hook("prompt", prompt=text, **event)

    def put(self, name, text):
        path = os.path.join(self.root, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def get(self, name):
        with open(os.path.join(self.root, name), encoding="utf-8") as handle:
            return handle.read()

    def edit(self, name, text="x\n", **event):
        return self.hook("post", tool_name="Write", tool_input={"file_path": self.put(name, text)}, **event)

    def ran(self, command, failed=False, **event):
        return self.hook("post", tool_name="Bash", tool_input={"command": command},
                         hook_event_name="PostToolUseFailure" if failed else "PostToolUse", **event)

    def tasks(self):
        return sorted(glob.glob(os.path.join(self.root, "todo", "*.md")))

    def task(self):
        paths = self.tasks()
        self.assertEqual(len(paths), 1, paths)
        return os.path.relpath(paths[0], self.root)

    def fill(self, boxes, result="Retries three times.", needs="nothing"):
        name = self.task()
        text = self.get(name)
        text = text.replace("## Checklist\n", "## Checklist\n" + boxes + "\n", 1)
        text = text.replace("**Result:**", "**Result:** " + result).replace("**Needs you:**", "**Needs you:** " + needs)
        self.put(name, text)

    def day(self):
        return self.get("labbook/{}.md".format(TODAY))

    def test_a_question_files_nothing(self):
        self.say("what does this function do exactly")
        self.assertEqual(self.ran("ls"), {})
        self.assertEqual(self.hook("stop"), {})
        self.assertEqual(self.tasks(), [])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_first_edit_files_the_request_and_short_replies_do_not_replace_it(self):
        self.say("make the downloader retry on errors")
        self.say("go")
        reply = self.edit("src/download.py")
        self.assertIn("A task file was filed", reply["hookSpecificOutput"]["additionalContext"])
        text = self.get(self.task())
        self.assertIn('Request: "make the downloader retry on errors"', text)
        self.assertRegex(text, r"Status: open · Filed {} \d\d:\d\d · Finished —".format(TODAY))
        self.assertTrue(self.task().startswith("todo/" + TODAY + "-make-the-downloader"))
        self.assertEqual(self.git("status", "--porcelain"), "?? src/\n")  # todo/ and the state are excluded

    def test_a_shell_change_files_a_task(self):
        self.say("generate the table for the report")
        self.put("table.tsv", "a\n")
        self.ran("python make.py")
        self.assertIn("python make.py", self.get(".mycelium-extra/tasks/{}.log.jsonl".format(
            os.path.basename(self.task())[:-3])))

    def test_a_read_only_command_files_nothing_and_a_redirect_does(self):
        self.say("show me the table for the report")
        self.put("table.tsv", "a\n")
        self.ran("cat table.tsv")
        self.assertEqual(self.tasks(), [])
        self.ran("cat table.tsv > copy.tsv")
        self.assertEqual(len(self.tasks()), 1)

    def test_compiled_files_are_not_listed_and_a_quoted_semicolon_is_not_a_chain(self):
        self.say("make the downloader retry on errors")
        self.edit("src/a.py")
        self.put("__pycache__/a.cpython-312.pyc", "x")
        self.ran("python3 -c 'import a; print(a)'")
        self.ran("pytest -q | tail -3")
        self.fill("1. [x] Retry (E2, E3)")
        self.hook("stop")
        text = self.get(self.task())
        self.assertNotIn(".pyc", text)
        self.assertIn("print(a)'`, ok\n", text)
        self.assertIn("tail -3`, ok (pipeline", text)

    def test_an_interrupted_or_backgrounded_command_proves_nothing(self):
        self.say("make the downloader retry on errors")
        self.edit("src/a.py")
        bash = {"tool_name": "Bash", "hook_event_name": "PostToolUse", "tool_input": {"command": "pytest -q"}}
        for response in ({"interrupted": True}, {"backgroundTaskId": "b1"}, {"exit_code": 2}):
            reply = self.hook("post", tool_response=response, **bash)
            self.assertNotIn("(recorded)", reply["hookSpecificOutput"]["additionalContext"], response)
        self.fill("1. [x] Retry (E2)\n2. [x] More (E3)\n3. [x] Last (E4)")
        reason = self.hook("stop")["reason"]
        for number in "123":
            self.assertIn("box " + number, reason)

    def test_an_armed_handoff_silences_the_task_list(self):
        self.say("make the downloader retry on errors")
        self.edit("src/a.py")
        self.assertIn("Open tasks", self.hook("start", session_id="s2")["hookSpecificOutput"]["additionalContext"])
        self.put(".mycelium-extra/resume.json", json.dumps({"state": "armed"}))
        self.assertEqual(self.hook("start", session_id="s2"), {})

    def test_a_background_ampersand_or_a_negation_proves_nothing(self):
        self.say("make the downloader retry on errors")
        self.edit("src/a.py")
        for command in ("pytest -q &", "! pytest -q"):
            self.assertIn("result unknown", self.ran(command)["hookSpecificOutput"]["additionalContext"], command)
        for command in ("pytest -q 2>&1", "make && pytest", "pytest &> log.txt", "echo 'a & b'"):
            self.assertIn("(recorded)", self.ran(command)["hookSpecificOutput"]["additionalContext"], command)

    def test_the_tracker_never_rewrites_the_git_index(self):
        # a `git status` that refreshes the index holds .git/index.lock; killed on timeout it leaves the lock behind
        path = self.put("a.txt", "a\n")
        self.git("add", "a.txt")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "a")
        os.utime(path, (1, 1))  # same content, other time: a locking status would rewrite the index
        index = os.path.join(self.root, ".git", "index")
        before = os.stat(index).st_mtime_ns
        self.say("make the downloader retry on errors")
        self.edit("src/a.py")
        self.hook("stop")
        self.assertEqual(os.stat(index).st_mtime_ns, before)

    def test_reading_the_log_with_a_redirect_is_allowed(self):
        for command in ("ls .mycelium-extra/tasks 2>/dev/null", "cat .mycelium-extra/tasks/a.log.jsonl > /tmp/copy",
                        "grep -c ok .mycelium-extra/tasks/a.log.jsonl 2>&1", "rm x; ls .mycelium-extra/tasks"):
            self.assertEqual(self.hook("pre", tool_name="Bash", tool_input={"command": command}), {}, command)
        for command in ("echo x >.mycelium-extra/tasks/off", "sed -i s/a/b/ .mycelium-extra/tasks/a.log.jsonl",
                        "true && tee -a .mycelium-extra/tasks/a.log.jsonl"):
            reply = self.hook("pre", tool_name="Bash", tool_input={"command": command})
            self.assertEqual(reply["hookSpecificOutput"]["permissionDecision"], "deny", command)

    def test_changes_in_the_trackers_own_folders_file_nothing(self):
        self.say("park this idea for later please")
        self.edit("todo/idea.md")
        self.edit(".living/learnings.md")
        self.assertEqual(self.tasks(), [os.path.join(self.root, "todo", "idea.md")])

    def test_unproven_tick_blocks_once(self):
        self.say("make the downloader retry on errors")
        self.edit("src/download.py")
        self.ran("pytest -k retry", failed=True)
        self.fill("1. [x] Retry on 503 (E2)")
        first = self.hook("stop")
        self.assertEqual(first["decision"], "block")
        self.assertIn("box 1", first["reason"])
        self.assertEqual(self.hook("stop"), {})
        self.assertIn("FAILED", self.get(self.task()))

    def test_an_empty_task_blocks_once(self):
        self.say("make the downloader retry on errors")
        self.edit("src/download.py")
        self.assertIn("no checklist", self.hook("stop")["reason"])
        self.assertEqual(self.hook("stop"), {})

    def test_proven_task_closes_with_dates_links_and_a_notebook_entry(self):
        self.say("make the downloader retry on errors")
        self.edit("src/download.py")
        self.ran("pytest -q")
        self.fill("1. [x] Retry on 503 (E2)")
        self.assertIn("task done", self.hook("stop")["systemMessage"])
        text = self.get(self.task())
        self.assertRegex(text, r"Status: done · Filed [\d-]+ \d\d:\d\d · Finished [\d-]+ \d\d:\d\d")
        self.assertIn("- [src/download.py](../src/download.py)", text)
        self.assertIn("- E2 `pytest -q`, ok", text)
        self.assertNotIn("## Did not work", text)
        self.assertNotIn("**Next:**", text)
        self.assertIn("Result: Retries three times.", self.day())
        index = self.get("labbook/README.md")
        self.assertIn("[{0}]({0}.md)".format(TODAY), index)
        self.edit("src/other.py")  # a change after done files the next task
        self.assertEqual(len(self.tasks()), 2)

    def test_second_request_joins_the_open_task_and_a_new_session_resumes_it(self):
        self.say("make the downloader retry on errors")
        self.edit("src/a.py")
        self.say("also log every retry to a file")
        self.edit("src/b.py")
        self.assertIn('Also asked: "also log every retry to a file"', self.get(self.task()))
        self.fill("1. [ ] Retry on 503", result="", needs="")
        out = self.hook("start", session_id="s2")["hookSpecificOutput"]["additionalContext"]
        self.assertIn("next: 1 Retry on 503", out)

    def test_a_parallel_session_gets_its_own_task(self):
        self.say("make the downloader retry on errors")
        self.edit("src/a.py")
        self.say("rewrite the readme introduction please", session_id="s2")
        self.edit("README.md", session_id="s2")
        self.assertEqual(len(self.tasks()), 2)

    def test_accept_keeps_the_agent_going_until_waiting(self):
        self.say("make the downloader retry on errors")
        self.edit("src/a.py")
        self.fill("1. [ ] Retry on 503", result="", needs="")
        self.assertEqual(self.hook("stop"), {})  # not accepted: an open box is fine
        reply = self.say("accept")
        self.assertIn("push, merge or delete", reply["hookSpecificOutput"]["additionalContext"])
        self.assertIn("accepted this checklist", self.hook("stop")["reason"])
        name = self.task()
        self.put(name, self.get(name).replace("Status: open", "Status: waiting"))
        self.assertEqual(self.hook("stop"), {})
        self.assertIn("(waiting)", self.day())

    def test_note_is_kept_verbatim_and_secrets_are_not(self):
        self.say("note: PI wants donor 3 dropped?  token=abc123def")
        self.assertIn("PI wants donor 3 dropped?  token=<redacted>", self.day())
        self.say("use API_KEY=supersecretvalue in the downloader config")
        self.edit("src/a.py")
        self.ran("curl -H 'Authorization: Bearer zzzz' x")
        everything = self.get(self.task()) + self.get(".mycelium-extra/tasks/{}.log.jsonl".format(
            os.path.basename(self.task())[:-3]))
        self.assertNotIn("supersecretvalue", everything)
        self.assertNotIn("zzzz", everything)

    def test_tracker_off_and_on(self):
        self.say("tracker off")
        self.say("make the downloader retry on errors")
        self.assertEqual(self.edit("src/a.py"), {})
        self.assertEqual(self.tasks(), [])
        self.say("tracker on")
        self.say("make the downloader retry on errors")
        self.edit("src/b.py")
        self.assertEqual(len(self.tasks()), 1)

    def test_the_agent_cannot_write_the_log(self):
        for event in ({"tool_name": "Write", "tool_input": {"file_path": ".mycelium-extra/tasks/off"}},
                      {"tool_name": "Bash", "tool_input": {"command": "echo x >> .mycelium-extra/tasks/a.log.jsonl"}},
                      {"tool_name": "Bash", "tool_input": {"command": "rm -r .mycelium-extra/tasks"}}):
            self.assertEqual(self.hook("pre", **event)["hookSpecificOutput"]["permissionDecision"], "deny", event)
        self.assertEqual(self.hook("pre", tool_name="Bash",
                                   tool_input={"command": "cat .mycelium-extra/tasks/a.log.jsonl"}), {})

    def test_mycelium_project_commits_todo_and_r_package_ignores_it(self):
        os.makedirs(os.path.join(self.root, ".living"))
        self.put("DESCRIPTION", "Package: x\n")
        self.say("make the downloader retry on errors")
        self.edit("R/a.R")
        self.assertIn("todo/", self.git("status", "--porcelain"))
        self.assertIn("^todo$", self.get(".Rbuildignore"))

    def test_outside_a_project_nothing_happens(self):
        plain = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, plain)
        self.say("make the downloader retry on errors", cwd=plain)
        self.assertEqual(os.listdir(plain), [])

    def test_weekly_draft_once(self):
        monday = datetime.date.today() - datetime.timedelta(days=datetime.date.today().weekday() + 7)
        self.put("labbook/{}.md".format(monday), "# d\n\n## 10:00 Retry (done)\n\n- Result: works\n")
        os.makedirs(os.path.join(self.root, ".mycelium-extra", "tasks"))
        out = self.hook("start")["hookSpecificOutput"]["additionalContext"]
        name = re.search(r"labbook/week-\S+\.md", out).group(0)
        self.assertIn("- Result: works", self.get(name))
        self.assertEqual(self.hook("start"), {})

    def test_bad_input_is_silent_on_stdout(self):
        out = subprocess.run([sys.executable, TRACK, "post"], input="not json", stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual((out.returncode, out.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()

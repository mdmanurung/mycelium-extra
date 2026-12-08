"""Run: python3 hooks/tests/test_gate_scan_fixes.py

Regression tests for the gate findings in docs/archive/roadmap/13-function-audit.md: the spellings an
honest agent types (command substitution, a wrapper's unknown options, `cd` options, stdin code)
must be read like their plain form, and the look-alikes must stay allowed.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "..", "gate.py")
LAUNCHER = os.path.join(HERE, "..", "gate_run.py")
sys.path.insert(0, os.path.join(HERE, ".."))
import gate  # noqa: E402

PLAN = "## Plan\n| 1 | run `analysis/x.py` | repo | check |\n\nPlan status: READY"


class ScanFixTest(unittest.TestCase):
    entry = GATE

    def setUp(self):
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        for key in ("CONDA_DEFAULT_ENV", "CONDA_PREFIX", "VIRTUAL_ENV", "PIXI_ENVIRONMENT_NAME"):
            os.environ.pop(key, None)
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home)
        os.environ["HOME"] = home
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        os.makedirs(os.path.join(self.root, ".mycelium-extra"))
        self.config({})

    def config(self, data):
        with open(os.path.join(self.root, ".mycelium-extra", "gate.json"), "w") as handle:
            json.dump(data, handle)

    def hook(self, event, payload, cwd=None, session="s1"):
        payload = dict(payload, session_id=session, cwd=cwd or self.root)
        proc = subprocess.Popen([sys.executable, self.entry, event], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out, err = proc.communicate(json.dumps(payload).encode("utf-8"))
        self.assertEqual(proc.returncode, 0, err)
        return json.loads(out.decode("utf-8")) if out.strip() else None

    def bash(self, command, cwd=None):
        return self.hook("tool", {"tool_name": "Bash", "tool_input": {"command": command}}, cwd)

    def denied(self, result):
        return bool(result) and result.get("hookSpecificOutput", {}).get("permissionDecision") == "deny"

    def test_ansi_c_escapes_name_the_same_unapproved_script(self):
        for operand in [r"$'analys\151s/x.py'", r"$'\x61nalysis/x.py'", r"$'analysis/\170.py'",
                        r"$'\u0061nalysis/x.py'", r"$'\U00000061nalysis/x.py'",
                        r"$'analysis/x.py\0ignored'", r"$'analysis/it\'s.py'",
                        r"$'analysis/\cA.py'", r"$'analysis/\xff.py'"]:
            self.assertTrue(self.denied(self.bash("python " + operand)), operand)
        self.assertEqual(gate.tokenize(r"python $'analys\151s/x.py'"), ["python", "analysis/x.py"])
        self.assertEqual(gate.tokenize(r"echo $'it\'s café'"), ["echo", "it's café"])
        for command in [r"echo $'python analys\151s/x.py'", r"python $'tools/\170.py'"]:
            self.assertIsNone(self.bash(command), command)

    def test_ionice_and_setsid_wrappers_do_not_hide_the_run(self):
        for wrapper in ["ionice", "ionice -c 3", "ionice --class idle", "ionice -c2 -n7",
                        "ionice -t", "setsid", "setsid -f", "setsid --wait",
                        "setsid ionice -c 3", "/usr/bin/setsid /usr/bin/ionice -c 3"]:
            self.assertTrue(self.denied(self.bash(wrapper + " python analysis/x.py")), wrapper)
            self.assertIsNone(self.bash(wrapper + " echo analysis/x.py"), wrapper)

    @unittest.skipUnless(shutil.which("bash"), "Bash required for ANSI-C equivalence")
    def test_supported_ansi_c_literals_match_bash_bytes(self):
        for operand in [r"$'analys\151s/x.py'", r"$'\x61nalysis/x.py'", r"$'\u0061nalysis/x.py'",
                        r"$'\U00000061nalysis/x.py'", r"$'analysis/x.py\0ignored'",
                        r"$'it\'s café'", r"$'a\nb\tc\\d'", r"pre$'\141'post"]:
            actual = subprocess.check_output(["bash", "-c", "printf '%s' " + operand])
            self.assertEqual(gate.tokenize(operand), [actual.decode("utf-8")], operand)

    # C0: command substitution runs the command inside it
    def test_command_substitution_is_read(self):
        for command in [
            "x=$(Rscript analysis/x.R)",
            'echo "$(python analysis/x.py)"',
            "x=`Rscript analysis/x.R`",
            "echo start && x=$(python analysis/x.py) && echo done",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in ["echo $(date)", "x=$(pwd) && echo $x", "echo `date`"]:
            self.assertIsNone(self.bash(command), command)

    # C1: a heredoc or a pipe into a shell runs that text as code
    def test_stdin_code_is_read(self):
        for command in [
            "bash <<EOF\nRscript analysis/x.R\nEOF",
            "bash <<'EOF'\nRscript analysis/x.R\nEOF",
            "cat <<EOF | bash\nRscript analysis/x.R\nEOF",
            "echo 'Rscript analysis/x.R' | bash",
            "sh -s <<EOF\npython analysis/x.py\nEOF",
            # UD-01 (RB-01): a heredoc into a non-shell runner is its inline code, read like `-c`
            "Rscript - <<EOF\nsource('analysis/x.R')\nEOF",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in [
            "cat > notes.md <<EOF\nRscript analysis/x.R\nEOF",  # data written to a file, not run
            "cat <<'END OF FILE'\nRscript analysis/x.R\nEND OF FILE",
            "echo hello | grep bash",
            "python3 - <<EOF\nimport os\nEOF",
            # another language's stdin is not shell: scanning it as shell would deny plain data
            "echo \"open('analysis/x.py','w')\" | python3",
        ]:
            self.assertIsNone(self.bash(command), command)

    # C2: `env VAR=/path ...` names a variable, not the command
    def test_env_assignment_value_is_not_the_command(self):
        for command in [
            "env VAR=/tmp/x python analysis/x.py",
            "env A=/tmp/a B=/tmp/b python analysis/x.py",
            "FOO=/tmp/x python analysis/x.py",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in ["env VAR=/tmp/x true", "FOO=/tmp/x true"]:
            self.assertIsNone(self.bash(command), command)

    # C3: a wrapper's unknown options do not hide the run behind them
    def test_srun_unknown_options_do_not_hide_the_run(self):
        for command in [
            "srun --unknown1 x --unknown2 y python analysis/x.py",
            "srun --mpi=pmix --unknown python analysis/x.py",
            "srun -q --unknown x python analysis/x.py",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        self.assertIsNone(self.bash("srun --unknown1 x true"))

    # C4: `cd` options come before the folder
    def test_cd_options_do_not_hide_the_folder(self):
        for command in [
            "cd -P analysis && python x.py",
            "cd -- analysis && python x.py",
            "cd -L analysis && python x.py",
            "cd -P -- analysis && python x.py",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        self.assertIsNone(self.bash("cd -P -- tools && python y.py"))

    # C5: a line continuation joins the command with its path
    def test_line_continuation_is_not_a_separator(self):
        self.assertTrue(self.denied(self.bash("python \\\nanalysis/x.py")))
        self.assertTrue(self.denied(self.bash("Rscript \\\n  analysis/x.R")))
        self.assertIsNone(self.bash("echo hi \\\nthere"))

    # C7: every redirect form and `sed --in-place`
    def test_state_folder_writes_are_read(self):
        for command in [
            "echo hi >| .mycelium-extra/receipts.jsonl",
            "echo hi >& .mycelium-extra/receipts.jsonl",
            "echo hi &> .mycelium-extra/receipts.jsonl",
            "echo hi 1>&2 .mycelium-extra/receipts.jsonl",
            "sed --in-place s/a/b/ .mycelium-extra/gate.json",
            "sed --in-place=.bak s/a/b/ .mycelium-extra/gate.json",
            "sed -i s/a/b/ .mycelium-extra/gate.json",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in ["cat .mycelium-extra/gate.json", "echo hi >| /tmp/notes.txt",
                        "sed --in-place s/a/b/ notes.md"]:
            self.assertIsNone(self.bash(command), command)

    # C8: package-manager runners are wrappers
    def test_package_manager_runners_are_wrappers(self):
        for command in [
            "poetry run python analysis/x.py",
            "pipx run python analysis/x.py",
            "rye run python analysis/x.py",
            "pdm run python analysis/x.py",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in ["poetry install", "pipx list", "pdm add pandas"]:
            self.assertIsNone(self.bash(command), command)

    # C9: `python -m <gated command>`
    def test_python_dash_m_reads_gated_commands(self):
        for command in ["python3 -m snakemake", "python -m snakemake.cli", "python3 -m sbatch"]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in ["python3 -m pytest tests", "python3 -m pip list"]:
            self.assertIsNone(self.bash(command), command)

    # C10: a bare folder name after a folder change names a folder
    def test_inline_code_bare_folder_names(self):
        for command in [
            "Rscript -e \"setwd('analysis'); source('x.R')\"",
            "python3 -c \"import os; os.chdir('analysis'); exec(open('x.py').read())\"",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        self.assertIsNone(self.bash("Rscript -e \"setwd('tools'); source('y.R')\""))

    # C11: a quoted heredoc delimiter may hold spaces
    def test_quoted_heredoc_delimiter_with_spaces(self):
        self.assertTrue(self.denied(self.bash("cat <<'END OF FILE'\ntext\nEND OF FILE\nRscript analysis/x.R")))
        self.assertIsNone(self.bash("cat <<'END OF FILE'\nRscript analysis/x.R\nEND OF FILE"))

    # C12: a subshell and popd restore the outer folder
    def test_subshell_and_popd_scope(self):
        for command in ["(cd analysis && python x.py)", "(cd analysis; python x.py)"]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in ["(cd analysis; true); python x.py",
                        "pushd analysis; true; popd; python x.py"]:
            self.assertIsNone(self.bash(command), command)

    # C13: `timeout` durations
    def test_timeout_durations(self):
        for command in ["timeout 1.5s python analysis/x.py", "timeout 0.5 python analysis/x.py",
                        "timeout 2m python analysis/x.py", "timeout 90 python analysis/x.py"]:
            self.assertTrue(self.denied(self.bash(command)), command)
        self.assertIsNone(self.bash("timeout 5s true"))

    # X0: `$'...'` keeps its path
    def test_ansi_c_quoted_path(self):
        self.assertTrue(self.denied(self.bash("Rscript $'analysis/x.R'")))
        self.assertIsNone(self.bash("Rscript $'tools/y.R'"))  # read as a path, not as an expansion
        self.assertIsNone(self.bash("echo $'hi'"))

    # G1: a huge number in gate.json does not make the gate fail open
    def test_huge_config_number_does_not_fail_open(self):
        self.config({"approval_hours": 10 ** 400})
        self.assertTrue(self.denied(self.bash("python analysis/x.py")))

    # X5: a crash-truncated receipts tail does not swallow the next receipt
    def test_truncated_receipt_tail_does_not_swallow_the_next(self):
        path = os.path.join(self.root, ".mycelium-extra", "receipts.jsonl")
        with open(path, "w") as handle:
            handle.write('{"ts": 1, "call_id": "a"}')  # no newline: a crash mid-write
        gate.append_line(path, {"ts": 2, "call_id": "b"})
        with open(path) as handle:
            lines = handle.read().splitlines()
        self.assertTrue(json.loads(lines[-1])["call_id"] == "b")
        self.assertEqual(len(lines), 2)

    # C18: a receipt larger than the old 1 MB window is still found
    def test_duplicate_callback_found_beyond_one_megabyte(self):
        path = os.path.join(self.root, ".mycelium-extra", "receipts.jsonl")
        gate.append_line(path, {"ts": 1, "call_id": "c1", "session_id": "s1", "output": "x" * (1 << 20)})
        gate.append_line(path, {"ts": 2, "call_id": "c2", "session_id": "s1"})
        self.assertTrue(gate.reported_call(self.root, {"session_id": "s1", "tool_use_id": "c1"}))
        self.assertFalse(gate.reported_call(self.root, {"session_id": "s1", "tool_use_id": "c9"}))

    # C14: the reply's last status line governs
    def test_last_plan_status_governs(self):
        ready_then_required = (PLAN.replace("\n\nPlan status: READY", "")
                               + "\n\nPlan status: READY\n\nMore prose.\n\nPlan status: DECISION_REQUIRED")
        result = self.hook("stop", {"last_assistant_message": ready_then_required})
        self.assertNotIn("approve plan", json.dumps(result or {}))
        required_then_ready = ("## Plan\n| 1 | run `analysis/x.py` | repo | check |\n\n"
                               "Plan status: DECISION_REQUIRED\n\nSettled.\n\nPlan status: READY")
        result = self.hook("stop", {"last_assistant_message": required_then_ready})
        self.assertIn("approve plan", json.dumps(result or {}))

    # C16: a denied command leaves no explore entry
    def test_denied_command_leaves_no_explore_entry(self):
        self.hook("prompt", {"prompt": "allow explore"})
        command = "MYCELIUM_EXTRA_EXPLORE=1 python analysis/x.py && sbatch job.sh"
        self.assertTrue(self.denied(self.bash(command)))
        log = os.path.join(self.root, ".mycelium-extra", "explore.log")
        text = open(log).read() if os.path.isfile(log) else ""
        self.assertNotIn("analysis/x.py", text)

    # C6: an event whose cwd is outside the repository still finds the gate
    def test_event_outside_the_repository_still_finds_the_gate(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside)

        def call(command):
            payload = {"session_id": "s1", "cwd": outside, "tool_name": "Bash",
                       "tool_input": {"command": command}}
            proc = subprocess.run([sys.executable, LAUNCHER, "tool"], input=json.dumps(payload).encode("utf-8"),
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout.decode("utf-8")) if proc.stdout.strip() else None

        self.assertTrue(self.denied(call("python " + os.path.join(self.root, "analysis", "x.py"))))
        relative = os.path.relpath(os.path.join(self.root, "analysis", "x.py"), outside)
        self.assertTrue(self.denied(call("python " + relative)))
        self.assertIsNone(call("python /tmp/elsewhere/y.py"))

    # X24: an unreadable OpenCode tool_input is not read as an empty, allowed command
    def test_unreadable_opencode_tool_input_is_reported(self):
        payload = {"cwd": self.root, "session_id": "s1", "tool_name": "shell", "tool_input": "python analysis/x.py"}
        proc = subprocess.run([sys.executable, LAUNCHER, "--host", "opencode", "tool"],
                              input=json.dumps(payload).encode("utf-8"), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout.decode("utf-8")) if proc.stdout.strip() else None
        self.assertTrue(result)
        self.assertIn("did not run", json.dumps(result))

    # 0.18.2 adversarial review: shell spellings the tokenizer or the reader mis-split, each a silent allow before
    def test_quoting_that_hid_a_run_is_read(self):
        for command in [
            'git commit -m "fix \\"quote\\"" && python analysis/x.py',  # `\"` inside double quotes
            'echo "a\\"" ; python analysis/x.py',
            'echo $(echo ")"); python analysis/x.py',  # a quoted `)` inside `$(...)`
            "echo $(echo ')'); python analysis/x.py",
            "bash <<< 'python analysis/x.py'",  # a here-string is the shell's stdin
            "python3 <<< \"exec(open('analysis/x.py').read())\"",
            'eval "python analysis/x.py"',
            "function f { python analysis/x.py; }; f",
            "coproc python analysis/x.py",
            "cat analysis/x.py | python",  # a script piped into a runner that names none
            "head -n 3 analysis/x.py | python3 -",
            "CDPATH=. cd analysis && python x.py",
            "cd analy*s && python x.py",  # a globbed folder is unresolved, like `cd $DIR`
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in [
            'git commit -m "fix \\"quote\\""',
            'echo $(echo ")")',
            "echo 'python analysis/x.py' | grep python",
            "ls |& grep x",
        ]:
            self.assertIsNone(self.bash(command), command)

    def test_launchers_that_took_the_run_elsewhere_are_read(self):
        for command in [
            "echo analysis/x.py | xargs python",  # the script arrives on stdin
            "parallel python ::: analysis/x.py",
            "watch -n 5 python analysis/x.py",
            "screen -dmS fit python analysis/x.py",
            "tmux new -d 'python analysis/x.py'",
            "tmux send-keys -t fit 'python analysis/x.py' Enter",
            "ssh -p 22 node01 python analysis/x.py",  # a shared filesystem: the same repository path
            "find analysis -name '*.py' -exec python {} \\;",  # `{}` is unresolved, like `$f`
            "p=python; $p analysis/x.py",  # an unresolved command on a gated script
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in ["find analysis -name '*.py'", "ssh node01 ls", "tmux ls", "echo x | xargs echo",
                        "$EDITOR notes.md"]:
            self.assertIsNone(self.bash(command), command)

    def test_a_runner_under_xargs_with_no_operand_reads_its_script_from_stdin(self):
        # RB-02, r2a08: the script arrives on stdin, so no plan can cover it (docs/reference/gate.md)
        for command in [
            "xargs python3 < list.txt",
            "cat list.txt | xargs python3",
            "find analysis -name '*.py' | xargs -n1 python3",
            "printf 'analysis/a.py\\n' | parallel python3",
            "xargs -P 4 -n 1 Rscript < list.txt",
            "ls | xargs python3 2>/dev/null",
            "ls | xargs python3 2> err.txt",
            "ls | xargs python3 > out.txt",
            "ls | xargs python3 2>&1",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in [  # an operand or inline code is on the line; no runner is not a run
            "xargs python3 -c 'import sys; print(sys.argv)' < list.txt",
            "xargs python3 tools/y.py < list.txt",
            "xargs python3 -m json.tool < list.txt",
            "ls | xargs python3 -c 'print(1)' 2> err.txt",
            "xargs echo < list.txt",
            "xargs rm < list.txt",
        ]:
            self.assertIsNone(self.bash(command), command)

    def test_an_info_flag_alone_on_a_fed_runner_runs_no_script(self):
        # the flag ends the run before the script xargs appends is read (python3 -V x.py, bash --version x.sh)
        for command in [
            "xargs python3 -V < list.txt",
            "xargs python3 --version",
            "xargs python3 --help",
            "xargs python3 -h",
            "xargs python3.12 -VV",
            "echo analysis/x.py | xargs python3 -V",
            "ls analysis/*.py | xargs -n1 python3 --version",
            "echo analysis/x.py | parallel python3 -V",
            "xargs bash --version",
            "xargs bash --help",
        ]:
            self.assertIsNone(self.bash(command), command)
        for command in [  # an extra argument, another flag, or a runner not checked stays denied
            "xargs python3 -V -V",
            "xargs python3 -V -u < list.txt",
            "xargs python3 --version --help",
            "xargs python3 --help-env",
            "xargs python3 -VV -V",
            "xargs python3 -VX",
            "xargs python3 -u",
            "xargs python3 -",
            "xargs bash -h",
            "xargs bash -V",
            "xargs bash -x",
            "xargs sh --version",
            "xargs Rscript --version",
            "xargs Rscript --help",
            "xargs perl --version",
            "xargs node --version",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)

    def test_a_trailing_inline_flag_takes_its_module_or_code_from_stdin(self):
        # `echo analysis.x | xargs python3 -m` runs analysis/x.py as a module: xargs appends the module name
        for command in [
            "echo analysis.x | xargs python3 -m",
            "xargs python3 -u -m < list.txt",
            "xargs python3 -c",
            "echo analysis.x | parallel python3 -m",
            "xargs Rscript -e",
            "xargs bash -c",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in [  # the module or code is on the line, so the gate reads it
            "xargs python3 -m json.tool",
            "xargs python3 -c 'import sys; print(sys.argv)'",
        ]:
            self.assertIsNone(self.bash(command), command)

    def test_a_consent_phrase_handed_to_a_host_cli_is_denied(self):
        # RB-03, R2a F3: a host started from Bash fires the prompt hook, so its prompt reads as the user's typing
        for command in [
            "claude -c -p approve",
            "claude --resume 0a1b2c3d -p 'approve plan 6136da5d'",
            "env -u CLAUDECODE claude --resume abc -p approve",
            "claude -c -p 'gate off'",
            "claude -p 'allow explore'",
            "claude -c -p 'freeze 6136da5d'",
            "claude -c -p '/goal clear'",
            "codex exec resume --last 'approve'",
            "codex exec 'gate off'",
            "opencode run --continue 'approve'",
            "opencode run 'send packet " + "a" * 12 + "'",
            "claude -c -p \"confirm write 6136da5d\"",
            "echo approve | claude -c -p",
            "printf 'approve\\n' | codex exec -",
            "claude -c -p <<< approve",
            "claude -c -p <<'EOF'\napprove\nEOF",
            "bash -c 'claude -c -p approve'",
            "x=1 claude -c -p approve",
            "cd . && opencode run 'approve' 2>&1",
            "{ claude -p approve; }",
            "claude -p $'line one\napprove'",  # any line of a prompt counts (leans toward denying)
            "claude mcp add approve",  # every later argument is scanned (leans toward denying)
            "cat <<'EOF' | claude -p\napprove\nEOF",
            "echo approve | cat | claude -p",
            "{ echo approve; } | claude -p",
            "if true; then claude -p approve; fi",
            "for w in approve; do claude -p $w; done",
            "while true; do claude -p approve; done",
            "echo approve > /tmp/a; claude -p < /tmp/a",
            "pnpm dlx claude -p approve",
            "script -qc 'claude -p approve' /dev/null",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)
        for command in [  # other prompts, other programs, text about a host
            "claude -c -p 'summarise the plan'",
            "claude -c -p 'please approve the plan'",
            "codex exec 'fix the typo'",
            "opencode run 'gate the run'",
            "echo approve",
            "echo approve > notes.txt",
            "git commit -m approve",
            "grep approve claude.log",
            "cat claude.md approve",
            "claude --version",
            "echo approve; echo hi | claude -p",
            "for w in a b; do claude -p $w; done",
            "echo hi > /tmp/a; claude -p < /tmp/a",
        ]:
            self.assertIsNone(self.bash(command), command)

    def test_an_option_value_that_names_state_is_a_state_write(self):
        self.assertTrue(self.denied(self.bash("python tools/y.py --out=.mycelium-extra/x.json")))
        self.assertIsNone(self.bash("python tools/y.py --out=outputs/x.json"))

    def test_list_settings_of_the_wrong_type_fall_back_with_a_notice(self):
        for config in ({"gated_paths": "analysis/**"}, {"gated_paths": None}, {"gated_paths": [1]},
                       {"gated_commands": "sbatch"}):
            self.config(config)
            result = self.bash("python analysis/x.py")
            self.assertTrue(self.denied(result), config)  # the default still gates
            notice = self.hook("prompt", {"prompt": "hello"})
            self.assertIn("must be a list of strings", notice["systemMessage"], config)
        self.config({"gated_commands": ["sbatch"]})
        self.assertIsNone(self.bash("s analysis/x"))  # no substring match on a string setting

    def test_a_pending_file_of_the_wrong_shape_holds_no_plan(self):
        folder = os.path.join(self.root, ".mycelium-extra", "pending")
        os.makedirs(folder)
        for content in ('{"x": 1}', '["a", 1]', '[{"ts": 0}]', '[{"hash": 5}]'):
            with open(os.path.join(folder, "s1.json"), "w") as handle:
                handle.write(content)
            reply = self.hook("prompt", {"prompt": "approve plan 12345678"})
            self.assertIn("no pending plan 12345678", reply["systemMessage"], content)
            self.assertNotIn("gate error", reply["systemMessage"], content)
            stop = self.hook("stop", {"last_assistant_message": PLAN})
            self.assertNotIn("gate error", json.dumps(stop), content)

    def test_a_crash_keeps_the_root_the_event_named(self):
        self.config({"on_error": "deny"})
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside)
        payload = {"session_id": {"x": 1}, "cwd": outside, "tool_name": "Bash",  # the session id makes the gate raise
                   "tool_input": {"command": "python " + os.path.join(self.root, "analysis", "x.py")}}
        proc = subprocess.run([sys.executable, LAUNCHER, "tool"], input=json.dumps(payload).encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=outside)
        result = json.loads(proc.stdout.decode("utf-8"))
        self.assertTrue(self.denied(result), result)
        self.assertTrue(os.path.isfile(os.path.join(self.root, ".mycelium-extra", "gate-errors.jsonl")))

    # RS-01 (1.0 review R2a F5-F10, F12): spellings that ran a covered script and passed
    def touch(self, *rels):
        for rel in rels:
            path = os.path.join(self.root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as handle:
                handle.write("# t\n")

    def covered(self, command):
        """The gated scripts the classifier reads as run by `command`."""
        found = set()
        config = dict(gate.DEFAULTS, _notices=[])
        for _x, _label, paths, _s, _t, _c in gate.analyse_command(command, self.root, self.root, config):
            found.update(paths)
        return found

    def test_rs01_each_spelling_is_a_deny(self):
        self.touch("analysis/a.py", "analysis/b.R", "analysis/run.sh", "analysis/x.py", "scripts/ok.py")
        for command in [
            "trap 'python3 analysis/a.py' EXIT; true",  # r2a03: the first operand is a command line
            "trap \"python3 analysis/a.py\" INT TERM",
            "bash <(cat analysis/run.sh)",  # r2a04: a process substitution fed to a runner is its code
            "source <(cat analysis/run.sh)",
            "Rscript <(cat analysis/b.R)",
            "bash -c \"$(cat analysis/run.sh)\"",  # r2a05
            "sh -c \"$(cat analysis/run.sh)\"",
            "eval \"$(cat analysis/run.sh)\"",
            "bash -c \"$(<analysis/run.sh)\"",
            "python3 ~+/analysis/a.py",  # r2a06: `~+` is $PWD
            "cd ~+ && python3 analysis/a.py",
            "cd analysis && python3 ~+/a.py",
            "python3 ~-/analysis/a.py",  # `~-` is $OLDPWD, which the gate cannot resolve
            "PYTHONPATH=analysis python3 -c 'import a'",  # r2a07
            "PYTHONPATH=analysis python3 -m a",
            "env PYTHONPATH=analysis python3 -c 'import a'",
            "export PYTHONPATH=analysis; python3 -c 'import a'",
            "PYTHONPATH=/nowhere:analysis python3 -c 'from a import f'",
            "python3 -c \"import importlib; importlib.import_module('analysis.a')\"",
            "python3 -c \"__import__('analysis.a')\"",
            "python3 -c 'import runpy; runpy.run_module(\"analysis.a\")'",  # r2a12
            "x=`python3 analysis/a.py`",  # r2a13
            "echo `python3 analysis/a.py`",
            # copy, link or write a gated script out and run the copy in the same command
            "cp analysis/a.py /tmp/r2a_a.py && python3 /tmp/r2a_a.py",
            "cat analysis/a.py > /tmp/x.py; python3 /tmp/x.py",
            "cp analysis/a.py scripts/tmp_a.py && python3 scripts/tmp_a.py",
            "ln -sf ../analysis/a.py scripts/z.py && python3 scripts/z.py",
            "cp analysis/run.sh /tmp/run.sh && bash /tmp/run.sh",
            "cp analysis/a.py /tmp/ && python3 /tmp/a.py",
            "mv analysis/a.py /tmp/m.py && python3 /tmp/m.py",
        ]:
            self.assertTrue(self.denied(self.bash(command)), command)

    def test_rs01_look_alikes_pass(self):
        self.touch("analysis/a.py", "analysis/run.sh", "scripts/ok.py")
        for command in [
            "trap 'rm -f /tmp/lock' EXIT",
            "trap - EXIT",
            "trap -p",
            "trap 'echo bye' EXIT; python3 scripts/ok.py",
            "diff <(ls analysis) <(ls scripts)",
            "cat <(echo hi)",
            "bash <(echo hi)",
            "python3 -c \"$(cat scripts/ok.py)\"",
            "bash -c \"$(cat scripts/ok.py)\"",
            "x=\"$(cat analysis/run.sh)\"",  # read into a variable, never run
            "python3 ~+/scripts/ok.py",
            "PYTHONPATH=scripts python3 -c 'import ok'",
            "PYTHONPATH=analysis python3 -c 'import numpy'",
            "python3 -c \"import importlib; importlib.import_module('numpy')\"",
            "cp analysis/a.py /tmp/r2a_a.py",  # a copy alone runs nothing
            "cp analysis/a.py /tmp/r2a_a.py && python3 /tmp/other.py",
            "cat analysis/a.py > /tmp/x.py; cat /tmp/x.py",
            "x=`ls analysis`",
            "x=`ls analysis/x` y=2",
            "echo `date`",
        ]:
            self.assertIsNone(self.bash(command), command)

    def test_rs01_the_backtick_run_names_the_script_without_the_backtick(self):
        self.touch("analysis/a.py")
        self.assertEqual(self.covered("x=`python3 analysis/a.py`"), {"analysis/a.py"})
        # after a plan that names the script, the same call passes (before, the closing backtick stuck to the target)
        self.approve_plan("## Plan\n| 1 | run `analysis/a.py` | repo | check |\n\nPlan status: READY")
        self.assertIsNone(self.bash("x=`python3 analysis/a.py`"))

    def approve_plan(self, text):
        notice = self.hook("stop", {"last_assistant_message": text})
        digest = notice["systemMessage"].split("approve plan ")[1][:8]
        self.hook("prompt", {"prompt": "approve plan " + digest})
        return digest

    # RS-03 (1.0 review R2b-S1, N2, N3, R6-14): the run limit, the lock, the receipt journal and the clean-tree line
    def launch(self, command, call):
        return self.hook("tool", {"tool_name": "Bash", "tool_input": {"command": command}, "tool_use_id": call})

    def report(self, command, call, code=0):
        return self.hook("post", {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_use_id": call,
                                  "tool_input": {"command": command}, "tool_response": {"stdout": "1", "exit_code": code}})

    def test_rs03_a_launch_whose_post_has_not_arrived_counts_toward_the_run_limit(self):
        self.touch("analysis/x.py")
        self.config({"max_runs_per_approval": 1})
        self.approve_plan(PLAN)
        run = "python3 analysis/x.py"
        self.assertIsNone(self.launch(run, "c1"))  # allowed
        self.assertTrue(self.denied(self.launch(run, "c2")), "call 2 passed while call 1 was still open")
        self.assertIn("used for 1 run(s)", self.launch(run, "c3")["hookSpecificOutput"]["permissionDecisionReason"])
        self.report(run, "c1")  # the receipt replaces the open launch: still one run, not two
        reply = self.launch(run, "c4")
        self.assertIn("used for 1 run(s)", reply["hookSpecificOutput"]["permissionDecisionReason"])
        # a limit of 2 lets the second open call through and stops the third
        self.config({"max_runs_per_approval": 2})
        self.assertIsNone(self.launch(run, "c5"))
        self.assertTrue(self.denied(self.launch(run, "c6")))

    def test_rs03_a_lock_that_stayed_busy_is_logged(self):
        import stateio
        os.makedirs(os.path.join(self.root, ".mycelium-extra", "locks"))
        with stateio.locked(os.path.join(self.root, ".mycelium-extra", "locks", "demo.lock")):
            with gate.state_lock(self.root, "demo"):  # waits 2 s, then goes ahead unlocked
                pass
        with open(os.path.join(self.root, ".mycelium-extra", "gate-errors.jsonl")) as handle:
            lines = [json.loads(line) for line in handle]
        self.assertEqual([line["event"] for line in lines], ["state_lock"])
        self.assertIn("demo", lines[0]["error"])

    def test_rs03_unreadable_receipt_lines_are_counted_and_said(self):
        folder = os.path.join(self.root, ".mycelium-extra")
        with open(os.path.join(folder, "receipts.jsonl"), "w") as handle:
            handle.write('{"ts": 1, "plans": ["abc"]}\n{"ts": 2, "pla\n\n[1]\n')
        receipts, unread = gate.read_receipts_checked(self.root)
        self.assertEqual((len(receipts), unread), (1, 2))  # a torn line and a non-object; the blank line is not one
        self.assertEqual(len(gate.read_receipts(self.root)), 1)
        self.touch("analysis/x.py")
        self.config({"max_runs_per_approval": 5})
        self.approve_plan(PLAN)
        reply = self.launch("python3 analysis/x.py", "c1")
        self.assertIn("2 receipt line(s)", reply["systemMessage"])

    def test_rs03_a_null_dirty_flag_is_not_a_clean_tree(self):
        from unittest import mock
        runs = [{"git": {"head": "a" * 12, "dirty": None}}]
        for before, said in ((None, False), (True, False), (False, True)):
            runs = [{"git": {"head": "a" * 12, "dirty": before}}]
            with mock.patch.object(gate, "git_state", return_value={"head": "a" * 12, "dirty": True}):
                lines = gate.limit_changes(self.root, runs, {"bytes": 0, "deadline": 0}, {})
            self.assertEqual(any("clean tree" in line for line in lines), said, before)

    # RS-09 (1.0 review R4-02, R4-06, R4-12, R4-13, R4-18, R2a N4): first-use messages
    def reason_of(self, reply):
        return reply["hookSpecificOutput"]["permissionDecisionReason"]

    def test_rs09_the_deny_names_approvals_given_in_other_sessions(self):
        self.touch("analysis/x.py")
        digest = self.approve_plan(PLAN)  # session s1 holds it; approvals stay session-bound (UD-09)
        other = self.reason_of(self.hook("tool", {"tool_name": "Bash", "tool_input": {"command": "python3 analysis/x.py"}},
                                         session="s2"))
        self.assertIn("Active approved plans (last 24 h): none.", other)
        self.assertRegex(other, r"another session[^\n]*" + digest)
        self.assertIn("types `approve` in this session", other)
        self.touch("analysis/y.py")  # the session that holds the approval gets no such line
        mine = self.reason_of(self.bash("python3 analysis/y.py"))
        self.assertIn("Active approved plans (last 24 h): " + digest + ".", mine)
        self.assertNotIn("another session", mine)

    def test_rs09_a_second_approve_says_the_plan_is_already_approved(self):
        digest = self.approve_plan(PLAN)
        message = self.hook("prompt", {"prompt": "approve"})["systemMessage"]
        self.assertIn(digest + " is already approved; nothing to do", message)
        self.assertNotIn("not waiting", message)

    def test_rs09_the_post_notice_says_a_run_failed(self):
        self.touch("analysis/x.py")
        self.approve_plan(PLAN)
        failed = self.report("python3 analysis/x.py", "c1", code=127)["systemMessage"]
        self.assertIn("run receipt recorded: python3 (plan ", failed.split("\n")[0])
        self.assertIn("failed (exit 127)", failed.split("\n")[0])
        self.assertNotIn("failed", self.report("python3 analysis/x.py", "c2", code=0)["systemMessage"])

    def test_rs09_a_bare_focus_word_gets_the_documented_shape(self):
        self.touch("analysis/demo/a.py")
        for prompt in ("focus demo", "focus", "focus demo."):
            reply = self.hook("prompt", {"prompt": prompt})
            self.assertEqual(reply["decision"], "block", prompt)
            self.assertIn("focus analysis/<name>", reply["reason"])
        self.assertIn("Did you mean `focus analysis/demo`?", self.hook("prompt", {"prompt": "focus demo"})["reason"])
        self.assertNotIn("Did you mean", self.hook("prompt", {"prompt": "focus nothing"})["reason"])
        for prose in ("focus on the DE results please", "focus status", "focus end"):
            reply = self.hook("prompt", {"prompt": prose})
            self.assertNotIn("focus analysis/<name>", json.dumps(reply), prose)

    def test_rs09_a_deny_names_the_target_once(self):
        self.touch("analysis/a.py", "analysis/run.sh")
        for command in ("uv run --script analysis/a.py", "cat analysis/run.sh | bash", "./analysis/run.sh"):
            lines = [ln for ln in self.reason_of(self.bash(command)).split("\n") if ln.startswith("  - ")]
            self.assertEqual(len(lines), 1, command)
            words = lines[0][4:].split()
            self.assertEqual(len(words), len(set(words)), lines[0])

    def test_rs09_a_cut_ends_at_a_word_not_in_the_middle_of_one(self):
        text = "record its path with the init skill and then re-verify"
        for limit in range(12, len(text)):
            cut = gate.clean(text, limit)
            if cut != text:
                self.assertTrue(cut.endswith("\u2026"), cut)
                self.assertTrue(text.startswith(cut[:-1]), cut)
                self.assertTrue(text[len(cut) - 1:len(cut)] in (" ", ""), (limit, cut))
        wide = " ".join(["word"] * 60)
        self.assertTrue(gate.fit(wide).endswith("word\u2026"), gate.fit(wide)[-12:])
        self.assertEqual(gate.clean("x" * 80, 20), "x" * 19 + "\u2026")  # one long word is still cut hard

    def test_rs09_the_lint_line_prints_a_repeated_note_once_and_keeps_the_action(self):
        note = "not checked (`scilintr` not found. See init --tools.)"
        self.assertEqual(gate.lint_summary({1: note, 2: note, 3: note}), "steps 1, 2, 3: " + note)
        self.assertEqual(gate.lint_summary({1: "clean", 2: "1 open (x)"}), "step 2: 1 open (x)")
        self.assertEqual(gate.lint_summary({1: "clean"}), "clean")
        self.assertEqual(gate.lint_summary({1: note, 2: "1 open (x)"}), "step 1: " + note + "; step 2: 1 open (x)")
        gap = ("`scilintr` not found. Install it (`pip install scilintr`) and re-verify, or record its path with the "
               "init skill (`--tools --scilintr PATH`).")
        self.assertEqual(gate.lint_gap_text("scilintr (Python) not checked: " + gap),
                         "`scilintr` not found. See init --tools.")
        self.assertEqual(gate.lint_gap_text("`/nonexistent/scilintr` not found. Install it"), "`/nonexistent/scilintr` not found.")

    # RS-02 (1.0 review R2b-S4): Claude Code's Monitor tool runs a shell command, so it is gated like Bash
    def launcher(self, event, payload):
        payload = dict(payload, session_id="s1", cwd=self.root)
        proc = subprocess.run([sys.executable, LAUNCHER, event], input=json.dumps(payload).encode("utf-8"),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.root)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout.decode("utf-8")) if proc.stdout.strip() else None

    def monitor(self, command):
        return {"tool_name": "Monitor", "tool_input": {"command": command, "description": "d", "timeout_ms": 60000}}

    def test_rs02_a_monitor_command_is_gated_like_bash(self):
        self.assertTrue(self.denied(self.launcher("tool", self.monitor("python3 analysis/x.py"))))
        self.assertTrue(self.denied(self.launcher("tool", self.monitor("cp x .mycelium-extra/approvals/x.json"))))
        self.assertIsNone(self.launcher("tool", self.monitor("tail -f log.txt")))
        self.assertIsNone(self.launcher("tool", {"tool_name": "Monitor", "tool_input": {  # a socket source has no command
            "ws": {"url": "wss://x"}, "description": "d", "timeout_ms": 60000}}))

    def test_a_monitor_start_is_not_recorded_as_a_finished_run(self):
        # Monitor only starts the command, so its receipt can name no exit status
        done = dict(self.monitor("python3 analysis/x.py"), hook_event_name="PostToolUse", tool_response={})
        self.launcher("post", done)
        with open(os.path.join(self.root, ".mycelium-extra", "receipts.jsonl"), encoding="utf-8") as handle:
            receipt = json.loads(handle.readline())
        self.assertEqual((receipt["exit_status"], receipt.get("background")), ("unknown", True))

    def test_rs02_every_bash_matcher_also_lists_monitor_and_the_loop_guard_reads_it(self):
        with open(os.path.join(HERE, "..", "hooks.json")) as handle:
            hooks = json.load(handle)["hooks"]
        for event in ("PreToolUse", "PostToolUseFailure"):
            for entry in hooks[event]:
                self.assertIn("Monitor", entry["matcher"].split("|"), event)
        self.assertIn("Monitor", hooks["PostToolUse"][0]["matcher"].split("|"))
        sys.path.insert(0, os.path.join(HERE, ".."))
        import loop_guard
        self.assertEqual(loop_guard.command_of({"tool_name": "Monitor", "tool_input": {"command": "git commit -m x"}}),
                         "git commit -m x")


if __name__ == "__main__":
    unittest.main(verbosity=2)

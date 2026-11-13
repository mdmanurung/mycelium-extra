"""Run: python3 hooks/tests/test_shellwords.py

hooks/shellwords.py: the shell tokenizer, folder moves and word tables the gate reads commands with.
Every name must also stay reachable as `gate.<name>`, the same object."""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.dont_write_bytecode = True
import gate  # noqa: E402
import shellwords as sw  # noqa: E402

CONFIG = {"gated_paths": ["analysis/**"], "gated_commands": ["sbatch", "snakemake", "nextflow"]}


class Tokenize(unittest.TestCase):
    def test_quotes_and_operators(self):
        self.assertEqual(sw.tokenize("python 'a b.py' && echo \"x y\" | cat"),
                         ["python", "a b.py", "&&", "echo", "x y", "|", "cat"])

    def test_substitution_stays_in_one_word(self):
        self.assertEqual(sw.tokenize("x=$(ls a | head -1) python y.py"), ["x=$(ls a | head -1)", "python", "y.py"])

    def test_heredoc_body_is_not_a_token(self):
        bodies = []
        tokens = sw.tokenize("cat <<EOF\npython hidden.py\nEOF\necho done", bodies)
        self.assertEqual(tokens, ["cat", "<<", "EOF", ";", "echo", "done"])
        self.assertNotIn("hidden.py", tokens)
        self.assertEqual(bodies, ["python hidden.py"])

    def test_line_continuation_joins_lines(self):
        self.assertEqual(sw.tokenize("python \\\n x.py"), ["python", "x.py"])

    def test_ansi_c_quote(self):
        self.assertEqual(sw.tokenize("cat $'a\\tb'"), ["cat", "a\tb"])
        self.assertEqual(sw.ansi_literal("\\x41"), "A")
        self.assertEqual(sw.ansi_literal("\\x80"), "$<unresolved-ansi-c>")

    def test_segments_split_on_separators(self):
        self.assertEqual(list(sw.segments("a b; c | d && (e)")), [["a", "b"], ["c"], ["d"], ["e"]])

    def test_scoped_segments_keep_parentheses(self):
        found = [(tokens, opened, closed) for tokens, opened, closed, _, _ in sw.scoped_segments("(cd D); cmd")]
        self.assertEqual(found, [(["cd", "D"], 1, 0), (["cmd"], 0, 1)])

    def test_words_and_separators(self):
        self.assertTrue(sw.is_separator("&&"))
        self.assertFalse(sw.is_separator(">"))
        self.assertTrue(sw.is_assignment("A=1"))
        self.assertFalse(sw.is_assignment("=1"))
        self.assertEqual(sw.substitutions("a$(b c)d`e`"), ["b c", "e"])
        self.assertTrue(sw.reads_code(["/bin/bash", "-s"]))
        self.assertFalse(sw.reads_code(["python3", "-"]))


class Folders(unittest.TestCase):
    def test_split_option_forms(self):
        flags = ("-C", "--chdir")
        self.assertEqual(sw.split_option("-C", flags), ("-C", None))
        self.assertEqual(sw.split_option("-Cdir", flags), ("-C", "dir"))
        self.assertEqual(sw.split_option("--chdir=dir", flags), ("--chdir", "dir"))
        self.assertEqual(sw.split_option("--other=dir", flags), (None, None))

    def test_move_folder_resolves_pwd_and_flags_unknowns(self):
        self.assertEqual(sw.move_folder("/r", "a/b"), "/r/a/b")
        self.assertEqual(sw.move_folder("/r", "$PWD/a"), "/r/a")
        moved = sw.move_folder("/r", "$X/a")
        self.assertIsInstance(moved, sw.UnknownFolder)
        self.assertEqual((str(moved), moved.raw), ("/r", "$X/a"))

    def test_cd_target(self):
        self.assertEqual(sw.cd_target("/r", ["cd", "-P", "--", "a"]), "/r/a")
        self.assertIsInstance(sw.cd_target("/r", ["cd", "-"]), sw.UnknownFolder)


class Paths(unittest.TestCase):
    def test_repo_relative(self):
        self.assertEqual(sw.repo_relative("/r", "/r/analysis", "x.py"), "analysis/x.py")
        self.assertIsNone(sw.repo_relative("/r", "/r", "/elsewhere/x.py"))
        self.assertIsNone(sw.repo_relative("/r", "/r", "."))

    def test_gated_rel_follows_the_config(self):
        self.assertEqual(sw.gated_rel("/r", "/r", "analysis/x.py", CONFIG), "analysis/x.py")
        self.assertIsNone(sw.gated_rel("/r", "/r", "data/x.py", CONFIG))

    def test_paths_in_text(self):
        self.assertEqual(sw.paths_in_text("/r", "/r", "source('analysis/x.R')", CONFIG), ["analysis/x.R"])
        self.assertEqual(sw.paths_in_text("/r", "/r", "setwd('analysis')", CONFIG), ["analysis"])
        self.assertEqual(sw.paths_in_text("/r", "/r", "print('analysis/readme')", CONFIG), [])


class Tables(unittest.TestCase):
    def test_word_tables(self):
        self.assertTrue(sw.RUNNERS.match("python3.11"))
        self.assertTrue(sw.MYCELIUM_SEES.match("./run.sh"))
        self.assertFalse(sw.MYCELIUM_SEES.match("julia"))
        self.assertTrue(sw.SCRIPT_EXT.search("a/Snakefile"))
        self.assertTrue(sw.SHELL_C.match("-lc"))
        self.assertIn("env", sw.WRAPPERS)
        self.assertIn("-C", sw.WRAPPER_OPTIONS["env"][1])
        self.assertTrue(sw.DURATION.match("1.5s"))


class TokenizerStress(unittest.TestCase):
    """Stress findings 1, 2, 10, 30 and 34: quoting inside substitutions, heredoc delimiters, literal text,
    nested parentheses and comments."""

    def test_a_quote_inside_a_substitution_does_not_end_the_double_quoted_string(self):
        for command in ["""V="$(tr -d '"' < f)" && python analysis/x.py""",
                        """echo "$(echo 'a"b')"; python analysis/x.py""",
                        """echo "`echo 'a"b'`"; python analysis/x.py""",
                        """echo "$(echo \\"a)\\")"; python analysis/x.py""",
                        """echo "a $(echo "b $(echo 'c"d')")"; python analysis/x.py""",
                        """git commit -m "$(cat <<'EOF'\nsay "hi\nEOF\n)"; python analysis/x.py"""]:
            with self.subTest(command=command):
                self.assertIn(["python", "analysis/x.py"], list(sw.segments(command)))

    def test_a_substitution_in_double_quotes_is_live_and_one_word(self):
        tokens = sw.tokenize("""echo "a $(echo 'b"c') d" e""")
        self.assertEqual(tokens, ["echo", """a $(echo 'b"c') d""", "e"])
        self.assertEqual(tokens[1].subs, ["""echo 'b"c'"""])

    def test_a_heredoc_delimiter_is_the_whole_word(self):
        for delimiter in ["END-OF-FILE", "EOF.txt", "EOF-", "'END-1'", '"END.1"', "\\EOF-1", "E\"O\"F-1"]:
            with self.subTest(delimiter=delimiter):
                bodies = []
                command = "cat <<%s\ntext\n%s\npython analysis/x.py" % (delimiter, delimiter.replace("'", "").replace(
                    '"', "").replace("\\", ""))
                tokens = sw.tokenize(command, bodies)
                self.assertEqual(tokens[-2:], ["python", "analysis/x.py"], tokens)
                self.assertEqual(bodies, ["text"])

    def test_a_dash_heredoc_ends_at_an_indented_delimiter(self):
        bodies = []
        tokens = sw.tokenize("cat <<-END-1\n\ttext\n\tEND-1\npython analysis/x.py", bodies)
        self.assertEqual(tokens[-2:], ["python", "analysis/x.py"])
        self.assertEqual(bodies, ["\ttext"])

    def test_a_shift_is_not_a_heredoc(self):
        for command in ["(( x = 1 << 2 ))\npython analysis/x.py", "(( x = 1 << N ))\npython analysis/x.py",
                        "echo $((1 << N))\npython analysis/x.py"]:
            with self.subTest(command=command):
                self.assertIn(["python", "analysis/x.py"], list(sw.segments(command)))

    def test_only_an_unquoted_heredoc_body_expands_substitutions(self):
        bodies = []
        sw.tokenize("cat <<EOF\n$(echo a)\nEOF\ncat <<'EOF'\n$(echo b)\nEOF", bodies)
        self.assertEqual([getattr(body, "subs", None) for body in bodies], [["echo a"], None])

    def test_text_in_single_quotes_or_after_a_backslash_is_not_a_substitution(self):
        for command in ["echo 'use $(python analysis/x.py)'", "echo 'run `python analysis/x.py`'",
                        'echo "run \\`python analysis/x.py\\` first"', 'echo "\\$(python analysis/x.py)"',
                        "grep -rn '$(python' analysis", "echo $'$(python analysis/x.py)'"]:
            with self.subTest(command=command):
                self.assertEqual([t.subs for t in sw.tokenize(command) if isinstance(t, sw.Word)],
                                 [[]] * len(sw.tokenize(command)))
        self.assertEqual(sw.substitutions("echo 'a $(b)' \"$(c)\" `d` \\$(e)"), ["c", "d"])

    def test_backticks_stay_in_one_word(self):
        tokens = sw.tokenize("x=`ls analysis | head -1` python y.py")
        self.assertEqual(tokens, ["x=`ls analysis | head -1`", "python", "y.py"])
        self.assertEqual(tokens[0].subs, ["ls analysis | head -1"])
        self.assertEqual(sw.tokenize("echo a ` b"), ["echo", "a", "`", "b"])  # an unclosed backtick is a plain word

    def test_double_quote_escapes_drop_the_backslash_for_the_inner_shell(self):
        # `bash -c "echo \$(cmd)"` hands `echo $(cmd)` to the inner shell, where it is live
        self.assertEqual(sw.tokenize('bash -c "echo \\$(cmd) \\"q\\" \\\\"'), ["bash", "-c", 'echo $(cmd) "q" \\'])

    def test_nested_parentheses_open_two_subshells(self):
        for command in ["((python analysis/x.py); echo done)", "(( python analysis/x.py ) )",
                        "( (python analysis/x.py) )", "(((python analysis/x.py); echo a); echo b)"]:
            with self.subTest(command=command):
                self.assertIn(["python", "analysis/x.py"], list(sw.segments(command)))
        found = [(t, o, c) for t, o, c, _, _ in sw.scoped_segments("((cd D); cmd)")]
        self.assertEqual(found, [(["cd", "D"], 2, 0), (["cmd"], 0, 1)])

    def test_an_arithmetic_command_is_one_word(self):
        self.assertEqual(sw.tokenize("(( x = 1 << 2 )); echo a"), ["(( x = 1 << 2 ))", ";", "echo", "a"])
        self.assertEqual(sw.tokenize("for ((i=0;i<2;i++)); do echo; done")[:2], ["for", "((i=0;i<2;i++))"])
        self.assertEqual(sw.tokenize("((x=$(cmd)))")[0].subs, ["cmd"])

    def test_a_comment_is_not_code(self):
        self.assertEqual(sw.tokenize("ls # a; python analysis/x.py"), ["ls"])
        self.assertEqual(sw.tokenize("ls # a && python analysis/x.py"), ["ls"])
        self.assertEqual(sw.tokenize("# first; python analysis/x.py\nls"), [";", "ls"])
        self.assertEqual(sw.tokenize("ls # it's\npython analysis/x.py"), ["ls", ";", "python", "analysis/x.py"])
        self.assertEqual(sw.tokenize("echo a#b $# ${#x} 'a #b' \"#c\" \\#d"), ["echo", "a#b", "$#", "${#x}", "a #b", "#c", "#d"])
        self.assertEqual(sw.tokenize("echo a;# c\necho b"), ["echo", "a", ";", ";", "echo", "b"])


    def test_an_ansi_c_quote_in_a_substitution_may_hold_an_escaped_quote(self):
        for command in ["""echo "$(echo $'\\'')"; python analysis/x.py""",
                        """echo "$(echo $'a\\'b')" && python analysis/x.py""",
                        """echo "`echo $'\\''`"; python analysis/x.py"""]:
            with self.subTest(command=command):
                self.assertIn(["python", "analysis/x.py"], list(sw.segments(command)))
        self.assertEqual(sw.substitutions("""x $'\\'' "$(a)" """), ["a"])

    def test_quotes_inside_a_parameter_expansion_and_a_case_pattern_pair_up(self):
        for command in ["""echo "${x:-"'"}"; python analysis/x.py""",
                        """echo "$(case x in x) echo 'a"b';; esac)"; python analysis/x.py""",
                        """echo "$(case x in (x) echo 'a"b';; esac)"; python analysis/x.py""",
                        """echo "$(case $y in a) echo 1;; b) echo 2;; esac)"; python analysis/x.py"""]:
            with self.subTest(command=command):
                self.assertIn(["python", "analysis/x.py"], list(sw.segments(command)))
        # `case` as an argument opens no pattern list
        self.assertEqual(sw.tokenize("echo $(echo case in x) y")[1].subs, ["echo case in x"])

    def test_a_long_run_of_parentheses_is_scanned_once(self):
        import time
        start = time.time()
        for command in ("(" * 6000 + "x" + ")" * 6000, "(" * 8000, "((" * 3000):
            sw.tokenize(command)
        self.assertLess(time.time() - start, 3)


class ProgramWords(unittest.TestCase):
    """Stress findings 3, 5, 6, 8, 32 and 33."""

    def test_command_words_skips_the_words_that_lead_into_a_command(self):
        for tokens in (["then", "cd", "D"], ["do", "cd", "D"], ["{", "cd", "D"], ["!", "cd", "D"], ["time", "cd", "D"],
                       ["else", "cd", "D"], ["if", "!", "cd", "D"], ["X=1", "cd", "D"], ["time", "-p", "cd", "D"],
                       ["builtin", "cd", "D"], ["command", "cd", "D"], ["while", "cd", "D"]):
            with self.subTest(tokens=tokens):
                self.assertEqual(sw.command_words(tokens), ["cd", "D"])
        self.assertEqual(sw.command_words(["X=1"]), ["X=1"])
        self.assertEqual(sw.command_words(["sudo", "cd", "D"]), ["sudo", "cd", "D"])

    def test_runners_come_from_the_shells(self):
        for shell in sw.SHELLS:
            self.assertTrue(sw.RUNNERS.match(shell), shell)
        for name in ("dash", "ksh", "fish", "csh", "ash", "python3.12t", "python3.13t", "python3.12"):
            self.assertTrue(sw.RUNNERS.match(name), name)
        self.assertFalse(sw.RUNNERS.match("python3.12x"))

    def test_shell_payload_is_the_first_word_that_is_not_an_option(self):
        self.assertEqual(sw.shell_payload(["-c", "-l", "CODE"], 0), "CODE")
        self.assertEqual(sw.shell_payload(["-c", "-x", "CODE"], 0), "CODE")
        self.assertEqual(sw.shell_payload(["-c", "-o", "pipefail", "CODE", "arg"], 0), "CODE")
        self.assertEqual(sw.shell_payload(["-lc", "CODE"], 0), "CODE")
        self.assertEqual(sw.shell_payload(["-c", "--", "CODE"], 0), "CODE")
        self.assertIsNone(sw.shell_payload(["-c", "-l"], 0))

    def test_wrapper_text_reads_the_command_a_wrapper_takes_with_c(self):
        self.assertEqual(sw.wrapper_text(["su", "-c", "CODE"], 0), "CODE")
        self.assertEqual(sw.wrapper_text(["su", "bob", "-c", "CODE"], 0), "CODE")
        self.assertEqual(sw.wrapper_text(["su", "-lc", "CODE", "bob"], 0), "CODE")
        self.assertEqual(sw.wrapper_text(["su", "--command=CODE", "bob"], 0), "CODE")
        self.assertEqual(sw.wrapper_text(["runuser", "-l", "bob", "-c", "CODE"], 0), "CODE")
        self.assertEqual(sw.wrapper_text(["flock", "/tmp/l", "-c", "CODE"], 0), "CODE")
        self.assertEqual(sw.wrapper_text(["flock", "-w", "5", "/tmp/l", "--command=CODE"], 0), "CODE")
        self.assertIsNone(sw.wrapper_text(["runuser", "-u", "bob", "--", "python", "-c", "x"], 0))
        self.assertIsNone(sw.wrapper_text(["flock", "/tmp/l", "python", "-c", "x"], 0))
        self.assertIsNone(sw.wrapper_text(["su", "-", "bob"], 0))
        self.assertIsNone(sw.wrapper_text(["python", "-c", "x"], 0))

    def test_new_wrappers_have_option_tables(self):
        for name in ("sudo", "doas", "su", "runuser", "flock", "taskset", "numactl", "chrt", "mpirun", "mpiexec",
                     "unshare", "chroot", "builtin"):
            self.assertIn(name, sw.WRAPPERS)
        self.assertNotIn("sudo", sw.HEAD_SKIP)
        self.assertEqual(sw.split_option("-u", sw.WRAPPER_OPTIONS["sudo"][0]), ("-u", None))
        self.assertEqual(sw.split_option("-D", sw.WRAPPER_OPTIONS["sudo"][1]), ("-D", None))

    def test_reads_code_takes_the_program_and_sbatch_stdin(self):
        self.assertTrue(sw.reads_code(["dash"]))
        self.assertTrue(sw.reads_code(["sbatch", "-p", "gpu"]))
        self.assertTrue(sw.reads_code(["sbatch", "-o", __file__]))  # an option's value is not a job script
        self.assertFalse(sw.reads_code(["sbatch", __file__]))  # a named script file wins over stdin
        self.assertFalse(sw.reads_code(["snakemake"]))

    def test_plugin_root_variables_exclude_names_that_point_at_the_project(self):
        for value in ("$CLAUDE_PLUGIN_ROOT/x.py", "${MYC}/x.py", "$MYCELIUM_HOME/x", "$SOME_PLUGIN_ROOT/x.py"):
            self.assertTrue(sw.PLUGIN_ROOT_VAR.match(value), value)
        for value in ("$CLAUDE_PROJECT_DIR/analysis/x.py", "${CLAUDE_PROJECT_DIR}/x.py", "$MYCELIUM_PROJECT_ROOT/x",
                      "$REPO_ROOT/x.py", "$ROOT/x.py"):
            self.assertFalse(sw.PLUGIN_ROOT_VAR.match(value), value)


    def test_command_words_skips_option_dashes_and_a_function_head(self):
        for tokens in (["command", "-p", "cd", "D"], ["command", "--", "cd", "D"], ["builtin", "--", "cd", "D"],
                       ["time", "-p", "--", "cd", "D"], ["command", "-p", "--", "cd", "D"],
                       ["function", "f", "{", "cd", "D"]):
            with self.subTest(tokens=tokens):
                self.assertEqual(sw.command_words(tokens), ["cd", "D"])
        self.assertEqual(sw.command_words(["command", "-v", "cd", "D"])[0], "-v")
        # bash runs a command named `--` after `time`, so nothing there moves the folder
        self.assertEqual(sw.command_words(["time", "--", "cd", "D"]), ["--", "cd", "D"])

    def test_command_words_is_never_empty(self):
        # `function NAME` alone used to give [], and the callers read plain[0]
        for tokens, last in ((["function", "a"], "a"), (["function"], "function"), (["time"], "time"),
                             (["{"], "{"), (["then", "!"], "!"), (["X=1"], "X=1"), (["command", "--"], "--")):
            with self.subTest(tokens=tokens):
                self.assertEqual(sw.command_words(tokens), [last])
        self.assertEqual(sw.lead_end(["function", "a"]), 2)
        self.assertEqual(sw.lead_end(["function", "f", "{"]), 3)
        self.assertEqual(sw.lead_end(["echo", "{"]), 0)

    def test_a_function_call_replays_its_cd_from_where_it_is_called(self):
        def folders(command, start="/r"):
            scopes, cwd, found = sw.FunctionScopes(), start, []
            parts = list(sw.scoped_segments(command))
            for index, part in enumerate(parts):
                plain = sw.command_words(part[0])
                cwd = scopes.visit(parts, index, plain, cwd)
                if plain[0] == "cd" and not sw.pipe_stage(parts, index):
                    cwd = sw.cd_target(cwd, plain)
                found.append((plain[0], cwd))
            return found
        self.assertEqual(folders("f() { cd ..; }; cd /r/a; f; x")[-1], ("x", "/r"))  # `..` of the call folder
        self.assertEqual(folders("f() { cd ..; }; cd /r/a/b; f; x")[-1], ("x", "/r/a"))
        self.assertEqual(folders("g() { cd a; }; f() { g; cd b; }; f; x")[-1], ("x", "/r/a/b"))  # a call in a body
        self.assertEqual(folders("f() { (cd a); cd b; }; f; x")[-1], ("x", "/r/b"))  # a subshell's cd stays in it
        self.assertEqual(folders("f() { cd a; }; f | cat; x")[-1], ("x", "/r"))  # a pipeline stage is a subshell
        self.assertEqual(folders("f() { cd a; }; f() { :; }; f; x")[-1], ("x", "/r"))  # the last definition wins
        self.assertEqual(folders("f() { ( { cd a; } ); cd b; }; f; x")[-1], ("x", "/r/b"))  # a group in a subshell
        self.assertEqual(folders("f() { { cd a; }; cd b; }; f; x")[-1], ("x", "/r/a/b"))  # a plain group leaks its cd

    def test_a_function_body_is_found_behind_leading_words_and_over_lines(self):
        def last(command):
            scopes, cwd = sw.FunctionScopes(), "/r"
            parts = list(sw.scoped_segments(command))
            for index, part in enumerate(parts):
                plain = sw.command_words(part[0])
                cwd = scopes.visit(parts, index, plain, cwd)
                if plain[0] == "cd":
                    cwd = "/r/" + plain[1]
            return cwd
        for command in ("{ g() { cd a; }; }; x", "if true; then g() { cd a; }; fi; x", "! g() { cd a; }; x",
                        "g() {\n cd a\n}\nx", "g()\n{\n cd a\n}\nx", "function g {\n cd a\n}\nx",
                        "function g\n{\n cd a\n}\nx", "function g() {\n cd a\n}\nx"):
            with self.subTest(command=command):
                self.assertEqual(last(command), "/r")
        self.assertEqual(last("{\n cd a\n}\nx"), "/r/a")  # a plain group is not scoped
        self.assertEqual(last("{ cd a; } | cat; x"), "/r")  # a piped group is a subshell
        self.assertEqual(last("echo y | { cd a; }; x"), "/r")

    def test_a_function_body_scopes_its_cd(self):
        def folders(command):
            scopes, cwd, found = sw.FunctionScopes(), "/r", []
            parts = list(sw.scoped_segments(command))
            for index, part in enumerate(parts):
                plain = sw.command_words(part[0])
                cwd = scopes.visit(parts, index, plain, cwd)
                if plain[0] == "cd":
                    cwd = "/r/" + plain[1]
                found.append((plain[0], cwd))
            return found
        self.assertEqual(folders("function f { cd a; }; x")[-1], ("x", "/r"))
        self.assertEqual(folders("f() { cd a; }; x")[-1], ("x", "/r"))
        self.assertEqual(folders("f() { cd a; }; f; x")[-2:], [("f", "/r/a"), ("x", "/r/a")])
        self.assertEqual(folders("{ cd a; }; x")[-1], ("x", "/r/a"))  # a plain group is not scoped

    def test_a_lone_dash_ends_the_options_of_bash_c(self):
        self.assertEqual(sw.shell_payload(["-c", "-", "echo a"], 0), "echo a")
        self.assertEqual(sw.shell_payload(["-c", "-l", "echo a"], 0), "echo a")

    def test_flags_bundled_in_front_of_an_option_with_a_value(self):
        self.assertEqual(sw.bundled_option("-nu", "sudo"), ("n", "-u", None))
        self.assertEqual(sw.bundled_option("-HEubob", "sudo"), ("HE", "-u", "bob"))
        self.assertEqual(sw.bundled_option("-nD", "sudo"), ("n", "-D", None))
        self.assertEqual(sw.bundled_option("-nE", "sudo"), (None, None, None))
        self.assertEqual(sw.bundled_option("-xu", "sudo"), (None, None, None))  # an unknown flag ends the bundle
        self.assertEqual(sw.option_width("mpirun", "--mca", None), 3)
        self.assertEqual(sw.option_width("mpirun", "-n", None), 2)
        self.assertEqual(sw.option_width("sudo", "-u", "bob"), 1)

    def test_a_pipe_feeds_a_group_it_opens(self):
        parts = list(sw.scoped_segments("echo x | (cd D; bash); ls | bash"))
        self.assertEqual([p[4] for p in parts][:2], ["", "|"])  # the pipe is kept over the `(`
        self.assertEqual(sw.fed_segments(parts, 0), [1, 2])
        self.assertEqual(sw.fed_segments(parts, 2), [])
        parts = list(sw.scoped_segments("echo x | { cd D; bash; }; ls"))
        self.assertEqual(sw.fed_segments(parts, 0), [1, 2, 3])
        self.assertEqual(sw.fed_segments(list(sw.scoped_segments("echo x | bash; ls")), 0), [1])

    def test_a_pipe_feeds_the_commands_inside_an_if_or_a_loop(self):
        for command, fed in (("echo x | if true; then bash; fi; ls", [1, 2, 3]),
                             ("echo x | while true; do bash; break; done; ls", [1, 2, 3, 4]),
                             ("echo x | for i in 1; do bash; done; ls", [1, 2, 3]),
                             ("echo x | if a; then if b; then bash; fi; fi; ls", [1, 2, 3, 4, 5]),
                             ("echo x | if a; then for i in 1; do bash; done; fi; ls", [1, 2, 3, 4, 5]),
                             ("echo x | case y in y) bash;; esac; ls", [1, 2, 3])):
            with self.subTest(command=command):
                self.assertEqual(sw.fed_segments(list(sw.scoped_segments(command)), 0), fed)
        # a compound command that does not open right after the pipe is not fed
        self.assertEqual(sw.fed_segments(list(sw.scoped_segments("echo x | cat; if a; then bash; fi")), 0), [1])

    def test_sbatch_names_a_script_only_by_an_operand_that_exists(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            open(os.path.join(folder, "job.sh"), "w").close()
            self.assertTrue(sw.reads_code(["sbatch"], folder))
            self.assertFalse(sw.reads_code(["sbatch", "job.sh"], folder))
            self.assertFalse(sw.reads_code(["sbatch", "--parsable", "job.sh"], folder))  # a flag, not a value
            self.assertTrue(sw.reads_code(["sbatch", "-p", "job.sh"], folder))  # the value of -p
            self.assertFalse(sw.reads_code(["sbatch", "-p", "cpu", "--", "job.sh"], folder))
        self.assertEqual(sw.script_chdir("#!/bin/bash\n#SBATCH -D analysis\n#SBATCH --chdir=tools\n"), "tools")
        self.assertIsNone(sw.script_chdir("#SBATCH -p cpu\n"))


class SymlinkDotDot(unittest.TestCase):
    """Stress finding 31: `..` after a symlinked folder leaves the link target, not the folder holding the link."""

    def setUp(self):
        import tempfile
        self.root = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, self.root)
        os.makedirs(os.path.join(self.root, "analysis", "x"))
        os.makedirs(os.path.join(self.root, "real", "sub"))
        for rel in ("x.py", "analysis/x.py"):
            with open(os.path.join(self.root, rel), "w") as handle:
                handle.write("1\n")
        os.symlink("analysis/x", os.path.join(self.root, "deep"))
        os.symlink("analysis", os.path.join(self.root, "lnk"))

    def test_dot_dot_after_a_symlink_goes_to_the_target_parent(self):
        self.assertEqual(sw.repo_relative(self.root, self.root, "deep/../x.py"), "analysis/x.py")
        self.assertEqual(sw.repo_relative(self.root, os.path.join(self.root, "deep"), "../x.py"), "analysis/x.py")
        self.assertEqual(sw.gated_rel(self.root, self.root, "deep/../x.py", CONFIG), "analysis/x.py")
        self.assertTrue(sw.operand_exists(self.root, "deep/../x.py"))

    def test_dot_dot_after_a_plain_folder_or_a_link_to_the_root_is_unchanged(self):
        self.assertEqual(sw.repo_relative(self.root, self.root, "real/sub/../../x.py"), "x.py")
        self.assertEqual(sw.repo_relative(self.root, self.root, "lnk/../x.py"), "x.py")  # analysis/.. is the root
        self.assertEqual(sw.repo_relative(self.root, self.root, "./analysis/../x.py"), "x.py")

    def test_cd_still_collapses_by_name_like_the_shell(self):
        self.assertEqual(sw.cd_target(self.root, ["cd", "deep/.."]), self.root)


class GateReExports(unittest.TestCase):
    def test_every_public_name_is_the_same_object(self):
        names = [n for n in dir(sw) if not n.startswith("_") and n not in ("fnmatch", "os", "re")]
        self.assertGreater(len(names), 30)
        for name in names:
            with self.subTest(name=name):
                self.assertIs(getattr(gate, name), getattr(sw, name))


if __name__ == "__main__":
    unittest.main()

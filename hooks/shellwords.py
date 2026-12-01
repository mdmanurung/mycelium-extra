"""Shell command words for the plan-approval gate: the tokenizer and the word tables.

Splits a shell command into words and operator tokens, keeps folder moves (`cd`, a wrapper's folder
option) and turns a word into a repository-relative path. hooks/gate.py imports every name here and
re-exports it, so `gate.tokenize` and the rest keep working. Stdlib-only and cheap to import: the hooks
load it on every call.
"""

import fnmatch
import os
import re


SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish", "csh", "tcsh", "ash", "mksh", "rbash", "posh", "yash"}
RUNNERS = re.compile(  # every shell runs a script, so the shells come from SHELLS; `python3.12t` is free-threaded
    r"^(python[\d.]*t?|pypy[\d.]*|ipython[\d.]*|Rscript|R|" + "|".join(sorted(SHELLS)) + r"|jupyter|papermill|quarto|julia|perl|node|torchrun|deepspeed|accelerate|source|\.)$")
LAUNCHERS = ("py.sh", "mxpy")  # the plugin's Python launcher, as hooks/py.sh and as hooks/mxpy
CONTAINERS = {"apptainer", "singularity", "docker", "podman"}  # `exec IMAGE CMD`: CMD is read as if run directly
# ponytail: a plugin or tool root (`$MYC/skills/..`, `$CLAUDE_PLUGIN_ROOT/..`) is never a planned analysis script;
# any other variable is unresolved. A name that points at the project (`$CLAUDE_PROJECT_DIR`) is not a tool root.
# Add a name here if a host's own scripts are denied.
PLUGIN_ROOT_VAR = re.compile(
    r"^\$\{?(?!\w*(?:PROJECT|REPO|WORKSPACE))(MYC\w*|MYCELIUM\w*|CLAUDE_\w+|\w*PLUGIN_ROOT|\w*SKILL_DIR)\}?/")
SHELL_C = re.compile(r"^-[A-Za-z]*c[A-Za-z]*$")  # `-c`, `-lc`, `-ec`, `-ce`: the shell runs inline code
# Mycelium >= 0.8.2 opens its post-action cycle for these runners (tested with 0.9.3 and 0.11.0); `./run.sh` is
# labelled by its path.
MYCELIUM_SEES = re.compile(r"^(python[\d.]*|Rscript|R|jupyter|bash|sh|zsh|dash|ksh|snakemake|sbatch|nextflow|.*\.sh)$")
SCRIPT_EXT = re.compile(r"(\.(py|R|r|sh|ipynb|qmd|Rmd|rmd|jl|smk|pl)$|(^|/)Snakefile$)")
WRAPPERS = {"env", "time", "nohup", "nice", "ionice", "setsid", "command", "builtin", "exec", "stdbuf", "timeout",
            "srun", "conda", "mamba", "micromamba", "pixi", "uv", "uvx", "run", "xvfb-run",
            "poetry", "pipx", "rye", "pdm", "hatch", "npx",
            "xargs", "parallel", "watch", "screen",  # package-manager and process-launcher runners
            "sudo", "doas", "su", "runuser", "flock", "taskset", "numactl", "chrt", "mpirun", "mpiexec",
            "unshare", "chroot"}  # privilege, lock, CPU-placement, MPI and namespace launchers
# Positional words between a wrapper and its command (`flock LOCKFILE CMD`, `chroot NEWROOT CMD`).
WRAPPER_OPERANDS = {"flock": 1, "taskset": 1, "chroot": 1}
VALUE_FLAGS = {"-n", "-p", "--name", "--prefix", "-e", "--environment", "--env", "-C", "--chdir",
               "-J", "--job-name", "-t", "--time", "-A", "--account", "--partition"}
# Value options of the wrappers that precede a command, and the ones that move the command's
# folder; `classify` skips an option's value instead of mistaking it for the command.
_CONDA_OPTIONS = ({"-n", "--name", "-p", "--prefix", "-r", "--root-prefix", "-a", "--attach", "--label",
                   "-e", "--environment", "--manifest-path", "--config", "--cwd"}, {"--cwd"})
WRAPPER_OPTIONS = {
    "xargs": ({"-n", "--max-args", "-P", "--max-procs", "-I", "-i", "--replace", "-d", "--delimiter", "-a",
               "--arg-file", "-s", "--max-chars", "-L", "--max-lines", "-E", "--eof", "--process-slot-var"}, set()),
    "parallel": ({"-j", "--jobs", "-N", "--max-args", "-n", "--colsep", "-C", "-a", "--arg-file", "-S", "--sshlogin",
                  "--results", "--joblog", "--tmpdir", "--delay", "--timeout", "--retries", "--load", "--memfree"}, set()),
    "watch": ({"-n", "--interval", "-d", "--differences"}, set()),
    "screen": ({"-S", "-dmS", "-t", "-c", "-e", "-h", "-p", "-s", "-T"}, set()),
    "ionice": ({"-c", "--class", "-n", "--classdata", "-p", "--pid", "-P", "--pgid", "-u", "--uid"}, set()),
    "env": ({"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, {"-C", "--chdir"}),
    "sudo": ({"-u", "--user", "-g", "--group", "-C", "--close-from", "-h", "--host", "-p", "--prompt", "-r", "--role",
              "-t", "--type", "-U", "--other-user", "-D", "--chdir", "-R", "--chroot", "-T", "--command-timeout"},
             {"-D", "--chdir"}),
    "doas": ({"-u", "-C"}, set()),
    "su": ({"-g", "--group", "-G", "--supp-group", "-s", "--shell", "-w", "--whitelist-environment", "-c",
            "--command"}, set()),
    "runuser": ({"-u", "--user", "-g", "--group", "-G", "--supp-group", "-s", "--shell", "-w",
                 "--whitelist-environment", "-c", "--command"}, set()),
    "flock": ({"-w", "--timeout", "-E", "--conflict-exit-code", "-c", "--command"}, set()),
    "taskset": ({"-c", "--cpu-list"}, set()),
    "numactl": ({"-N", "--cpunodebind", "-m", "--membind", "-C", "--physcpubind", "-i", "--interleave", "-p",
                 "--preferred", "--preferred-many", "-w", "--weighted-interleave"}, set()),
    "chrt": ({"-T", "--sched-runtime", "-P", "--sched-period", "-D", "--sched-deadline"}, set()),
    "mpirun": ({"-n", "-np", "--np", "-N", "-c", "-H", "--host", "-hostfile", "--hostfile", "-machinefile",
                "--machinefile", "-x", "-wdir", "--wdir", "-wd", "-map-by", "--map-by", "-bind-to", "--bind-to",
                "-mca", "--mca", "-ppn", "-genv", "-env", "-f", "-hosts", "-launcher", "--rank-by", "--prefix",
                "-rf", "--rankfile"}, {"-wdir", "--wdir", "-wd"}),
    "unshare": ({"-S", "--setuid", "-G", "--setgid", "--propagation", "-R", "--root", "-w", "--wd", "--map-user",
                 "--map-group", "--monotonic", "--boottime"}, {"-w", "--wd"}),
    "chroot": ({"--userspec", "--groups"}, set()),
    "srun": (VALUE_FLAGS | {"-D", "--chdir"}, {"-D", "--chdir"}),
    "conda": _CONDA_OPTIONS, "mamba": _CONDA_OPTIONS, "micromamba": _CONDA_OPTIONS, "pixi": _CONDA_OPTIONS,
    "uv": ({"--extra", "--no-extra", "--group", "--no-group", "--only-group", "--env-file", "-w", "--with",
            "--with-editable", "--with-requirements", "--package", "--python-platform", "--index",
            "--default-index", "-i", "--index-url", "--extra-index-url", "-f", "--find-links",
            "--index-strategy", "--keyring-provider", "-P", "--upgrade-package", "--upgrade-group",
            "--resolution", "--prerelease", "--fork-strategy", "--exclude-newer", "--exclude-newer-package",
            "--no-sources-package", "--reinstall-package", "--link-mode", "-C", "--config-setting",
            "--config-settings-package", "--no-build-isolation-package", "--no-build-package",
            "--no-binary-package", "--cache-dir", "--refresh-package", "-p", "--python", "--color",
            "--allow-insecure-host", "--directory", "--project", "--config-file"}, {"--directory"}),
}
# Flags of the wrappers that take no value, so the word after one is the command, not its value.
_CONDA_FLAGS = {"-v", "--verbose", "--dev", "--debug-wrapper-scripts", "--no-capture-output",
                "--live-stream", "-h", "--help"}
WRAPPER_FLAGS = {
    "xargs": {"-0", "--null", "-r", "--no-run-if-empty", "-t", "--verbose", "-p", "--interactive", "-x", "--exit",
              "-o", "--open-tty", "--show-limits"},
    "parallel": {"-k", "--keep-order", "--dry-run", "--bar", "--eta", "--progress", "--line-buffer", "--lb", "-u",
                 "--ungroup", "-X", "-m", "-q", "--quote", "--halt-on-error", "--no-notice", "--will-cite",
                 "--citation", "-v", "--verbose", "--pipe", "--group"},
    "watch": {"-t", "--no-title", "-b", "--beep", "-e", "--errexit", "-g", "--chgexit", "-c", "--color", "-x",
              "--exec", "-p", "--precise", "-w", "--no-wrap"},
    "screen": {"-d", "-m", "-dm", "-D", "-r", "-R", "-RR", "-x", "-X", "-L", "-U", "-q", "-A", "-a", "-f",
               "-fn", "-fa", "-l", "-ln", "-O", "-wipe", "-ls", "-list"},
    "ionice": {"-t", "--ignore", "-h", "--help", "-V", "--version"},
    "setsid": {"-c", "--ctty", "-f", "--fork", "-w", "--wait", "-h", "--help", "-V", "--version"},
    "env": {"-i", "--ignore-environment", "-0", "--null", "-v", "--debug", "-h", "--help"},
    "sudo": {"-A", "--askpass", "-B", "--bell", "-b", "--background", "-E", "--preserve-env", "-e", "--edit", "-H",
             "--set-home", "-i", "--login", "-K", "-k", "-l", "--list", "-n", "--non-interactive", "-P",
             "--preserve-groups", "-S", "--stdin", "-s", "--shell", "-V", "-v", "--validate", "--help"},
    "doas": {"-L", "-n", "-s"},
    "su": {"-", "-l", "--login", "-m", "-p", "--preserve-environment", "-P", "--pty", "-f", "--fast", "-h", "--help"},
    "runuser": {"-l", "--login", "-m", "-p", "--preserve-environment", "-P", "--pty", "-f", "--fast"},
    "flock": {"-s", "--shared", "-x", "--exclusive", "-u", "--unlock", "-n", "--nonblock", "-o", "--close", "-F",
              "--no-fork", "-e"},
    "taskset": {"-a", "--all-tasks", "-p", "--pid"},
    "numactl": {"-l", "--localalloc", "-s", "--show", "-H", "--hardware", "-t", "--touch", "--dump"},
    "chrt": {"-b", "--batch", "-d", "--deadline", "-f", "--fifo", "-i", "--idle", "-o", "--other", "-r", "--rr",
             "-R", "--reset-on-fork", "-a", "--all-tasks", "-v", "--verbose", "-m", "--max", "-p", "--pid"},
    "mpirun": {"--oversubscribe", "-oversubscribe", "--allow-run-as-root", "--bind-to-core", "-v", "--verbose",
               "--report-bindings", "-nolocal", "--nolocal", "--tag-output", "--timestamp-output"},
    "unshare": {"-r", "--map-root-user", "-c", "--map-current-user", "-m", "--mount", "-u", "--uts", "-i", "--ipc",
                "-n", "--net", "-p", "--pid", "-U", "--user", "-C", "--cgroup", "-T", "--time", "-f", "--fork",
                "--kill-child", "--mount-proc", "--keep-caps"},
    "srun": {"-v", "-q", "--quiet", "-O", "--overcommit", "-s", "--oversubscribe", "-u", "--unbuffered",
             "-k", "--no-kill", "-l", "--label", "-Q", "--exact", "--exclusive", "--overlap", "--pty",
             "--contiguous", "--help", "--usage", "--verbose"},
    "conda": _CONDA_FLAGS, "mamba": _CONDA_FLAGS, "micromamba": _CONDA_FLAGS, "pixi": _CONDA_FLAGS,
    "uv": {"--all-extras", "--no-dev", "--no-default-groups", "--all-groups", "--dev", "-m", "--module",
           "--only-dev", "--no-editable", "--exact", "--inexact", "--no-env-file", "--isolated", "--active",
           "--no-sync", "--locked", "--frozen", "-s", "--script", "--gui-script", "--all-packages",
           "--no-project", "--no-index", "-U", "--upgrade", "--no-sources", "--reinstall",
           "--compile-bytecode", "--no-build-isolation", "--no-build", "--no-binary", "-n", "--no-cache",
           "--refresh", "--managed-python", "--no-managed-python", "--no-python-downloads", "-q", "--quiet",
           "-v", "--verbose", "--system-certs", "--offline", "--no-progress", "--no-config", "-h", "--help"},
}
# Programs that read, list, edit or search their operands and run none of them. An unknown program
# before a runner (`mpirun -n 4 python x.py`, `sudo -u bob python x.py`) is read as a launcher of that
# runner; these are not (`echo python x.py`, `grep -rn python x/`).
NON_EXEC = {"echo", "printf", "grep", "egrep", "fgrep", "rg", "ag", "ack", "cat", "less", "more", "head", "tail",
            "man", "which", "type", "whereis", "whatis", "apropos", "help", "ls", "wc", "sed", "awk", "sort", "uniq",
            "cut", "tr", "diff", "cmp", "stat", "file", "touch", "chmod", "chown", "ln", "cp", "mv", "rm", "mkdir",
            "tar", "zip", "unzip", "gzip", "md5sum", "sha256sum", "sha1sum", "du", "vim", "vi", "nvim", "nano",
            "emacs", "code", "tee", "test", "[", "[[", "true", "false", "pip", "pip3", "apt", "apt-get", "yum",
            "dnf", "brew", "module", "ml", "alias", "unalias", "export", "set", "unset", "declare", "local",
            "readonly", "history", "git", "gh", "hg", "svn", "curl", "wget", "ssh-add",
            "pytest", "py.test",  # `pytest -k python analysis/demo` stays a test run (hooks/tests/test_gate.py:2707)
            "bat", "pygmentize", "highlight", "shellcheck", "source-highlight"}  # take a language name as a value
# Programs that run a script named straight after their own options (`valgrind ./analysis/run.sh`,
# `chrt 10 analysis/run.sh`); the scan stops at a reader (`sudo cat analysis/a.py`). Roadmap 19, grill Q5.
DIRECT_LAUNCHERS = {"valgrind", "chrt", "mpirun", "mpiexec", "horovodrun", "strace", "ltrace", "perf", "numactl",
                    "taskset", "flock", "sudo", "doas", "runuser", "systemd-run"}
# Options of a launcher whose value is a whole command line (`su -c CMD`, `script -c CMD`, `flock -c CMD`,
# `git rebase -x CMD`); any program's `-c` that holds a runner is read this way.
PAYLOAD_FLAGS = {"-c", "--command", "-x", "--exec"}
WRAPPER_OPTIONS["mpiexec"], WRAPPER_FLAGS["mpiexec"] = WRAPPER_OPTIONS["mpirun"], WRAPPER_FLAGS["mpirun"]
HEAD_SKIP = {"do", "then", "else", "elif", "!", "{", "if", "while", "until", "function", "coproc"}
# Words in front of a command that do not change which command it is, so a `cd` behind them still moves.
CD_LEAD = (HEAD_SKIP - {"function", "coproc"}) | {"time", "builtin", "command"}
DURATION = re.compile(r"^\d+(?:\.\d+)?[smhd]?$")  # a `timeout` duration: 5, 1.5s, 2m, 1h
PATHLIKE = re.compile(r"[\w./~-]+")
LOADS_FOLDER = re.compile(r"\bsys\.path\b|\b(os\.)?chdir\s*\(|\bsetwd\s*\(|\.libPaths\s*\(")


def ansi_literal(value):
    """Decode literal ANSI-C escapes; unsupported spellings stay visibly unresolved."""
    escapes = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n",
               "r": "\r", "t": "\t", "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?"}

    def escape(match):
        token = match.group(1)
        if token in escapes:
            return escapes[token]
        base = 8 if token[0] in "01234567" else 16
        number = int(token if base == 8 else token[1:], base)
        if (token[0] in "01234567x" and number > 127) or 0xD800 <= number <= 0xDFFF:
            raise ValueError("non-text byte or surrogate")
        return chr(number)

    try:
        return re.sub(r"\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}|[0-7]{1,3}|.)",
                      escape, value, flags=re.S).split("\x00", 1)[0]
    except (ValueError, OverflowError):
        return "$<unresolved-ansi-c>"


class Word(str):
    """A word `tokenize` built. `subs` holds the commands of its live `$(...)` and backtick substitutions.

    A substitution in single quotes or after a backslash is text, so it is not listed."""
    subs = ()

    def __new__(cls, text, subs=()):
        word = str.__new__(cls, text)
        word.subs = list(subs)
        return word


def _backtick_end(text, i):
    """Index of the backtick that closes the one at text[i]; -1 if it never closes."""
    j, n = i + 1, len(text)
    while j < n:
        if text[j] == "\\":
            j += 2
        elif text[j] == "`":
            return j
        else:
            j += 1
    return -1


def _unescape_backtick(inner):
    return re.sub(r"\\([`\\$])", r"\1", inner)


def _heredoc_delimiter(text, i):
    """(delimiter or None, end, quoted) for the word after `<<` or `<<-` that starts at text[i]: quotes and
    backslashes are removed, and an unquoted word runs to a blank or an operator, so `END-OF-FILE` and
    `EOF.txt` are whole delimiters. A bare word of digits is the shift in `1 << 2`, not a delimiter. A quoted
    delimiter makes the body plain text; otherwise the body expands `$(...)` and backticks."""
    n, start = len(text), i
    while start < n and text[start] in " \t":
        start += 1
    j, out = start, []
    while j < n and text[j] not in " \t\n;&|()<>":
        c = text[j]
        if c == "\\" and j + 1 < n:
            out.append(text[j + 1])
            j += 2
        elif c in "'\"":
            end = text.find(c, j + 1)
            end = n if end < 0 else end
            out.append(text[j + 1:end])
            j = end + 1
        else:
            out.append(c)
            j += 1
    delimiter = "".join(out)
    quoted = text[start:j] != delimiter
    return (delimiter if j > start and (quoted or not delimiter.isdigit()) else None), j, quoted


def _body_substitutions(body):
    """The commands in `$(...)` and backticks of an unquoted heredoc body: they run, quotes do not hide them."""
    found, i, n = [], 0, len(body)
    while i < n:
        if body[i] == "\\":
            i += 2
        elif body.startswith("$(", i):
            end = _close_paren(body, i + 1)
            found.append(body[i + 2:end])
            i = end + 1
        elif body[i] == "`" and _backtick_end(body, i) >= 0:
            end = _backtick_end(body, i)
            found.append(_unescape_backtick(body[i + 1:end]))
            i = end + 1
        else:
            i += 1
    return found


def _heredoc_body(text, i, delimiter):
    """(body, index after its delimiter line) of the heredoc whose body starts at text[i]."""
    n, lines = len(text), []
    while i < n:
        end = text.find("\n", i)
        end = n if end < 0 else end
        line = text[i:end]
        i = end + 1
        if line.strip() == delimiter:
            break
        lines.append(line)
    return "\n".join(lines), min(i, n)


def _ansi_end(text, i):
    """Index after the `'` that closes the `$'...'` at text[i]; len(text) if it never closes. A backslash
    escapes the next character there, so `$'\\''` is one quote character, not the end of a string."""
    j, n = i + 2, len(text)
    while j < n:
        if text[j] == "\\":
            j += 2
        elif text[j] == "'":
            return j + 1
        else:
            j += 1
    return n


_PLAIN = re.compile(r"[^\\'\"`#()<$;\n]+")  # nothing in `_close_paren` reacts to these ...
_PLAIN_BUT_WORDS = re.compile(r"[^\\'\"`#()<$;\nA-Za-z]+")  # ... or, when it tracks `case`, to these
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_PAREN_ENDS = {}  # text -> {index of a `(`: index of its `)`}, so a long run of `(` is scanned once


def _at_command(text, j):
    """Whether a word at text[j] starts a command: after `;`, `&`, `|`, `(`, `{`, a newline, or a word such
    as `then`, so `echo case in` is not the start of a `case`."""
    k = j
    while k > 0 and text[k - 1] in " \t":
        k -= 1
    if k == 0 or text[k - 1] in ";&|(){\n":
        return True
    m = k
    while m > 0 and text[m - 1].isalpha():
        m -= 1
    return text[m:k] in ("then", "do", "else", "elif", "time")


def _close_paren(text, i):
    """Index of the `)` that closes the `(` at text[i]; len(text) if it never closes.

    Quotes, nested substitutions, comments, heredoc bodies and `case` patterns inside follow the shell's
    rules, so a quote character inside a single-quoted word does not end an outer double-quoted string and the
    `)` after a `case` pattern does not close the substitution. One scan records the end of every `(` it
    passes, so `((((...))))` costs one pass, not one per parenthesis."""
    ends = _PAREN_ENDS.get(text)
    if ends is not None and i in ends:
        return ends[i]
    if len(_PAREN_ENDS) > 32:
        _PAREN_ENDS.clear()
    ends = _PAREN_ENDS.setdefault(text, {})
    n, j, opened, pending = len(text), i, [], []
    skip = _PLAIN_BUT_WORDS if text.find("case", i) >= 0 else _PLAIN  # words matter only if a `case` may open
    cases = []  # one per open `case`: "head" until its `in`, then "pattern" or "body"
    while j < n:
        plain = skip.match(text, j)  # skip the characters that mean nothing here in one step
        if plain:
            j = plain.end()
            continue
        c = text[j]
        if c == "\\":
            j += 2
            continue
        if c == "'":
            end = text.find("'", j + 1)
            j = n if end < 0 else end + 1
            continue
        if c == "$" and text.startswith("$'", j):
            j = _ansi_end(text, j)
            continue
        if c == '"':
            j = _quoted(text, j)[0] + 1
            continue
        if c == "`":
            end = _backtick_end(text, j)
            j = j + 1 if end < 0 else end + 1
            continue
        if c == "#" and text[j - 1] in " \t\n;&|()":
            end = text.find("\n", j)
            j = n if end < 0 else end
            continue
        if c.isalpha():  # a whole word: only one at the start of a command can be `case`, `in` or `esac`
            end = _WORD.match(text, j).end()
            if text[j - 1] in " \t\n;&|(){":
                word = text[j:end]
                if word == "case" and _at_command(text, j):
                    cases.append("head")
                elif word == "in" and cases and cases[-1] == "head":
                    cases[-1] = "pattern"
                elif word == "esac" and cases:
                    cases.pop()
            j = end
            continue
        if c == ";" and cases and cases[-1] == "body" and text.startswith((";;", ";&"), j):
            cases[-1] = "pattern"
            j += 2
            continue
        if cases and cases[-1] == "pattern" and c in "()":
            if c == ")":
                cases[-1] = "body"  # the `)` that ends a case pattern closes nothing
            j += 1
            continue
        if c == "(":
            opened.append(j)
        elif c == ")":
            if opened:
                ends[opened.pop()] = j
            if not opened:
                return j
        elif c == "<" and text.startswith("<<<", j):
            j += 3
            continue
        elif c == "<" and text.startswith("<<", j):
            delimiter, j, _ = _heredoc_delimiter(text, j + 2 + text.startswith("-", j + 2))
            if delimiter is not None:
                pending.append(delimiter)
            continue
        elif c == "\n" and pending:
            j += 1
            for delimiter in pending:
                j = _heredoc_body(text, j, delimiter)[1]
            pending = []
            continue
        j += 1
    for start in opened:
        ends[start] = n
    return n


def _arithmetic_end(text, i):
    """Index of the last `)` of the arithmetic command `((...))` at text[i]; -1 if the two parentheses open
    nested subshells instead (`((cmd); cmd)`, `(( cmd ) )`). An expression that opens with `(` is read as
    subshells too: some shells run `(((cmd)))`, and reading it as commands costs nothing."""
    end = _close_paren(text, i)
    if (i + 3 <= end < len(text) and text[end - 1] == ")" and _close_paren(text, i + 1) == end - 1
            and not text[i + 2:end - 1].lstrip().startswith("(")):
        return end
    return -1


def _quoted(text, i):
    """Read the double-quoted string that opens at text[i]: (index of its closing quote, or len(text) if it never
    closes; the characters it holds, escapes resolved; the commands of its live substitutions).

    A `"` inside `${...}` opens a string of its own, so `"${x:-"'"}"` is closed by its last quote."""
    n, j, out, subs, braces = len(text), i + 1, [], [], 0
    while j < n and (text[j] != '"' or braces):
        c = text[j]
        if c == "\\" and j + 1 < n and text[j + 1] in '"\\$`\n':  # the only escapes inside double quotes
            if text[j + 1] != "\n":
                out.append(text[j + 1])
            j += 2
        elif c == '"':  # inside `${...}`: a nested string
            end, value, found = _quoted(text, j)
            out.append(value)
            subs.extend(found)
            j = end + 1
        elif c == "$" and text.startswith("${", j):
            braces += 1
            out.append("${")
            j += 2
        elif c == "}" and braces:
            braces -= 1
            out.append(c)
            j += 1
        elif c == "$" and text.startswith("$(", j):
            end = _close_paren(text, j + 1)
            out.append(text[j:end + 1])
            subs.append(text[j + 2:end])
            j = end + 1
        elif c == "`" and _backtick_end(text, j) >= 0:
            end = _backtick_end(text, j)
            out.append(text[j:end + 1])
            subs.append(_unescape_backtick(text[j + 1:end]))
            j = end + 1
        else:
            out.append(c)
            j += 1
    return j, "".join(out), subs


def tokenize(command, bodies=None, operators=None):
    """Split a shell command into words and operator tokens.

    Quote-aware; `$(...)` and backticks stay inside their word, and the word lists the live ones in `.subs`;
    heredoc bodies and comments are dropped, since they are not commands. Newlines become ";". If given,
    `bodies` gets one entry per `<<` token, in order: its heredoc text, or "".
    """
    bodies = [] if bodies is None else bodies
    tokens, word, subs, i, n = [], [], [], 0, len(command)
    heredocs = []
    in_word = False

    def flush():
        if in_word:
            tokens.append(Word("".join(word), subs))
        del word[:]
        del subs[:]
        return False

    while i < n:
        c = command[i]
        if c == "\\" and i + 1 < n:
            if command[i + 1] == "\n":  # a line continuation joins the two lines; it is not a word or a separator
                i += 2
                continue
            word.append(command[i + 1])
            in_word = True
            i += 2
        elif c == "$" and command.startswith("$'", i):
            literal = re.match(r"\$'((?:\\[\s\S]|[^'\\])*)'", command[i:])
            word.append(ansi_literal(literal.group(1)) if literal else "$<unresolved-ansi-c>")
            in_word = True
            i += literal.end() if literal else n - i
        elif c == "'":
            end = command.find("'", i + 1)
            end = n if end < 0 else end
            word.append(command[i + 1:end])
            in_word = True
            i = end + 1
        elif c == '"':
            end, value, found = _quoted(command, i)
            word.append(value)
            subs.extend(found)
            in_word = True
            i = end + 1
        elif c == "$" and command.startswith("$(", i):
            end = _close_paren(command, i + 1)
            word.append(command[i:end + 1])
            subs.append(command[i + 2:end])
            in_word = True
            i = end + 1
        elif c == "`" and _backtick_end(command, i) >= 0:
            end = _backtick_end(command, i)
            word.append(command[i:end + 1])
            subs.append(_unescape_backtick(command[i + 1:end]))
            in_word = True
            i = end + 1
        elif c == "#" and not in_word:  # a comment runs to the end of the line; `a#b` is one word
            end = command.find("\n", i)
            i = n if end < 0 else end
        elif c in "<>" and command.startswith("(", i + 1) and command[i - 1:i] != c:
            # `<(cmd)` and `>(cmd)`: a process substitution is one word, as `$(...)` is
            in_word = flush()
            end = _close_paren(command, i + 1)
            word.append(command[i:end + 1])
            subs.append(command[i + 2:end])
            in_word = True
            i = end + 1
        elif c in " \t\r":
            in_word = flush()
            i += 1
        elif c == "\n":
            in_word = flush()
            tokens.append(";")
            i += 1
            for delimiter, slot, quoted in heredocs:
                body, i = _heredoc_body(command, i, delimiter)
                bodies[slot] = body if quoted else Word(body, _body_substitutions(body))
            heredocs = []
        elif c == "(" and command.startswith("((", i) and _arithmetic_end(command, i) > 0:
            end = _arithmetic_end(command, i)  # `((x = 1 << 2))`: arithmetic, one word, no commands
            in_word = flush()
            tokens.append(Word(command[i:end + 1], substitutions(command[i:end + 1])))
            i = end + 1
        elif c in ";&|()<>":
            in_word = flush()
            j = i
            # `<<<` is a here-string; a parenthesis is always one token, so `((a); b)` opens two subshells
            while j < n and command[j] == c and j - i < (3 if c == "<" else 1 if c in "()" else 2):
                j += 1
            op = command[i:j]
            if op in ("<<",) and command.startswith("-", j):
                j += 1
            if c == "|" and command.startswith("&", j):  # `|&`: stdout and stderr piped, one operator
                j += 1
            elif c in "<>" and command.startswith("&", j):
                j += 1
                while j < n and (command[j].isdigit() or command[j] == "-"):
                    j += 1
            elif c == ">" and command.startswith("|", j):  # `>|`: clobber redirect, one operator
                j += 1
            elif c == "&" and command.startswith(">", j):  # `&>`: stdout and stderr, one operator
                j += 1
            tokens.append(command[i:j])
            if operators is not None:
                operators.append(command[i:j])
            i = j
            if op == "<<":
                bodies.append("")
                delimiter, _, quoted = _heredoc_delimiter(command, i)
                if delimiter is not None:
                    heredocs.append((delimiter, len(bodies) - 1, quoted))
        else:
            word.append(c)
            in_word = True
            i += 1
    flush()
    return tokens


def is_separator(token):
    return token in (";", ";;", "&", "&&", "|", "||", "(", ")", "|&")


def segments(command):
    current = []
    for token in tokenize(command):
        if is_separator(token):
            if current:
                yield current
            current = []
        else:
            current.append(token)
    if current:
        yield current


def is_assignment(token):
    return re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", token) is not None


def expand_user(cwd, token):
    """`os.path.expanduser`, plus the shell's `~+` (the working folder). `~-` (the previous folder) stays as written."""
    if token == "~+" or token.startswith("~+/"):
        return str(cwd) + token[2:]
    return os.path.expanduser(token)


def physical_join(cwd, token):
    """`cwd` joined with `token` the way the kernel resolves a path: a `..` after a symlink leads to the link
    target's parent, not to the folder holding the link. `normpath` alone gets that wrong for `deep/../x.py`
    with `deep -> analysis/x`. (`cd deep/..` is different: the shell collapses it by name, as cd_target does.)"""
    path = os.path.join(cwd, token)
    if ".." not in token.split("/") or not os.path.isabs(path):
        return os.path.normpath(path)
    cur = "/"
    for part in path.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            cur = os.path.dirname(os.path.realpath(cur) if os.path.islink(cur) else cur)
        else:
            cur = os.path.join(cur, part)
    return cur


def repo_relative(root, cwd, token):
    token = expand_user(cwd, token)
    path = physical_join(cwd, token)
    rel = os.path.relpath(os.path.realpath(path), os.path.realpath(root))
    if rel.startswith(".."):
        rel = os.path.relpath(path, root)
    if rel.startswith("..") or rel == ".":
        return None
    return rel.replace(os.sep, "/")


def operand_exists(cwd, token):
    """True if a command operand names a file or folder that exists, resolved from the command's folder."""
    return os.path.exists(physical_join(cwd, expand_user(cwd, token)))


def gated_rel(root, cwd, token, config):
    rel = repo_relative(root, cwd, token)
    if rel is None:
        return None
    for pattern in config["gated_paths"]:
        glob = pattern.replace("**", "*")
        if fnmatch.fnmatch(rel, glob) or fnmatch.fnmatch(rel + "/", glob):
            return rel
    return None


# `importlib.import_module("a.b")`, `__import__("a.b")` and `runpy.run_module("a.b")` name a module by a string
STRING_IMPORT = re.compile(r"""(?:import_module|__import__|run_module)\(\s*['"]([\w.]+)['"]""")
PY_IMPORT = re.compile(r"(?:^|[;\n]|\s)(?:import\s+([\w.]+(?:\s*,\s*[\w.]+)*)|from\s+([\w.]+)\s+import\s+([\w\s,]+))")


def imported_modules(text):
    """Module paths (`a/b`) that inline Python code imports: `import a.b`, `from a import b, c`."""
    names = []
    for plain, package, members in PY_IMPORT.findall(text):
        if plain:
            names += [name.strip() for name in plain.split(",")]
        else:
            names += [package + "." + member.strip() for member in members.split(",") if member.strip()]
            names.append(package)
    names += STRING_IMPORT.findall(text)
    return [name.replace(".", "/") for name in names if name]


def module_files(root, cwd, module, config, search=()):
    """Gated files a module path (`a/b`) names: under the working folder, or under a `PYTHONPATH` folder."""
    found = []
    for base in ("",) + tuple(search):
        rel = gated_rel(root, cwd, os.path.join(base, module) + ".py", config)
        if rel and os.path.isfile(os.path.join(root, rel)):
            found.append(rel)
    return found


def read_scripts(root, cwd, text, config):
    """Gated scripts a command line names as operands: what `cat FILE` or `<FILE` in a substitution feeds on."""
    return [r for r in (gated_rel(root, cwd, t, config) for t in tokenize(text) if SCRIPT_EXT.search(t)) if r]


def paths_in_text(root, cwd, text, config, search=()):
    """Gated scripts named in inline code; any gated path if the code imports from or moves into a folder.
    An imported module counts when its file exists (`import analysis.a` runs `analysis/a.py`). `search` lists
    the folders `PYTHONPATH` adds, where a bare module name (`import a`) is looked up too."""
    loads = LOADS_FOLDER.search(text) is not None
    found = []
    for module in imported_modules(text):
        found += module_files(root, cwd, module, config, search)
    for word in PATHLIKE.findall(text):
        # after a folder change a bare name names a folder too (`setwd("analysis")`); otherwise it needs a path shape
        rel = gated_rel(root, cwd, word, config) if (loads or "/" in word or "." in word) else None
        if rel and (loads or SCRIPT_EXT.search(rel)):
            found.append(rel)
    return found


def split_option(token, flags):
    """(option, attached value or None) if token is one of flags, as `-C DIR`, `-CDIR` or `--chdir=DIR`."""
    if token in flags:
        return token, None
    if token.startswith("--"):
        name, equals, value = token.partition("=")
        return (name, value) if equals and name in flags else (None, None)
    if token.startswith("-") and token[:2] in flags and len(token) > 2:
        return token[:2], token[2:]
    return None, None


# Wrapper options that take two values (`mpirun --mca KEY VALUE`, `-genv NAME VALUE`).
WRAPPER_PAIRS = {"mpirun": {"-mca", "--mca", "-gmca", "--gmca", "-genv", "-env", "-set"}}
WRAPPER_PAIRS["mpiexec"] = WRAPPER_PAIRS["mpirun"]


def bundled_option(token, wrapper):
    """(letters, option, attached value) for a bundle of short flags that ends in an option with a value, as
    `sudo -nu bob`, `-Eu bob` and `-HEubob`: `letters` are the flags before it; (None, None, None) if
    `token` is no such bundle. The value is None when it is the next word."""
    options, flags = WRAPPER_OPTIONS.get(wrapper, ((), ()))[0], WRAPPER_FLAGS.get(wrapper, ())
    if not re.match(r"^-[A-Za-z]{2,}$", token):
        return None, None, None
    for k in range(1, len(token)):
        letter = "-" + token[k]
        if letter in options:
            return token[1:k], letter, token[k + 1:] or None
        if letter not in flags:
            break
    return None, None, None


def option_width(wrapper, flag, inline):
    """How many words a wrapper option takes in all: the option, and its value or values."""
    return 1 if inline is not None else 3 if flag in WRAPPER_PAIRS.get(wrapper, ()) else 2


class UnknownFolder(str):
    """The outer folder, standing in for a command's real one when a wrapper's folder option held an
    expansion that cannot be resolved (`env -C "$X/a"`). `raw` is that option's text; `readings` are the other
    (label, paths) readings of the run, for a plan to cover instead of the one returned."""
    def __new__(cls, path, raw, readings=()):
        folder = str.__new__(cls, path)
        folder.raw, folder.readings = raw, list(readings)
        return folder


def move_folder(cwd, value):
    """The folder after a wrapper's folder option: `$PWD`/`${PWD}` and `$HOME`/`${HOME}` are resolved; a value
    that still holds `$` or a backtick, or a relative move from an unknown folder, gives an UnknownFolder."""
    unknown = isinstance(cwd, UnknownFolder)
    if not unknown:
        value = re.sub(r"\$(?:\{(PWD|HOME)\}|(PWD|HOME)(?![A-Za-z0-9_]))",
                       lambda m: cwd if "PWD" in m.group(0) else os.path.expanduser("~"), value)
    if re.search(r"[$`*?\[]", value):  # an expansion or a glob: the shell decides where this goes
        return cwd if unknown else UnknownFolder(cwd, value)
    path = os.path.normpath(os.path.join(cwd, expand_user(cwd, value)))
    return UnknownFolder(path, cwd.raw, cwd.readings) if unknown and not os.path.isabs(
        expand_user(cwd, value)) else path


def cd_target(cwd, tokens):
    rest = tokens[1:]
    while rest and rest[0] != "-" and rest[0].startswith("-") and rest[0] in ("-P", "-L", "-e", "-@", "--"):
        rest.pop(0)  # `cd -P -- DIR`: options come before the folder
    target = rest[0] if rest else os.path.expanduser("~")
    if target == "-" or re.match(r"^[+-]\d+$|^~[+-]\d+$|^~-(/|$)", target):  # OLDPWD or the stack: not tracked
        return move_folder(cwd, "$OLDPWD")
    if re.search(r"[$`*?\[]", target):  # an expansion or a glob: move_folder reads it as unresolved
        return move_folder(cwd, target)
    return os.path.normpath(os.path.join(cwd, expand_user(cwd, target)))


def substitutions(text):
    """The commands inside the live `$(...)`, `<(...)`, `>(...)` and backticks of one shell word, as written.

    A tokenized word already lists them in `.subs`; this reads a plain string the same way: a substitution in
    single quotes or after a backslash is text and is skipped."""
    found, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == "\\":  # an escaped `$` or backtick is text
            i += 2
        elif c == "$" and text.startswith("$'", i):  # an ANSI-C string: a backslash escapes its quote
            i = _ansi_end(text, i)
        elif c == "'":  # so is anything in single quotes
            end = text.find("'", i + 1)
            i = n if end < 0 else end + 1
        elif c == '"':
            end, _, inner = _quoted(text, i)
            found += inner
            i = end + 1
        elif text.startswith("$(", i):
            end = _close_paren(text, i + 1)
            found.append(text[i + 2:end])
            i = end + 1
        elif c in "<>" and text.startswith("(", i + 1) and text[i - 1:i] != c:  # a process substitution runs too
            end = _close_paren(text, i + 1)
            found.append(text[i + 2:end])
            i = end + 1
        elif c == "`" and _backtick_end(text, i) >= 0:
            end = _backtick_end(text, i)
            found.append(_unescape_backtick(text[i + 1:end]))
            i = end + 1
        else:
            i += 1
    return found


def scoped_segments(command, bodies=None):
    """Like segments(), with parentheses kept as scope: yield (tokens, opened, closed, heredocs, before).

    `closed` parentheses end before this segment and `opened` ones start before it, so
    `(cd D); cmd` reads cmd in the outer folder and `popd` is never mistaken for a plain cd.
    `heredocs` holds this segment's `<<` bodies, in order; `before` is the separator that led to it
    (`|` when the previous segment's output is its stdin).
    """
    bodies = [] if bodies is None else bodies
    current, opened, closed, own, used, before = [], 0, 0, [], 0, ""
    for token in tokenize(command, bodies):
        if token in ("<<", "<<-"):
            own.append(bodies[used])
            used += 1
        if token == "(":
            if current:
                yield current, opened, closed, own, before
                current, opened, closed, own = [], 0, 0, []
            opened += 1
            before = before if before in ("|", "|&") else token  # `echo x | (bash)`: the pipe still feeds it
        elif token == ")":
            if current:
                yield current, opened, closed, own, before
                current, opened, closed, own = [], 0, 0, []
            closed += 1
            before = token
        elif is_separator(token):
            if current:
                yield current, opened, closed, own, before
                current, opened, closed, own = [], 0, 0, []
            before = token
        else:
            current.append(token)
    if current:
        yield current, opened, closed, own, before


PIPES = ("|", "|&")


def pipe_stage(parts, index):
    """Whether parts[index] is a pipeline stage on its own (`cd D | cat`, `echo x | cd D`). A stage runs in a
    subshell, so a `cd` there does not move the commands after the pipeline. The first segment of a group a
    pipe feeds (`echo x | (cd D; bash)`, `| { cd D; bash; }`) is not one: its `cd` holds inside the group."""
    tokens, opened, _, _, before = parts[index]
    return (before in PIPES and not opened and "{" not in tokens[:lead_end(tokens)]
            or index + 1 < len(parts) and parts[index + 1][4] in PIPES)


def definition_name(tokens):
    """NAME when these segment words are `NAME` or `function NAME`, behind leading words; else None."""
    k = lead_end(tokens)
    if k == len(tokens) - 1 or k == len(tokens) and "function" in tokens:
        return tokens[-1]
    return None


def moved(body, cwd):
    """The folder after a function body's folder moves (see FunctionScopes), replayed from `cwd`."""
    for kind, argument in body:
        if kind == "call":
            cwd = moved(argument, cwd)
        elif argument[0] == "popd" or argument[0] == "pushd" and len(argument) == 1:
            cwd = move_folder(cwd, "$OLDPWD")
        else:
            cwd = cd_target(cwd, argument)
    return cwd


class FunctionScopes:
    """Where the commands of a function body run. A `cd` in `function NAME { ...; }` or `NAME() { ...; }`
    moves the folder for the rest of the body and for a later call of NAME; it does not move the commands
    after the closing `}`, because the body runs only when NAME is called. A call replays the body's `cd`
    words from the folder it is called in. A plain `{ ...; }` group is not scoped: it runs where it stands,
    unless a pipe leads into it or out of it, which makes it a subshell.

    `visit` is called for each segment of `scoped_segments` before its command is read, and returns the
    folder that segment runs in."""

    def __init__(self):
        # one [function name or None, folder before the body, its folder moves, piped, open subshells] per `{`
        self.open = []
        self.called = {}  # function name -> the folder moves of its body: ("cd", words) or ("call", body)

    def visit(self, parts, index, plain, cwd):
        tokens, opened, closed, _, before = parts[index]
        lead = tokens[:lead_end(tokens)]
        prev = parts[index - 1][0] if index else []
        name, at = None, lead.index("{") if "{" in lead else -1
        if "function" in lead[:at] and lead.index("function") + 1 < at:  # `function NAME {`
            name = lead[lead.index("function") + 1]
        # `NAME() {` and `NAME()\n{` (the `()` is the definition's, not a subshell), `function NAME\n{`
        definition = at == 0 and opened == closed == 1 and before in (")", ";")
        if at == 0 and (definition or opened == closed == 0 and "function" in prev):
            name = definition_name(prev)
        if self.open and not definition:
            self.open[-1][4] = max(self.open[-1][4] - closed, 0)
        if tokens[:1] == ["}"] and self.open:
            name_, saved, body, piped, _ = self.open.pop()
            local = name_ or piped or index + 1 < len(parts) and parts[index + 1][4] in PIPES
            if name_:
                self.called[name_] = body
            if local:
                cwd = saved
            elif self.open and not self.open[-1][4]:  # a group moves the folder of the body that holds it,
                self.open[-1][2].extend(body)  # unless a subshell holds the group
        if self.open and not definition:
            self.open[-1][4] += opened
        for k in range(lead.count("{")):
            self.open.append([name if k == 0 else None, cwd, [], before in PIPES, 0])
        word = plain[0] if plain and not is_assignment(plain[0]) else None
        later = parts[index + 1] if index + 1 < len(parts) else ((), 0, 0, 0, "")
        if "function" in lead and len(lead) == len(tokens) or later[0][:1] == ["{"] and later[1] == later[2] == 1 and later[4] in (")", ";"):
            word = None  # the name in `NAME() {` or `function NAME` is not a call
        stage = pipe_stage(parts, index)
        if self.open and word and not stage and not self.open[-1][4]:
            if word in ("cd", "pushd", "popd"):
                self.open[-1][2].append(("cd", plain))
            elif word in self.called:
                self.open[-1][2].append(("call", self.called[word]))
        return moved(self.called[word], cwd) if word in self.called and not stage else cwd


def reads_code(tokens, cwd=None):
    """Whether this segment runs code from stdin as shell: a shell, or sbatch (its job script), not an
    interpreter of another language. `tokens` start at the program, so a wrapper is already skipped.

    A heredoc or pipe into `python3` or `Rscript` is that language's code, which the shell reader
    cannot parse: scanning it as shell would deny harmless data, so only a shell's stdin is read.
    sbatch reads the script from stdin only when no script file is named; an operand that exists on disk
    and is not an option's value is that file.
    """
    word = os.path.basename(tokens[0])
    if word in SHELLS:
        return True
    if word != "sbatch":
        return False
    return not sbatch_script_named(tokens, cwd)


COMPOUND_OPEN = ("if", "while", "until", "for", "select", "case")
COMPOUND_CLOSE = ("fi", "done", "esac")


def fed_segments(parts, index):
    """The indexes of the segments (of `scoped_segments`) that read the output of parts[index]: the next one
    after a pipe, and every segment of a subshell, `{ ...; }` group or `if`/`while`/`for`/`case` command that
    opens right there, so `echo cmd | (cd D; bash)` feeds `bash` too."""
    nxt = index + 1
    if nxt >= len(parts) or parts[nxt][4] not in PIPES:
        return []
    found, depth, braces, keywords = [], 0, 0, 0
    for k in range(nxt, len(parts)):
        tokens, opened, closed = parts[k][0], parts[k][1], parts[k][2]
        if k > nxt:
            depth -= closed
            if depth <= 0 and braces <= 0 and keywords <= 0:
                break
        depth += opened
        braces += tokens[:1] == ["{"]
        braces -= tokens[:1] == ["}"]
        keywords += sum(t in COMPOUND_OPEN for t in tokens[:lead_end(tokens) + 1])  # `then if b`, `do while c`
        keywords -= tokens[0] in COMPOUND_CLOSE
        found.append(k)
        if k == nxt and depth <= 0 and braces <= 0 and keywords <= 0:
            break
    return found


# sbatch options that take no value: the word after one of these can be the job script
SBATCH_FLAGS = {"--parsable", "-Q", "--quiet", "-v", "--verbose", "-h", "--help", "--usage", "-V", "--version",
                "-W", "--wait", "--test-only", "--exclusive", "--requeue", "--no-requeue", "-s", "--oversubscribe",
                "-H", "--hold", "--contiguous", "-O", "--overcommit", "-k", "--no-kill", "--spread-job",
                "--use-min-nodes", "--reboot", "--ignore-pbs", "--get-user-env", "--wait-all-nodes"}


def sbatch_script_named(tokens, cwd):
    """Whether sbatch's operands name a script file that exists: it then ignores stdin. A word after an option
    that takes a value is that value; one after a flag (`--parsable`) or `--` is an operand."""
    for k, t in enumerate(tokens[1:], 1):
        before = tokens[k - 1]
        value = before.startswith("-") and before != "--" and "=" not in before and before not in SBATCH_FLAGS
        if t and not t.startswith("-") and not value and operand_exists(cwd or "", t):
            return True
    return False


def script_chdir(text):
    """The folder a job script asks for with `#SBATCH -D DIR` or `#SBATCH --chdir=DIR` (the last one); None if
    it names none."""
    found = re.findall(r"^[ \t]*#SBATCH[ \t]+(?:-D[ \t]*|--chdir(?:=|[ \t]+))(?:\"([^\"]*)\"|'([^']*)'|(\S+))",
                       str(text), re.M)
    return next((g for g in found[-1] if g), None) if found else None


def shell_payload(args, j):
    """The inline code of `bash -c CODE`: the first word after the `-c` at args[j] that is not an option, so
    `-c -l CODE` and `-c -o pipefail CODE` read CODE. None if there is none."""
    k = j + 1
    while k < len(args):
        token = args[k]
        if token in ("--", "-"):  # either ends the options
            return args[k + 1] if k + 1 < len(args) else None
        if token in ("-o", "-O", "+o", "+O", "--rcfile", "--init-file"):
            k += 2
        elif token.startswith(("-", "+")) and len(token) > 1:
            k += 1
        else:
            return token
    return None


def wrapper_text(tokens, i):
    """The shell text a wrapper takes with `-c`, for the program at tokens[i]: `su [USER] -c CMD`,
    `runuser -l USER -c CMD` and `flock LOCK -c CMD`. None if there is none: `runuser -u USER CMD` and
    `flock LOCK CMD` run the words after them themselves."""
    word, rest = os.path.basename(tokens[i]), tokens[i + 1:]
    if word == "flock":  # only an option before the command is flock's own `-c`
        k, seen = 0, False
        while k < len(rest):
            token = rest[k]
            if token in ("-w", "--timeout", "-E", "--conflict-exit-code"):
                k += 2
            elif token in ("-c", "--command"):
                return rest[k + 1] if k + 1 < len(rest) else None
            elif token.startswith("--command="):
                return token.split("=", 1)[1]
            elif token.startswith("-"):
                k += 1
            elif seen:
                return None
            else:
                seen, k = True, k + 1
        return None
    if word == "runuser" and any(t in ("-u", "--user") or t.startswith("--user=") for t in rest):
        return None
    if word not in ("su", "runuser"):
        return None
    for j, token in enumerate(rest):
        if token == "--":
            return None
        if token.startswith("--command="):
            return token.split("=", 1)[1]
        if SHELL_C.match(token) or token == "--command":
            return rest[j + 1] if j + 1 < len(rest) else None
    return None


def lead_end(tokens):
    """Index where the command starts in a segment: past assignments, the words that only lead into a command
    (`then`, `{`, `!`, `time`, `builtin`, `command -p`) and `function NAME`. `--` ends the options of `command`
    and `builtin` (and of `time -p`), but `time -- cd D` runs a command named `--`, so it moves nothing.
    len(tokens) when nothing else is left."""
    k = 0
    while k < len(tokens):
        token = tokens[k]
        if token == "function":
            k += 2
        elif is_assignment(token) or token in CD_LEAD or (
                k and (token == "-p" and tokens[k - 1] in ("time", "command", "builtin", "-p")
                       or token == "--" and tokens[k - 1] in ("command", "builtin", "-p"))):
            k += 1
        else:
            break
    return min(k, len(tokens))


def command_words(tokens):
    """The segment from its command on: `if true; then cd D` and `command -p cd D` are read as `cd D`. A
    segment with nothing but leading words keeps its last word, so the result is never empty."""
    return tokens[min(lead_end(tokens), len(tokens) - 1):]

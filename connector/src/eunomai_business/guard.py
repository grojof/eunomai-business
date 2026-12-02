"""Files Claude never writes or saves: the project's context and the repository's configuration, which only IT
changes, and anything Windows runs or opens as a program on a double click, since the workspace folder lives on
the user's computer.

The same rules serve two barriers. The PreToolUse hook denies a write as it is attempted (the file tools always; the
sandbox shell best effort, since it sees a command as text), so Claude learns at once and nothing dangerous lands
on the computer. `version_save` enforces them on the host, where the sandbox cannot reach: context and
configuration files are put back as the last save point has them, and an executable stops the save.

Executables are refused everywhere Claude writes. Context and configuration rules apply inside workspaces only, so
the plugin does not get in the way of Cowork's own files elsewhere.

The hook also keeps the sandbox shell out of a workspace's repository: Cowork's sandbox can create files there but
not delete them, so a git command that touches .git leaves a lock or temporary objects behind, and the next save
stops. Like every rule on a shell command, this sees text and prevents mistakes; it is not a boundary.

A task in the cloud (the unified Claude experience) reaches the computer through the tools Claude Desktop relays from
it: of those only an exact list passes (the connector's, the browser pane, the computer's tools that only read), and
the connector's workspace tools are how such a task changes a workspace's files. Claude's own tools are checked the
same wherever the hook runs: what decides is the tool's name, never an environment variable.

Standard library only: in the cloud, start.py runs it without the connector's environment.
"""

import argparse
import json
import os
import re
import sys
from typing import NamedTuple

from . import data_dir, plugin_name, rules

CONTEXT_FILES = {"agents.md", "claude.md"}
# Claude's configuration, the repository's, the project's declaration, and continuous integration, which runs on
# IT's servers; what runs on its own on a computer that opens or installs the project (an editor's tasks, git hooks,
# a package registry); and submodules, which fetch another repository.
CONFIG_FOLDERS = {".claude", ".eunomai", ".git", ".gitea", ".github", ".forgejo", ".circleci", ".woodpecker", ".vscode",
                  ".husky"}
CONFIG_FILES = {".mcp.json", ".gitlab-ci.yml", ".woodpecker.yml", ".drone.yml", "jenkinsfile", "azure-pipelines.yml",
                "bitbucket-pipelines.yml", ".gitmodules", ".npmrc"}
# What Windows runs, installs or follows on a double click. Script sources that need an interpreter's file
# association (.js through Windows Script Host, .py through the Python launcher) cannot be refused without refusing
# every web application; turning those associations off is an operating-system control (docs/barriers.md).
HOST_EXECUTABLES = {".appinstaller", ".application", ".appref-ms", ".appx", ".bat", ".chm", ".cmd", ".com", ".cpl",
                    ".diagcab", ".exe", ".gadget", ".hta", ".jar", ".jse", ".library-ms", ".lnk", ".msc", ".msi",
                    ".msix", ".msp", ".pif", ".ps1", ".psd1", ".psm1", ".reg", ".scf", ".scr", ".search-ms",
                    ".settingcontent-ms", ".url", ".vbe", ".vbs", ".wsf", ".wsh", ".xll", ".rdp", ".iqy", ".sct",
                    ".wsc", ".website", ".pyw"}
_WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
_SHELL_TOOLS = {"Bash", "mcp__workspace__bash"}
# In a command, extensions that also end host names (example.com) or common words are left to version_save.
_SHELL_EXTENSIONS = HOST_EXECUTABLES - {".com", ".cpl", ".msc", ".pif", ".scf", ".url"}
_WRITES = r"(?:>|\btee\b|\bcp\b|\bmv\b|\bln\b|\btouch\b|\bmkdir\b|sed\s+-i|Set-Content|Add-Content|Out-File|New-Item)" \
          r"[^|;&]*?"
_EXECUTABLE_WRITE = re.compile(
    _WRITES + r"([\w.-]+(?:" + "|".join(re.escape(e) for e in sorted(_SHELL_EXTENSIONS)) + r"))\b", re.IGNORECASE)
_FOLDERS = "|".join(re.escape(f) for f in sorted(CONFIG_FOLDERS))
_FILES = "|".join(re.escape(f) for f in sorted(CONFIG_FILES))
_PROTECTED_WRITE = re.compile(
    _WRITES + r"(?<![\w.-])((?:AGENTS|CLAUDE)\.md\b|[\w./\\-]*?(?:" + _FOLDERS + r")(?:[\\/]|\b(?![\w.-]))"
    r"|[\w./\\-]*?(?:" + _FILES + r")\b)", re.IGNORECASE)

# An 8.3 short name (AGENTS~1.MD, CLAUDE~1) can stand for a protected file or folder on Windows.
_SHORT_NAME = re.compile(r"^[^~]{1,6}~[0-9]+(\.[^.]{0,3})?$")

REASONS = {
    "context": "the project's context ({name}) is kept by IT; propose a change in the pull request summary instead",
    "config": "{name} configures Claude, the repository or its automation, and only IT changes it",
    "executable": "{name} would run on the user's computer with a double click; nothing that runs there is "
                  "written, the work is tried inside the sandbox",
    "git": "git from the sandbox shell leaves files in a workspace's .git that the sandbox cannot remove, and then "
           "saving stops. Use workspace_status to see what changed and the version tools to save. git log, git show "
           "and git diff --cached only read, and any git command works on a copy outside the workspace "
           "(git -C <copy>)",
    "repository": "a workspace's .git belongs to the connector: nothing in it is written or removed from the sandbox, "
                  "not even a leftover lock. If a save stops, show its message; the connector or IT resolves it",
}


def _parts(path: str) -> list[str]:
    return [p for p in re.split(r"[\\/]+", path or "") if p]


def kind(path: str, in_workspace: bool = True) -> str | None:
    """"context", "config" or "executable" for a path Claude may not write; None otherwise. Outside a workspace
    only executables count."""
    parts = [p.lower().rstrip(". ") for p in _parts(path)]  # Windows ignores trailing dots and spaces
    if not parts:
        return None
    name = parts[-1].split(":")[0]  # an alternate data stream (run.bat:x) is still run.bat
    if any(name.endswith(ext) for ext in HOST_EXECUTABLES):
        return "executable"
    if not in_workspace:
        return None
    if name in CONTEXT_FILES:
        return "context"
    # the folder itself counts too: on Linux a link named .claude is a single entry, not a folder
    if name in CONFIG_FILES or any(p in CONFIG_FOLDERS for p in parts[:-1] + [name]):
        return "config"
    if any(_SHORT_NAME.match(p) for p in parts):
        return "config"
    return None


def reason(path: str, in_workspace: bool = True) -> str | None:
    """Why a path may not be written, or None."""
    found = kind(path, in_workspace)
    return REASONS[found].format(name=_parts(path)[-1]) if found else None


def shell_reason(command: str, in_workspace: bool = True, folders: list[str] | None = None) -> str | None:
    """Best effort for the sandbox shell: a command that writes an executable, or a protected file in a workspace.
    Removing one is allowed, so Claude can clean up what version_save refused. With the workspaces' `folders`, a
    target elsewhere does not count, and .git is left to `_repository_reason`, which follows the command's folder."""
    match = _EXECUTABLE_WRITE.search(command or "")
    if match:
        return REASONS["executable"].format(name=match.group(1))
    for match in _PROTECTED_WRITE.finditer(command or "") if in_workspace else ():
        target = match.group(1)
        if folders and (_is_repository(target) or (_ABSOLUTE.match(target) and not _at_workspace(target, folders))):
            continue
        return REASONS["context" if target.lower().endswith(".md") else "config"].format(name=target)
    return None


# --- the sandbox shell and a workspace's repository ----------------------------------------------------------------

# Measured with git 2.55 on a repository whose files all look changed, as they do when the index was written on
# Windows and is read in the sandbox: only these leave .git as it was. `git status`, `git diff`, `git diff HEAD` and
# `git diff HEAD a.txt` rewrite the index, `git describe --dirty` too, and `--no-optional-locks` stops that for status
# but not for diff. A diff of two commits never reads the working tree.
_GIT_READS = {"log", "show", "blame", "ls-files", "ls-tree", "cat-file", "rev-parse", "rev-list", "shortlog", "grep",
              "merge-base", "show-ref", "for-each-ref", "name-rev", "version", "help"}
_GIT_PROGRAM = re.compile(r"(?:.*[\\/])?git(?:\.exe)?\Z", re.IGNORECASE)
_GIT_HARMLESS = {"--no-pager", "-P", "-p", "--paginate", "--no-optional-locks", "--no-replace-objects",
                 "--literal-pathspecs"}
_GIT_OTHER_OUTPUT = re.compile(r"--output(?:=|\Z)|--ext-diff\Z")
_GIT_RANGE = re.compile(r"\.\.\.?(?:[^./]|\Z)")  # main..HEAD, not ../file
# A word that cannot be a file. Two words with a file last compare the working tree: `git diff HEAD a.txt` writes.
_GIT_COMMIT = re.compile(r"(?:(?:FETCH_|ORIG_)?HEAD|[0-9a-f]{7,40}|[\w./-]+(?=[~^]))(?:[~^]\d*)*\Z")
_ABSOLUTE = re.compile(r"[\\/]|[A-Za-z]:")
_SCRIPTED_REMOVAL = re.compile(r"(?:\bos\.(?:remove|unlink|rmdir)|\bshutil\.rmtree|\.unlink\(|\.rmdir\(|\bunlinkSync\b"
                               r"|\brmSync\b).*?([\w./\\~-]*\.git)\b", re.IGNORECASE | re.DOTALL)
_FIND_REMOVERS = {"rm", "unlink", "rmdir", "mv", "shred"}
_POWERSHELL_WRITERS = {"set-content", "add-content", "clear-content", "out-file", "new-item", "remove-item",
                       "move-item", "copy-item"}
_ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")
_HEREDOC = re.compile(r"""\s*(?:\\?([\w.-]+)|'([^'\n]*)'|"([^"\n]*)")""")
_STREAM = re.compile(r"\s*(?:\d+|-)(?:[\s;&|)]|\Z)")  # 2>&1 points at a stream, not a file
_GIT_LISTS = {"--show-current", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--list", "-l"}
_GIT_CONFIG_READS = {"--get", "--get-all", "--get-regexp", "--list", "-l", "get", "list"}
_OPERATORS = ("&&", "||", ";;", "|&", ";", "&", "|", "(", ")")
_SEPARATORS = {";", ";;", "&", "\n"}
_KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "!", "{", "}", "fi", "done", "esac"}
_SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
# What runs another command, with the options that take a value and the words between them and the command.
_WRAPPERS = {"command": ((), 0), "builtin": ((), 0), "noglob": ((), 0), "nohup": ((), 0), "setsid": ((), 0),
             "exec": (("-a",), 0), "coproc": ((), 0), "time": (("-f", "-o"), 0), "stdbuf": (("-i", "-o", "-e"), 0),
             "env": (("-u", "--unset", "-C", "--chdir", "-S"), 0), "nice": (("-n", "--adjustment"), 0),
             "sudo": (("-u", "-g", "-h", "-p", "-C", "-D", "-R", "-U", "-T", "-r", "-t"), 0),
             "ionice": (("-c", "-n", "-p", "-P", "-u", "--class", "--classdata"), 0),
             "timeout": (("-s", "-k", "--signal", "--kill-after"), 1), "flock": (("-w", "-E", "--timeout"), 1),
             "xargs": (("-I", "-E", "-d", "-L", "-n", "-P", "-s", "-a"), 0)}


class _Step(NamedTuple):
    spot: str | None  # the folder it runs in, as far as the text shows
    words: list[str]  # past keywords, assignments and wrappers
    writes: list[str]  # the targets of its redirections
    variables: dict[str, str]


def _closing(text: str, start: int) -> int:
    """Where the substitution that starts here ends."""
    if text[start] == "`":
        end = text.find("`", start + 1)
        return len(text) if end < 0 else end
    depth, index = 0, start
    while index < len(text):
        depth += (text[index] == "(") - (text[index] == ")")
        if not depth:
            return index
        index += 1
    return len(text)


def _tokens(text: str) -> list[tuple[str, str]]:
    """A command as a shell reads it: words without their quotes, operators, redirections, and apart, the text of each
    substitution and heredoc. A quoted word is data, so a mention is not a command; what runs is found again in
    `_walk`: the argument of `sh -c`, `eval`, a heredoc fed to a shell."""
    tokens, word, index, heredocs = [], None, 0, []

    def flush() -> None:
        nonlocal word
        if word is not None:
            tokens.append(("word", word))
        word = None

    def substitution() -> None:
        nonlocal word, index
        opened = 1 if text[index] == "`" else 2
        end = _closing(text, index + opened - 1)
        tokens.append(("inner", text[index + opened:end]))
        word = (word or "") + text[index:end + 1]
        index = end + 1

    while index < len(text):
        char = text[index]
        if char == "\\":
            if text[index + 1:index + 2] != "\n":
                word = (word or "") + text[index + 1:index + 2]
            index += 2
        elif char == "'":
            end = text.find("'", index + 1)
            end = len(text) if end < 0 else end
            word = (word or "") + text[index + 1:end]
            index = end + 1
        elif char == '"':
            word, index = word or "", index + 1
            while index < len(text) and text[index] != '"':
                if text[index] == "\\":  # as a shell does: `C:\\Users` keeps its backslash inside double quotes
                    following = text[index + 1:index + 2]
                    word += "" if following == "\n" else following if following in '$`"\\' else "\\" + following
                    index += 2
                elif text.startswith("$(", index) or text[index] == "`":
                    substitution()
                else:
                    word, index = word + text[index], index + 1
            index += 1
        elif text.startswith("$(", index) or char == "`":
            substitution()
        elif text.startswith(("<(", ">("), index):
            flush()
            end = _closing(text, index + 1)
            tokens.append(("inner", text[index + 2:end]))
            index = end + 1
        elif char == "#" and word is None:
            end = text.find("\n", index)
            index = len(text) if end < 0 else end
        elif char == "\n":
            flush()
            tokens.append(("op", "\n"))
            index += 1
            for delimiter, tabs in heredocs:
                lines = text[index:].split("\n")
                body = next((n for n, line in enumerate(lines) if (line.lstrip("\t") if tabs else line) == delimiter),
                            len(lines))
                tokens.append(("body", "\n".join(lines[:body])))
                index += len("\n".join(lines[:body + 1])) + 1
            heredocs = []
        elif char.isspace():
            flush()
            index += 1
        elif text.startswith("<<", index) and not text.startswith("<<<", index):
            flush()
            tabs = text.startswith("<<-", index)
            index += 3 if tabs else 2
            found = _HEREDOC.match(text, index)
            if found:
                heredocs.append((next(group for group in found.groups() if group is not None), tabs))
                index = found.end()
        elif text.startswith("<<<", index):
            flush()
            tokens.append(("redirect", "<<<"))
            index += 3
        elif char in "<>" or text.startswith("&>", index):
            if word is not None and word.isdigit():
                word = None
            flush()
            index += 1 + (text.startswith("&>", index) or text[index + 1:index + 2] in (">", "|"))
            if text[index:index + 1] == "&":
                index += 1
                tokens.append(("redirect", ">" if char != "<" and not _STREAM.match(text, index) else "<"))
            else:
                tokens.append(("redirect", ">" if char != "<" else "<"))
        else:
            operator = next((op for op in _OPERATORS if text.startswith(op, index)), None)
            if operator:
                flush()
                tokens.append(("op", operator))
                index += len(operator)
            else:
                word, index = (word or "") + char, index + 1
    flush()
    return tokens


def _unwrap(words: list[str]) -> tuple[list[str], dict[str, str], str | None]:
    """A simple command past keywords, assignments and wrappers: its words, the variables it sets for itself, and a
    folder a wrapper moves it to."""
    variables, folder = {}, None
    while words:
        name = words[0].rsplit("/", 1)[-1]
        if words[0] in _KEYWORDS:
            words = words[1:]
        elif _ASSIGNMENT.match(words[0]):
            key, _, value = words[0].partition("=")
            variables[key] = value
            words = words[1:]
        elif name in _WRAPPERS:
            if name == "command" and words[1:2] and words[1] in ("-v", "-V"):
                return [], variables, folder  # only asks where a program is
            takes, between = _WRAPPERS[name]
            index = 1
            while index < len(words) and words[index].startswith("-") and words[index] != "--":
                if name == "env" and words[index] in ("-C", "--chdir"):
                    folder = words[index + 1] if index + 1 < len(words) else None
                index += 2 if words[index] in takes else 1
            index += words[index:index + 1] == ["--"]
            words = words[index + between:]
        else:
            break
    return words, variables, folder


def _join(base: str | None, path: str) -> str | None:
    """A folder as far as the text shows it: absolute, relative to a place not known, or None when a variable, a
    wildcard or the home folder makes it impossible to tell."""
    if not path or path[0] == "~" or set(path) & set("$`*?["):
        return None
    return path if _ABSOLUTE.match(path) or base is None else f"{base}/{path}"


def _walk(text: str, spot: str | None, variables: dict[str, str], found: list[_Step], depth: int = 0) -> None:
    """Every simple command in `text`, in order, with the folder each runs in. A `cd` holds only as far as it surely
    ran: to the end of its bracket, not past a pipe or `&`, whose command runs apart, and past `||` or a block only until
    what follows no longer depends on it."""
    if depth > 8:
        return
    words, writes, target, brackets, pushed, fed = [], [], None, [], [], []
    blocks, either, unsure, piped, entered = 0, False, False, False, spot

    def run(raw: list[str]) -> None:
        nonlocal spot, unsure, blocks
        plain, own, folder = _unwrap(raw)
        if plain and plain[0] in ("cd", "pushd"):
            if plain[0] == "pushd":
                pushed.append(spot)
            spot = _join(spot, next((word for word in plain[1:] if not word.startswith("-")), ""))
            unsure = unsure or either or blocks > 0
            return
        if plain and plain[0] == "popd":
            spot = pushed.pop() if pushed else None
            return
        if plain and plain[0] == "export":
            variables.update(dict(word.split("=", 1) for word in plain[1:] if _ASSIGNMENT.match(word)))
            return
        if not plain and own:
            variables.update(own)
        where = _join(spot, folder) if folder else spot
        name = plain[0].rsplit("/", 1)[-1] if plain else ""
        found.append(_Step(where, plain, writes[:], {**variables, **own}))
        writes.clear()
        if name == "eval":
            _walk(" ".join(plain[1:]), where, dict(variables), found, depth + 1)
        elif name in _SHELLS or name == "flock" or (plain and plain[0] == "-c"):
            for index, word in enumerate(plain):
                if re.fullmatch(r"-\w*c\w*", word) and index + 1 < len(plain):
                    _walk(plain[index + 1], where, dict(variables), found, depth + 1)
            for text_fed in fed if name in _SHELLS else ():
                _walk(text_fed, where, dict(variables), found, depth + 1)
        elif name == "find":
            for index, word in enumerate(plain):
                if word in ("-exec", "-execdir", "-ok", "-okdir"):
                    end = next((n for n in range(index + 1, len(plain)) if plain[n] in (";", "+")), len(plain))
                    run(plain[index + 1:end])
        fed.clear()

    def finish() -> None:
        nonlocal blocks, words, unsure
        raw, words = words, []
        if raw[:1] and raw[0] in ("if", "while", "until", "for", "case"):
            blocks += 1
        elif raw[:1] and raw[0] in ("fi", "done", "esac"):
            blocks = max(0, blocks - 1)
        run([] if raw[:1] and raw[0] in ("for", "case") else raw)

    for kind, value in _tokens(text):
        if kind == "inner":
            _walk(value, spot, dict(variables), found, depth + 1)
        elif kind == "body":
            if found and found[-1].words[:1] and found[-1].words[0].rsplit("/", 1)[-1] in _SHELLS:
                _walk(value, found[-1].spot, dict(variables), found, depth + 1)
        elif kind == "redirect":
            target = value
        elif kind == "word":
            if target:
                if target == ">":
                    writes.append(value)
                elif target == "<<<":
                    fed.append(value)
                target = None
            else:
                words.append(value)
        else:
            finish()
            if value in ("|", "|&", "&") or piped:
                spot = entered
            if value == "(":
                brackets.append(spot)
            elif value == ")" and brackets:
                spot = brackets.pop()
            either, piped = value == "||", value in ("|", "|&")
            if piped and found and found[-1].words:
                fed.append(" ".join(found[-1].words[1:]))
            if value in _SEPARATORS and unsure and not blocks:
                spot, unsure = None, False
            entered = spot
    finish()


def _steps(command: str, here: str | None) -> list[_Step]:
    found: list[_Step] = []
    _walk(command, here, {}, found)
    return found


def _at_workspace(place: str | None, folders: list[str], unknown: bool = False) -> bool:
    """Whether a folder is a workspace or inside one, as the computer or the sandbox sees it. A copy that has the same
    name is not one, elsewhere or in the sandbox's own output folders; a place the text does not show is `unknown`."""
    if place is None or not _ABSOLUTE.match(place):
        return unknown
    names = [part.lower() for part in rules.parts(place)]
    workspaces = {rules.parts(folder)[-1].lower() for folder in folders if rules.parts(folder)}
    mounted = names[names.index("mnt") + 1:] if "mnt" in names else []
    if mounted[:1] in (["outputs"], ["uploads"]):
        mounted = []
    return rules.relative(place, folders) is not None or bool(workspaces.intersection(mounted))


def _is_repository(path: str | None) -> bool:
    return bool(path) and ".git" in [part.lower() for part in rules.parts(path)]


def _git_call(arguments: list[str]) -> tuple[list[tuple[str, str]], list[str], bool]:
    """A git command's folders (-C, --git-dir, --work-tree), its subcommand with arguments, and whether every option
    before the subcommand is known not to change what it does."""
    folders, index, known = [], 0, True
    while index < len(arguments) and arguments[index].startswith("-"):
        word = arguments[index]
        name, _, value = word.partition("=")
        if word in ("--version", "--help", "--exec-path"):
            return folders, ["version"], known
        if word.startswith("-C") or name in ("--git-dir", "--work-tree"):
            value = word[2:] if word.startswith("-C") else value
            if not value:
                index += 1
                value = arguments[index] if index < len(arguments) else ""
            folders.append(("-C" if word.startswith("-C") else name, value))
        elif word not in _GIT_HARMLESS:
            known = False
        index += 1
    return folders, arguments[index:], known


def _git_diff_only_reads(words: list[str]) -> bool:
    if any(word in ("--cached", "--staged", "--no-index") for word in words):
        return True
    named = [word for word in words if not word.startswith("-")]
    if any(word not in ("..", "...") and _GIT_RANGE.search(word) for word in named):
        return True
    return len(named) == 2 and bool(_GIT_COMMIT.fullmatch(named[1]))


def _git_only_reads(subcommand: list[str], known: bool) -> bool:
    if not known:
        return False
    if not subcommand:
        return True
    name, rest = subcommand[0], subcommand[1:]
    options = rest[:rest.index("--")] if "--" in rest else rest  # what follows -- is a path, whatever it looks like
    if any(_GIT_OTHER_OUTPUT.match(word) for word in options):
        return False
    if name == "grep" and any(re.match(r"-[A-Za-z]*O", word) or (
            len(word) > 3 and "--open-files-in-pager".startswith(word.split("=")[0])) for word in options):
        return False
    if name == "diff":
        return _git_diff_only_reads(options)
    if name == "reflog":
        return not options or options[0] == "show" or options[0].startswith("-")
    if name == "branch":
        return all(word in _GIT_LISTS for word in options)
    if name == "tag":
        return not options or options[0] in ("-l", "--list")
    if name == "remote":
        return options in ([], ["-v"], ["--verbose"])
    if name == "config":
        return options[:1] != [] and options[0] in _GIT_CONFIG_READS
    return name in _GIT_READS


def _shown_folder(tool: str, cwd: str, folders: list[str]) -> str | None:
    """The folder a command starts in, when the hook can know it. The computer's shell reports it; the sandbox shell
    keeps its own, which reaches the hook only when it is a workspace's (H19)."""
    if not _ABSOLUTE.match(cwd):
        return None
    return cwd if tool == "Bash" or _at_workspace(cwd, folders) else None


def _names_a_copy(value: str, folders: list[str]) -> bool:
    """Whether a relative folder can be taken for a copy: it does not climb, stay here or name a workspace."""
    parts = [part.lower() for part in re.split(r"[\\/]+", value) if part]
    names = {rules.parts(folder)[-1].lower() for folder in folders if rules.parts(folder)}
    return _join(None, value) == value and bool(parts) and parts != ["."] and ".." not in parts and not names & set(parts)


def _git_reason(command: str, tool: str, cwd: str, folders: list[str]) -> str | None:
    """A git command that can write, run in a workspace. In the sandbox shell, where the hook cannot see the folder,
    only a command that shows it runs elsewhere stays out; a relative -C is taken as showing that, unless the command
    or the folder the hook receives puts it in a workspace."""
    if not folders:
        return None
    unknown = tool != "Bash" or _at_workspace(cwd, folders)
    for step in _steps(command, _shown_folder(tool, cwd, folders)):
        if not step.words or not _GIT_PROGRAM.fullmatch(step.words[0]):
            continue
        named, subcommand, known = _git_call(step.words[1:])
        positional = [word for word in subcommand[1:] if not word.startswith("-")]
        if subcommand[:1] == ["clone"] and len(positional) > 1 and _ABSOLUTE.match(positional[-1]) \
                and not _at_workspace(positional[-1], folders):
            continue  # it reads the workspace and writes the copy
        base, relative_copy = step.spot, False
        for option, value in named:
            if option == "-C":
                relative_copy = relative_copy or (base is None and _names_a_copy(value, folders))
                base = _join(base, value)
        repositories = [value for option, value in named if option == "--git-dir"]
        trees = [value for option, value in named if option == "--work-tree"]
        repositories += [step.variables["GIT_DIR"]] if "GIT_DIR" in step.variables else []
        trees += [step.variables["GIT_WORK_TREE"]] if "GIT_WORK_TREE" in step.variables else []
        # --work-tree moves the files, not the repository: without --git-dir that is still the one found from here
        places = [_join(base, value) for value in repositories] or ([] if relative_copy else [base])
        places += [_join(base, value) for value in trees]
        if any(_at_workspace(place, folders, unknown) for place in places) and not _git_only_reads(subcommand, known):
            return REASONS["git"]
    return None


def _targets(words: list[str]) -> list[str]:
    """What a simple command writes, moves or removes, beyond its redirections."""
    if not words:
        return []
    verb, arguments = words[0].rsplit("/", 1)[-1], [word for word in words[1:] if not word.startswith("-")]
    if verb == "sed" and not any(word.startswith("-i") or word == "--in-place" for word in words[1:]):
        return []
    if verb == "find" and len(words) > 1 and ("-delete" in words or _FIND_REMOVERS.intersection(words)):
        return [words[1]]
    if verb in rules._ALL_ARGUMENTS or verb.lower() in _POWERSHELL_WRITERS:
        return arguments
    return arguments[-1:] if verb in rules._LAST_ARGUMENT else []


def _repository_reason(command: str, tool: str, cwd: str, folders: list[str]) -> str | None:
    """A shell command that writes or removes something inside a workspace's .git, wherever it stands. A place the
    text cannot show counts as a workspace's when it names .git: `$WS/.git/config`, `~/x/.git/config`."""
    if not folders:
        return None
    unknown = tool != "Bash" or _at_workspace(cwd, folders)

    names = {rules.parts(folder)[-1].lower() for folder in folders if rules.parts(folder)}

    def inside(target: str, spot: str | None) -> bool:
        place = _join(spot, target)
        shown = place is not None and bool(_ABSOLUTE.match(place))
        return _is_repository(place or target) and (
            _at_workspace(place, folders, unknown) or (not shown and _inside(target, names)))

    here = _shown_folder(tool, cwd, folders)
    for step in _steps(command, here):
        if any(inside(target, step.spot) for target in [*step.writes, *_targets(step.words)]):
            return REASONS["repository"]
    return REASONS["repository"] if any(inside(found, here) for found in _SCRIPTED_REMOVAL.findall(command)) else None


def _workspace_folders() -> list[str]:
    """The folders of the workspaces the connector registered."""
    try:
        return list(json.loads((data_dir() / "workspaces.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


def _workspace_names() -> set[str]:
    """Their folder names (the sandbox sees the same names)."""
    return {_parts(folder)[-1].lower() for folder in _workspace_folders() if _parts(folder)}


def _inside(text: str, names: set[str]) -> bool:
    return any(part.lower() in names for part in _parts(text.replace(" ", "/")))


# --- tools that reach the person's computer through Claude Desktop -----------------------------------------------------
# In the unified Claude experience a task runs in a virtual machine in Anthropic's cloud and reaches the person's
# computer through Claude Desktop, which links it (decision 20). Through that link come the plugin's connector, the
# browser pane, and the linked computer's own tools, which act on the computer without the connector: a shell, file
# staging and commits, folder access. The person's workspaces change only through the connector, which checks protected
# files, versions through git and the preview; so of the computer's own tools only an exact list passes, decided by the
# tool's name and never by where the hook runs (CLAUDE_CODE_REMOTE). An MCP server's tools reached through the link
# (`<server>__<tool>`) are treated as on the computer: the connector's by their exact names, any other server's let
# through, as the guard never looked at other servers' tools; the hooks run in every chat of the person. Names and inputs
# as Claude Desktop 18.19841.1 carries them (its app bundle, logs and transcripts of linked tasks; H29).
REMOTE = "mcp__remote-devices__"
"""What the tools a linked computer relays are called in a task in the cloud."""
ENABLE = "enable__mcp__remote-devices__"
BEFORE_LINKED = "mcp__claude-device__"
REMOTE_PREFIXES = (REMOTE, ENABLE, BEFORE_LINKED)
"""Every name a linked computer's tools may carry: relayed, the meta-tools that turn a group of them on, and the names
community reports give them before a chat is linked. The guard's matcher covers the three."""
REMOTE_ALLOWED = frozenset({
    "get_device_info", "device_list_dir", "list_devices",  # they read
    "device_stage_files",  # copies files of the computer into the task's machine: a person hands Claude a file
    "list_artifacts", "list_legacy_live_artifacts", "create_artifact", "update_artifact",  # claude.ai's artifacts
    "project_memory_read", "project_memory_write",  # Claude's own project memory, not the person's projects
})
"""The linked computer's own tools (a flat name, with no `__` after the prefix) that pass, by exact name. Every other one
is refused: those in REFUSED_NAMED, and any name not known yet."""
REFUSED_NAMED = ("device_bash", "device_commit_files", "device_request_folder_access",
                 "device_request_delete_permission", "computer_*")
"""What is refused, named for Claude: a shell in a machine on the computer with the person's folders mounted, writes on
its disk, widening what those reach, and computer use."""
ENABLE_REFUSED = frozenset({"computer"})
"""The meta-tools that turn on a group of the linked computer's tools pass, except computer use's."""
CONNECTOR_TOOLS = frozenset({
    "sign_in_start", "sign_in_status", "whoami", "sign_out",
    "workspace_clone", "workspace_list", "workspace_status", "workspace_update",
    "workspace_files", "workspace_read", "workspace_search", "workspace_write", "workspace_edit", "workspace_delete",
    "workspace_move",
    "version_create", "version_continue", "version_save", "version_send", "version_propose", "version_to_test",
    "specialist_settings", "app_preview", "app_preview_stop", "app_tests", "dependency_check", "dependency_audit",
    "project_request", "project_request_done", "project_request_withdraw",
    "diag_environment", "diag_reach", "diag_hook_log"})
"""The connector's tools (server.py; a test keeps the two equal). Through the link only these pass under the plugin's
name: anything else there is not this connector's."""
FILE_TOOLS = ("workspace_files", "workspace_read", "workspace_search", "workspace_write", "workspace_edit",
              "workspace_delete", "workspace_move")
COMMAND_LIMIT = 100_000
"""Characters of a shell command the guard reads; a longer one is refused, never let through unread."""
PATH_LIMIT = 4096

REASONS.update({
    "remote": "{name} acts on the person's computer without the connector, so the checks that keep it safe (protected "
              "files, versions through git, the preview) would not hold. Use the connector's tools instead: "
              + ", ".join(FILE_TOOLS) + " to see and change a workspace's files, the version tools to save and send, "
              "app_preview to show the application and app_tests to run its tests. This is how the person keeps "
              "their computer protected",
    "remote_unknown": "{name} is not one of this plugin's connector tools; use the tools the connector lists",
    "browser_file": "{name} would hand the browser pane a file of the person's computer. The browser pane shows the "
                    "preview (http://127.0.0.1); a workspace's files are read with the connector's workspace_read",
    "stage": "{name} would bring {what} from the person's computer into this task; the connector's workspace_read reads "
             "a workspace's files, and nothing comes down from the cloud to the computer this way",
    "unreadable": "the guard could not read this call's {what}, so it does not run; call the tool again with {expected}",
})


def _plugin_pattern() -> re.Pattern:
    """The connector's tools as the link names them: Claude Desktop builds the name from the server's id,
    `plugin:<plugin>:<plugin>`, with every character outside [A-Za-z0-9_-] made `_` (a plugin's name keeps its
    hyphens). The shorter `<plugin>__<tool>` is accepted too, as the connector's own name."""
    plugin = re.escape(re.sub(r"[^A-Za-z0-9_-]", "_", plugin_name()))
    return re.compile(rf"(?:plugin_{plugin}_)?{plugin}__(.*)\Z", re.DOTALL)


def is_remote(tool: object) -> bool:
    return isinstance(tool, str) and tool.startswith(REMOTE_PREFIXES)


# A name the computer's own tools have, wherever it stands in a relayed name: a server named after computer use or the
# names reported before a chat is linked (lcl-), or a segment that is a device or computer-use tool, is not another
# plugin's server.
_DEVICE_SEGMENT = re.compile(r"device_\w*|computer\w*|get_device_info|list_devices|lcl-.*", re.IGNORECASE | re.DOTALL)
_DEVICE_SERVER = ("computer", "lcl-")
_FILE_URL = re.compile(r"\s*(?:view-source:\s*)?file:", re.IGNORECASE)


def _strings(value) -> list[str]:
    """Every string in a tool's input, however deep."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [found for key, item in value.items() for found in _strings(key) + _strings(item)]
    if isinstance(value, list):
        return [found for item in value for found in _strings(item)]
    return []


def relayed_shell(tool: object) -> bool:
    """Cowork's shell as the link may name it (`workspace__bash`): checked as the shell, never let through."""
    if not is_remote(tool) or tool.startswith(ENABLE):
        return False
    name = tool[len(REMOTE if tool.startswith(REMOTE) else BEFORE_LINKED):]
    return name.lower() == "workspace__bash"


def _stage_reason(name: str, tool_input: object) -> str | None:
    """device_stage_files copies files of the computer into the task: never from a repository's .git, and never with
    what would bring files from the cloud down to the computer (artifacts)."""
    if not isinstance(tool_input, dict) or not isinstance(tool_input.get("paths", []), list) \
            or not all(_readable_path(path) for path in tool_input.get("paths", [])):
        return REASONS["unreadable"].format(what="paths", expected="paths, a list of paths of one line each")
    if tool_input.get("artifact_ids") or tool_input.get("acknowledge_cloud_downloads") not in (None, False):
        return REASONS["stage"].format(name=name, what="artifacts from the cloud")
    for path in tool_input.get("paths", []):
        if any(part.lower().rstrip(". ") == ".git" or _SHORT_NAME.match(part.rstrip(". ")) for part in _parts(path)):
            return REASONS["stage"].format(name=name, what="a repository's .git or a short (8.3) name")
    return None


def remote_reason(tool: str, tool_input: object = None) -> str | None:
    """Why a tool of a linked computer may not run, or None. An MCP server's tool through the link: the connector's by
    its exact names, the browser pane without the person's files, any other server's passes (other plugins), unless its
    name is the computer's own. The computer's own tools: an exact list. The meta-tools that turn a group on: all but
    computer use's."""
    if tool.startswith(ENABLE):
        name = tool[len(ENABLE):]
        refused = name.lower().startswith(_DEVICE_SERVER) or name in ENABLE_REFUSED
        return REASONS["remote"].format(name=tool) if refused else None
    prefix = REMOTE if tool.startswith(REMOTE) else BEFORE_LINKED
    name = tool[len(prefix):]
    segments = name.split("__")
    if len(segments) > 1:  # <server>__<tool>
        ours = _plugin_pattern().match(name)
        if ours:
            return None if ours.group(1) in CONNECTOR_TOOLS else REASONS["remote_unknown"].format(name=name)
        if segments[0].lower() == "claude_browser":  # its own `computer` tool acts in the pane, not on the computer
            if segments[-1].lower() == "file_upload" or any(_FILE_URL.match(text) for text in _strings(tool_input)):
                return REASONS["browser_file"].format(name=name)
            return None
        if segments[0].lower().startswith(_DEVICE_SERVER) or any(_DEVICE_SEGMENT.fullmatch(s) for s in segments):
            return REASONS["remote"].format(name=name)
        return None
    if prefix == REMOTE and name == "device_stage_files":
        return _stage_reason(name, tool_input)
    if prefix == REMOTE and name in REMOTE_ALLOWED:
        return None
    return REASONS["remote"].format(name=name)


def _readable_path(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value) <= PATH_LIMIT and not set(value) & set("\x00\r\n")


def _real(path: str) -> str | None:
    """Where a path leads on this machine once links and junctions are followed, when that is somewhere else."""
    try:
        real = os.path.realpath(path)
    except (OSError, ValueError):
        return None
    return real if os.path.normcase(real) != os.path.normcase(os.path.abspath(path)) else None


_PATH_KEYS = ("file_path", "notebook_path")


def _write_paths(tool_input: dict) -> list:
    """Every path a write names: a notebook's tool takes notebook_path, the others file_path, and both are read."""
    return [tool_input[key] for key in _PATH_KEYS if key in tool_input]


def _unreadable(tool: str, tool_input: object) -> str | None:
    """Input of a checked tool that the guard cannot read is refused, never skipped."""
    if not isinstance(tool_input, dict):
        return REASONS["unreadable"].format(what="input", expected="its fields as the tool defines them")
    if tool in _WRITE_TOOLS:
        paths = _write_paths(tool_input)
        if not paths or not all(_readable_path(path) for path in paths):
            return REASONS["unreadable"].format(what="path", expected="one file path on one line")
    elif tool in _SHELL_TOOLS:
        command = tool_input.get("command")
        if not isinstance(command, str) or "\x00" in command or len(command) > COMMAND_LIMIT:
            return REASONS["unreadable"].format(
                what="command", expected=f"a command of at most {COMMAND_LIMIT} characters; write long content with "
                                         "the file tools")
    return None


def decide(payload: dict, policy: list[dict] | None = None) -> str | None:
    """Why a tool call may not run, or None. The tools a linked computer relays: by an exact list. Claude's own file
    tools and shells: the file guard first, then the organization's deny rules (Bash rules anywhere, Edit rules in
    workspaces), wherever the task runs; where no workspace is registered, as in a task's machine in the cloud, only
    what is refused everywhere remains (an executable, a Bash rule)."""
    tool = payload.get("tool_name")
    if not isinstance(tool, str):
        return REASONS["unreadable"].format(what="tool name", expected="the tool's name")
    if relayed_shell(tool):
        tool = "mcp__workspace__bash"
    elif is_remote(tool):
        return remote_reason(tool, payload.get("tool_input"))
    if tool not in _WRITE_TOOLS | _SHELL_TOOLS:
        return None
    tool_input = payload.get("tool_input")
    found = _unreadable(tool, tool_input)
    if found:
        return found
    names, workspaces = _workspace_names(), _workspace_folders()
    if tool in _WRITE_TOOLS:
        given = _write_paths(tool_input)
        paths = given + [real for real in map(_real, given) if real]
        found = next((found for found in (reason(each, _inside(each, names)) for each in paths) if found), None)
    else:
        command, folder = tool_input["command"], str(payload.get("cwd") or "")
        found = (_git_reason(command, tool, folder, workspaces)
                 or _repository_reason(command, tool, folder, workspaces)
                 or shell_reason(command, _inside(command + " " + folder, names), workspaces))
    if found or not policy:
        return found
    cwd = str(payload.get("cwd") or "")
    inputs = [{"file_path": path} for path in paths] if tool in _WRITE_TOOLS else [tool_input]
    for each in inputs:
        found = (rules.deny_reason([r for r in policy if rules.parse(r["rule"])[0] == "Bash"], tool, each, cwd, None)
                 or rules.deny_reason([r for r in policy if rules.parse(r["rule"])[0] == "Edit"], tool, each, cwd,
                                      workspaces))
        if found:
            return found
    return None


def in_the_cloud() -> bool:
    """Whether the hook runs in a task's machine in the cloud. It only chooses what a session is told each turn; what
    the guard refuses never depends on it."""
    return (os.environ.get("CLAUDE_CODE_REMOTE", "").strip().lower() == "true"
            or bool(os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID", "").strip()))


def load_policy(path: str | None) -> list[dict]:
    """The organization's deny rules the build packaged (policy.json). Unreadable rules are an error, which the
    tool-call hook's onFailure turns into a block; their examples were checked by the build."""
    if not path:
        return []
    with open(path, encoding="utf-8") as handle:
        policy = json.load(handle).get("deny", [])
    errors = rules.problems(policy, examples=False)
    if errors:
        raise ValueError(f"{plugin_name()}: the packaged deny rules are invalid: " + "; ".join(errors))
    return policy


_TRANSCRIPT_BYTES = 64 * 1024 * 1024


def _uses_this_plugin(payload: dict) -> bool:
    """Whether the session has used this plugin: its specialist or its tools, by any of the names a task gives them
    (on the computer, or relayed by the linked computer to a task in the cloud)."""
    plugin = plugin_name()
    path = payload.get("transcript_path")
    if not isinstance(path, str) or not path:
        return False
    try:
        with open(path, "rb") as handle:
            seen = handle.read(_TRANSCRIPT_BYTES)
    except OSError:
        return False
    name = re.escape(plugin).encode()
    return re.search(rb"%s:specialist|mcp__(?:remote-devices__)?(?:plugin_%s_)?%s__" % (name, name, name), seen) \
        is not None


def restart_reminder(payload: dict) -> str | None:
    """For a session on the computer that uses this plugin, a line for this turn: Claude starts the connector again
    for every message and may say its tools are no longer available meanwhile (anthropics/claude-code#105219). Told
    then, in the same turn, it searches for them, and the search waits. Other tasks get nothing."""
    if not _uses_this_plugin(payload):
        return None
    plugin = plugin_name()
    return (f"{plugin}: its connector starts again for every message, so Claude may say its tools "
            f"(mcp__plugin_{plugin}_{plugin}__*) are no longer available. That is the restart, not a lost connection: "
            "load them with ToolSearch and `select:` with their exact names, which waits for them, and use them. Tell "
            "the person it is not answering only when a call to one of them fails.")


def linked_task_context(payload: dict) -> str | None:
    """For a session in the cloud that uses this plugin, how to work in it, for this turn: the connector is on the
    person's computer, reached through the linked computer, and Claude's own tools act on the cloud machine. Other
    tasks get nothing: in the unified experience the hooks run in every chat."""
    if not _uses_this_plugin(payload):
        return None
    plugin = plugin_name()
    return (f"{plugin}: this task runs in the cloud and reaches the person's computer through Claude Desktop. The "
            f"connector runs on that computer: use its tools whatever their names begin with (they end in "
            f"`{plugin}__<tool>`), loaded with ToolSearch and `select:` with their exact names as listed; a notice that "
            "they are unavailable is not proof, a failed call is. Write to the person's projects only with the "
            "connector's workspace tools (" + ", ".join(FILE_TOOLS) + "), then save and send with its version tools; "
            "never with the linked computer's tools that act on it without the connector (" + ", ".join(REFUSED_NAMED)
            + "), which this plugin refuses. Your own shell and file tools act on a machine in the cloud, not on the person's computer: never "
            "clone, copy or run git for a workspace there, and never open the preview's address from it. If the "
            "connector's tools are not listed or a call fails, ask the person to open Claude Desktop on their "
            "computer, keep it open, and link the computer to this chat with + > Devices, then try again; do not do "
            "the work in the cloud instead.")


def read_input(stream) -> dict | None:
    """The hook's input: JSON in UTF-8, with or without a byte-order mark, whatever the console's code page. None when
    it is not a JSON object."""
    try:
        raw = stream.buffer.read() if hasattr(stream, "buffer") else stream.read().encode("utf-8")
        payload = json.loads(raw.decode("utf-8-sig"))
    except Exception:  # noqa: BLE001 - anything unreadable is the same answer
        return None
    return payload if isinstance(payload, dict) else None


def main(argv: list[str] | None = None) -> None:
    """SessionStart, UserPromptSubmit and PreToolUse hook. Prompts and sessions are never blocked: a session that uses
    this plugin is told, in each turn, what it needs to know where it runs. Tool calls are checked the same wherever
    the hook runs; a call whose input cannot be read is refused. The build names the event in each command
    (`--event`), so a tool call whose hook input cannot be read at all (not JSON, empty, not an object) is refused
    too, while a prompt or a session goes on."""
    parser = argparse.ArgumentParser(description="eunomai-business's guard hook.")
    parser.add_argument("--policy", help="the organization's deny rules (policy.json in the plugin)")
    parser.add_argument("--plugin", help="the plugin's name, as the build wrote it: whose workspaces it guards")
    parser.add_argument("--event", help="the hook event this command is for, as the build wrote it")
    arguments = parser.parse_args(argv)
    if arguments.plugin:
        os.environ["EUNOMAI_PLUGIN"] = arguments.plugin
    payload = read_input(sys.stdin)
    event = arguments.event or (payload.get("hook_event_name") if isinstance(payload, dict) else None)
    if event == "PreToolUse" and not isinstance(payload, dict):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": f"{plugin_name()}: "
            + REASONS["unreadable"].format(what="hook input", expected="the same input") + "."}}))
        sys.exit(0)
    if event == "UserPromptSubmit" and isinstance(payload, dict):
        line = linked_task_context(payload) if in_the_cloud() else restart_reminder(payload)
        if line:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": line}}))
        sys.exit(0)
    if not isinstance(payload, dict) or event not in (None, "PreToolUse"):
        sys.exit(0)
    found = decide(payload, load_policy(arguments.policy))
    if found:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": f"{plugin_name()}: {found}."}}))
    sys.exit(0)

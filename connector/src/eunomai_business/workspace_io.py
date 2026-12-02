"""A workspace's files, listed, read and changed by the connector itself.

In a task in the cloud (the unified Claude experience, decision 20) Claude's own file tools act on a machine in
Anthropic's cloud, and the guard refuses the linked computer's own tools, which would act on the computer without any
check. These tools are how such a task changes a workspace on the person's computer; on the computer they work the
same. They run in the connector, on the computer, so no hook is needed to hold them:

- only a workspace the connector cloned and registered, by its name;
- only a path relative to it, with its links and junctions refused rather than followed, that stays inside it once
  resolved;
- never `.git`; never what the guard protects (the project's context, the repository's configuration, anything Windows
  runs on a double click: guard.kind) nor what the organization's `Edit` rules deny, in one place with the hook;
- text in UTF-8 only, within limits per file and per call, keeping an existing file's line endings and byte-order mark;
- one operation at a time per workspace, with the version tools: a save never sees a file half written.

version_save still checks everything that is saved, whatever wrote it.
"""

import os
import re
import stat
import time
from pathlib import Path

from . import gitops, guard, rules
from .support import NeedsIT

FILE_BYTES = 512 * 1024
"""Bytes of one file written or edited."""
CALL_BYTES = 2 * 1024 * 1024
"""Bytes of every file written in one call."""
READ_BYTES = 100 * 1024
"""Bytes of text one file gives in one answer: Claude's tool results have a limit of their own. A larger file is read in
parts, by lines."""
READ_CALL_BYTES = 200 * 1024
FILE_READ_LIMIT = 20 * 1024 * 1024
"""Bytes of the largest file read in parts or searched."""
SEARCH_RESULTS = 200
SEARCH_PATTERN = 200
"""Characters of a search."""
SEARCH_LINE = 300
"""Characters shown around a place found."""
FILES_PER_CALL = 50
LISTED = 2000
PATH_CHARACTERS = 400
SKIPPED = {".git", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
           ".tox", ".nox", ".next", ".nuxt", ".svelte-kit", ".astro", ".cache", ".parcel-cache", ".turbo",
           ".gradle", "target", "dist", "build", "htmlcov", ".idea", ".vs"}
"""Folders a listing does not walk into: the repository, dependencies, caches and build output. Named, they are
listed."""
_BOM = b"\xef\xbb\xbf"


# --- where ---------------------------------------------------------------------------------------------------------

def _top(workspace: str) -> Path:
    """A workspace's folder, resolved: one the connector cloned, under the workspaces folder, by its name."""
    folder = gitops.registered_folder(workspace)
    if folder is None:
        raise FileNotFoundError(f"no workspace named {workspace!r} that the connector cloned; see workspace_list")
    return folder


def _relative(path: object) -> str:
    """A path relative to the workspace, with /: never absolute, on another drive, a network share, the home folder,
    climbing with .., or a name Windows forbids or trims (streams, trailing dots or spaces, device names)."""
    if not isinstance(path, str) or not path.strip() or len(path) > PATH_CHARACTERS or set(path) & set("\x00\r\n"):
        raise ValueError(f"{str(path)[:80]!r} is not a path: give one relative to the workspace, such as app/main.py")
    text = path.replace("\\", "/")
    if text.startswith(("/", "~")) or (len(text) > 1 and text[1] == ":"):
        raise ValueError(f"{path!r}: give the path relative to the workspace, such as app/main.py")
    names = [name for name in text.split("/") if name not in ("", ".")]
    if not names or ".." in names:
        raise ValueError(f"{path!r}: give a path inside the workspace, without ..")
    for name in names:
        if gitops.invalid_name(name):
            raise ValueError(f"{path!r}: {name!r} is not a name Windows keeps as it is")
    return "/".join(names)


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _place(top: Path, relative: str) -> Path:
    """The file, on a way with no link or junction (the file itself included), and inside the workspace once
    resolved. A link is refused, never followed: it could lead anywhere on the computer."""
    place = top
    for name in relative.split("/"):
        place = place / name
        if _is_link(place):
            raise PermissionError(f"{relative}: {place.relative_to(top).as_posix()} is a link to another place, which "
                                  "the connector never follows")
        if not place.exists():
            break
    target = top.joinpath(*relative.split("/"))
    if not target.resolve().is_relative_to(top):
        raise PermissionError(f"{relative}: it leads outside the workspace")
    return target


def _repository(relative: str) -> bool:
    return any(name.lower().rstrip(". ") == ".git" or guard._SHORT_NAME.match(name) for name in relative.split("/"))


def policy_file() -> str:
    """Where the organization's rules are: policy.json in the plugin, which every build writes. The connector's
    environment names it; when Claude did not expand ${CLAUDE_PLUGIN_ROOT} there, beside the bundled connector."""
    path = os.environ.get("EUNOMAI_POLICY", "")
    if not path or "${" in path:
        path = str(Path(__file__).resolve().parents[3] / "policy.json")
    return path


def _edit_rules() -> list[dict]:
    """The organization's `Edit` rules, as the build packaged them for the guard. Rules that cannot be read, or are not
    there, stop every change: a damaged plugin never lets through what IT protects."""
    path = policy_file()
    try:
        policy = guard.load_policy(path)
    except (OSError, ValueError) as exc:
        raise NeedsIT("No file was changed: this plugin's rules could not be read. Your work is safe on this computer; "
                      "IT can look at it.", "the organization's rules (policy.json) could not be read",
                      {"Path": path, "Error": f"{type(exc).__name__}: {exc}"[:300]}) from exc
    return [rule for rule in policy if rules.parse(rule["rule"])[0] == "Edit"]


def _check_change(top: Path, relative: str, target: Path, removing: bool = False) -> None:
    """What the guard protects in a workspace is not changed here either: the same rules, from the same place. Removing
    an executable is allowed, as from the shell, so a refused one can be cleaned up."""
    for path in {relative, target.resolve().relative_to(top).as_posix()}:
        found = guard.kind(path)
        if found and not (removing and found == "executable"):
            raise PermissionError(guard.reason(path))
        for rule in _edit_rules():
            if rules.path_matches(rules.parse(rule["rule"])[1], path):
                raise PermissionError(f"{rule['reason']} ({path})")


def _single(target: Path, relative: str) -> os.stat_result:
    """A file the connector may replace: a plain file with one name. A second name (a hard link) could be a file
    outside the workspace."""
    info = target.lstat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"{relative} is not a file")
    if info.st_nlink > 1:
        raise PermissionError(f"{relative} has another name elsewhere (a hard link), so the connector does not change it")
    return info


# --- text ----------------------------------------------------------------------------------------------------------

def _decode(raw: bytes, relative: str) -> tuple[str, bool]:
    """The text of a file, without its byte-order mark, and whether it had one."""
    bom = raw.startswith(_BOM)
    try:
        text = raw[len(_BOM) if bom else 0:].decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{relative} is not UTF-8 text; the connector reads and changes only text files") from None
    if "\x00" in text:
        raise ValueError(f"{relative} is not text; the connector reads and changes only text files")
    return text, bom


def _endings(text: str) -> str:
    crlf = text.count("\r\n")
    if not crlf:
        return "lf"
    return "crlf" if crlf == text.count("\n") else "mixed"


def _for_claude(text: str) -> str:
    """As Claude writes text: lines end in \\n. A file with mixed endings is shown as it is."""
    return text.replace("\r\n", "\n") if _endings(text) == "crlf" else text


def _as_the_file_had(text: str, endings: str, bom: bool) -> bytes:
    """New text with the line endings and byte-order mark the file had."""
    if endings == "crlf":
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    elif endings == "lf":
        text = text.replace("\r\n", "\n")
    return (_BOM if bom else b"") + _encode(text)


def _encode(text: object) -> bytes:
    if not isinstance(text, str):
        raise ValueError("content is text")
    if "\x00" in text:
        raise ValueError("content is text, without NUL characters")
    try:
        return text.encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("content is not valid text (a lone surrogate)") from None


def _still_inside(top: Path, relative: str, place: Path | None = None) -> None:
    """The way checked again right before acting, and where the file really is: a link put in its way after the
    checks (by the person, or by a program on the computer) stops the change."""
    _place(top, relative)
    if place is not None and not Path(os.path.realpath(place)).is_relative_to(top):
        raise PermissionError(f"{relative}: it leads outside the workspace now")


def _write(top: Path, relative: str, target: Path, data: bytes, mode: int | None) -> None:
    """Replace or create the file at once, through a temporary file beside it: a preview reloading never reads half."""
    _still_inside(top, relative)
    target.parent.mkdir(parents=True, exist_ok=True)
    _still_inside(top, relative, target.parent)
    temporary = target.with_name(f".{target.name}.{os.getpid()}.connector-tmp")
    try:
        with open(temporary, "xb") as handle:
            handle.write(data)
        if mode is not None:
            os.chmod(temporary, mode)
        _still_inside(top, relative, temporary)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def _limit(paths: object, what: str) -> list:
    if not isinstance(paths, list) or not paths:
        raise ValueError(f"{what} is a list of at least one")
    if len(paths) > FILES_PER_CALL:
        raise ValueError(f"at most {FILES_PER_CALL} {what} in one call")
    return paths


# --- the tools -----------------------------------------------------------------------------------------------------

def files(workspace: str, folder: str = "") -> dict:
    """The files in a workspace, or in one of its folders, with their sizes. Links are named, never followed."""
    top = _top(workspace)
    start = top
    if folder:
        relative = _relative(folder)
        if _repository(relative):
            raise PermissionError(".git belongs to the connector; workspace_status says what changed")
        start = _place(top, relative)
        if not start.is_dir():
            raise FileNotFoundError(f"{relative} is not a folder of {workspace}")
    found, links, skipped, more = [], [], [], 0
    pending = [start]
    while pending:
        here = pending.pop()
        with os.scandir(here) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                path = Path(entry.path)
                relative = path.relative_to(top).as_posix()
                if _is_link(path):
                    links.append(relative)
                elif entry.is_dir(follow_symlinks=False):
                    if entry.name.lower() in SKIPPED and path != start:
                        skipped.append(relative)
                    else:
                        pending.append(path)
                elif entry.is_file(follow_symlinks=False):
                    if len(found) < LISTED:
                        found.append({"path": relative, "bytes": entry.stat(follow_symlinks=False).st_size})
                    else:
                        more += 1
    found.sort(key=lambda item: item["path"])
    return {"workspace": workspace, "folder": folder and _relative(folder), "files": found, "more": more,
            "skipped": sorted(skipped), "links": sorted(links)}


def _whole_number(value: object, name: str, least: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < least:
        raise ValueError(f"{name} is a whole number from {least}")
    return value


_EXAMPLES = {".env.example", ".env.sample", ".env.template"}


def _secret(relative: str) -> bool:
    """A file of secrets (`.env`, `.env.local`...): its values would leave the computer in a task in the cloud, and
    Claude never needs them. An example of one is not."""
    name = relative.rsplit("/", 1)[-1].lower().rstrip(". ")
    return (name == ".env" or name.startswith(".env.")) and name not in _EXAMPLES


_SECRET_REASON = ("{path} holds secrets (a .env file): it is never read or searched, so its values never leave the "
                  "computer; .env.example shows which settings exist")


def _readable(top: Path, relative: str) -> Path:
    """A file the connector may read: not .git, not secrets, by a way without links, with one name."""
    if _repository(relative):
        raise PermissionError(".git belongs to the connector; workspace_status says what changed")
    if _secret(relative):
        raise PermissionError(_SECRET_REASON.format(path=relative))
    return _place(top, relative)


def _lines(handle) -> "Iterator[bytes]":
    """A file's lines as editors, git and tracebacks count them: split at \\n only (\\r\\n included), never at a lone
    \\r, a form feed or the separators Unicode adds. One line at a time, never the whole file."""
    first = True
    for raw in handle:
        if first:
            raw, first = raw.removeprefix(_BOM), False
        yield raw


def _text_line(raw: bytes, relative: str) -> str:
    if b"\x00" in raw:
        raise ValueError(f"{relative} is not text; the connector reads and changes only text files")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError(f"{relative} is not UTF-8 text; the connector reads and changes only text files") from None


def _count_lines(path: Path) -> int:
    """How many lines a file has, counted on bytes, a block at a time."""
    count, last = 0, b"\n"
    with open(path, "rb") as handle:
        while block := handle.read(1024 * 1024):
            count += block.count(b"\n")
            last = block[-1:]
    return count + (last != b"\n")


SCAN_CALL_BYTES = 100 * 1024 * 1024
"""Bytes one read call may count lines in, to say how many a file has when it gives only part of it."""


def read(workspace: str, paths: list[str], from_line: int = 1, lines: int = 0) -> dict:
    """The text of some files, from line `from_line` and `lines` lines (0: to the end), up to READ_BYTES of each and
    READ_CALL_BYTES in all, read a line at a time. What does not fit says from which line to go on (`next_line`). A
    file not text, larger than FILE_READ_LIMIT, or that does not fit at all in what the call has left is named with
    why, not read."""
    top = _top(workspace)
    from_line = _whole_number(from_line, "from_line", 1)
    lines = _whole_number(lines, "lines", 0)
    named = [_relative(path) for path in _limit(paths, "paths")]
    if len({relative.lower() for relative in named}) < len(named):
        raise ValueError("each path once in a call")
    answers, left, scan = [], READ_CALL_BYTES, SCAN_CALL_BYTES
    for relative in named:
        target = _readable(top, relative)
        if not target.is_file():
            answers.append({"path": relative, "missing": True})
            continue
        _single(target, relative)
        size = target.stat().st_size
        if size > FILE_READ_LIMIT:
            answers.append({"path": relative, "bytes": size, "not_read": f"larger than {FILE_READ_LIMIT} bytes"})
            continue
        if left <= 0:
            answers.append({"path": relative, "bytes": size, "not_read": "over this call's limit: read it in another"})
            continue
        budget = min(READ_BYTES, left)
        taken, used, number, cut, ended, bom = [], 0, 0, False, True, False
        try:
            with open(target, "rb") as handle:
                bom = handle.read(len(_BOM)) == _BOM
                handle.seek(0)
                for raw in _lines(handle):
                    number += 1
                    if number < from_line:
                        continue
                    if lines and number >= from_line + lines:
                        ended = False
                        break
                    if used + len(raw) > budget:
                        ended = False
                        if not taken and budget == READ_BYTES:  # one line larger than an answer: its start, said so
                            taken.append(raw[:budget].decode("utf-8", "ignore").encode("utf-8"))
                            used, cut = budget, True
                        break
                    _text_line(raw, relative)
                    taken.append(raw)
                    used += len(raw)
        except ValueError as exc:
            answers.append({"path": relative, "bytes": size, "not_read": str(exc)})
            continue
        if not taken and not ended and number >= from_line:  # its next line does not fit: the call is spent
            left = 0
            answers.append({"path": relative, "bytes": size, "not_read": "over this call's limit: read it in another"})
            continue
        left -= used
        endings = [b"crlf" if raw.endswith(b"\r\n") else b"lf" for raw in taken if raw.endswith(b"\n")]
        kind = "lf" if not endings or set(endings) == {b"lf"} else "crlf" if set(endings) == {b"crlf"} else "mixed"
        text = b"".join(taken).decode("utf-8", "ignore" if cut else "strict")
        answer = {"path": relative, "content": text.replace("\r\n", "\n") if kind == "crlf" else text,
                  "line_endings": kind, **({"byte_order_mark": True} if bom else {})}
        if ended and number < from_line:  # the file ends before the line asked for
            answer.update(from_line=from_line, total_lines=number, past_end=True)
        elif from_line > 1 or not ended:  # a part: where it is in the file
            total = number if ended else _count_lines(target) if size <= scan else None
            scan -= 0 if ended else size
            answer["from_line"] = from_line
            answer["to_line"] = from_line + len(taken) - 1
            if total is not None:
                answer["total_lines"] = total
            if not ended:  # more in the file: from where to go on
                answer["next_line"] = from_line + len(taken)
        if cut:
            answer["line_cut"] = True
        answers.append(answer)
    return {"workspace": workspace, "files": answers}


def _walk(top: Path, start: Path):
    """The files under `start` the listing would show: no link followed, no dependency, cache or `.git` walked into."""
    pending = [start]
    while pending:
        here = pending.pop()
        with os.scandir(here) as entries:
            for entry in sorted(entries, key=lambda item: item.name):
                path = Path(entry.path)
                if _is_link(path):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if entry.name.lower() not in SKIPPED:
                        pending.append(path)
                elif entry.is_file(follow_symlinks=False):
                    yield path, path.relative_to(top).as_posix()


SEARCH_SECONDS = 20.0
SEARCH_BYTES = 100 * 1024 * 1024
SEARCH_FILES = 20_000
"""What one search may spend: it stops there and says so (`stopped`), well inside the time a call has through the
link."""


def search(workspace: str, text: str, folder: str = "", case_sensitive: bool = False) -> dict:
    """The places in a workspace's text files that contain `text`, literally (without regard to case unless
    `case_sensitive`), with their file, line and column and the text around them, up to SEARCH_RESULTS. Read a found
    place with read(from_line=...). Never a regular expression: one can take longer than any call, and the connector
    answers one call at a time."""
    top = _top(workspace)
    if not isinstance(text, str) or not text or len(text) > SEARCH_PATTERN or set(text) & set("\x00\r\n"):
        raise ValueError(f"search for one line of text, up to {SEARCH_PATTERN} characters")
    if not isinstance(case_sensitive, bool):
        raise ValueError("case_sensitive is true or false")
    start = top
    if folder:
        relative = _relative(folder)
        if _repository(relative):
            raise PermissionError(".git belongs to the connector; workspace_status says what changed")
        start = _place(top, relative)
        if not start.is_dir():
            raise FileNotFoundError(f"{relative} is not a folder of {workspace}")
    literal = re.compile(re.escape(text), 0 if case_sensitive else re.IGNORECASE)  # a literal: no backtracking
    results, searched, not_searched, secrets, spent, stopped = [], 0, 0, 0, 0, None
    deadline = time.monotonic() + SEARCH_SECONDS
    for path, relative in _walk(top, start):
        if searched + not_searched >= SEARCH_FILES:
            stopped = f"{SEARCH_FILES} files looked at"
        elif spent >= SEARCH_BYTES:
            stopped = f"{SEARCH_BYTES // (1024 * 1024)} MB read"
        elif time.monotonic() > deadline:
            stopped = f"{int(SEARCH_SECONDS)} seconds"
        if stopped:
            break
        if _secret(relative):
            secrets += 1
            continue
        try:
            info = path.lstat()
            if info.st_size > FILE_READ_LIMIT or info.st_nlink > 1:
                not_searched += 1
                continue
            found = []
            with open(path, "rb") as handle:
                for number, raw in enumerate(_lines(handle), start=1):
                    spent += len(raw)
                    line = _text_line(raw, relative).removesuffix("\n").removesuffix("\r")
                    match = literal.search(line)
                    if match:
                        begin = max(0, match.start() - (SEARCH_LINE - len(text)) // 2)
                        found.append({"path": relative, "line": number, "column": match.start() + 1,
                                      "text": line[begin:begin + SEARCH_LINE]})
                    if len(results) + len(found) > SEARCH_RESULTS or time.monotonic() > deadline:
                        break
        except (OSError, ValueError):
            not_searched += 1
            continue
        searched += 1
        results += found
        if len(results) > SEARCH_RESULTS:
            stopped = f"{SEARCH_RESULTS} results"
            break
        if time.monotonic() > deadline:
            stopped = f"{int(SEARCH_SECONDS)} seconds"
            break
    answer = {"workspace": workspace, "text": text, "results": results[:SEARCH_RESULTS], "more": stopped is not None,
              "files_searched": searched, "files_not_searched": not_searched}
    if stopped:
        answer["stopped"] = f"the search stopped after {stopped}; narrow it with folder or a longer text"
    if secrets:
        answer["secret_files_not_searched"] = secrets
    return answer


@gitops.one_at_a_time
def write(workspace: str, files: list[dict]) -> dict:
    """Create or replace whole text files. Everything is checked before anything is written."""
    top = _top(workspace)
    planned, total = [], 0
    for item in _limit(files, "files"):
        if not isinstance(item, dict) or set(item) != {"path", "content"}:
            raise ValueError('each file is {"path": "<relative path>", "content": "<the whole text>"}')
        relative = _relative(item["path"])
        target = _place(top, relative)
        _check_change(top, relative, target)
        data = _encode(item["content"])
        mode, status = None, "created"
        if target.exists() or target.is_symlink():
            info = _single(target, relative)
            old = target.read_bytes()
            text, bom = _decode(old, relative)
            data = _as_the_file_had(item["content"], _endings(text), bom)
            mode, status = stat.S_IMODE(info.st_mode), "unchanged" if data == old else "changed"
        if len(data) > FILE_BYTES:
            raise ValueError(f"{relative}: at most {FILE_BYTES} bytes in one file")
        total += len(data)
        if total > CALL_BYTES:
            raise ValueError(f"at most {CALL_BYTES} bytes in one call: write the rest in another")
        if any(relative.lower() == other.lower() for other, *_ in planned):
            raise ValueError(f"{relative} is given twice")
        planned.append((relative, target, data, mode, status))
    for relative, target, data, mode, status in planned:
        if status != "unchanged":
            _write(top, relative, target, data, mode)
    return {"workspace": workspace,
            "written": [{"path": relative, "status": status, "bytes": len(data)}
                        for relative, _, data, _, status in planned]}


@gitops.one_at_a_time
def edit(workspace: str, path: str, old_text: str, new_text: str, replace_all: bool = False) -> dict:
    """Replace exact text in a file: once, where it is the only place it appears, or everywhere with replace_all. Lines
    end in \\n here whatever the file has; the file keeps its own."""
    top = _top(workspace)
    relative = _relative(path)
    target = _place(top, relative)
    _check_change(top, relative, target)
    if not target.exists():
        raise FileNotFoundError(f"{relative} is not in {workspace}; workspace_write creates a file")
    info = _single(target, relative)
    if not isinstance(old_text, str) or not isinstance(new_text, str) or not old_text:
        raise ValueError("old_text and new_text are text, and old_text is not empty")
    if old_text == new_text:
        raise ValueError("old_text and new_text are the same")
    raw = target.read_bytes()
    text, bom = _decode(raw, relative)
    endings = _endings(text)
    shown = _for_claude(text)
    if endings != "mixed":
        old_text, new_text = old_text.replace("\r\n", "\n"), new_text.replace("\r\n", "\n")
    count = shown.count(old_text)
    if not count:
        raise ValueError(f"old_text is not in {relative}: read it again with workspace_read and give the text exactly")
    if count > 1 and not replace_all:
        raise ValueError(f"old_text appears {count} times in {relative}: give more of the text around it so it appears "
                         "once, or replace_all true")
    data = _as_the_file_had(shown.replace(old_text, new_text), endings, bom)
    if len(data) > FILE_BYTES:
        raise ValueError(f"{relative}: at most {FILE_BYTES} bytes in one file")
    _write(top, relative, target, data, stat.S_IMODE(info.st_mode))
    return {"workspace": workspace, "path": relative, "replaced": count, "bytes": len(data)}


@gitops.one_at_a_time
def delete(workspace: str, paths: list[str]) -> dict:
    """Remove files (not folders). Everything is checked before anything is removed."""
    top = _top(workspace)
    planned = []
    for path in _limit(paths, "paths"):
        relative = _relative(path)
        target = _place(top, relative)
        _check_change(top, relative, target, removing=True)
        if not target.exists():
            raise FileNotFoundError(f"{relative} is not in {workspace}")
        _single(target, relative)
        planned.append((relative, target))
    for relative, target in planned:
        _still_inside(top, relative, target)
        target.unlink()
    return {"workspace": workspace, "deleted": [relative for relative, _ in planned]}


@gitops.one_at_a_time
def move(workspace: str, source: str, destination: str) -> dict:
    """Move or rename one file inside the workspace, never over another."""
    top = _top(workspace)
    origin, target = _relative(source), _relative(destination)
    origin_place, target_place = _place(top, origin), _place(top, target)
    _check_change(top, origin, origin_place, removing=True)
    _check_change(top, target, target_place)
    if not origin_place.exists():
        raise FileNotFoundError(f"{origin} is not in {workspace}")
    _single(origin_place, origin)
    if target_place.exists() or target_place.is_symlink():
        same = os.path.normcase(str(origin_place)) == os.path.normcase(str(target_place))
        if not same:  # a change of case only, on Windows, is a rename of the same file
            raise FileExistsError(f"{target} already exists; delete it first or choose another name")
    _still_inside(top, target)
    target_place.parent.mkdir(parents=True, exist_ok=True)
    _still_inside(top, origin, origin_place)
    _still_inside(top, target, target_place.parent)
    os.rename(origin_place, target_place)
    return {"workspace": workspace, "moved": {"from": origin, "to": target}}

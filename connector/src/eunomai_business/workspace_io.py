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
"""Characters of a found line shown."""
REGEX_LINE = 20_000
"""Characters of the longest line a regular expression is tried on (a minified file's single line is skipped)."""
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


def read(workspace: str, paths: list[str], from_line: int = 1, lines: int = 0) -> dict:
    """The text of some files, from line `from_line` and `lines` lines (0: to the end), up to READ_BYTES of each and
    READ_CALL_BYTES in all. What does not fit says from which line to go on (`next_line`). A file not text, larger than
    FILE_READ_LIMIT, or that does not fit at all in what the call has left is named with why, not read."""
    top = _top(workspace)
    from_line = _whole_number(from_line, "from_line", 1)
    lines = _whole_number(lines, "lines", 0)
    answers, left = [], READ_CALL_BYTES
    for path in _limit(paths, "paths"):
        relative = _relative(path)
        if _repository(relative):
            raise PermissionError(".git belongs to the connector; workspace_status says what changed")
        target = _place(top, relative)
        if not target.is_file():
            answers.append({"path": relative, "missing": True})
            continue
        size = target.stat().st_size
        if size > FILE_READ_LIMIT:
            answers.append({"path": relative, "bytes": size, "not_read": f"larger than {FILE_READ_LIMIT} bytes"})
            continue
        try:
            text, bom = _decode(target.read_bytes(), relative)
        except ValueError as exc:
            answers.append({"path": relative, "bytes": size, "not_read": str(exc)})
            continue
        every = _for_claude(text).splitlines(keepends=True)
        wanted = every[from_line - 1:from_line - 1 + lines] if lines else every[from_line - 1:]
        budget = min(READ_BYTES, left)
        taken, used, cut = [], 0, False
        for line in wanted:
            weight = len(line.encode("utf-8"))
            if used + weight > budget:
                if not taken and budget == READ_BYTES:  # one line larger than an answer: its start, said so
                    taken.append(line.encode("utf-8")[:budget].decode("utf-8", "ignore"))
                    used, cut = budget, True
                break
            taken.append(line)
            used += weight
        if wanted and not taken:
            answers.append({"path": relative, "bytes": size, "not_read": "over this call's limit: read it in another"})
            continue
        left -= used
        answer = {"path": relative, "content": "".join(taken), "line_endings": _endings(text),
                  **({"byte_order_mark": True} if bom else {})}
        if from_line > 1 or len(taken) < len(every):  # a part: where it is in the file
            answer["total_lines"] = len(every)
            answer["from_line"] = from_line
            answer["to_line"] = from_line + len(taken) - 1
        following = from_line + len(taken)
        if following <= len(every):  # more in the file: from where to go on
            answer["next_line"] = following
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


def search(workspace: str, text: str, folder: str = "", regex: bool = False, case_sensitive: bool = False) -> dict:
    """The lines of a workspace's text files that contain `text` (or match it as a regular expression), with their
    file and line number, up to SEARCH_RESULTS. Read a found place with read(from_line=...)."""
    top = _top(workspace)
    if not isinstance(text, str) or not text or len(text) > SEARCH_PATTERN or set(text) & set("\x00\r\n"):
        raise ValueError(f"search for one line of text, up to {SEARCH_PATTERN} characters")
    start = top
    if folder:
        relative = _relative(folder)
        if _repository(relative):
            raise PermissionError(".git belongs to the connector; workspace_status says what changed")
        start = _place(top, relative)
        if not start.is_dir():
            raise FileNotFoundError(f"{relative} is not a folder of {workspace}")
    if regex:
        try:
            pattern = re.compile(text, 0 if case_sensitive else re.IGNORECASE)
        except re.error as exc:
            raise ValueError(f"not a regular expression: {exc}") from None
        found_in = lambda line: len(line) <= REGEX_LINE and pattern.search(line) is not None  # noqa: E731
    else:
        wanted = text if case_sensitive else text.casefold()
        found_in = lambda line: wanted in (line if case_sensitive else line.casefold())  # noqa: E731
    results, searched, not_text, more = [], 0, 0, False
    for path, relative in _walk(top, start):
        if more:
            break
        try:
            if path.stat().st_size > FILE_READ_LIMIT:
                not_text += 1
                continue
            content, _ = _decode(path.read_bytes(), relative)
        except (OSError, ValueError):
            not_text += 1
            continue
        searched += 1
        for number, line in enumerate(content.splitlines(), start=1):
            if found_in(line):
                if len(results) == SEARCH_RESULTS:
                    more = True
                    break
                results.append({"path": relative, "line": number, "text": line.strip()[:SEARCH_LINE]})
    return {"workspace": workspace, "text": text, "results": results, "more": more, "files_searched": searched,
            "files_not_searched": not_text}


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

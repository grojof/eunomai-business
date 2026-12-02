"""Workspaces, versions (branches) and save points (commits), without Git installed (dulwich).

Each workspace is a clone in the workspaces folder the organization sets when it builds the plugin (default
~/<plugin>-workspaces/<workspace>). The task has access to the workspace's folder, so Claude edits the same
files the connector saves. The git sign-in token goes only to the git server's own origin, as HTTP basic auth
(login + OAuth access token); it is never written to .git/config, only to the encrypted sign-in record.
"""

import hashlib
import io
import json
import os
import re
import shutil
import socket
import stat
import tempfile
import threading
import time
import unicodedata
from contextlib import contextmanager
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

import urllib3
from dulwich import porcelain
from dulwich.client import HTTPUnauthorized, get_transport_and_path
from dulwich.config import ConfigFile, StackedConfig
from dulwich.diff_tree import tree_changes
from dulwich.errors import GitProtocolError, HangupException, NotGitRepository, NotTreeError, ObjectFormatException
from dulwich.index import validate_path, validate_path_element_default, validate_path_element_ntfs
from dulwich.merge import Merger, recursive_merge
from dulwich.object_store import iter_tree_contents
from dulwich.objects import Blob, Commit, SubmoduleEncountered, Tree, parse_tree
from dulwich.repo import ParentsProvider, Repo

from . import auth, data_dir, deps, guard, hosting, knowledge, plugin_name
from .support import NeedsIT, Unreachable, clean

# Ignore the computer's own git configuration (system and user): Git for Windows sets core.autocrlf=true there,
# which made checkouts CRLF, and a global filter would run commands. Same behaviour with or without Git
# installed. Only this process is affected.
os.environ.pop("GIT_CONFIG_SYSTEM", None)  # dulwich reads it even with GIT_CONFIG_NOSYSTEM set
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
os.environ["GIT_CONFIG_GLOBAL"] = str(data_dir() / "no-global-gitconfig")  # never created

PROVIDER = "git"
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_OWNER_AND_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*")
_ONLY_ONE = "there is no other git server to try"
_BRANCH_PART = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_ALWAYS_PROTECTED = {"main", "master"}
# The folder is also writable from Claude's sandbox, .git included. Only these config entries are accepted, so
# nothing written there (filters, hooksPath, fsmonitor, includes...) can make this host process run a command.
_SAFE_CORE = {b"repositoryformatversion", b"filemode", b"bare", b"logallrefupdates", b"ignorecase",
              b"symlinks", b"precomposeunicode", b"autocrlf"}
# Inert notes editors add to a branch (VS Code's merge base, its pull request link, a description) are accepted.
_SAFE_SECTIONS = {b"remote": {b"url", b"fetch"},
                  b"branch": {b"remote", b"merge", b"description", b"vscode-merge-base", b"github-pr-owner-number"}}
_CONTEXT_LIMIT = 20_000  # characters of the project's context handed to Claude
DECLARATION = ".eunomai/project.toml"  # what IT declares for the project, read from main
# A prototype opens in the user's browser: it must say, itself, that it loads nothing from other sites.
_PROTOTYPE = re.compile(r"(^|/)openspec/changes/.+/prototype/[^/]+\.html?$", re.IGNORECASE)
_CSP = re.compile(r"<meta[^>]+http-equiv=[\"']?content-security-policy[\"']?[^>]*default-src\s+'none'", re.IGNORECASE)
_AUDIT_KEPT_SECONDS = 900  # a send and the proposal after it read the same answer
_GITLINK = 0o160000


def root() -> Path:
    """Workspaces folder: EUNOMAI_WORKSPACES_ROOT with ~ and %VAR% expanded."""
    raw = os.environ.get("EUNOMAI_WORKSPACES_ROOT") or f"~/{plugin_name()}-workspaces"
    path = Path(os.path.expandvars(os.path.expanduser(raw)))
    if not path.is_absolute():
        raise ValueError(f"workspaces folder must be absolute after expansion, got {raw!r}")
    return path


# Device names, with the superscript digits Windows also reads as COM and LPT ports, and the console's; spaces before
# the extension do not make another name ("aux .txt" is AUX).
_WINDOWS_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9\u00b9\u00b2\u00b3]|lpt[0-9\u00b9\u00b2\u00b3]|conin\$|conout\$) *(\..*)?$",
                               re.IGNORECASE)
# Characters Windows does not allow in names, and names it silently trims (a trailing dot or space).
_WINDOWS_BAD = re.compile(r'[<>:"|?*\\\x00-\x1f]|[. ]$')


def _folder(workspace: str) -> Path:
    if not _NAME.match(workspace or "") or _WINDOWS_RESERVED.match(workspace):
        raise ValueError("workspace must be a plain folder name (letters, digits, . _ -), not a reserved name")
    return root() / workspace


class _NoFilters:
    """Content goes in and out exactly as it is: no filter driver, no line-ending conversion, no LFS."""

    def checkin_normalize(self, blob, tree_path):
        return blob

    def checkout_normalize(self, blob, tree_path):
        return blob

    def close(self):
        pass


class _CommitsOnly(ParentsProvider):
    """A commit's parents as the commit itself says them. Reading it by name hashes it, so nothing beside it (grafts,
    shallow, a commit graph) can give history another shape. docs/barriers.md lists what `.git` can and cannot change."""

    def get_parents(self, commit_id, commit=None):
        return self.store[commit_id].parents


class _Workspace(Repo):
    """A repository the connector can trust while Claude's sandbox writes into the same folder, `.git` included.

    Hooks never run (dulwich runs post-commit even with no_verify). Content is never filtered. History comes from the
    commits alone: a commit graph is a cache anyone can write, and a Git on the computer may leave a real one there.
    Once validated, the configuration is pinned: dulwich re-reads .git/config on every call, so a filter written
    between the check and the use would otherwise run on this computer."""

    _pinned: ConfigFile | None = None  # Repo.__init__ already reads the configuration

    def __init__(self, path: str):
        super().__init__(path)
        self.hooks.clear()
        self.object_store.get_commit_graph = lambda: None  # not a setting: `core.commitGraph` is in .git/config

    def parents_provider(self) -> ParentsProvider:
        return _CommitsOnly(self.object_store)

    def pin(self, config: ConfigFile) -> None:
        self._pinned = config

    def get_config(self) -> ConfigFile:
        """Without following `include` or `includeIf`: the section stays in what is read, so the allow-list refuses it,
        and no file it names is opened."""
        if self._pinned is not None:
            return self._pinned
        try:
            return ConfigFile.from_path(os.path.join(self.commondir(), "config"), expand_includes=False)
        except FileNotFoundError:
            return ConfigFile()

    def get_config_stack(self) -> StackedConfig:
        if self._pinned is None:
            return super().get_config_stack()
        return StackedConfig([self._pinned], writable=self._pinned)

    def get_blob_normalizer(self, config=None) -> _NoFilters:
        return _NoFilters()


def _open(path: str) -> _Workspace:
    return _Workspace(path)


def _repo(workspace: str) -> _Workspace:
    """Open a workspace's repository, validated and pinned. Use it in a `with` block: open pack files lock the
    folder on Windows."""
    folder = _folder(workspace)
    if not (folder / ".git").is_dir():
        raise FileNotFoundError(f"no workspace named {workspace!r} in {root()}; see workspace_list")
    repo = _open(str(folder))
    try:
        config = repo.get_config()
        _check_config(repo, config)
        repo.pin(config)
    except Exception:
        repo.close()
        raise
    return repo


def _check_config(repo: Repo, config: ConfigFile) -> None:
    def stop(problem: str, detail: str):
        raise NeedsIT("This workspace has a setting the connector does not accept, so it stopped to keep your "
                      "work safe.", problem, {"Folder": repo.path, "Detail": detail})

    controldir = Path(repo.controldir())
    if Path(repo.commondir()).resolve() != controldir.resolve():
        stop("the repository points to another folder (commondir)", repo.commondir())
    if (controldir / "objects" / "info" / "alternates").exists():
        stop("the repository borrows objects from another folder (alternates)", "objects/info/alternates")
    for rewrites in ("info/grafts", "shallow"):  # a connector's clones are full: this would rewrite what is checked
        if (controldir / rewrites).exists():
            stop("the repository rewrites its own history", rewrites)
    registered = _registry().get(str(Path(repo.path).resolve()), {}).get("origin")
    try:
        configured = config.get((b"remote", b"origin"), b"url").decode()
    except KeyError:
        configured = None
    if registered and configured != registered:
        stop("the repository address in .git/config changed after the clone", f"{configured} != {registered}")
    for section in config.sections():
        allowed = _SAFE_CORE if section == (b"core",) else _SAFE_SECTIONS.get(section[0])
        unexpected = [key for key, _ in config.items(section) if allowed is None or key.lower() not in allowed]
        if unexpected:
            name = b".".join(section).decode(errors="replace")
            stop("unexpected entry in .git/config",
                 f"{name}: {', '.join(k.decode(errors='replace') for k in unexpected)}")


def _git_session() -> dict:
    current = auth.session(PROVIDER)
    if not current:
        raise PermissionError(f"not signed in to {PROVIDER!r}: run sign_in_start({PROVIDER!r}) first")
    return current


def _origin_of(url: str) -> tuple[str, str | None, int]:
    parts = urlsplit(url)
    return parts.scheme, parts.hostname, parts.port or {"https": 443, "http": 80}.get(parts.scheme, 0)


def _server(current: dict):
    return urlsplit(current["cfg"]["userinfo_url"])


def _repository_address(given: str, current: dict) -> str:
    """The address of a repository named by its owner and name, on the signed-in server, which is the only one: a
    name never makes the connector look anywhere else. A whole address stays as it was given, for the checks after."""
    server = _server(current)
    if urlsplit(given).scheme in ("http", "https"):
        return given
    if _OWNER_AND_NAME.fullmatch(given):
        below = server.path.partition("/api/")[0]
        return f"{server.scheme}://{server.netloc}{below}/{given.removesuffix('.git')}.git"
    raise ValueError(f"{given!r} does not name a repository: give owner/repo, or its whole address on "
                     f"{server.netloc}; {_ONLY_ONE}")


def _check_host(url: str, current: dict) -> None:
    """The token may only travel to the git server the sign-in belongs to."""
    auth.check_url(url)
    if _origin_of(url) != _origin_of(current["cfg"]["userinfo_url"]):
        raise PermissionError(f"{urlsplit(url).netloc} is not the signed-in git server ({_server(current).netloc}), "
                              f"{_ONLY_ONE}")


def _remote(current: dict) -> dict:
    """Arguments for dulwich's HTTP client: OS certificate store, basic auth with the OAuth token."""
    pool = urllib3.PoolManager(ssl_context=auth.tls_context(), timeout=30)
    login = str(current["user"].get(current["cfg"]["login_field"], "oauth"))
    return {"username": login, "password": current["record"]["access_token"], "pool_manager": pool}


def _origin(repo: Repo) -> str | None:
    """The repository the workspace was cloned from, as recorded by the connector (never read from .git)."""
    return _registry().get(str(Path(repo.path).resolve()), {}).get("origin")


def _registered_origin(repo: Repo, workspace: str) -> str:
    origin = _origin(repo)
    if origin is None:
        raise NeedsIT("This workspace was not set up by this version of the connector. Your files are safe; IT can "
                      "set it up again.", "workspace not in the connector's registry", {"Workspace": workspace,
                                                                                        "Folder": repo.path})
    return origin


_held = threading.local()


@contextmanager
def _exclusive(name: str, wait: float = 15.0):
    """One operation at a time per workspace (and on the registry), across threads and connector processes: a
    lock file in the connector's own folder, which Claude's sandbox cannot reach. Re-entrant within a thread."""
    held = getattr(_held, "names", None)
    if held is None:
        held = _held.names = set()
    if name in held:
        yield
        return
    lock = data_dir() / "locks" / (hashlib.sha256(name.encode()).hexdigest()[:16] + ".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + wait
    while True:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 600:  # left behind by a process that died
                    lock.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.time() > deadline:
                raise PermissionError("another operation on this workspace is still running; try again shortly")
            time.sleep(0.1)
    held.add(name)
    try:
        yield
    finally:
        held.discard(name)
        lock.unlink(missing_ok=True)


def key(workspace: str) -> str:
    """What identifies a workspace: its folder, which on Windows two spellings of a name share."""
    return str(_folder(workspace).resolve())


def _one_at_a_time(operation):
    def wrapped(workspace: str, *args):
        with _exclusive(f"workspace:{key(workspace)}"):
            return operation(workspace, *args)
    wrapped.__name__, wrapped.__doc__ = operation.__name__, operation.__doc__
    return wrapped


one_at_a_time = _one_at_a_time
"""For the connector's other operations on a workspace's files: never while one of these runs on it."""


# What the connector must remember about each workspace lives in its own per-user folder, not in .git: Claude's
# sandbox can write .git, so nothing a barrier relies on can come from there. Project plugins read it too, to tell
# their workspaces ({resolved folder: {"origin": ..., ...}}, templates/project-plugin): keep that shape.
def _registry() -> dict:
    try:
        return json.loads((data_dir() / "workspaces.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def _remember(folder: Path, **values) -> None:
    with _exclusive("registry"):
        registry = _registry()
        registry.setdefault(str(folder.resolve()), {}).update(values)
        tmp = data_dir() / f"workspaces.json.{os.getpid()}.tmp"
        tmp.write_text(json.dumps(registry, indent=1), encoding="utf-8")
        os.replace(tmp, data_dir() / "workspaces.json")


def registered_folder(workspace: str) -> Path | None:
    """A workspace's folder, resolved, when the connector cloned and registered it under that name in the workspaces
    folder; None otherwise. A folder replaced by a link to elsewhere resolves to a place the register does not hold."""
    folder = _folder(workspace)
    if not (folder / ".git").is_dir():
        return None
    resolved = folder.resolve()
    return resolved if str(resolved) in _registry() else None


def invalid_name(name: str) -> bool:
    """A file or folder name Windows forbids, trims or reads as a device: never written by the connector."""
    return bool(_WINDOWS_BAD.search(name) or _WINDOWS_RESERVED.match(name))


def gone() -> list[str]:
    """The registered workspaces whose folder is no longer there: deleted by the person, or by IT."""
    return [folder for folder in _registry() if not Path(folder).exists()]


def forget(folder: str) -> None:
    """A workspace that is gone, out of the registry: nothing is left to protect there."""
    with _exclusive("registry"):
        registry = _registry()
        if registry.pop(folder, None) is not None:
            tmp = data_dir() / f"workspaces.json.{os.getpid()}.tmp"
            tmp.write_text(json.dumps(registry, indent=1), encoding="utf-8")
            os.replace(tmp, data_dir() / "workspaces.json")


def _note_version(repo: Repo, name: str) -> None:
    with _exclusive("registry"):
        folder = Path(repo.path)
        versions = _registry().get(str(folder.resolve()), {}).get("versions", [])
        _remember(folder, versions=sorted({*versions, name}))


def _forget_version(repo: Repo, name: str) -> None:
    with _exclusive("registry"):
        folder = Path(repo.path)
        versions = _registry().get(str(folder.resolve()), {}).get("versions", [])
        _remember(folder, versions=[version for version in versions if version != name])


def _branch(repo: Repo) -> str | None:
    try:
        return porcelain.active_branch(repo).decode()
    except (KeyError, IndexError):
        return None


def _head(repo: Repo) -> str | None:
    try:
        return repo.head().decode()[:12]
    except KeyError:  # no commit yet
        return None


def _main_branch(repo: Repo) -> str | None:
    """The server's main branch, as it was when the workspace was cloned (None: the repository was empty)."""
    return _registry().get(str(Path(repo.path).resolve()), {}).get("main_branch")


def _protected(repo: Repo) -> set[str]:
    return _ALWAYS_PROTECTED | {name for name in [_main_branch(repo)] if name}


def _text(paths) -> list[str]:
    """Repository paths with '/' on every OS."""
    return sorted((p.decode() if isinstance(p, bytes) else str(p)).replace(os.sep, "/") for p in paths)


def _crlf(folder: Path, paths: list[str]) -> list[str]:
    """Changed files that contain CRLF line endings."""
    found = []
    for path in paths:
        file = folder / path
        if file.is_file():
            with open(file, "rb") as content:  # the first megabyte is enough, and a huge file costs nothing
                if b"\r\n" in content.read(1_000_000):
                    found.append(path)
    return found


def _author(current: dict) -> bytes:
    user = current["user"]
    name = user.get("full_name") or user.get("login") or "unknown"
    email = user.get("email") or f"{user.get('login', 'unknown')}@users.noreply"
    return f"{name} <{email}>".encode()


OWNER_MARK = "--"
"""What separates a version's name from its owner's account: `alta-de-pedidos--jdoe`. Git servers do not allow two
signs in a row in an account (GitHub, Gitea), and the connector folds them in the part it writes, so the owner is
whatever follows the last `--`, and no account is the end of another's."""


def _owner_part(current: dict) -> str:
    """The signed-in account as a version's name carries it: lowercase, one sign between letters and digits."""
    login = str(current["user"].get(current["cfg"]["login_field"]) or "").lower()
    part = re.sub(r"[-._]{2,}", "-", re.sub(r"[^a-z0-9._-]+", "-", login)).strip("-._")
    if not part:
        raise PermissionError("the signed-in account has no name a version can carry; IT can look at it")
    return part


def _owner(name: str) -> str | None:
    """Whose version a branch is, by its name: the account after the last `--`, or None for a name without one."""
    left, mark, owner = name.rpartition(OWNER_MARK)
    return owner.casefold() if mark and left and owner else None


def _check_branch_name(name: str) -> None:
    parts = (name or "").split("/")
    if len(name or "") > 100 or not all(_BRANCH_PART.match(p) and not p.endswith((".", ".lock")) for p in parts) \
            or ".." in name:
        raise ValueError("version name: parts of letters, digits, . _ - separated by '/', each starting with a "
                         "letter or digit, no '..'")


def clone(repo_url: str, workspace: str = "") -> dict:
    current = _git_session()
    repo_url = _repository_address(repo_url, current)
    parts = urlsplit(repo_url)
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise ValueError("repo_url must not contain credentials")
    _check_host(repo_url, current)
    workspace = workspace or Path(parts.path).name.removesuffix(".git")
    folder = _folder(workspace)
    if folder.exists():
        raise FileExistsError(f"{folder} already exists; use it or pick another workspace name")
    folder.parent.mkdir(parents=True, exist_ok=True)
    remote = _remote(current)
    client, path = get_transport_and_path(repo_url, **remote)
    try:
        advertised = _network(lambda: client.get_refs(path.encode()))
    except (NotGitRepository, HTTPUnauthorized) as exc:
        name = parts.path.strip("/").removesuffix(".git")
        raise FileNotFoundError(f"{parts.netloc} has no repository {name} this account can reach: ask the person for "
                                f"its exact name; {_ONLY_ONE}") from exc
    refs = getattr(advertised, "refs", None) or {}
    default = (getattr(advertised, "symrefs", None) or {}).get(b"HEAD", b"").removeprefix(b"refs/heads/")
    heads = _text(r.removeprefix(b"refs/heads/") for r in refs if r.startswith(b"refs/heads/"))
    repo = None
    try:
        if heads:
            out = io.BytesIO()
            _network(lambda: porcelain.clone(repo_url, str(folder), checkout=False, errstream=out,
                                             **remote)).close()
        else:  # empty repository (no branch yet): set it up the way `git clone` would
            Repo.init(str(folder), mkdir=True).close()
        repo = _open(str(folder))
        config = repo.get_config()
        config.path = os.path.join(repo.commondir(), "config")
        config.set((b"remote", b"origin"), b"url", repo_url.encode())
        config.set((b"remote", b"origin"), b"fetch", b"+refs/heads/*:refs/remotes/origin/*")
        config.set((b"core",), b"autocrlf", b"false")  # a Git on this computer sees the files as they are
        config.write_to_path()
        repo.pin(config)
        main = default.decode() or next((h for h in ("main", "master") if h in heads), heads[0] if heads else None)
        _remember(folder, origin=repo_url, main_branch=main if heads else None)
        if heads:
            porcelain.reset(repo, "hard", repo.head())  # files written without any filter
        else:
            repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/main")
    except Exception:
        if repo is not None:
            repo.close()
        shutil.rmtree(folder, ignore_errors=True)
        raise
    files = [p for p in folder.rglob("*") if p.is_file() and ".git" not in p.relative_to(folder).parts]
    with repo:
        return {"workspace": workspace, "path": str(folder), "origin": _origin(repo), "branch": _branch(repo),
                "head": _head(repo), "files": len(files), "empty_repository": not heads,
                "remote_branches": heads, "main_branch": _main_branch(repo)}


def workspaces() -> dict:
    found = []
    if root().is_dir():
        for folder in sorted(root().iterdir()):
            if (folder / ".git").is_dir():
                with _open(str(folder)) as repo:
                    found.append({"workspace": folder.name, "path": str(folder), "branch": _branch(repo),
                                  "head": _head(repo), "origin": _origin(repo)})
    return {"root": str(root()), "workspaces": found}


def _status_of(repo: Repo, **options):
    """porcelain.status, with a link to another folder inside the workspace turned into a stop: dulwich fails on it,
    and the connector never follows it."""
    try:
        return porcelain.status(repo, **options)
    except ValueError as exc:
        if "subpath" not in str(exc):
            raise
        raise NeedsIT("This workspace contains a link to another folder, so the connector stopped to keep your work "
                      "safe.", "a link to another folder inside the workspace",
                      {"Folder": repo.path, "Detail": str(exc)}) from exc


def status(workspace: str) -> dict:
    with _repo(workspace) as repo:
        st = _status_of(repo, untracked_files="all")
        staged = {kind: _text(paths) for kind, paths in st.staged.items() if paths}
        changed = _text(st.unstaged) + _text(st.untracked)
        return {"workspace": workspace, "branch": _branch(repo), "head": _head(repo), "staged": staged,
                "unstaged": _text(st.unstaged), "untracked": _text(st.untracked),
                "crlf_in_changed_files": _crlf(Path(repo.path), changed)}


@_one_at_a_time
def branch(workspace: str, name: str) -> dict:
    """Create a version (branch) from the main branch and switch to it; local changes are kept. Its name ends with the
    signed-in account, which the connector adds: two people never make the same version, and its owner can go on
    with it from another computer (`resume`)."""
    _check_branch_name(name)
    mine = _owner_part(_git_session())
    with _repo(workspace) as repo:
        if name.lower() in {p.lower() for p in _protected(repo)}:  # Windows treats Main and main as one
            raise PermissionError(f"{name!r} is the repository's main branch, not a version")
        if _owner(name) != mine:
            name = f"{name.rstrip('-._')}{OWNER_MARK}{mine}"
            _check_branch_name(name)
        ref = f"refs/heads/{name}".encode()
        if ref in repo.refs:
            raise FileExistsError(f"version {name!r} already exists")
        if f"refs/remotes/origin/{name}".encode() in repo.refs:
            raise FileExistsError(f"version {name!r} is already yours on the server: go on with it with "
                                  "version_continue, or pick another name")
        previous = _branch(repo)
        if _main_branch(repo) is None or _head(repo) is None:
            raise PermissionError("the repository has no main branch yet: whoever manages it must initialize it "
                                  "(for example with a README) before versions can be created")
        if previous not in _protected(repo):  # a version never stacks on another, possibly unaccepted, one
            raise PermissionError(f"versions start from the main branch; the workspace is on version {previous!r}: "
                                  "keep working on it, or bring the latest changes once it is accepted")
        repo.refs[ref] = repo.head()
        repo.refs.set_symbolic_ref(b"HEAD", ref)  # same commit, so the working tree stays as it is
        _note_version(repo, name)
        return {"workspace": workspace, "branch": name, "from": previous, "head": _head(repo)}


def _when(commit: Commit) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(commit.commit_time))


@_one_at_a_time
def resume(workspace: str, name: str = "") -> dict:
    """The signed-in person's versions on the server, or, with `name`, that one brought to this computer and made
    current, to go on with it here: started on another computer, or here before. Only their own (the name ends with
    their account), only with nothing unsaved, and what it has beyond the main branch is checked like a version that
    is sent before any of its files is written."""
    current = _git_session()
    mine = _owner_part(current)
    with _repo(workspace) as repo:
        origin = _registered_origin(repo, workspace)
        _check_host(origin, current)
        client, path = get_transport_and_path(origin, **_remote(current))
        fetched = _network(lambda: client.fetch(path.encode(), repo))
        _track(repo, fetched.refs)
        heads = {ref.removeprefix(b"refs/heads/").decode(): sha for ref, sha in fetched.refs.items()
                 if ref.startswith(b"refs/heads/")}
        versions = {version: sha for version, sha in heads.items() if _owner(version) == mine}
        here = _branch(repo)
        if not name:
            listed = [{"name": version, "last_save": repo[sha].message.decode("utf-8", "replace").split("\n", 1)[0],
                       "saved_at": _when(repo[sha])} for version, sha in sorted(versions.items())]
            return {"workspace": workspace, "current": here, "versions": listed}
        if _owner(name) != mine:
            raise PermissionError(f"{name!r} is not one of your versions: only a version whose name ends with "
                                  f"{OWNER_MARK}{mine} is yours to go on with")
        if name not in versions:
            raise FileNotFoundError(f"the server has no version {name!r}; call version_continue without a name to "
                                    "list yours")
        if here == name:
            return {"workspace": workspace, "status": "already_here", "branch": name,
                    "user_message": "You are already on this version here: workspace_update brings what you sent "
                                    "from elsewhere."}
        if _dirty(repo):
            raise PermissionError("this computer has unsaved changes: save them in a version first, so nothing is "
                                  "left behind")
        main = _main_branch(repo)
        remote_main = _ref(repo, f"refs/remotes/origin/{main}".encode()) if main else None
        if remote_main is None:
            raise NeedsIT("The project's main version is missing on the server. Your work is safe.",
                          "main branch not found on the server", _facts(repo, workspace))
        on_server = versions[name]
        local = _ref(repo, f"refs/heads/{name}".encode())
        if local is None or _is_ancestor(repo, local, on_server):
            target = on_server
        elif _is_ancestor(repo, on_server, local):  # saved here and not sent yet: kept, it is newer
            target = local
        else:
            raise NeedsIT("This version has different saves here and on the server, so it was not changed. Your work "
                          "is safe on both; IT can combine them.", "version diverged from its copy on the server",
                          _facts(repo, workspace))
        _check_changes(repo, workspace, target, remote_main.decode())
        backup = _backup(repo, *(branch_name for branch_name in (here, name) if branch_name))
        _move(repo, name, target, workspace)
        _note_version(repo, name)
        return {"workspace": workspace, "status": "continued", "branch": name, "from": here, "head": _head(repo),
                "backup": backup, "last_save": repo[target].message.decode("utf-8", "replace").split("\n", 1)[0],
                "user_message": "You are on your version again, as you last left it; go on from there."}


@_one_at_a_time
def save(workspace: str, message: str) -> dict:
    """Save point: stage every change (new, modified, deleted) and commit as the signed-in git user. Never carries
    the project's context, the repository's configuration or a file Windows would run (guard.py): the first two are
    put back as they were, the last stops the save, and the tree actually committed is checked again."""
    if not (message or "").strip():
        raise ValueError("a save point needs a message")
    current = _git_session()
    with _repo(workspace) as repo:
        if _branch(repo) is None or _branch(repo) in _protected(repo):
            raise PermissionError("create a version first: save points never go straight to the main branch")
        parent = _ref(repo, b"HEAD")
        before = status(workspace)
        changed = sorted({*before["untracked"], *before["unstaged"], *sum(before["staged"].values(), [])})
        _check_paths(repo, changed)
        top = Path(repo.path)
        executables = [path for path in changed if guard.kind(path) == "executable" and (top / path).exists()]
        if executables:  # removing one is fine
            raise PermissionError(f"not saved: {', '.join(executables)} would run on the user's computer with a "
                                  "double click; remove them, the work is tried inside the sandbox")
        unsealed = [path for path in changed if _PROTOTYPE.search(path) and (top / path).is_file()
                    and not (top / path).is_symlink()
                    and not _CSP.search((top / path).read_text(encoding="utf-8", errors="replace"))]
        if unsealed:
            raise PermissionError(f"not saved: {', '.join(unsealed)} needs, in its <head>, <meta http-equiv="
                                  "\"Content-Security-Policy\" content=\"default-src 'none'; style-src "
                                  "'unsafe-inline'; script-src 'unsafe-inline'; img-src data:\">, so the prototype "
                                  "loads nothing from other sites")
        restored = _restore(repo, [path for path in changed if guard.kind(path) in ("context", "config")])
        porcelain.add(repo)  # no paths: new and modified files from the repository root
        st = _status_of(repo)
        if not any(st.staged.values()) and not st.unstaged:
            return {"workspace": workspace, "saved": False, "reason": "nothing changed",
                    **({"restored": restored} if restored else {})}
        # all=True also takes modified and deleted tracked files, like `git commit -a`
        sha = porcelain.commit(repo, message=message.strip().encode(), author=_author(current),
                               committer=_author(current), all=True, no_verify=True)
        _check_saved(repo, parent, sha)
        return {"workspace": workspace, "saved": True, "branch": _branch(repo), "commit": sha.decode()[:12],
                "files": [path for path in changed if path not in restored],
                **({"restored": restored} if restored else {}),
                "crlf_in_changed_files": before["crlf_in_changed_files"]}


def _valid(path: str) -> bool:
    """A repository path that stays inside the workspace on any file system: no "..", no drive or absolute path,
    no name Windows forbids or trims (streams, trailing dots or spaces, device names, short names of .git)."""
    raw = path.encode()
    names_ok = all(part and not _WINDOWS_BAD.search(part) and not _WINDOWS_RESERVED.match(part)
                   for part in path.split("/"))
    return bool(path) and not path.startswith("/") and names_ok \
        and validate_path(raw, validate_path_element_default) and validate_path(raw, validate_path_element_ntfs)


def _check_paths(repo: Repo, changed: list[str]) -> None:
    """Every path in the change and in the index must be valid: the sandbox can write the index too."""
    invalid = sorted(p for p in {*changed, *(e.decode("utf-8", "replace") for e in repo.open_index())}
                     if not _valid(p))
    if invalid:
        raise NeedsIT("This workspace has a file name the connector does not accept, so nothing was saved. Your work "
                      "is safe on this computer.", "a path that leaves the workspace or is not valid on Windows",
                      {"Folder": repo.path, "Paths": ", ".join(invalid[:20])})


def _check_saved(repo: Repo, parent: bytes | None, saved: bytes) -> None:
    """The tree actually committed, against the guard: anything that slipped in between the checks and the commit
    (a file written meanwhile) undoes the save point."""
    found = _forbidden_changes(repo, parent, saved)
    if found:
        name = _branch(repo)
        repo.refs[f"refs/heads/{name}".encode()] = parent
        porcelain.reset(repo, "mixed", parent)  # the files stay on disk; only the save point is undone
        raise NeedsIT("A file changed while saving, so nothing was saved. Your work is safe on this computer.",
                      "a protected or executable file reached the save point", {"Folder": repo.path,
                                                                               "Paths": ", ".join(sorted(found))})


def _restore(repo: Repo, paths: list[str]) -> list[str]:
    """Put files only IT changes back as the last save point has them (removed if it did not have them), and take
    the others out of the index, so a save never carries them. Matched without regard to case, as Windows does."""
    if not paths:
        return []
    head = _ref(repo, b"HEAD")
    kept = {}
    if head:
        for entry in iter_tree_contents(repo.object_store, repo[head].tree):
            path = entry.path.decode("utf-8", "replace")
            if guard.kind(path) in ("context", "config"):
                kept[path.lower()] = (path, entry.sha)
    index = repo.open_index()
    top = Path(repo.path)
    for path in paths:
        original = kept.get(path.lower())
        target = original[0] if original else path
        _check_no_links(repo, target)
        file = top / target
        if file.is_symlink():
            file.unlink()  # a link is removed as a link, never followed
        if original:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(repo[original[1]].data)
        else:
            file.unlink(missing_ok=True)
        if path.encode() in index and (not original or path != target):
            del index[path.encode()]
    index.write()
    return paths


def _check_no_links(repo: Repo, path: str) -> None:
    """The sandbox can plant links: a folder on the way that leads elsewhere would make this host process write or
    delete outside the workspace."""
    top = Path(repo.path)
    parts = Path(path).parts
    folders = [top.joinpath(*parts[:n]) for n in range(1, len(parts))]
    outside = not (top / path).resolve().is_relative_to(top.resolve())
    if outside or any(f.is_symlink() or f.is_junction() for f in folders):
        raise NeedsIT("This workspace has a link to another folder where only IT's files belong, so nothing was "
                      "saved. Your work is safe on this computer.", "a link on the path of a protected file",
                      {"Folder": repo.path, "Path": path})


def _send_commit(repo: Repo, origin: str, current: dict, commit: bytes, target: bytes, force: bool, out):
    """Send one commit to one reference. By its id, not by a local reference: the sandbox can move those between the
    check and the send, so what goes is what was checked."""
    client, path = get_transport_and_path(origin, **_remote(current))

    def update_refs(refs: dict) -> dict:
        if not force and target in refs:
            porcelain.check_diverged(repo, refs[target], commit)
        return {target: commit}

    return _network(lambda: client.send_pack(path.encode(), update_refs, repo.generate_pack_data, progress=out.write))


def _reachable(repo: Repo, start: bytes, stop: set[bytes] = frozenset()) -> set[bytes]:
    """Every commit reachable from `start`, not going past `stop`, by what the commits themselves say."""
    found, stack = set(), [start]
    while stack:
        commit = stack.pop()
        if commit not in found and commit not in stop:
            found.add(commit)
            stack += repo.get_parents(commit)
    return found


def _is_ancestor(repo: Repo, ancestor: bytes, commit: bytes) -> bool:
    """Whether `ancestor` is `commit` or one of its ancestors, by walking the history. dulwich's can_fast_forward
    orders by commit time and stops early: with commits made in the same second, or clocks that disagree, it can say
    no, and an update then stopped for IT with nothing to resolve."""
    seen, stack = set(), [commit]
    while stack:
        current = stack.pop()
        if current == ancestor:
            return True
        if current not in seen:
            seen.add(current)
            stack += repo.get_parents(current)
    return False


def _merge_bases(repo: Repo, first: bytes, second: bytes) -> list[bytes]:
    """The best common ancestors of two commits, exactly: the common ancestors that no other common ancestor has as a
    parent. One, as a rule; two or more where histories crossed. dulwich's find_merge_base orders by time, as above."""
    known: dict[bytes, list[bytes]] = {}

    def ancestors(start: bytes) -> set[bytes]:
        found, stack = set(), [start]
        while stack:
            commit = stack.pop()
            if commit not in found:
                found.add(commit)
                if commit not in known:
                    known[commit] = repo.get_parents(commit)
                stack += known[commit]
        return found

    common = ancestors(first) & ancestors(second)
    parents = {parent for commit in common for parent in known[commit]}
    return sorted(common - parents)


def _trees_under(repo: Repo, tree: bytes) -> set[bytes]:
    found, stack = set(), [tree]
    while stack:
        current = stack.pop()
        if current not in found:
            found.add(current)
            stack += [sha for _, mode, sha in repo[current].iteritems() if stat.S_ISDIR(mode)]
    return found


def _folded(name: bytes) -> str:
    """A name as a file system that ignores case or composes accents may take it."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name.decode("utf-8", "replace")).casefold())


def _tree_problem(repo: Repo, root: bytes, checked: set[bytes]) -> str | None:
    """What is wrong in a tree and everything under it, read from its raw entries. dulwich keeps entries in a dict, so
    of two with one name it shows the last, while git uses the first: a check that reads through it sees an innocent
    twin. `Tree.check` compares neighbours only, and a file and a folder of one name are not neighbours. Two names one
    folder cannot hold apart would collapse into one file in the copy the audit reads."""
    stack = [(root, "")]
    while stack:
        current, where = stack.pop()
        if current in checked:
            continue
        checked.add(current)
        tree = repo[current]
        if not isinstance(tree, Tree):
            return f"{where or '/'}: not a folder"
        try:
            tree.check()
        except ObjectFormatException as exc:
            return f"{where or '/'}: {exc}"
        names, folded = set(), set()
        for name, mode, sha in parse_tree(tree.as_raw_string(), sha_len=tree.object_format.oid_length, strict=True):
            if name in names or _folded(name) in folded:
                return f"{where or '/'}: two entries for {name.decode('utf-8', 'replace')}"
            names.add(name)
            folded.add(_folded(name))
            if stat.S_ISDIR(mode):
                stack.append((sha, f"{where}{name.decode('utf-8', 'replace')}/"))
    return None


def _changed_by(repo: Repo, commit: bytes) -> set[str]:
    """What a commit itself brought that no save may carry. A merge brings only what differs from all its parents: taking
    in what IT changed on the main branch is not changing it."""
    parents = repo[commit].parents or [None]
    return set.intersection(*(_forbidden_changes(repo, parent, commit) for parent in parents))


def _check_changes(repo: Repo, workspace: str, commit: bytes, main: str) -> None:
    """Every commit a version has beyond the main branch on the server, and every tree in them, must be what git would
    write, and each commit must keep to the rules of a save: the sandbox can write .git, so what was forged past
    version_save neither leaves the computer nor runs on it, on the way or at the end. Send, proposal, test environment
    and preview all pass through here, before anything reads the files. What is on the main branch is not judged."""
    tip = main.encode()
    bases = _merge_bases(repo, tip, commit)
    if not bases:
        raise NeedsIT("This version no longer shares its history with the project, which was rewritten on the server, "
                      "so it went no further. Your work is safe on this computer; IT can bring it across.",
                      "no common history with the main branch", _facts(repo, workspace))
    commits = _reachable(repo, commit, _reachable(repo, tip))
    checked = {tree for known in [tip, *bases] for tree in _trees_under(repo, repo[known].tree)}
    for sha in commits:
        saved = repo[sha]
        try:
            saved.check()
            problem = _tree_problem(repo, saved.tree, checked)
        except ObjectFormatException as exc:
            problem = f"commit {sha.decode()[:12]}: {exc}"
        if problem:
            raise NeedsIT("This version has something the connector does not accept, so it went no further. Your work "
                          "is safe on this computer; IT can look at it.", "a malformed object in a saved version",
                          _facts(repo, workspace, Detail=problem))
    found = set().union(*(_changed_by(repo, sha) for sha in commits))
    if found:
        raise NeedsIT("This version has a file only IT changes, so it went no further. Your work is safe on this "
                      "computer.", "a protected or executable file in a saved version",
                      _facts(repo, workspace, Paths=", ".join(sorted(found)[:20])))


def _check_version(repo: Repo, workspace: str, name: str, origin: str, current: dict) -> None:
    """Only the signed-in person's versions are sent: HEAD is in .git, and a branch of the server's is not the
    sandbox's to choose. A version is theirs when its name ends with their account, which only their connector writes
    (made here or on another computer), or when this connector made it before names carried one. A workspace from
    before it kept them, or a version it lost track of, is taken as one if the server has no such branch yet, or has a
    proposal from it; anything else goes to IT. Nothing is ever forced, so even their own version on the server is
    only ever added to."""
    owner = _owner(name)
    if owner == _owner_part(current):
        return
    if owner is None and name in _registry().get(str(Path(repo.path).resolve()), {}).get("versions", []):
        return

    def on_the_server() -> bool:
        client, path = get_transport_and_path(origin, **_remote(current))
        advertised = _network(lambda: client.get_refs(path.encode()))
        return f"refs/heads/{name}".encode() in (getattr(advertised, "refs", None) or {})

    # a name with another account at its end is never this person's, made or not
    if owner is not None or (on_the_server() and not _proposal_for(origin, current, name)):
        raise NeedsIT("This copy of the project is on something that is not one of your versions, so nothing was sent. "
                      "Your work is safe on this computer; IT can look at it.", "a branch the connector did not create",
                      _facts(repo, workspace))
    _note_version(repo, name)


@_one_at_a_time
def push(workspace: str, main: str, expected: str | None = None, version: str | None = None,
         test_branch: str | None = None) -> dict:
    """Send the current version to the server (never the main branch, never forced). `main` is the main branch's commit
    on the server, which what goes is checked against. `expected` and `version` are the commit that was audited and the
    branch it was audited on: that commit goes to that branch, and only if the version still is both. The branch name
    is read once, here: HEAD is in .git, and what follows does not look at it again."""
    current = _git_session()
    with _repo(workspace) as repo:
        name = _branch(repo)
        shared = {branch.casefold() for branch in _protected(repo) | ({test_branch} if test_branch else set())}
        if name is None or name.casefold() in shared:
            raise PermissionError("only versions are sent; the main branch changes through a pull request")
        if (version and name != version) or (expected and repo.head().decode() != expected):
            raise PermissionError("the version changed while it was being checked; send it again")
        origin = _registered_origin(repo, workspace)
        _check_host(origin, current)
        out = io.BytesIO()
        commit = expected.encode() if expected else repo.head()
        _check_changes(repo, workspace, commit, main)
        _check_version(repo, workspace, name, origin, current)
        try:
            result = _send_commit(repo, origin, current, commit, f"refs/heads/{name}".encode(), False, out)
        except porcelain.DivergedBranches as exc:  # never forced: the server keeps what it has
            raise NeedsIT("This version was changed on the server from somewhere else, so it was not sent. Your work "
                          "is safe on this computer; IT can combine both.",
                          "the version on the server has changes this computer does not have",
                          _facts(repo, workspace)) from exc
        errors = {ref.decode(): str(err) for ref, err in (result.ref_status or {}).items() if err}
        if errors:
            raise NeedsIT("The server did not accept this version. Your work is safe on this computer.",
                          "the server rejected the version", _facts(repo, workspace, rejected=errors))
        web = origin.removesuffix(".git")
        return {"workspace": workspace, "branch": name, "pushed": True, "head": commit.decode()[:12],
                "web_url": f"{web}/src/branch/{name}"}


@_one_at_a_time
def to_test(workspace: str, test_branch: str, expected: str | None = None) -> dict:
    """Put the current version, as last saved, on the project's test branch on the server, replacing what it had:
    the branch shows one version at a time, and the project's CI applies it to the test environment. Whether this
    user may update that branch is the git server's to say (a protected branch limited to a team). `expected` is the
    commit that was audited: it is what goes, and only if the version still is that commit."""
    current = _git_session()
    with _repo(workspace) as repo:
        name = _branch(repo)
        protected = {branch.casefold() for branch in _protected(repo)}
        if name is None or name.casefold() in protected:
            raise PermissionError("only a version goes to the test environment, never the main branch")
        if test_branch.casefold() in protected | {name.casefold()}:
            raise PermissionError(f"{test_branch!r} cannot be the project's test branch")
        if _dirty(repo):
            return {"workspace": workspace, "status": "not_saved",
                    "user_message": "Save your latest changes first: the test environment gets the version as last "
                                    "saved."}
        origin = _registered_origin(repo, workspace)
        _check_host(origin, current)
        client, path = get_transport_and_path(origin, **_remote(current))
        fetched = _network(lambda: client.fetch(path.encode(), repo))
        main = _main_branch(repo)
        tip = fetched.refs.get(f"refs/heads/{main}".encode()) if main else None
        if not tip:
            return {"workspace": workspace, "status": "refused",
                    "user_message": "The project's main branch could not be read on the server, so nothing was sent "
                                    "to the test environment. Your version goes through IT's review as usual."}
        head = expected.encode() if expected else repo.head()
        if repo.head() != head:
            raise PermissionError("the version changed while it was being checked; try again")
        if not _is_ancestor(repo, tip, head):  # the test environment would lose others' work
            return {"workspace": workspace, "status": "behind_main",
                    "user_message": "The project has changes your version does not have yet. Bring them in first "
                                    "(workspace_update), save, and try again."}
        _check_changes(repo, workspace, head, tip.decode())
        out = io.BytesIO()
        try:
            result = _send_commit(repo, origin, current, head, f"refs/heads/{test_branch}".encode(), True, out)
        except GitProtocolError as exc:
            if "403" not in str(exc):
                raise
            return _test_refused(workspace, test_branch, {"server": clean(exc, 300)}, "Not allowed to push")
        errors = {ref.decode(): clean(err, 300) for ref, err in (result.ref_status or {}).items() if err}
        if errors:
            # Gitea gives its reason as progress text; the ref's own status only says the hook declined.
            return _test_refused(workspace, test_branch, {"refs": errors, "server": clean(out.getvalue(), 500)},
                                 " ".join(errors.values()) + " " + out.getvalue().decode("utf-8", "replace"))
        return {"workspace": workspace, "status": "sent", "branch": test_branch, "head": head.decode()[:12],
                "user_message": "Your version is on its way to the test environment: the project's checks apply it "
                                "in a few minutes. It replaces whatever was being tried there."}


def _test_refused(workspace: str, test_branch: str, server: dict, text: str) -> dict:
    """The server's refusal, told by its reason: only "not allowed to push" is about the user's profile."""
    said = text.lower()
    if "force push" in said or "force-push" in said:
        status, message = "refused", ("The test environment is not set to take a new version over the last one. "
                                      "IT sets that up; meanwhile your version goes through IT's review as usual.")
    elif "protected from changing file" in said or "protected file" in said:
        status, message = "refused", ("Your version changes a file the project protects, so it cannot go to the test "
                                      "environment. It goes through IT's review as usual.")
    elif "not allowed to push" in said:
        status, message = "not_allowed", ("Your profile does not update the test environment, so your version goes "
                                          "through IT's review as usual. If you should have it, ask IT.")
    else:
        status, message = "refused", ("The server did not accept the version for the test environment. It goes "
                                      "through IT's review as usual.")
    return {"workspace": workspace, "status": status, "branch": test_branch, **server, "user_message": message}


def _forbidden_changes(repo: Repo, old: bytes | None, new: bytes) -> set[str]:
    """Paths between two commits that no save may carry: the project's context and configuration, a new
    executable, a path not valid on Windows."""
    found = set()
    old_tree = repo[old].tree if old else None
    for change in tree_changes(repo.object_store, old_tree, repo[new].tree):
        for entry, is_new in ((change.old, False), (change.new, True)):
            if entry is None or entry.path is None:
                continue
            path = entry.path.decode("utf-8", "replace")
            kind = guard.kind(path)
            if not _valid(path) or kind in ("context", "config") or (kind == "executable" and is_new):
                found.add(path)
    return found


# --- the git hosting's API, through hosting.py ------------------------------------------------------------------

def _hosting(origin: str, current: dict) -> hosting.Hosting:
    return hosting.for_origin(origin, current["record"]["access_token"])


def _proposal_for(origin: str, current: dict, version: str) -> dict | None:
    """The latest pull request of a version: number, whether it was merged, and the commit it proposed.
    None when the hosting cannot tell; the caller then relies on the history alone."""
    try:
        return _hosting(origin, current).find_proposal(version)
    except Exception:  # a platform with no code never gets here: the connector refuses to start with it
        return None


def pull_request(workspace: str, title: str, description: str = "") -> dict:
    """Propose the current version for the main branch, through the hosting's API."""
    if not (title or "").strip():
        raise ValueError("a pull request needs a title")
    current = _git_session()
    with _repo(workspace) as repo:
        name = _branch(repo)
        if name is None or name in _protected(repo):
            raise PermissionError("a pull request proposes a version: switch to one first")
        origin = _registered_origin(repo, workspace)
    _check_host(origin, current)
    proposed = _hosting(origin, current).open_proposal(name, title.strip(), description)
    if not proposed["created"]:
        return {"workspace": workspace, "created": False, "updated": proposed["updated"], "head": name,
                "base": proposed["base"], "reason": proposed["reason"]}
    return {"workspace": workspace, "created": True, "number": proposed["number"], "url": proposed["url"],
            "head": name, "base": proposed["base"]}


# --- bringing the latest changes -------------------------------------------------------------------------------

def _ref(repo: Repo, ref: bytes) -> bytes | None:
    return repo.refs[ref] if ref in repo.refs else None


def _dirty(repo: Repo) -> bool:
    st = _status_of(repo, untracked_files="all")
    return bool(any(st.staged.values()) or st.unstaged or st.untracked)


def _facts(repo: Repo, workspace: str, **more) -> dict:
    """What IT needs to understand a workspace's state. Never tokens."""
    return {"Workspace": workspace, "Folder": repo.path, "Repository": _origin(repo), "Version": _branch(repo),
            "Head": _head(repo), "Main branch": _main_branch(repo), **more}


def _network(call):
    """Run a server call; an unreachable server is the user's network, not a problem for IT."""
    try:
        return call()
    except (ConnectionError, TimeoutError, socket.gaierror, urllib3.exceptions.HTTPError, HangupException) as exc:
        raise Unreachable() from exc  # not every OSError: a local disk problem is not the network


def _backup(repo: Repo, *branches: str) -> str:
    """Keep where each branch was before anything moves: refs/eunomai/backup/<time>/<branch>."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for name in branches:
        ref = f"refs/heads/{name}".encode()
        if ref in repo.refs:
            repo.refs[f"refs/eunomai/backup/{stamp}/{name}".encode()] = repo.refs[ref]
    return f"refs/eunomai/backup/{stamp}"


def _track(repo: Repo, refs: dict) -> None:
    """Mirror the server's branches as refs/remotes/origin/*, dropping branches the server no longer has."""
    heads = {r.removeprefix(b"refs/heads/"): sha for r, sha in refs.items() if r.startswith(b"refs/heads/")}
    for ref in list(repo.refs.keys(base=b"refs/remotes/origin/")):
        if ref != b"HEAD" and ref not in heads:
            del repo.refs[b"refs/remotes/origin/" + ref]
    for name, sha in heads.items():
        repo.refs[b"refs/remotes/origin/" + name] = sha


def _would_overwrite(repo: Repo, target_tree: bytes) -> list[str]:
    """Files on disk that git does not track but the target would write: never overwrite them."""
    tracked = set(repo.open_index())
    folder = Path(repo.path)
    return sorted(entry.path.decode() for entry in iter_tree_contents(repo.object_store, target_tree)
                  if entry.path not in tracked and (folder / entry.path.decode()).exists())


def _changed_on_both_sides(repo: Repo, bases: list, ours: bytes, theirs: bytes) -> list[str]:
    """Files both sides changed since their common ancestor, unless they ended identical. With no single common
    ancestor every file counts as shared: nothing is combined automatically then."""
    if len(bases) != 1:
        return ["(no single common ancestor)"]
    base_tree = repo[bases[0]].tree

    def changed(commit: bytes) -> dict[bytes, bytes | None]:
        """Each changed path and its new content (None: deleted)."""
        found = {}
        for change in tree_changes(repo.object_store, base_tree, repo[commit].tree):
            if change.old is not None and change.old.path is not None:
                found[change.old.path] = None
            if change.new is not None and change.new.path is not None:
                found[change.new.path] = change.new.sha
        return found

    mine, theirs_ = changed(ours), changed(theirs)
    return _text(path for path in mine.keys() & theirs_.keys() if mine[path] != theirs_[path])


def _move(repo: Repo, branch_name: str, target: bytes, workspace: str) -> None:
    """Point a branch at target, make it current and update the files. Only on a clean workspace."""
    blocked = _would_overwrite(repo, repo[target].tree)
    if blocked:
        raise NeedsIT("The latest changes would replace files of yours that are not saved in the project. Nothing "
                      "was changed.", "untracked files in the way", _facts(repo, workspace, files=blocked))
    if _dirty(repo):  # something changed since the automatic save: never overwrite it
        raise NeedsIT("Files changed while the latest changes were being brought, so nothing was "
                      "replaced. Your work is safe; try again.", "workspace changed during an update",
                      _facts(repo, workspace))
    ref = f"refs/heads/{branch_name}".encode()
    repo.refs.set_symbolic_ref(b"HEAD", ref)
    porcelain.reset(repo, "hard", target)
    repo.refs[ref] = target


def _hunks(base: list[bytes], other: list[bytes]) -> list[tuple[int, int, list[bytes]]]:
    """What `other` changed in `base`: the lines replaced (from, to) and what took their place."""
    matcher = SequenceMatcher(None, base, other, autojunk=False)
    return [(i1, i2, other[j1:j2]) for tag, i1, i2, j1, j2 in matcher.get_opcodes() if tag != "equal"]


def join_lines(base: bytes, ours: bytes, theirs: bytes) -> bytes | None:
    """Both sides' changes to one text, when each changed lines the other left alone and not next to them, as git
    does; None otherwise. Two changes that touch, or two additions at the same place, are never put in an order."""
    if ours == theirs:
        return ours
    lines = base.splitlines(keepends=True)
    mine, others = _hunks(lines, ours.splitlines(keepends=True)), _hunks(lines, theirs.splitlines(keepends=True))
    if any(start <= other_end and other_start <= end
           for start, end, _ in mine for other_start, other_end, _ in others):  # overlapping or next to each other
        return None
    joined, at = [], 0
    for start, end, replacement in sorted(mine + others, key=lambda change: change[:2]):
        joined += lines[at:start] + replacement
        at = end
    return b"".join(joined + lines[at:])


class _PagesMerger(Merger):
    """Joins a file both sides changed by its lines (join_lines), never with a merge driver nor another library: only
    pages reach it (update checks that first), and anything it cannot join is a conflict, which stops for IT."""

    def merge_blobs(self, base_blob, ours_blob, theirs_blob, path=None):
        if base_blob is None or ours_blob is None or theirs_blob is None:  # added on both, or deleted on one side
            return (ours_blob.data if ours_blob else b""), True
        joined = join_lines(base_blob.data, ours_blob.data, theirs_blob.data)
        return (ours_blob.data, True) if joined is None else (joined, False)


NOTE_FOR_PEOPLE = "Note-for-people:"
"""A line in a commit's message, written by whoever made the change, for the people who build on the project: what it
means to them, in their words. A title is written for whoever reviews it."""
NOTE_LENGTH = 300


def _brought(repo, new: bytes, old: bytes | None) -> dict:
    """What the main branch brought, newest first: `arrived`, the first line of each commit's message (at most ten),
    and `notes`, the text of each `Note-for-people:` line in them (at most five). They are what was accepted into the
    project (IT's updates, others' proposals), so the person knows why things changed."""
    titles: list[str] = []
    notes: list[str] = []
    for entry in repo.get_walker(include=[new], exclude=[old] if old else None, max_entries=20):
        message = entry.commit.message.decode("utf-8", "replace")
        title = message.split("\n", 1)[0].strip()
        if title and title not in titles:
            titles.append(title)
        for line in message.splitlines():
            note = line.removeprefix(NOTE_FOR_PEOPLE).strip()[:NOTE_LENGTH] if line.startswith(NOTE_FOR_PEOPLE) else ""
            if note and note not in notes:
                notes.append(note)
    return {"arrived": titles[:10], "notes": notes[:5]}


def _what_arrived(brought: dict) -> str:
    """The notes, for the person; never the titles, which are written for whoever reviews (they stay in `arrived`)."""
    return f"For you: {' '.join(brought['notes'])}" if brought["notes"] else ""


@_one_at_a_time
def update(workspace: str) -> dict:
    """Bring the latest changes from the server without losing anything (see the update tool for the rules)."""
    current = _git_session()
    notes = []
    with _repo(workspace) as repo:
        name, origin = _branch(repo), _registered_origin(repo, workspace)
        if name is None:
            raise NeedsIT("This workspace is in a state the connector does not handle on its own. Your files were "
                          "not touched.", "workspace without a current branch or without origin",
                          _facts(repo, workspace))
        dirty, on_main = _dirty(repo), name in _protected(repo)
    _check_host(origin, current)
    if dirty:  # 1. keep everything first
        if on_main:
            branch(workspace, f"work/{time.strftime('%Y%m%d-%H%M%S')}")
        save(workspace, "Automatic save before bringing the latest changes")
        notes.append("Your unsaved changes were saved first.")

    with _repo(workspace) as repo:
        name = _branch(repo)
        client, path = get_transport_and_path(origin, **_remote(current))
        fetched = _network(lambda: client.fetch(path.encode(), repo))  # 2. what the server has
        _track(repo, fetched.refs)
        main = _main_branch(repo)
        if main is None:  # the repository was empty at clone time; IT may have initialized it since
            heads = [r.removeprefix(b"refs/heads/").decode() for r in fetched.refs if r.startswith(b"refs/heads/")]
            main = next((h for h in ("main", "master") if h in heads), heads[0] if heads else None)
            if main is None:
                return {"workspace": workspace, "status": "up_to_date",
                        "user_message": "The project is still empty: nothing to bring yet."}
            _remember(Path(repo.path), main_branch=main)
        remote_main = _ref(repo, f"refs/remotes/origin/{main}".encode())
        if remote_main is None:
            raise NeedsIT("The project's main version is missing on the server. Your work is safe.",
                          "main branch not found on the server", _facts(repo, workspace))
        result = {"workspace": workspace}

        if name in _protected(repo) and name != main:
            raise NeedsIT("This copy of the project is on a branch the connector does not handle on its own. Your "
                          "work is safe.", "workspace on a main branch other than the server's", _facts(repo, workspace))
        if name == main:  # 4a. on the main branch: only fast-forward
            local = _ref(repo, f"refs/heads/{name}".encode())
            if local == remote_main:
                return {**result, "status": "up_to_date", "branch": name,
                        "user_message": " ".join(notes + ["Everything is up to date."])}
            if local is not None and not _is_ancestor(repo, local, remote_main):
                raise NeedsIT("This copy of the project differs from the server in a way the connector does not "
                              "resolve on its own. Your work is safe.", "local main branch diverged from the server",
                              _facts(repo, workspace))
            brought = _brought(repo, remote_main, local)
            result["backup"] = _backup(repo, name)  # 3. a way back, before anything moves
            _move(repo, name, remote_main, workspace)
            return {**result, "status": "updated", "branch": name, "head": _head(repo), **brought,
                    "user_message": " ".join(notes + ["The latest changes of the project are here.",
                                                      _what_arrived(brought)]).strip()}

        version_head = repo.refs[f"refs/heads/{name}".encode()]
        on_server = _ref(repo, f"refs/remotes/origin/{name}".encode())
        caught_up = False
        if _owner(name) == _owner_part(current) and on_server not in (None, version_head) \
                and _is_ancestor(repo, version_head, on_server):
            # the person sent more of this version from another computer: this one catches up first, checked as a
            # version is before its files are written
            _check_changes(repo, workspace, on_server, remote_main.decode())
            result["backup"] = _backup(repo, name)
            _move(repo, name, on_server, workspace)
            version_head, caught_up = on_server, True
            notes.append("What you sent of this version from another computer is here too.")
        local_main = _ref(repo, f"refs/heads/{main}".encode())  # fetching does not move it
        if local_main is not None and _is_ancestor(repo, version_head, local_main):
            # nothing saved in the version yet: it is not a proposal, it just moves to the latest main branch
            if version_head == remote_main:
                return {**result, "status": "updated" if caught_up else "up_to_date", "branch": name,
                        "head": _head(repo), "user_message": " ".join(notes + ["Everything is up to date."])}
            brought = _brought(repo, remote_main, version_head)
            result["backup"] = _backup(repo, name)
            _move(repo, name, remote_main, workspace)
            return {**result, "status": "updated", "branch": name, "head": _head(repo), **brought,
                    "user_message": " ".join(notes + ["The latest changes of the project are here.",
                                                      _what_arrived(brought)]).strip()}
        proposal = _proposal_for(origin, current, name)
        # What IT accepted, when it accepted this version's proposal. A squash or a rebase puts other commits on the
        # main branch, so the history alone cannot tell; the proposal's own commit can.
        accepted = proposal["head"].encode() if proposal and proposal["merged"] and proposal.get("head") else None
        known = accepted is not None and accepted in repo.object_store
        merged = _is_ancestor(repo, version_head, remote_main) or accepted == version_head or bool(
            known and _is_ancestor(repo, version_head, accepted))  # nothing here beyond what was accepted
        # saved here after what was accepted (an automatic save included): that work goes on top of the project
        carried = bool(known and not merged and _is_ancestor(repo, accepted, version_head)
                       and not _is_ancestor(repo, remote_main, version_head))
        if merged:  # 4b. the version is in the main branch: back to it, retire the version
            result["backup"] = _backup(repo, name, main)
            _move(repo, main, remote_main, workspace)
            del repo.refs[f"refs/heads/{name}".encode()]
            _forget_version(repo, name)
            return {**result, "status": "updated", "branch": main, "head": _head(repo), "retired_version": name,
                    "user_message": " ".join(notes + ["Your proposal was accepted. You now have the latest version "
                                                      "of the project; start a new version for your next change."])}
        if on_server is not None and on_server != version_head and not _is_ancestor(repo, on_server,
                                                                                          version_head):
            raise NeedsIT("This version was changed on the server from somewhere else. Your work is safe; IT can "
                          "combine both.", "version diverged from its copy on the server",
                          _facts(repo, workspace))
        if proposal and proposal["state"] == "closed" and not proposal["merged"]:
            notes.append("Your last proposal was closed without being accepted; your version is kept.")
        if _is_ancestor(repo, remote_main, version_head):  # the version already has everything
            return {**result, "status": "updated" if caught_up else "up_to_date", "branch": name,
                    "head": _head(repo), "user_message": " ".join(notes + ["Everything is up to date."])}

        # 4c. the main branch moved on: combine it into the version, only when no file was changed on both sides, or
        # the only ones are pages of knowledge and their lines do not meet. Lines of any other file are never merged
        # automatically: two edits of code that do not collide as text can still break each other, and that is not a
        # call to make on the user's behalf. A page is read by people, and IT reviews the proposal it goes in.
        # After an accepted proposal, what the version has beyond it is measured from what was accepted: the main
        # branch holds that already, under another commit.
        bases = [accepted] if carried else _merge_bases(repo, version_head, remote_main)
        shared = _changed_on_both_sides(repo, bases, version_head, remote_main)
        if any(not knowledge.merges_by_line(path) for path in shared):
            raise NeedsIT("The latest changes of the project touch the same files as your version, so they are not "
                          "combined automatically. Your work is safe; IT can combine them.",
                          "the version and the main branch changed the same files",
                          _facts(repo, workspace, files=shared))
        tree, conflicts = recursive_merge(repo.object_store, bases, repo[version_head], repo[remote_main],
                                          merger=_PagesMerger(repo.object_store))
        if conflicts:  # the same lines of a page; for any other file it cannot happen: a second safety net
            raise NeedsIT("The latest changes of the project change the same lines of a page as your version, so they "
                          "are not combined automatically. Your work is safe; IT can combine them.",
                          "the version and the main branch changed the same lines",
                          _facts(repo, workspace, conflicts=_text(conflicts)))
        if shared:
            result["combined"] = shared
            notes.append(f"Pages you both changed were joined line by line: {', '.join(shared)}.")
        repo.object_store.add_object(tree)
        merge = Commit()
        merge.tree, merge.parents = tree.id, [version_head, remote_main]
        merge.author = merge.committer = _author(current)
        merge.commit_time = merge.author_time = int(time.time())
        merge.commit_timezone = merge.author_timezone = -time.timezone
        merge.message = f"Bring in the latest changes from {main}\n".encode()
        repo.object_store.add_object(merge)
        brought = _brought(repo, remote_main, version_head)
        result["backup"] = _backup(repo, name)
        _move(repo, name, merge.id, workspace)
        if carried:
            return {**result, "status": "updated", "branch": name, "head": _head(repo), **brought,
                    "accepted_proposal": proposal["number"],
                    "user_message": " ".join(notes + ["Your proposal was accepted. What you saved after sending it is "
                                                      "still in your version, now on top of the latest project.",
                                                      _what_arrived(brought)]).strip()}
        return {**result, "status": "updated", "branch": name, "head": _head(repo), **brought,
                "user_message": " ".join(notes + ["The latest changes of the project were added to your version; "
                                                  "your work is kept.", _what_arrived(brought)]).strip()}


def current_version(workspace: str, test_branch: str | None) -> str | None:
    """The current branch, or None if it is not one a version can be: HEAD is in .git, which the sandbox can write."""
    with _repo(workspace) as repo:
        name = _branch(repo)
        shared = {branch.casefold() for branch in _protected(repo) | ({test_branch} if test_branch else set())}
        return None if name is None or name.casefold() in shared else name


def server_head(workspace: str) -> str | None:
    """The commit the current version has on the server, which is what a proposal holds; None if it was never sent."""
    current = _git_session()
    with _repo(workspace) as repo:
        name, origin_url = _branch(repo), _registered_origin(repo, workspace)
    _check_host(origin_url, current)
    client, path = get_transport_and_path(origin_url, **_remote(current))
    advertised = _network(lambda: client.get_refs(path.encode()))
    found = (getattr(advertised, "refs", None) or {}).get(f"refs/heads/{name}".encode())
    return found.decode() if found else None


def behind_main(workspace: str, tip: str) -> bool:
    """Whether the main branch at `tip`, a commit already fetched, has changes the saved version does not: what
    `update` would bring. False when it cannot tell (nothing saved, an object this computer does not have)."""
    with _repo(workspace) as repo:
        head = _ref(repo, b"HEAD")
        try:
            return head is not None and not _is_ancestor(repo, tip.encode(), head)
        except KeyError:
            return False


def saved_head(workspace: str) -> str:
    """The commit of what is saved."""
    with _repo(workspace) as repo:
        commit = _ref(repo, b"HEAD")
        if commit is None:
            raise PermissionError("nothing is saved yet")
        return commit.decode()


def saved_summary(workspace: str) -> dict:
    """The version a workspace is on, and whether its folder has changes not saved."""
    with _repo(workspace) as repo:
        return {"unsaved_changes": _dirty(repo), "branch": _branch(repo)}


@_one_at_a_time
def export_saved(workspace: str, target: Path, main: str, head: str | None = None, summary: bool = True) -> dict:
    """Write the saved version's files to `target`, outside the workspace: what was saved, never what is in the
    folder. The objects are in .git, which the sandbox can write, so the version is checked first, against `main`, the
    main branch's commit, and every path again; a saved link becomes a plain file holding its target, and a submodule
    stays out."""
    with _repo(workspace) as repo:
        commit = head.encode() if head else _ref(repo, b"HEAD")
        if commit is None:
            raise PermissionError("nothing is saved yet")
        _check_changes(repo, workspace, commit, main)
        entries = list(iter_tree_contents(repo.object_store, repo[commit].tree))
        invalid = sorted(entry.path.decode("utf-8", "replace") for entry in entries
                         if not _valid(entry.path.decode("utf-8", "replace")))
        if invalid:
            raise NeedsIT("This version has a file name the connector does not accept. Your work is safe on this "
                          "computer.", "a path that leaves the workspace or is not valid on Windows",
                          {"Folder": repo.path, "Paths": ", ".join(invalid[:20])})
        target.mkdir(parents=True, exist_ok=True)
        for entry in entries:
            if entry.mode != _GITLINK:
                file = target / entry.path.decode("utf-8")
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(repo[entry.sha].data)
        if not summary:  # whether the folder has changes not saved takes as long as the rest: asked apart
            return {"head": commit.decode()}
        return {"head": commit.decode(), "unsaved_changes": _dirty(repo), "branch": _branch(repo)}


_audits: dict[str, tuple[bytes, float, dict]] = {}  # workspace: its tree, when, and the `allowed` answer


def newer_on_main(workspace: str, main: str | None, head: str | None = None, files: list[str] = ()) -> bool:
    """Whether the main branch at `main`, a commit already fetched, changed any of `files` since the version, or
    `head`, parted from it: what was accepted since may already solve what the audit refused in them. Any other
    change on the main branch says nothing about it."""
    if not main or not files:
        return False
    with _repo(workspace) as repo:
        commit = head.encode() if head else _ref(repo, b"HEAD")
        try:
            if commit is None or _is_ancestor(repo, main.encode(), commit):
                return False
            bases = _merge_bases(repo, main.encode(), commit)
            if not bases:
                return False

            def blob(commit_id: bytes, path: str) -> bytes | None:
                try:
                    return repo[repo[commit_id].tree].lookup_path(repo.object_store.__getitem__, path.encode())[1]
                except (KeyError, NotTreeError):
                    return None

            return any(blob(base, path) != blob(main.encode(), path) for base in bases for path in files)
        except KeyError:  # an object this computer does not have: nothing to say
            return False


def audit_saved(workspace: str, main: str, head: str | None = None, copy: Path | None = None, kept=None) -> dict:
    """The dependency audit of what is saved, with the commit it answers for in `head`, once that passes the checks
    against `main`, the main branch's commit. An `allowed` answer is kept for that tree for a while, so a send and the
    proposal after it wait once; any other answer is asked again, since a registry that did not answer may come back.
    `copy` is that commit's files, already exported. `kept`, for a preview only, is a pair of calls: one that answers
    an `allowed` it kept, or None, and one that keeps a new one; the checks against `main` run whatever it answers."""
    with _repo(workspace) as repo:
        commit = head.encode() if head else _ref(repo, b"HEAD")
        if commit is None:
            raise PermissionError("nothing is saved yet")
        tree = repo[commit].tree
        _check_changes(repo, workspace, commit, main)
    remembered = _audits.get(key(workspace))
    if remembered and remembered[0] == tree and time.time() - remembered[1] < _AUDIT_KEPT_SECONDS:
        return {**remembered[2], "head": commit.decode()}
    found = kept[0]() if kept else None
    if found:
        return {**found, "head": commit.decode()}
    if copy is not None:
        result = deps.audit(copy)
    else:
        with tempfile.TemporaryDirectory(prefix="eunomai-audit-", ignore_cleanup_errors=True) as folder:
            export_saved(workspace, Path(folder), main, commit.decode())
            result = deps.audit(Path(folder))
    if result["verdict"] == "allowed":
        _audits[key(workspace)] = (tree, time.time(), result)
        if kept:
            kept[1](result)
    return {**result, "head": commit.decode()}


_KNOWLEDGE_BYTES = 256 * 1024
_KNOWLEDGE_FILES = 2000
_KNOWLEDGE_TOTAL = 4 * 1024 * 1024
"""What the knowledge check reads at most: a page longer than this is not one a person wrote, and the whole stays small
enough to answer within a tool call."""


@_one_at_a_time
def knowledge_files(workspace: str, head: str) -> tuple[dict[str, str], int]:
    """The application's pages and requirements as `head`, a commit already checked and audited, holds them, never the
    folder; and how many were left unread by the limits, which the report says."""
    found: dict[str, str] = {}
    unread = total = 0
    with _repo(workspace) as repo:
        for entry in iter_tree_contents(repo.object_store, repo[head.encode()].tree):
            path = entry.path.decode("utf-8", "replace")
            if entry.mode == _GITLINK or not knowledge.is_read(path):
                continue
            size = len(repo[entry.sha].data)
            if size > _KNOWLEDGE_BYTES or len(found) >= _KNOWLEDGE_FILES or total + size > _KNOWLEDGE_TOTAL:
                unread += 1
                continue
            total += size
            found[path] = repo[entry.sha].data.decode("utf-8", "replace")
    return found, unread


def folder(workspace: str) -> Path:
    """A registered workspace's folder."""
    with _repo(workspace) as repo:
        return Path(repo.path)


def origin(workspace: str) -> str | None:
    """The repository a workspace was cloned from."""
    with _repo(workspace) as repo:
        return _origin(repo)


@_one_at_a_time
def project_files(workspace: str) -> dict:
    """What IT keeps for the project, as the main branch on the server has it now, in one fetch: its context
    (`context`: AGENTS.md, else CLAUDE.md, at the repository's root) and its declaration (`declaration`:
    .eunomai/project.toml). Never a copy edited in the folder or a reference rewritten in .git. Each is None when
    the project has none; `read` says whether the main branch could be read at all."""
    found = {"context": None, "declaration": None, "read": False, "tip": None}
    current = _git_session()
    with _repo(workspace) as repo:
        main = _main_branch(repo)
        if not main:
            return found
        origin = _registered_origin(repo, workspace)
        _check_host(origin, current)
        client, path = get_transport_and_path(origin, **_remote(current))
        fetched = _network(lambda: client.fetch(path.encode(), repo))  # the server says which commit is main
        tip = fetched.refs.get(f"refs/heads/{main}".encode())
        if not tip:
            return found
        tree = repo[repo[tip].tree]
        found["read"], found["tip"] = True, tip.decode()

        def text_of(name: str) -> str | None:
            # missing, a file where a folder should be, a submodule, or an object the server did not send
            try:
                _, sha = tree.lookup_path(repo.object_store.__getitem__, name.encode())
                item = repo[sha]
            except (KeyError, NotTreeError, SubmoduleEncountered):
                return None
            return item.data.decode("utf-8", errors="replace") if isinstance(item, Blob) else None

        source = f"the {main} branch on the server"
        for name in ("AGENTS.md", "CLAUDE.md"):
            text = text_of(name)
            if text is not None:
                found["context"] = {"file": name, "from": source, "text": text[:_CONTEXT_LIMIT],
                                    "truncated": len(text) > _CONTEXT_LIMIT}
                break
        text = text_of(DECLARATION)
        if text is not None:
            found["declaration"] = {"file": DECLARATION, "from": source, "text": text}
        return found


def project_context(workspace: str) -> dict | None:
    """The project's context as the main branch on the server has it now; None when the project has none."""
    return project_files(workspace)["context"]


def proposal_state(workspace: str) -> dict | None:
    """The pull request of the current version, if the hosting can tell: number, state, merged and, while it is
    open, what reviewers asked (`review`). Best effort."""
    try:
        current = _git_session()
        with _repo(workspace) as repo:
            name, origin_url = _branch(repo), _origin(repo)
            if name is None or name in _protected(repo) or origin_url is None:
                return None
            head = _head(repo)
        proposal = _proposal_for(origin_url, current, name)
    except Exception:
        return None
    if proposal and proposal["merged"] and not (proposal.get("head") or "").startswith(head or "-"):
        return None  # an accepted proposal of what the version was before: what it has now is not proposed yet
    if proposal and proposal["state"] == "open" and proposal["number"]:
        try:
            proposal["review"] = _hosting(origin_url, current).review(proposal["number"], proposal["author"],
                                                                      proposal["head"])
        except Exception:
            proposal["review"] = None
    return proposal

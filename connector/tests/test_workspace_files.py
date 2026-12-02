"""The connector's workspace file tools: the only way a task in the cloud changes a workspace on the person's computer,
so they hold what the guard holds, on the computer, without a hook."""

import json
import os
import sys
import uuid
from pathlib import Path

import pytest

from eunomai_business import gitops, server
from eunomai_business.support import NeedsIT
from eunomai_business import workspace_io as files


@pytest.fixture(autouse=True)
def rules_of_the_organization(tmp_path, monkeypatch) -> Path:
    """The policy.json every build ships, here without rules: the tools refuse every change without it."""
    policy = tmp_path / "policy.json"
    policy.write_text('{"deny": []}', encoding="utf-8")
    monkeypatch.setenv("EUNOMAI_POLICY", str(policy))
    return policy


@pytest.fixture
def ws(workspaces) -> Path:
    """A workspace the connector registered, without a git server: what the tools check is the register."""
    folder = workspaces / "ventas"
    (folder / ".git").mkdir(parents=True)
    (folder / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    gitops._remember(folder, origin="https://git.example.test/me/ventas.git", main_branch="main")
    return folder


def link(target: Path, place: Path) -> None:
    """A link to a folder: a symbolic link, or on Windows without the right to make one, a junction."""
    try:
        place.symlink_to(target, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            raise
        import _winapi
        _winapi.CreateJunction(str(target), str(place))


def test_files_are_written_listed_read_and_saved_as_text(ws):
    answer = files.write("ventas", [{"path": "app/main.py", "content": "print('hola')\n"},
                                    {"path": "templates\\index.html", "content": "<p>ñ</p>\n"}])
    assert answer["written"] == [{"path": "app/main.py", "status": "created", "bytes": 14},
                                 {"path": "templates/index.html", "status": "created", "bytes": 10}]
    assert (ws / "app" / "main.py").read_bytes() == b"print('hola')\n"
    again = files.write("ventas", [{"path": "app/main.py", "content": "print('hola')\n"}])
    assert again["written"][0]["status"] == "unchanged"
    listed = files.files("ventas")
    assert [item["path"] for item in listed["files"]] == ["app/main.py", "templates/index.html"]
    read = files.read("ventas", ["app/main.py", "nada.txt"])["files"]
    assert read == [{"path": "app/main.py", "content": "print('hola')\n", "line_endings": "lf"},
                    {"path": "nada.txt", "missing": True}]
    assert not [path for path in ws.rglob("*connector-tmp")]


def test_the_server_offers_them_and_turns_a_refusal_into_an_error_for_claude(ws):
    assert server.workspace_write("ventas", [{"path": "a.py", "content": "x = 1\n"}])["written"][0]["status"] == "created"
    assert server.workspace_edit("ventas", "a.py", "x = 1", "x = 2")["replaced"] == 1
    assert server.workspace_move("ventas", "a.py", "b.py")["moved"] == {"from": "a.py", "to": "b.py"}
    assert server.workspace_read("ventas", ["b.py"])["files"][0]["content"] == "x = 2\n"
    assert server.workspace_files("ventas")["files"] == [{"path": "b.py", "bytes": 6}]
    assert server.workspace_delete("ventas", ["b.py"])["deleted"] == ["b.py"]
    refused = server.workspace_write("ventas", [{"path": "AGENTS.md", "content": "x"}])
    assert set(refused) == {"error"} and "kept by IT" in refused["error"]


@pytest.mark.parametrize("path", [
    "../fuera.txt", "app/../../fuera.txt", "/etc/passwd", "\\Windows\\win.ini", "C:/Users/p/fuera.txt",
    "C:fuera.txt", "c:\\fuera.txt", "\\\\server\\share\\x.txt", "//server/share/x.txt", "~/x.txt", "", "   ",
    "a\nb.txt", "a\x00b", "con.txt", "app/NUL", "a.txt:secreto", "a.txt.", "a.txt ", "x" * 401, 5, None, ".",
])
def test_a_path_that_is_not_plainly_inside_the_workspace_is_refused(ws, path):
    with pytest.raises((ValueError, PermissionError)):
        files.write("ventas", [{"path": path, "content": "x"}])
    with pytest.raises((ValueError, PermissionError)):
        files.read("ventas", [path])
    assert sorted(p.name for p in ws.iterdir()) == [".git"]


@pytest.mark.parametrize("path, why", [
    ("AGENTS.md", "kept by IT"), ("docs/CLAUDE.md", "kept by IT"), ("Agents.MD", "kept by IT"),
    (".git/config", "only IT"), (".GIT/hooks/post-commit", "only IT"), (".github/workflows/ci.yml", "only IT"),
    (".GitHub/workflows/ci.yml", "only IT"), (".claude/settings.json", "only IT"), (".mcp.json", "only IT"),
    (".eunomai/project.toml", "only IT"), (".gitlab-ci.yml", "only IT"), ("AGENTS~1.MD", "only IT"),
    ("GIT~1/config", "only IT"), ("run.bat", "double click"), ("tools/setup.PS1", "double click"),
    ("app.exe", "double click"), ("acceso.lnk", "double click"),
])
def test_what_the_guard_protects_is_refused_here_too(ws, path, why):
    for call in (lambda: files.write("ventas", [{"path": path, "content": "x"}]),
                 lambda: files.edit("ventas", path, "a", "b"),
                 lambda: files.move("ventas", "nuevo.txt", path)):
        (ws / "nuevo.txt").write_text("x", encoding="utf-8")
        with pytest.raises(PermissionError) as refused:
            call()
        assert why in str(refused.value)
    assert not (ws / path).exists() or path.lower().startswith((".git", "git~1"))  # GIT~1 is .git


def test_the_projects_context_is_neither_removed_nor_moved_away_but_an_executable_can_be_cleaned_up(ws):
    (ws / "AGENTS.md").write_text("# IT\n", encoding="utf-8")
    (ws / "run.bat").write_text("echo x\n", encoding="utf-8")
    for call in (lambda: files.delete("ventas", ["AGENTS.md"]), lambda: files.move("ventas", "AGENTS.md", "x.md")):
        with pytest.raises(PermissionError):
            call()
    assert files.delete("ventas", ["run.bat"])["deleted"] == ["run.bat"]
    assert (ws / "AGENTS.md").read_text(encoding="utf-8") == "# IT\n"
    assert files.read("ventas", ["AGENTS.md"])["files"][0]["content"] == "# IT\n"  # reading it is fine


def test_the_organizations_edit_rules_are_refused_here_too(ws, tmp_path, monkeypatch):
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps({"deny": [{"rule": "Edit(/data/raw/**)", "reason": "raw data is imported"},
                                           {"rule": "Bash(npm *)", "reason": "no Node"}]}), encoding="utf-8")
    monkeypatch.setenv("EUNOMAI_POLICY", str(policy))
    with pytest.raises(PermissionError, match="raw data is imported"):
        files.write("ventas", [{"path": "data/raw/a.csv", "content": "a,b\n"}])
    assert files.write("ventas", [{"path": "data/clean/a.csv", "content": "a,b\n"}])["written"]
    with pytest.raises(PermissionError, match="raw data is imported"):
        files.move("ventas", "data/clean/a.csv", "data/raw/a.csv")



@pytest.mark.parametrize("problem", ["not json", "missing", "unexpanded", "unset"])
def test_without_the_organizations_rules_nothing_is_changed(ws, tmp_path, monkeypatch, problem):
    """Review finding: rules that were missing, unreadable or not found (an unexpanded ${CLAUDE_PLUGIN_ROOT} with the
    connector run from connector_path) let every change through. Now they stop it, for IT."""
    policy = tmp_path / "policy.json"
    if problem == "not json":
        policy.write_text("not json", encoding="utf-8")
    elif problem == "missing":
        monkeypatch.setenv("EUNOMAI_POLICY", str(tmp_path / "gone.json"))
    elif problem == "unexpanded":
        monkeypatch.setenv("EUNOMAI_POLICY", "${CLAUDE_PLUGIN_ROOT}/policy.json")  # beside this source: not there
    else:
        monkeypatch.delenv("EUNOMAI_POLICY")
    for call in (lambda: files.write("ventas", [{"path": "b.txt", "content": "x"}]),
                 lambda: files.delete("ventas", ["a.txt"]), lambda: files.move("ventas", "a.txt", "c.txt")):
        (ws / "a.txt").write_text("a", encoding="utf-8")
        with pytest.raises(NeedsIT):
            call()
    answer = server.workspace_write("ventas", [{"path": "b.txt", "content": "x"}])
    assert answer["status"] == "needs_it" and "rules could not be read" in answer["user_message"]
    assert not (ws / "b.txt").exists() and files.read("ventas", ["a.txt"])["files"][0]["content"] == "a"


def test_a_link_or_junction_is_never_followed(ws, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("s", encoding="utf-8")
    link(outside, ws / "out")
    link(ws / ".git", ws / "docs")  # inside, to where only the connector writes
    for path in ("out/secret.txt", "out/new.txt", "docs/config", "OUT/new.txt"):
        with pytest.raises(PermissionError, match="link"):
            files.write("ventas", [{"path": path, "content": "x"}])
        with pytest.raises(PermissionError, match="link"):
            files.read("ventas", [path])
    with pytest.raises(PermissionError, match="link"):
        files.delete("ventas", ["out/secret.txt"])
    with pytest.raises(PermissionError, match="link"):
        files.files("ventas", "out")
    assert files.files("ventas")["links"] == ["docs", "out"]
    assert sorted(p.name for p in outside.iterdir()) == ["secret.txt"]
    assert (outside / "secret.txt").read_text(encoding="utf-8") == "s"


def test_a_workspace_replaced_by_a_link_is_no_longer_the_registered_one(workspaces, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    (elsewhere / ".git").mkdir(parents=True)
    gitops._remember(workspaces / "real", origin="https://git.example.test/me/real.git")
    workspaces.mkdir(exist_ok=True)
    link(elsewhere, workspaces / "real")
    with pytest.raises(FileNotFoundError):
        files.write("real", [{"path": "a.txt", "content": "x"}])


def test_a_file_with_a_second_name_elsewhere_is_not_changed(ws, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("keep", encoding="utf-8")
    try:
        os.link(outside, ws / "hard.txt")
    except OSError:
        pytest.skip("hard links are not available here")
    for call in (lambda: files.write("ventas", [{"path": "hard.txt", "content": "x"}]),
                 lambda: files.edit("ventas", "hard.txt", "keep", "x")):
        with pytest.raises(PermissionError, match="hard link"):
            call()
    assert outside.read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("workspace", ["otra", "nadie", "../ventas", "ventas/app", "con", ""])
def test_only_a_workspace_the_connector_registered(ws, workspace):
    (ws.parent / "otra" / ".git").mkdir(parents=True)  # a folder with a repository nobody cloned
    with pytest.raises((FileNotFoundError, ValueError)):
        files.write(workspace, [{"path": "a.txt", "content": "x"}])
    with pytest.raises((FileNotFoundError, ValueError)):
        files.files(workspace)
    assert not (ws.parent / "otra" / "a.txt").exists()


def test_limits_are_checked_before_anything_is_written(ws, monkeypatch):
    with pytest.raises(ValueError, match="at most"):
        files.write("ventas", [{"path": "a.txt", "content": "x"}, {"path": "b.txt", "content": "x" * (files.FILE_BYTES + 1)}])
    many = [{"path": f"f{n}.txt", "content": "x" * (files.FILE_BYTES - 1)} for n in range(5)]
    with pytest.raises(ValueError, match="in one call"):
        files.write("ventas", many)
    with pytest.raises(ValueError, match="at most 50"):
        files.write("ventas", [{"path": f"f{n}.txt", "content": ""} for n in range(51)])
    with pytest.raises(ValueError, match="twice"):
        files.write("ventas", [{"path": "a.txt", "content": "x"}, {"path": "A.txt", "content": "y"}])
    for wrong in ([], "a.txt", [{"path": "a.txt"}], [{"path": "a.txt", "content": 5}],
                  [{"path": "a.txt", "content": "x", "mode": "755"}], [{"path": "a.txt", "content": "a\x00b"}],
                  [{"path": "a.txt", "content": "\ud800"}]):
        with pytest.raises(ValueError):
            files.write("ventas", wrong)
    assert sorted(p.name for p in ws.iterdir()) == [".git"]


def test_an_edit_replaces_text_that_appears_once_or_everywhere_when_asked(ws):
    files.write("ventas", [{"path": "a.py", "content": "x = 1\ny = 1\n"}])
    with pytest.raises(ValueError, match="2 times"):
        files.edit("ventas", "a.py", "= 1", "= 2")
    with pytest.raises(ValueError, match="is not in"):
        files.edit("ventas", "a.py", "z = 1", "z = 2")
    for old, new in (("", "x"), ("x", "x")):
        with pytest.raises(ValueError):
            files.edit("ventas", "a.py", old, new)
    with pytest.raises(FileNotFoundError):
        files.edit("ventas", "b.py", "a", "b")
    assert files.edit("ventas", "a.py", "x = 1", "x = 3")["replaced"] == 1
    assert files.edit("ventas", "a.py", "= 1", "= 2", True)["replaced"] == 1
    assert (ws / "a.py").read_text(encoding="utf-8") == "x = 3\ny = 2\n"


def test_a_file_keeps_its_line_endings_and_byte_order_mark(ws):
    (ws / "win.txt").write_bytes(b"\xef\xbb\xbfuno\r\ndos\r\n")
    (ws / "mixed.txt").write_bytes(b"uno\r\ndos\n")
    read = {item["path"]: item for item in files.read("ventas", ["win.txt", "mixed.txt"])["files"]}
    assert read["win.txt"] == {"path": "win.txt", "content": "uno\ndos\n", "line_endings": "crlf",
                               "byte_order_mark": True}
    assert read["mixed.txt"]["content"] == "uno\r\ndos\n" and read["mixed.txt"]["line_endings"] == "mixed"
    files.edit("ventas", "win.txt", "uno\ndos", "uno\ntres\ncuatro")
    assert (ws / "win.txt").read_bytes() == b"\xef\xbb\xbfuno\r\ntres\r\ncuatro\r\n"
    files.write("ventas", [{"path": "win.txt", "content": "cinco\nseis\n"}])
    assert (ws / "win.txt").read_bytes() == b"\xef\xbb\xbfcinco\r\nseis\r\n"
    (ws / "unix.txt").write_bytes(b"a\nb\n")
    files.write("ventas", [{"path": "unix.txt", "content": "c\r\nd\r\n"}])
    assert (ws / "unix.txt").read_bytes() == b"c\nd\n"


def test_only_text_is_read_or_changed(ws):
    (ws / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\xff")
    (ws / "big.csv").write_bytes(b"a,b\n" * (files.READ_BYTES // 4 + 1))
    read = {item["path"]: item for item in files.read("ventas", ["logo.png", "big.csv"])["files"]}
    assert "not UTF-8 text" in read["logo.png"]["not_read"] and "content" not in read["logo.png"]
    assert read["big.csv"]["from_line"] == 1 and read["big.csv"]["next_line"] > 1  # a large file is read in parts
    with pytest.raises(ValueError, match="text"):
        files.write("ventas", [{"path": "logo.png", "content": "x"}])
    assert (ws / "logo.png").read_bytes().startswith(b"\x89PNG")
    assert files.move("ventas", "logo.png", "static/logo.png")["moved"]["to"] == "static/logo.png"


def test_a_call_reads_up_to_its_limit_and_names_the_rest(ws):
    size = files.READ_BYTES - 10
    for n in range(3):
        (ws / f"f{n}.txt").write_text("x" * size, encoding="utf-8")
    read = files.read("ventas", ["f0.txt", "f1.txt", "f2.txt"])["files"]
    assert ["content" in item for item in read] == [True, True, False] and "another" in read[2]["not_read"]


def test_a_move_never_replaces_a_file(ws):
    files.write("ventas", [{"path": "a.txt", "content": "a"}, {"path": "b.txt", "content": "b"}])
    with pytest.raises(FileExistsError):
        files.move("ventas", "a.txt", "b.txt")
    with pytest.raises(FileNotFoundError):
        files.move("ventas", "nada.txt", "c.txt")
    files.move("ventas", "a.txt", "sub/A.txt")
    assert (ws / "sub" / "A.txt").read_text(encoding="utf-8") == "a" and (ws / "b.txt").read_text() == "b"


def test_a_listing_skips_the_repository_dependencies_and_caches(ws):
    for path in ("app/main.py", "node_modules/x/index.js", ".venv/lib/x.py", "app/__pycache__/m.pyc", "dist/a.js"):
        (ws / path).parent.mkdir(parents=True, exist_ok=True)
        (ws / path).write_text("x", encoding="utf-8")
    listed = files.files("ventas")
    assert [item["path"] for item in listed["files"]] == ["app/main.py"]
    assert listed["skipped"] == [".git", ".venv", "app/__pycache__", "dist", "node_modules"]
    assert [item["path"] for item in files.files("ventas", "dist")["files"]] == ["dist/a.js"]
    for folder in (".git", ".GIT", "../", "/tmp"):
        with pytest.raises((PermissionError, ValueError)):
            files.files("ventas", folder)
    with pytest.raises(FileNotFoundError):
        files.files("ventas", "nada")


def test_what_the_tools_wrote_is_saved_as_a_version(signed_in, workspaces):
    """End to end: a clone, files written by the tools, a save point, as a task in the cloud would do it."""
    name = f"files-{uuid.uuid4().hex[:8]}"
    signed_in.initialize(name)
    signed_in.server_commit(name, "main", {"AGENTS.md": b"# Project\n", "app.py": b"print(1)\r\n"})
    gitops.clone(f"{signed_in.url}/me/{name}.git")
    gitops.branch(name, "draft/files--tester")
    files.edit(name, "app.py", "print(1)", "print(2)")
    files.write(name, [{"path": "templates/index.html", "content": "<p>hola</p>\n"}])
    saved = gitops.save(name, "Files through the connector")
    assert saved["saved"] and sorted(saved["files"]) == ["app.py", "templates/index.html"]
    assert (gitops.folder(name) / "app.py").read_bytes() == b"print(2)\r\n"


@pytest.mark.parametrize("operation", ["write", "edit", "delete", "move"])
def test_a_link_put_in_the_way_after_the_checks_stops_the_change(ws, tmp_path, monkeypatch, operation):
    """Review finding: between the check of the way and the change, a folder replaced by a link or junction sent the
    write outside the workspace. The way is checked again right before acting."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "a.txt").write_text("inside", encoding="utf-8")  # the same text: an edit there would succeed
    (ws / "app").mkdir()
    (ws / "app" / "a.txt").write_text("inside", encoding="utf-8")
    checked = files._check_change

    def then_swapped(top, relative, target, removing=False):
        checked(top, relative, target, removing)
        if (ws / "app").is_dir() and not files._is_link(ws / "app"):
            for item in (ws / "app").iterdir():
                item.unlink()
            (ws / "app").rmdir()
            link(outside, ws / "app")

    monkeypatch.setattr(files, "_check_change", then_swapped)
    call = {"write": lambda: files.write("ventas", [{"path": "app/a.txt", "content": "x"}]),
            "edit": lambda: files.edit("ventas", "app/a.txt", "inside", "x"),
            "delete": lambda: files.delete("ventas", ["app/a.txt"]),
            "move": lambda: files.move("ventas", "app/a.txt", "b.txt")}[operation]
    with pytest.raises((PermissionError, FileNotFoundError, ValueError)):
        call()
    assert sorted(p.name for p in outside.iterdir()) == ["a.txt"]
    assert (outside / "a.txt").read_text(encoding="utf-8") == "inside"


@pytest.mark.parametrize("path", ["COM\u00b9.txt", "lpt\u00b3", "CONIN$", "conout$.log", "aux .txt", "nul .md",
                                  ".vscode/tasks.json", ".husky/pre-commit", ".gitmodules", ".npmrc", "a.rdp", "q.iqy",
                                  "s.sct", "w.wsc", "x.website", "app.pyw"])
def test_names_windows_reads_otherwise_and_files_that_run_on_their_own_are_refused(ws, path):
    with pytest.raises((ValueError, PermissionError)):
        files.write("ventas", [{"path": path, "content": "x"}])
    assert files.write("ventas", [{"path": "package.json", "content": "{}"}])["written"]  # an application needs it


# --- reading in parts and searching -----------------------------------------------------------------------------------

def read_all(path: str) -> str:
    """A file read in parts, as Claude would: from line 1, then from each answer's next_line."""
    parts, line = [], 1
    while True:
        answer = files.read("ventas", [path], from_line=line)["files"][0]
        assert len(answer["content"].encode("utf-8")) <= files.READ_BYTES
        parts.append(answer["content"])
        if "next_line" not in answer:
            return "".join(parts)
        line = answer["next_line"]


def test_a_file_larger_than_an_answer_is_read_whole_in_parts(ws):
    """The base's own icon and component indexes are hundreds of KB: Claude must be able to read all of them."""
    text = "".join(f"línea {n}: {'x' * (n % 90)}\n" for n in range(1, 8001))
    (ws / "tools").mkdir()
    (ws / "tools" / "index.json").write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert len(text.encode("utf-8")) > 3 * files.READ_BYTES
    first = files.read("ventas", ["tools/index.json"])["files"][0]
    assert first["total_lines"] == 8000 and first["line_endings"] == "crlf" and first["to_line"] < 8000
    assert read_all("tools/index.json") == text  # every line once, in order, as Claude writes text


def test_a_range_of_lines_is_read(ws):
    (ws / "a.txt").write_text("".join(f"{n}\n" for n in range(1, 101)), encoding="utf-8")
    answer = files.read("ventas", ["a.txt"], from_line=10, lines=5)["files"][0]
    assert answer["content"] == "10\n11\n12\n13\n14\n"
    assert (answer["from_line"], answer["to_line"], answer["next_line"], answer["total_lines"]) == (10, 14, 15, 100)
    last = files.read("ventas", ["a.txt"], from_line=99, lines=50)["files"][0]
    assert last["content"] == "99\n100\n" and "next_line" not in last
    whole = files.read("ventas", ["a.txt"])["files"][0]
    assert "from_line" not in whole and "next_line" not in whole and "total_lines" not in whole
    for wrong in ({"from_line": 0}, {"lines": -1}, {"from_line": True}, {"from_line": "2"}):
        with pytest.raises(ValueError):
            files.read("ventas", ["a.txt"], **wrong)


def test_a_line_larger_than_an_answer_gives_its_start_and_says_so(ws):
    (ws / "app.min.js").write_text("é" * files.READ_BYTES + "\nfin\n", encoding="utf-8")
    answer = files.read("ventas", ["app.min.js"])["files"][0]
    assert answer["line_cut"] and answer["next_line"] == 2 and len(answer["content"].encode()) <= files.READ_BYTES
    assert files.read("ventas", ["app.min.js"], from_line=2)["files"][0]["content"] == "fin\n"


def test_a_file_too_large_to_read_even_in_parts_is_named(ws, monkeypatch):
    monkeypatch.setattr(files, "FILE_READ_LIMIT", 10)
    (ws / "huge.log").write_text("x" * 11, encoding="utf-8")
    assert "larger than" in files.read("ventas", ["huge.log"])["files"][0]["not_read"]


def test_search_finds_lines_by_file_and_number(ws):
    (ws / "app").mkdir()
    (ws / "app" / "main.py").write_text("import os\nTITLE = 'Ventas'\n", encoding="utf-8")
    (ws / "app" / "list.html").write_text("<h1>{{ title }}</h1>\n<p>ventas del mes</p>\n", encoding="utf-8")
    (ws / "logo.png").write_bytes(b"\x89PNG\x00ventas")
    found = files.search("ventas", "ventas")
    assert [(r["path"], r["line"]) for r in found["results"]] == [("app/list.html", 2), ("app/main.py", 2)]
    assert found["files_not_searched"] == 1 and not found["more"]
    assert [r["path"] for r in files.search("ventas", "Ventas", case_sensitive=True)["results"]] == ["app/main.py"]
    assert files.search("ventas", "{{ title }}")["results"][0] == {
        "path": "app/list.html", "line": 1, "column": 5, "text": "<h1>{{ title }}</h1>"}
    assert [r["path"] for r in files.search("ventas", "ventas", folder="app")["results"]] == [
        "app/list.html", "app/main.py"]


def test_search_never_looks_in_git_dependencies_or_through_links(ws, tmp_path):
    (ws / ".git" / "HEAD").write_text("aguja\n", encoding="utf-8")
    (ws / "node_modules" / "x").mkdir(parents=True)
    (ws / "node_modules" / "x" / "i.js").write_text("aguja\n", encoding="utf-8")
    outside = tmp_path / "fuera"
    outside.mkdir()
    (outside / "secreto.txt").write_text("aguja\n", encoding="utf-8")
    link(outside, ws / "atajo")
    (ws / "ok.txt").write_text("una aguja\n", encoding="utf-8")
    assert [r["path"] for r in files.search("ventas", "aguja")["results"]] == ["ok.txt"]
    for folder in (".git", "../fuera", "atajo"):
        with pytest.raises((PermissionError, ValueError)):
            files.search("ventas", "aguja", folder=folder)


def test_search_stops_at_its_limit_and_refuses_what_is_not_a_search(ws):
    (ws / "many.txt").write_text("x\n" * (files.SEARCH_RESULTS + 5), encoding="utf-8")
    found = files.search("ventas", "x")
    assert len(found["results"]) == files.SEARCH_RESULTS and found["more"]
    for wrong in ("", "a\nb", "x" * (files.SEARCH_PATTERN + 1)):
        with pytest.raises(ValueError):
            files.search("ventas", wrong)
    assert files.search("ventas", "(")["results"] == []  # a literal, never a pattern
    with pytest.raises(TypeError):
        files.search("ventas", "x", regex=True)
    with pytest.raises(FileNotFoundError):
        files.search("otro", "x")


def test_a_search_is_literal_and_never_a_regular_expression(ws):
    """Review finding: with regex=True, `(a+)+$` on 27 characters took 16 seconds, and the connector, which answers
    one call at a time, stood still meanwhile. The search is literal: such a text is only text."""
    import time
    (ws / "a.txt").write_text("a" * 30 + "!\n(a+)+$ literal\n", encoding="utf-8")
    began = time.monotonic()
    found = files.search("ventas", "(a+)+$")
    assert time.monotonic() - began < 2
    assert [(r["line"], r["column"]) for r in found["results"]] == [(2, 1)]
    assert server.workspace_search("ventas", "(a+)+$")["results"][0]["line"] == 2
    import inspect
    assert "regex" not in inspect.signature(server.workspace_search).parameters


@pytest.mark.parametrize("limit, value, why", [("SEARCH_FILES", 3, "3 files"), ("SEARCH_BYTES", 10, "MB read"),
                                               ("SEARCH_SECONDS", -1.0, "seconds")])
def test_a_search_stops_within_its_budget_and_says_why(ws, monkeypatch, limit, value, why):
    for n in range(6):
        (ws / f"f{n}.txt").write_text("aguja\n" * 3, encoding="utf-8")
    monkeypatch.setattr(files, limit, value)
    found = files.search("ventas", "aguja")
    assert found["more"] and why in found["stopped"] and len(found["results"]) < 18


def test_a_search_shows_where_in_the_line_it_found_the_text(ws):
    """Review finding: a result showed the start of the line, not where the text was."""
    (ws / "icons.json").write_text("{" + '"x": 1, ' * 5000 + '"aguja": 2}\n', encoding="utf-8")
    result = files.search("ventas", "aguja")["results"][0]
    assert result["column"] == 1 + len("{" + '"x": 1, ' * 5000) + 1
    assert "aguja" in result["text"] and len(result["text"]) <= files.SEARCH_LINE


@pytest.mark.parametrize("separator", ["\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029", "\r"])
def test_lines_are_counted_at_newlines_only_as_editors_and_git_do(ws, separator):
    """Review finding: Python's splitlines also split at form feeds, Unicode separators and a lone carriage return,
    so line numbers did not match editors, git or tracebacks."""
    (ws / "a.py").write_text(f"uno{separator}dos\ntres\naguja\n", encoding="utf-8", newline="")
    assert files.search("ventas", "aguja")["results"][0]["line"] == 3
    part = files.read("ventas", ["a.py"], from_line=3)["files"][0]
    assert part["content"] == "aguja\n" and part["total_lines"] == 3


def test_a_large_file_is_read_a_line_at_a_time(ws):
    """Review finding: a 20 MB file of short lines took 680 MB to read two of its lines."""
    import tracemalloc
    (ws / "big.txt").write_bytes(b"x\n" * (5 * 1024 * 1024))
    tracemalloc.start()
    part = files.read("ventas", ["big.txt"], from_line=10, lines=2)["files"][0]
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert part["content"] == "x\nx\n" and part["next_line"] == 12 and part["total_lines"] == 5 * 1024 * 1024
    assert peak < 8 * 1024 * 1024, peak


def test_a_path_once_per_call_and_nothing_read_once_the_call_is_spent(ws, monkeypatch):
    """Review finding: 50 copies of a path were each read whole, and files past the call's budget were still read."""
    (ws / "a.txt").write_text("a\n", encoding="utf-8")
    with pytest.raises(ValueError, match="once"):
        files.read("ventas", ["a.txt", "A.txt"])
    for n in range(3):
        (ws / f"f{n}.txt").write_text("x" * 100 + "\n", encoding="utf-8")
    monkeypatch.setattr(files, "READ_CALL_BYTES", 150)
    opened = []
    real_open = open

    def counting(path, *args, **kwargs):
        opened.append(Path(path).name)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", counting)
    answers = files.read("ventas", ["f0.txt", "f1.txt", "f2.txt"])["files"]
    assert "content" in answers[0] and all("over this call's limit" in a["not_read"] for a in answers[1:])
    assert "f2.txt" not in opened


@pytest.mark.parametrize("from_line", [4, 10**12])
def test_a_line_past_the_end_says_so(ws, from_line):
    (ws / "a.txt").write_text("uno\ndos\ntres\n", encoding="utf-8")
    part = files.read("ventas", ["a.txt"], from_line=from_line)["files"][0]
    assert part["content"] == "" and part["past_end"] and part["total_lines"] == 3 and "next_line" not in part
    assert "to_line" not in part


@pytest.mark.parametrize("name", [".env", ".ENV", "app/.env.local", ".env.production", "config/.env.staging"])
def test_secrets_are_never_read_or_searched(ws, name):
    """Review finding: .env files were read and searched, so in a task in the cloud their values left the computer."""
    (ws / name).parent.mkdir(parents=True, exist_ok=True)
    (ws / name).write_text("TOKEN=aguja-secreta\n", encoding="utf-8")
    (ws / ".env.example").write_text("TOKEN=aguja-de-ejemplo\n", encoding="utf-8")
    with pytest.raises(PermissionError, match="secrets"):
        files.read("ventas", [name])
    found = files.search("ventas", "aguja")
    assert [r["path"] for r in found["results"]] == [".env.example"] and found["secret_files_not_searched"] == 1
    assert files.read("ventas", [".env.example"])["files"][0]["content"] == "TOKEN=aguja-de-ejemplo\n"


def test_a_file_with_a_second_name_elsewhere_is_not_read(ws, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("aguja fuera\n", encoding="utf-8")
    try:
        os.link(outside, ws / "hard.txt")
    except OSError:
        pytest.skip("hard links are not available here")
    with pytest.raises(PermissionError, match="hard link"):
        files.read("ventas", ["hard.txt"])
    assert files.search("ventas", "aguja")["results"] == []

"""The project's hook: denies its protected paths in its own workspaces, and nothing else."""

import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from eunomai_project import guard, rules


@pytest.fixture(autouse=True)
def on_the_users_computer(monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_REMOTE", raising=False)
    monkeypatch.delenv("CLAUDE_CODE_REMOTE_SESSION_ID", raising=False)


def test_the_template_carries_the_connectors_rules_unchanged():
    connector = Path(__file__).parents[4] / "connector" / "src" / "eunomai_business" / "rules.py"
    if not connector.exists():
        pytest.skip("copied into a project: eunomai-business's repository is not next to it")
    assert Path(rules.__file__).read_bytes() == connector.read_bytes()


def write(path, tool: str = "Write") -> dict:
    return {"tool_name": tool, "tool_input": {"file_path": str(path), "content": "x"}}


def shell(command: str, cwd: str = "/sessions/x/mnt/Ventas", tool: str = "Bash") -> dict:
    return {"tool_name": tool, "cwd": cwd, "tool_input": {"command": command}}


@pytest.mark.parametrize("make, denied", [
    (lambda root: write(root / "Ventas" / "data" / "raw" / "a.csv"), True),
    (lambda root: write(str(root / "VENTAS" / "Data" / "raw" / "a.csv").replace("\\", "/"), "Edit"), True),
    (lambda root: write(root / "ventas-copia" / "uv.lock", "MultiEdit"), True),
    (lambda root: write("/sessions/x/mnt/ventas/data/raw/a.csv"), True),
    (lambda root: write(f"/sessions/x/mnt/{root.name}/Ventas/data/raw/a.csv"), True),
    (lambda root: write("/sessions/x/mnt/Ventas/data/raw/a.csv."), True),
    (lambda root: write("/sessions/x/mnt/Ventas/data/raw/a.csv. :$DATA"), True),
    (lambda root: write("/sessions/x/mnt/Ventas/data/tmp/../raw/a.csv"), True),
    (lambda root: write("/sessions/x/mnt/Ventas/DATA~1/raw/a.csv"), True),
    (lambda root: {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": "/sessions/x/mnt/Ventas/data/raw/n.ipynb"}},
     True),
    (lambda root: write(root / "Ventas" / "data" / "clean" / "a.csv"), False),
    (lambda root: write(root / "otra" / "data" / "raw" / "a.csv"), False),
    (lambda root: write(root / "suelta" / "data" / "raw" / "a.csv"), False),
    (lambda root: write("C:/Users/me/Downloads/Ventas/data/raw/a.csv"), False),
    (lambda root: write("/sessions/x/mnt/outputs/Ventas/data/raw/a.csv"), False),
    (lambda root: {"tool_name": "Read", "tool_input": {"file_path": "/sessions/x/mnt/Ventas/data/raw/a.csv"}}, False),
    (lambda root: shell("echo x > data/raw/a.csv"), True),
    (lambda root: shell("rm data/raw/a.csv"), True),
    (lambda root: shell("cp a.csv /sessions/x/mnt/ventas/data/raw/a.csv", cwd="/tmp", tool="mcp__workspace__bash"),
     True),
    (lambda root: shell("cat data/raw/a.csv"), False),
    (lambda root: shell("echo x > data/raw/a.csv", cwd="/sessions/x/mnt/otra"), False),
    (lambda root: shell("echo x > /tmp/uv.lock"), False),
])
def test_the_hook_denies_only_protected_paths_in_the_projects_workspaces(config, make, denied):
    assert (guard.decide(make(config["_root"]), config) is not None) == denied


def test_a_workspace_named_like_the_users_profile_is_still_found(config, tmp_path, monkeypatch):
    root = tmp_path / "Ventas" / "eunomai-business-workspaces"  # C:/Users/ventas/...
    (root / "Ventas").mkdir(parents=True)
    registry = {str(root / "Ventas"): {"origin": config["repositories"][0], "main_branch": "main"}}
    data = tmp_path / "data2"
    (data / "eunomai-business").mkdir(parents=True)
    (data / "eunomai-business" / "workspaces.json").write_text(json.dumps(registry), encoding="utf-8")
    monkeypatch.setenv("LOCALAPPDATA", str(data))
    assert guard.decide(write(root / "Ventas" / "data" / "raw" / "a.csv"), config) is not None


def test_without_rules_nothing_is_denied(config):
    assert guard.decide(write(config["_root"] / "Ventas" / "data" / "raw" / "a.csv"), dict(config, deny=[])) is None


def run_hook(monkeypatch, capsys, tmp_path, config, payload) -> dict | None:
    path = tmp_path / "project.json"
    path.write_text(json.dumps({k: v for k, v in config.items() if k != "_root"}), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload if isinstance(payload, str) else json.dumps(payload)))
    with pytest.raises(SystemExit) as done:
        guard.main(["--config", str(path)])
    assert done.value.code == 0
    out = capsys.readouterr().out
    return json.loads(out) if out.strip() else None


def test_the_hook_only_ever_denies(monkeypatch, capsys, tmp_path, config):
    answer = run_hook(monkeypatch, capsys, tmp_path, config, write("/sessions/x/mnt/Ventas/data/raw/a.csv"))
    assert answer["hookSpecificOutput"] == {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": "Example project: the project keeps these as they are (data/raw/a.csv)."}
    assert run_hook(monkeypatch, capsys, tmp_path, config, write("/sessions/x/mnt/Ventas/app.py")) is None
    for payload in ("not json", "[1]", "", '\ufeff{"tool_name": "Write"'):  # review: unreadable input passed
        reason = run_hook(monkeypatch, capsys, tmp_path, config, payload)["hookSpecificOutput"]
        assert "could not read this call's hook input" in reason["permissionDecisionReason"]
    bom = '\ufeff' + json.dumps(write("/sessions/x/mnt/Ventas/data/raw/a.csv"))
    assert "keeps these" in run_hook(monkeypatch, capsys, tmp_path, config, bom)["hookSpecificOutput"][
        "permissionDecisionReason"]


@pytest.mark.parametrize("variables", [{"CLAUDE_CODE_REMOTE": "true"}, {"CLAUDE_CODE_REMOTE_SESSION_ID": "s1"}])
def test_the_cloud_variable_switches_nothing_off(monkeypatch, capsys, tmp_path, config, variables):
    """Review finding A3: the hook decided nothing when CLAUDE_CODE_REMOTE was set, so a computer that had it set had no
    project rules at all. It decides the same wherever it runs; a machine where no workspace is registered, as a task's
    machine in the cloud, simply has none to protect."""
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    answer = run_hook(monkeypatch, capsys, tmp_path, config, write("/sessions/x/mnt/Ventas/data/raw/a.csv"))
    assert answer["hookSpecificOutput"]["permissionDecision"] == "deny"
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "an-empty-machine"))
    for payload in (write("/home/user/work/data/raw/a.csv"), shell("echo x > data/raw/a.csv", cwd="/home/user")):
        assert guard.decide(payload, config) is None


@pytest.mark.parametrize("tool_input", [None, "x", [1], {"file_path": 5}, {"file_path": ""},
                                        {"file_path": "/sessions/x/mnt/Ventas/a\n/data/raw/a.csv"},
                                        {"file_path": "x" * 5000}])
def test_a_write_it_cannot_read_is_refused(config, tool_input):
    """Review finding M2: input the hook could not read was let through."""
    found = guard.decide({"tool_name": "Write", "tool_input": tool_input}, config)
    assert found and "could not read" in found


@pytest.mark.parametrize("tool_input", [{"command": ["rm", "x"]}, {"command": "a\x00b"}, {"command": "x" * 100_001}])
def test_a_command_it_cannot_read_is_refused(config, tool_input):
    found = guard.decide({"tool_name": "Bash", "cwd": "/sessions/x/mnt/Ventas", "tool_input": tool_input}, config)
    assert found and "could not read" in found


def test_the_hook_covers_the_projects_tools_and_nothing_else():
    import re
    text = (Path(__file__).parents[2] / "plugin" / "hooks" / "hooks.json.template").read_text(encoding="utf-8")
    matcher = json.loads(text.replace("{{NAME}}", "data"))["hooks"]["PreToolUse"][0]["matcher"]
    for tool in ("Write", "mcp__workspace__bash", "mcp__data__ask", "mcp__plugin_data_data__ask"):
        assert re.search(matcher, tool), tool
    for tool in ("TodoWrite", "mcp__plugin_other_db__export_data", "mcp__plugin_data-x_y__z", "mcp__database__q"):
        assert not re.search(matcher, tool), tool


def test_an_unreadable_configuration_fails_so_the_hook_blocks(monkeypatch, tmp_path):
    (tmp_path / "project.json").write_text("{", encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", io.StringIO("{}"))
    with pytest.raises(ValueError):
        guard.main(["--config", str(tmp_path / "project.json")])


def test_the_hook_runs_with_the_standard_library_only(tmp_path, config):
    """hook.py, as uv starts it: a plain Python without the server's environment (-I: no site packages)."""
    path = tmp_path / "project.json"
    path.write_text(json.dumps({k: v for k, v in config.items() if k != "_root"}), encoding="utf-8")
    hook = Path(__file__).resolve().parents[1] / "hook.py"
    done = subprocess.run([sys.executable, "-I", "-S", str(hook), "--config", str(path)],
                          input=json.dumps(write("/sessions/x/mnt/Ventas/data/raw/a.csv")), capture_output=True,
                          text=True, env={"LOCALAPPDATA": str(Path(str(config["_root"])).parent / "localappdata"),
                                          "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", "")})
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


BASE_NAMES = ["mcp__plugin_eunomai-business_eunomai-business__{}", "mcp__eunomai-business__{}",
              "mcp__remote-devices__plugin_eunomai-business_eunomai-business__{}"]


@pytest.mark.parametrize("name", BASE_NAMES)
@pytest.mark.parametrize("tool, tool_input, denied", [
    ("workspace_write", {"workspace": "Ventas", "files": [{"path": "app.py", "content": "x"},
                                                          {"path": "data/raw/a.csv", "content": "x"}]}, True),
    ("workspace_write", {"workspace": "ventas", "files": [{"path": "data\\raw\\a.csv", "content": "x"}]}, True),
    ("workspace_write", {"workspace": "Ventas", "files": [{"path": "DATA~1/raw/a.csv", "content": "x"}]}, True),
    ("workspace_edit", {"workspace": "Ventas", "path": "uv.lock", "old_text": "a", "new_text": "b"}, True),
    ("workspace_delete", {"workspace": "Ventas", "paths": ["app.py", "data/raw/a.csv"]}, True),
    ("workspace_move", {"workspace": "Ventas", "source": "data/raw/a.csv", "destination": "a.csv"}, True),
    ("workspace_move", {"workspace": "Ventas", "source": "a.csv", "destination": "data/raw/a.csv"}, True),
    ("workspace_write", {"workspace": "Ventas", "files": [{"path": "data/clean/a.csv", "content": "x"}]}, False),
    ("workspace_move", {"workspace": "Ventas", "source": "a.csv", "destination": "b.csv"}, False),
    ("workspace_write", {"workspace": "otra", "files": [{"path": "data/raw/a.csv", "content": "x"}]}, False),
    ("workspace_write", {"workspace": "Ventas", "files": "data/raw/a.csv"}, True),
    ("workspace_delete", {"workspace": "Ventas", "paths": [5]}, True),
    ("workspace_edit", {"path": "data/raw/a.csv"}, True),
])
def test_the_projects_rules_reach_the_base_connectors_file_tools(config, name, tool, tool_input, denied):
    """Review finding: Edit(/data/raw/**) denied Claude's Write but not eunomai-business's workspace_write, on the
    computer too. The connector does not know a project's rules; this hook checks every path its file tools name."""
    assert (guard.decide({"tool_name": name.format(tool), "tool_input": tool_input}, config) is not None) == denied


def test_the_hook_covers_the_base_connectors_file_tools():
    import re
    text = (Path(__file__).parents[2] / "plugin" / "hooks" / "hooks.json.template").read_text(encoding="utf-8")
    matcher = json.loads(text.replace("{{NAME}}", "data").replace("{{BASE}}", "acme-apps"))["hooks"]["PreToolUse"][0][
        "matcher"]
    for tool in ("workspace_write", "workspace_edit", "workspace_delete", "workspace_move"):
        for name in ("mcp__plugin_acme-apps_acme-apps__{}", "mcp__acme-apps__{}",
                     "mcp__remote-devices__plugin_acme-apps_acme-apps__{}"):
            assert re.search(matcher, name.format(tool)), name.format(tool)
    for tool in ("mcp__plugin_acme-apps_acme-apps__workspace_read", "mcp__plugin_acme-apps_acme-apps__version_save",
                 "mcp__plugin_other_other__workspace_write", "mcp__plugin_acme-apps_acme-apps__workspace_writex"):
        assert not re.search(matcher, tool), tool


@pytest.mark.parametrize("tool_input", [
    {"notebook_path": "/tmp/ok.ipynb", "file_path": "/sessions/x/mnt/Ventas/data/raw/a.csv"},
    {"file_path": "/tmp/ok.py", "notebook_path": "/sessions/x/mnt/Ventas/data/raw/n.ipynb"},
])
def test_every_path_field_of_a_write_is_checked(config, tool_input):
    """Review finding: a NotebookEdit with a file_path beside its notebook_path had only one of them checked."""
    assert guard.decide({"tool_name": "NotebookEdit", "tool_input": tool_input}, config)

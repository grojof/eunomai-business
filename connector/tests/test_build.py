"""The build tool: configuration checks, diagnostics on and off, quoting, line endings."""

import copy
import json
import re
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import build  # noqa: E402

EXAMPLE = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))


def test_example_configuration_is_valid():
    assert build.validate(EXAMPLE) == []


def test_without_diagnostics_only_the_guard_and_no_validation_skills(tmp_path):
    archive = build.build(dict(EXAMPLE, diagnostics=False), tmp_path)
    names = zipfile.ZipFile(archive).namelist()
    assert [n for n in names if n.startswith("hooks/")] == ["hooks/hooks.json"]
    hooks = json.loads((tmp_path / "eunomai-business" / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert list(hooks) == ["SessionStart", "UserPromptSubmit", "PreToolUse"]  # the guard alone, on three events
    assert all(len(entries) == 1 for entries in hooks.values())
    guard_command = 'eunomai-business-guard --plugin eunomai-business --event {} --policy "${{CLAUDE_PLUGIN_ROOT}}/policy.json"'
    assert all(e[0]["hooks"][0]["command"].endswith(guard_command.format(event)) for event, e in hooks.items())
    assert all('"${CLAUDE_PLUGIN_ROOT}/connector/start.py" eunomai-business eunomai-business-guard' in
               e[0]["hooks"][0]["command"] and "--project" not in e[0]["hooks"][0]["command"] for e in hooks.values())
    guard = hooks["PreToolUse"][0]
    assert "Write" in guard["matcher"] and "mcp__workspace__bash" in guard["matcher"]
    # every tool of a linked computer, as a task in the cloud names it, before and after it is linked
    assert {"^mcp__remote-devices__", "^enable__mcp__remote-devices__", "^mcp__claude-device__"} <= set(
        guard["matcher"].split("|"))
    assert guard["hooks"][0]["onFailure"] == "block"  # a guard that cannot run stops the write
    assert not any(n.startswith("skills/validate-") for n in names)
    assert "skills/specialist/SKILL.md" in names and "skills/specialist-specify/SKILL.md" in names
    assert "skills/review-skills/SKILL.md" in names
    assert not any("/tests/" in n for n in names)
    mcp = json.loads((tmp_path / "eunomai-business" / ".mcp.json").read_text(encoding="utf-8"))
    assert mcp["mcpServers"]["eunomai-business"]["env"]["EUNOMAI_DIAGNOSTICS"] == "0"
    args = mcp["mcpServers"]["eunomai-business"]["args"]
    # quiet: a warning of uv's on standard error hid the guard's reason in the cloud
    assert args[:3] == ["-q", "run", "--no-project"] and "--no-config" in args and "--system-certs" in args
    assert "--managed-python" in args  # uv's own Python, never whatever the computer has
    assert "alwaysLoad" not in mcp["mcpServers"]["eunomai-business"]  # an organization's choice, off by default
    python = (ROOT / "connector" / ".python-version").read_text(encoding="utf-8").split()[0]
    assert args[args.index("--python") + 1] == python  # one place for the connector's Python (decision 17)
    commands = [h["command"] for e in hooks.values() for h in e[0]["hooks"]]
    # The hooks need only the standard library: any Python 3.10 or later, uv's own first, never a download. In a task in
    # the cloud the VM cannot download uv's Python, and uv's error (exit 2) would block every message.
    assert all('--python-preference managed --python ">=3.10" ' in command for command in commands)
    assert not any("--managed-python" in command for command in commands)
    assert all(command.startswith("uv -q run --no-project ") for command in commands)
    assert args[-3:] == ["${CLAUDE_PLUGIN_ROOT}/connector/start.py", "eunomai-business", "eunomai-business"]
    assert "connector/start.py" in names and "connector/.python-version" in names
    assert "connector/uv.lock" in names and "connector/sbom.cdx.json" in names


def hook_command(cfg: dict, tmp_path) -> str:
    build.build(cfg, tmp_path)
    hooks = json.loads((tmp_path / "eunomai-business" / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    assert {"SessionStart", "PreToolUse"} <= set(hooks["hooks"]) and len(hooks["hooks"]["PreToolUse"]) == 2
    assert not (tmp_path / "eunomai-business" / "hooks" / "diagnostics.json").exists()
    return hooks["hooks"]["PreToolUse"][0]["hooks"][0]["command"]


def test_hook_command_is_bare_so_every_shell_runs_it(tmp_path):
    assert hook_command(dict(EXAMPLE, diagnostics=True), tmp_path).startswith("uv -q run --no-project ")
    hooks = json.loads((tmp_path / "eunomai-business" / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert all(h["command"].startswith("uv -q run ") for entries in hooks.values() for e in entries for h in e["hooks"])
    assert (tmp_path / "eunomai-business" / "skills" / "validate-setup" / "SKILL.md").exists()


@pytest.mark.parametrize("uv", [r"C:\Users\Some One\.local\bin\uv.exe", "C:/Program Files/uv/uv.exe", "D:uv.exe",
                                r"\\server\tools\uv.exe", "/usr/local/bin/uv", "~/.local/bin/uv", "uv run", 'uv"', "", 5])
def test_uv_is_a_command_name_never_a_path_of_one_computer(uv):
    """Review finding M3: the hooks run in Anthropic's cloud machine too, in every task of the unified experience. A
    path of the person's computer does not exist there, and the tool-call hook, which blocks when it cannot run, would
    stop Claude's own tools in every chat; so the build refuses it, as it refuses anything but a bare command."""
    assert any(error.startswith("uv must be a command name") for error in build.validate(dict(EXAMPLE, uv=uv)))


@pytest.mark.parametrize("uv", ["uv", "uv.exe", "uv-0.13"])
def test_a_uv_command_name_goes_into_every_command_as_it_is(tmp_path, uv):
    assert build.validate(dict(EXAMPLE, uv=uv)) == []
    assert hook_command(dict(EXAMPLE, diagnostics=True, uv=uv), tmp_path).startswith(f"{uv} -q run --no-project ")
    mcp = json.loads((tmp_path / "eunomai-business" / ".mcp.json").read_text(encoding="utf-8"))
    assert mcp["mcpServers"]["eunomai-business"]["command"] == uv


def test_built_text_files_use_lf(tmp_path):
    build.build(dict(EXAMPLE, diagnostics=True), tmp_path)
    for path in (tmp_path / "eunomai-business").rglob("*"):
        if path.is_file() and path.suffix in {".json", ".md", ".py", ".toml"}:
            assert b"\r" not in path.read_bytes(), path


@pytest.mark.parametrize("value", [False, True])
def test_app_preview_reaches_the_connector(tmp_path, value):
    build.build(dict(EXAMPLE, app_preview=value), tmp_path)
    mcp = json.loads((tmp_path / "eunomai-business" / ".mcp.json").read_text(encoding="utf-8"))
    assert json.loads(mcp["mcpServers"]["eunomai-business"]["env"]["EUNOMAI_SPECIALIST"])["app_preview"] is value


@pytest.mark.parametrize("value", [True, False])
def test_app_tests_reaches_the_connector_on_its_own(tmp_path, value):
    build.build(dict(EXAMPLE, app_tests=value), tmp_path)
    mcp = json.loads((tmp_path / "eunomai-business" / ".mcp.json").read_text(encoding="utf-8"))
    specialist = json.loads(mcp["mcpServers"]["eunomai-business"]["env"]["EUNOMAI_SPECIALIST"])
    assert specialist["app_tests"] is value and specialist["app_preview"] is False


def test_the_audience_reaches_the_connector_and_is_checked(tmp_path):
    build.build(dict(EXAMPLE, audience="technical"), tmp_path)
    mcp = json.loads((tmp_path / "eunomai-business" / ".mcp.json").read_text(encoding="utf-8"))
    assert json.loads(mcp["mcpServers"]["eunomai-business"]["env"]["EUNOMAI_SPECIALIST"])["audience"] == "technical"
    assert any("audience" in error for error in build.validate(dict(EXAMPLE, audience="sales")))


def test_the_message_style_reaches_the_connector(tmp_path):
    style = {"accent": "#7a1f5c", "font": "Verdana, sans-serif"}
    build.build(dict(EXAMPLE, message_style=style), tmp_path)
    mcp = json.loads((tmp_path / "eunomai-business" / ".mcp.json").read_text(encoding="utf-8"))
    assert json.loads(mcp["mcpServers"]["eunomai-business"]["env"]["EUNOMAI_SPECIALIST"])["message_style"] == style


@pytest.mark.parametrize("style", [{"accent": "red"}, {"accent": "#7a1f5c;x"}, {"font": "x}body{display:none"},
                                   {"colour": "#7a1f5c"}, {"accent": 5}, "Verdana", None])
def test_a_message_style_that_is_not_a_colour_and_font_names_is_refused(style):
    assert any(error.startswith("message_style takes") for error in build.validate(dict(EXAMPLE, message_style=style)))


def test_app_tests_is_off_in_the_example_and_must_be_true_or_false():
    assert EXAMPLE["app_tests"] is False
    assert "app_tests must be true or false" in build.validate(dict(EXAMPLE, app_tests="yes"))


def test_app_preview_is_off_in_the_example_and_must_be_true_or_false():
    assert EXAMPLE["app_preview"] is False
    assert "app_preview must be true or false" in build.validate(dict(EXAMPLE, app_preview="yes"))


def test_the_organizations_deny_rules_are_packaged_for_the_guard(tmp_path):
    deny = [{"rule": "Bash(npm *)", "reason": "not here", "examples": {"denied": ["npm ci"]}}]
    build.build(dict(EXAMPLE, deny=deny), tmp_path)
    assert json.loads((tmp_path / "eunomai-business" / "policy.json").read_text(encoding="utf-8")) == {"deny": deny}
    build.build({k: v for k, v in EXAMPLE.items() if k != "deny"}, tmp_path / "none")
    assert json.loads((tmp_path / "none" / "eunomai-business" / "policy.json").read_text(encoding="utf-8")) == {
        "deny": []}


@pytest.mark.parametrize("change, message", [
    (lambda c: c.update(deny=[{"rule": "Read(./.env)", "reason": "r"}]), "is not Bash(<command>)"),
    (lambda c: c.update(deny=[{"rule": "Bash(npm *)", "reason": "r", "examples": {"allowed": ["npm ci"]}}]),
     "which its examples allow"),
    (lambda c: c.update(typo_setting=1), "unknown setting 'typo_setting'"),
    (lambda c: c.update(connector_source="bundle"), 'connector_source must be "bundled" or "path"'),
    (lambda c: c.update(diagnostics="yes"), "diagnostics must be true or false"),
    (lambda c: c["providers"].pop("git"), 'at least a "git" provider'),
    (lambda c: c["providers"]["git"].update(token_url="http://git.example.test/t"), "token_url must be https"),
    (lambda c: c["providers"]["git"].update(redirect_uri="https://example.test/cb"), "redirect_uri must be"),
    (lambda c: c["providers"]["git"].update(redirect_uri=c["providers"]["directory"]["redirect_uri"]),
     "same port"),
    (lambda c: c["providers"]["git"].pop("client_id"), "missing client_id"),
    (lambda c: c.update(docs_language="Spanish"), "docs_language must be a language code"),
    (lambda c: c.update(free_development="no"), "free_development must be true or false"),
    (lambda c: c.update(allowed_technologies="Python"), "allowed_technologies must be a list"),
    (lambda c: c.update(projects={}), "each project declares it in .eunomai/project.toml"),
    (lambda c: c.update(dependency_exceptions=[{"package": "pypi:six"}]), 'needs "package"'),
    (lambda c: c.update(organization_context=["text"]), "organization_context must be text"),
    (lambda c: c.update(organization_skills=[{"skill": "brand:web"}]), "organization_skills must be a list"),
    (lambda c: c.update(knowledge_tags=["sales"]), "knowledge_tags must be a list"),
    (lambda c: c.update(knowledge_tags=[{"tag": "sales", "means": ""}]), "knowledge_tags must be a list"),
    (lambda c: c.update(knowledge_tags=[{"tag": "Sales Dept", "means": "Sales"}]), "not lowercase words joined by -"),
    (lambda c: c.update(knowledge_tags=[{"tag": "glossary", "means": "words"}]), "the kinds' own tags"),
    (lambda c: c.update(knowledge_tags=[{"tag": "erp", "means": "a"}, {"tag": "erp", "means": "b"}]), "each tag once"),
    (lambda c: c.update(knowledge_tags=[{"tag": f"t{n}", "means": "m"} for n in range(101)]), "at most 100"),
    (lambda c: c.update(knowledge_tags=[{"tag": "erp", "means": "m" * 121}]), "at most 120 characters"),
])
def test_configuration_errors_are_reported(change, message):
    cfg = copy.deepcopy(EXAMPLE)
    change(cfg)
    assert any(message in error for error in build.validate(cfg)), build.validate(cfg)


def test_the_build_and_the_connector_know_the_same_kinds_and_tags():
    """The build runs on the standard library alone, so it keeps its own copy of what the connector checks."""
    from eunomai_business import knowledge

    assert build.KNOWLEDGE_KINDS == tuple(knowledge.KINDS) and build.KNOWLEDGE_TAG.pattern == knowledge.TAG.pattern


def test_every_command_takes_the_connectors_python_from_one_place(tmp_path, monkeypatch):
    """A number typed in a template would pass with today's version and fail at the next: an unlikely one finds it."""
    monkeypatch.setattr(build, "connector_python", lambda: "3.99")
    build.build(dict(copy.deepcopy(EXAMPLE), diagnostics=True), tmp_path)
    plugin = tmp_path / "eunomai-business"
    connector = json.dumps(json.loads((plugin / ".mcp.json").read_text(encoding="utf-8")))
    hooks = (plugin / "hooks" / "hooks.json").read_text(encoding="utf-8")  # diagnostics' hooks merged in
    assert '"--python", "3.99"' in connector and not re.search(r'"--python", "3\.(?!99)', connector)
    # The hooks run the standard library only, with any Python 3.10 or later: never the connector's pinned one, which a
    # task in the cloud would have to download (decision 20).
    assert "3.99" not in hooks and hooks.count('--python-preference managed --python \\">=3.10\\"') == 5


def test_a_python_version_file_that_is_not_one_version_stops_the_build(tmp_path, monkeypatch):
    (tmp_path / ".python-version").write_text("3.14; calc\n", encoding="utf-8")
    monkeypatch.setattr(build, "CONNECTOR_SRC", tmp_path)
    with pytest.raises(SystemExit, match="one version such as 3.14"):
        build.connector_python()


# --- variants: one base configuration, several packages ------------------------------------------------------

def test_a_variant_changes_only_what_it_names():
    merged = build.overlay(EXAMPLE, {"diagnostics": True, "providers": {"git": {"client_id": "test-client"}}})
    assert merged["diagnostics"] is True and merged["providers"]["git"]["client_id"] == "test-client"
    assert merged["providers"]["git"]["token_url"] == EXAMPLE["providers"]["git"]["token_url"]
    assert merged["providers"]["directory"] == EXAMPLE["providers"]["directory"]
    assert EXAMPLE["diagnostics"] is False  # the base is untouched


def setup_variants(tmp_path, **variants) -> tuple[Path, Path]:
    config = tmp_path / "config.json"
    config.write_text(json.dumps(EXAMPLE), encoding="utf-8")
    folder = tmp_path / "variants"
    folder.mkdir()
    for name, changes in variants.items():
        (folder / f"{name}.json").write_text(json.dumps(changes), encoding="utf-8")
    return config, folder


def test_every_variant_is_built_in_its_own_folder(tmp_path):
    config, folder = setup_variants(tmp_path, tests={"diagnostics": True}, otra={"support_email": "it@otra.test"})
    out = tmp_path / "dist"
    assert build.main(["--config", str(config), "--variants", str(folder), "--out", str(out), "--all"]) == 0
    assert (out / "eunomai-business.zip").exists()
    assert (out / "tests" / "eunomai-business.zip").exists() and (out / "otra" / "eunomai-business.zip").exists()
    with zipfile.ZipFile(out / "tests" / "eunomai-business.zip") as built:
        assert any(name.startswith("skills/validate-") for name in built.namelist())  # diagnostics on
    with zipfile.ZipFile(out / "eunomai-business.zip") as built:
        assert not any(name.startswith("skills/validate-") for name in built.namelist())


def test_one_variant_alone(tmp_path):
    config, folder = setup_variants(tmp_path, tests={"diagnostics": True})
    out = tmp_path / "dist"
    assert build.main(["--config", str(config), "--variants", str(folder), "--out", str(out), "--variant",
                       "tests"]) == 0
    assert (out / "tests" / "eunomai-business.zip").exists() and not (out / "eunomai-business.zip").exists()


@pytest.mark.parametrize("variants, argument, message", [
    ({"tests": {"diagnostics": "yes"}}, "--all", "in variant tests"),
    ({}, "--variant=missing", "cannot read"),
    ({}, "--variant=../x", "lowercase letters, digits and hyphens"),
    ({"tests": {"projects": {}}}, "--all", ".eunomai/project.toml"),
    ({"eunomai-business": {"diagnostics": True}}, "--all", "not eunomai-business"),
])
def test_a_wrong_variant_builds_nothing(tmp_path, capsys, variants, argument, message):
    config, folder = setup_variants(tmp_path, **variants)
    out = tmp_path / "dist"
    assert build.main(["--config", str(config), "--variants", str(folder), "--out", str(out), argument]) == 1
    assert message in capsys.readouterr().err and not out.exists()


def built(tmp_path: Path, name: str, **settings) -> Path:
    build.build(dict(EXAMPLE, plugin_name=name, **settings), tmp_path)
    return tmp_path / name


def test_by_default_the_plugin_is_eunomai_business(tmp_path):
    archive = build.build(dict(EXAMPLE), tmp_path)
    assert archive.name == "eunomai-business.zip"
    manifest = json.loads((tmp_path / "eunomai-business" / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest["name"] == "eunomai-business" and manifest["description"] == build.DEFAULT_DESCRIPTION
    mcp = json.loads((tmp_path / "eunomai-business" / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert list(mcp) == ["eunomai-business"] and mcp["eunomai-business"]["env"]["EUNOMAI_PLUGIN"] == "eunomai-business"


def test_an_organization_names_its_plugin_everywhere_the_plugin_is_named(tmp_path):
    folder = built(tmp_path, "acme-apps", plugin_description="Applications made from the organization's template.")
    assert (tmp_path / "acme-apps.zip").is_file()
    manifest = json.loads((folder / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert manifest == {"name": "acme-apps", "version": manifest["version"],
                        "description": "Applications made from the organization's template.", "license": "MIT"}
    server = json.loads((folder / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    assert list(server) == ["acme-apps"]
    assert server["acme-apps"]["args"][-1] == "eunomai-business", "the program keeps its name; the plugin changes"
    assert server["acme-apps"]["env"]["EUNOMAI_PLUGIN"] == "acme-apps"
    assert server["acme-apps"]["env"]["EUNOMAI_WORKSPACES_ROOT"] == "~/acme-apps-workspaces"
    hooks = json.loads((folder / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert all(f'--plugin acme-apps --event {event} --policy' in entries[0]["hooks"][0]["command"]
               for event, entries in hooks.items())
    skills = {path: path.read_text(encoding="utf-8") for path in (folder / "skills").rglob("*.md")}
    assert not [path for path, text in skills.items() if "{{" in text or "eunomai-business" in text]
    specialist = skills[folder / "skills" / "specialist" / "SKILL.md"]
    assert "`acme-apps__<tool>`" in specialist and "`acme-apps:specialist-<stage>`" in specialist


def test_a_set_workspaces_root_is_kept_whatever_the_name(tmp_path):
    folder = built(tmp_path, "acme-web", workspaces_root="D:/projects/web")
    server = json.loads((folder / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["acme-web"]
    assert server["env"]["EUNOMAI_WORKSPACES_ROOT"] == "D:/projects/web"


@pytest.mark.parametrize("name", ["Acme", "acme apps", "acme_apps", "-acme", "a" * 41, "acme/apps", "acme.apps", ""])
def test_a_plugin_name_that_is_not_plain_is_refused(name):
    assert any(error.startswith("plugin_name:") for error in build.validate(dict(EXAMPLE, plugin_name=name)))


@pytest.mark.parametrize("description", ["", "   ", "x" * 301, 5])
def test_a_plugin_description_must_be_short_text(description):
    errors = build.validate(dict(EXAMPLE, plugin_description=description))
    assert "plugin_description must be text of at most 300 characters" in errors


@pytest.mark.parametrize(("minimum", "fine"), [("0.13.5", True), ("", True), ("0.13", False), ("latest", False), (13, False)])
def test_the_uv_minimum_is_a_version(minimum, fine):
    errors = build.validate_specialist(dict(EXAMPLE, uv_minimum=minimum))
    assert (not any("uv_minimum" in e for e in errors)) is fine


def test_the_specialist_says_where_to_write_when_the_connector_cannot_start(tmp_path):
    folder = built(tmp_path, "acme-apps", support_email="it@example.org")
    text = (folder / "skills" / "specialist" / "SKILL.md").read_text(encoding="utf-8")
    assert "write to IT at\nit@example.org" in text or "write to IT at it@example.org" in text
    assert "close Claude Desktop completely" in text and "{{" not in text
    unset = built(tmp_path / "other", "acme-web", support_email="")
    assert "write to IT at\nIT" in (unset / "skills" / "specialist" / "SKILL.md").read_text(encoding="utf-8")


def test_the_plugins_version_is_eunomai_business_or_it_says_its_own(tmp_path):
    """Every build said 0.1.0, whatever its eunomai-business: two plugins could not be told apart, and Claude keeps an
    installed plugin by its version."""
    def version(folder):
        return json.loads((folder / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert version(built(tmp_path, "acme-apps")) == build.eunomai_version()
    assert version(built(tmp_path / "own", "acme-apps", plugin_version="0.1.9")) == "0.1.9"
    assert "plugin_version" in " ".join(build.validate(dict(EXAMPLE, plugin_version="next")))


def test_the_version_in_pyproject_is_the_changelogs_latest():
    """One place for the version (connector/pyproject.toml); a release names it in the changelog too."""
    root = Path(build.__file__).resolve().parent.parent
    heading = re.search(r"^## (\S+)", (root / "CHANGELOG.md").read_text(encoding="utf-8"), re.MULTILINE)[1]
    assert heading == "Unreleased" or heading == build.eunomai_version()


def test_loading_the_connector_upfront_is_the_organizations_choice(tmp_path):
    build.build(dict(copy.deepcopy(EXAMPLE), connector_always_load=True), tmp_path)
    mcp = json.loads((tmp_path / "eunomai-business" / ".mcp.json").read_text(encoding="utf-8"))
    assert mcp["mcpServers"]["eunomai-business"]["alwaysLoad"] is True
    assert any("connector_always_load must be true or false" in error
               for error in build.validate(dict(copy.deepcopy(EXAMPLE), connector_always_load="yes")))


def test_the_connectors_workspace_tools_read_the_rules_the_guard_reads(tmp_path):
    """workspace_write and the other file tools refuse what the organization's Edit rules deny, from the same
    policy.json: named in the connector's environment, and beside the bundled connector when that is not expanded."""
    build.build(dict(EXAMPLE, deny=[{"rule": "Edit(/data/raw/**)", "reason": "raw data is imported"}]), tmp_path)
    plugin = tmp_path / "eunomai-business"
    mcp = json.loads((plugin / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["eunomai-business"]
    assert mcp["env"]["EUNOMAI_POLICY"] == "${CLAUDE_PLUGIN_ROOT}/policy.json"
    module = plugin / "connector" / "src" / "eunomai_business" / "workspace_io.py"
    assert (module.resolve().parents[3] / "policy.json").is_file()


def test_the_hooks_run_from_the_plugin_even_when_the_connector_runs_from_a_folder(tmp_path):
    """Review finding: with connector_source "path" the hooks named a folder of IT's computer, which does not exist in
    the cloud machine, and the tool-call hook would block Claude's own tools in every chat."""
    build.build(dict(EXAMPLE, diagnostics=True, connector_source="path", connector_path=str(ROOT / "connector")), tmp_path)
    plugin = tmp_path / "eunomai-business"
    hooks = json.loads((plugin / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    commands = [h["command"] for entries in hooks.values() for e in entries for h in e["hooks"]]
    assert commands and all('"${CLAUDE_PLUGIN_ROOT}/connector/start.py"' in command for command in commands)
    assert (plugin / "connector" / "start.py").is_file() and (plugin / "connector" / "src" / "eunomai_business" /
                                                              "guard.py").is_file()
    mcp = json.loads((plugin / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["eunomai-business"]
    assert mcp["args"][-3].endswith("connector/start.py") and not mcp["args"][-3].startswith("${CLAUDE_PLUGIN_ROOT}")
    events = {event: entries[0]["hooks"][0]["command"] for event, entries in hooks.items()}
    assert all(f"--event {event}" in events[event] for event in ("SessionStart", "UserPromptSubmit", "PreToolUse"))

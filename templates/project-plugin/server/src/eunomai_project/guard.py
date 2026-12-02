"""The project's PreToolUse hook: applies the project's deny rules (rules.py) in the project's own workspaces only.
It never allows and never rewrites a call: eunomai-business's guard runs on the same call, and a deny from either
one stops it.

A path is in a workspace when it is under the workspace's folder on the computer, or under its folder as Claude's
sandbox mounts it (.../mnt/<workspace>/...). The file tools are checked always; the sandbox shell best effort, since
a command is only text. Standard library only (see hook.py).
"""

import argparse
import json
import re
import sys

from . import project, rules

# An 8.3 short name (DATABA~1) can stand for a protected folder on Windows.
_SHORT_NAME = re.compile(r"^[^~]{1,6}~[0-9]+(\.[^.]{0,3})?$")
_SHORT_NAME_REASON = "short (8.3) names are not used in this project's workspaces; use the full name"

# The hook decides the same wherever it runs: what decides is the tool and its input, never an environment variable such
# as CLAUDE_CODE_REMOTE. In a task's machine in the cloud (the unified Claude experience) no workspace is registered,
# so nothing of the project's is denied there; eunomai-business's guard refuses the linked computer's own tools, and its
# connector's workspace tools are how such a task changes a workspace (docs/decisions.md, decision 20).
_UNREADABLE = "the hook could not read this call's {what}, so it does not run; call the tool again with {expected}"
COMMAND_LIMIT = 100_000  # as eunomai-business's guard


def _unreadable(tool: str, tool_input: object) -> str | None:
    """Input it cannot read is refused, never skipped."""
    if not isinstance(tool_input, dict):
        return _UNREADABLE.format(what="input", expected="its fields as the tool defines them")
    if tool in rules.WRITE_TOOLS:
        paths = [tool_input[key] for key in ("file_path", "notebook_path") if key in tool_input]
        if not paths or not all(isinstance(path, str) and 0 < len(path) <= 4096 and not set(path) & set("\x00\r\n")
                                for path in paths):
            return _UNREADABLE.format(what="path", expected="one file path on one line")
    else:
        command = tool_input.get("command")
        if not isinstance(command, str) or "\x00" in command or len(command) > COMMAND_LIMIT:
            return _UNREADABLE.format(what="command", expected=f"a command of at most {COMMAND_LIMIT} characters")
    return None


# eunomai-business's connector changes a workspace's files with its own tools, the only way a task in the cloud does it:
# each path they name is checked like a write of Claude's file tools, in this project's workspaces. The connector does
# not know a project's rules; this hook is where they hold.
_BASE_FILE_TOOLS = {"workspace_write", "workspace_edit", "workspace_delete", "workspace_move"}


def _base_file_tool(tool: str, config: dict) -> str | None:
    """The base plugin's file tool a name stands for (on the computer or through a linked computer), or None."""
    base = re.escape(str(config.get("base_plugin") or "eunomai-business"))
    found = re.fullmatch(rf"mcp__(?:remote-devices__)?(?:plugin_{base}_)?{base}__(\w+)", tool)
    return found.group(1) if found and found.group(1) in _BASE_FILE_TOOLS else None


def _base_paths(name: str, tool_input: object) -> tuple[str, list[str]] | None:
    """The workspace and the paths a base file tool changes, or None when they cannot be read."""
    if not isinstance(tool_input, dict) or not isinstance(tool_input.get("workspace"), str):
        return None
    if name == "workspace_write":
        files = tool_input.get("files")
        paths = [item.get("path") for item in files if isinstance(item, dict)] if isinstance(files, list) else None
        paths = paths if paths is not None and len(paths) == len(files) else None
    elif name == "workspace_edit":
        paths = [tool_input.get("path")]
    elif name == "workspace_delete":
        paths = tool_input.get("paths") if isinstance(tool_input.get("paths"), list) else None
    else:
        paths = [tool_input.get("source"), tool_input.get("destination")]
    if not paths or not all(isinstance(path, str) and 0 < len(path) <= 4096 and not set(path) & set("\x00\r\n")
                            for path in paths):
        return None
    return tool_input["workspace"], paths


def _base_reason(name: str, tool_input: object, config: dict, deny: list[dict]) -> str | None:
    found = _base_paths(name, tool_input)
    if found is None:
        return _UNREADABLE.format(what="input", expected="the workspace and its paths as the tool defines them")
    workspace, paths = found
    mine = [item for item in project.workspaces(config) if item["workspace"].lower() == workspace.strip().lower()]
    if not mine:
        return None  # another project's workspace, or none of this computer's
    folder = mine[0]["path"]
    for path in paths:
        write = {"tool_name": "Write", "tool_input": {"file_path": f"{folder}/{path.replace(chr(92), '/')}"}}
        reason = decide(write, config)
        if reason:
            return reason
    return None


def decide(payload: dict, config: dict) -> str | None:
    """Why the call may not run, or None."""
    deny = config.get("deny") or []
    tool = payload.get("tool_name")
    if not deny:
        return None
    if not isinstance(tool, str):
        return _UNREADABLE.format(what="tool name", expected="the tool's name")
    base = _base_file_tool(tool, config)
    if base:
        return _base_reason(base, payload.get("tool_input"), config, deny)
    if tool not in rules.WRITE_TOOLS | rules.SHELL_TOOLS:
        return None
    found = _unreadable(tool, payload.get("tool_input"))
    if found:
        return found
    tool_input = payload["tool_input"]
    folders = [item["path"] for item in project.workspaces(config)]
    if not folders:
        return None
    cwd = str(payload.get("cwd") or "")
    if tool in rules.WRITE_TOOLS:
        targets = [target for key in ("file_path", "notebook_path") if key in tool_input
                   for target in [rules.relative(tool_input[key], folders)] if target]
    else:
        here = rules.relative(cwd, folders)
        targets = []
        for _verb, path in rules.shell_writes(str(tool_input.get("command") or "")):
            inside = rules.relative(path, folders)
            if inside is None and here is not None and not re.match(r"^([\\/~]|[A-Za-z]:)", path):
                inside = "/".join(rules.parts("/".join(filter(None, [here, path]))))
            if inside:
                targets.append(inside)
    for target in targets:
        if any(_SHORT_NAME.match(part) for part in target.split("/")):
            return f"{_SHORT_NAME_REASON} ({target})"
    return rules.deny_reason(deny, tool, tool_input, cwd, folders)


def main(argv: list[str] | None = None) -> None:
    """PreToolUse hook. A call it cannot read, or whose hook input is not a JSON object, is refused; a configuration it
    cannot read is an error, which the hook's onFailure turns into a block."""
    parser = argparse.ArgumentParser(description="The project's PreToolUse hook.")
    parser.add_argument("--config", required=True)
    config = project.load(parser.parse_args(argv).config)
    try:  # UTF-8, with or without a byte-order mark, whatever the console's code page
        raw = sys.stdin.buffer.read() if hasattr(sys.stdin, "buffer") else sys.stdin.read().encode("utf-8")
        payload = json.loads(raw.decode("utf-8-sig"))
    except Exception:  # noqa: BLE001 - anything unreadable is the same answer
        payload = None
    if isinstance(payload, dict):
        found = decide(payload, config)
    else:  # this hook runs for tool calls only: one it cannot read is refused
        found = _UNREADABLE.format(what="hook input", expected="the same input")
    if found:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": f"{config.get('display_name') or config['name']}: {found}."}}))
    sys.exit(0)

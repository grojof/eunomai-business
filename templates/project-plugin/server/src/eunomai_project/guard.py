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
        path = tool_input.get("notebook_path") if tool == "NotebookEdit" else tool_input.get("file_path")
        if not isinstance(path, str) or not 0 < len(path) <= 4096 or set(path) & set("\x00\r\n"):
            return _UNREADABLE.format(what="path", expected="one file path on one line")
    else:
        command = tool_input.get("command")
        if not isinstance(command, str) or "\x00" in command or len(command) > COMMAND_LIMIT:
            return _UNREADABLE.format(what="command", expected=f"a command of at most {COMMAND_LIMIT} characters")
    return None


def decide(payload: dict, config: dict) -> str | None:
    """Why the call may not run, or None."""
    deny = config.get("deny") or []
    tool = payload.get("tool_name")
    if not deny or tool not in rules.WRITE_TOOLS | rules.SHELL_TOOLS:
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
        target = rules.relative(tool_input.get("notebook_path") if tool == "NotebookEdit" else tool_input["file_path"],
                                folders)
        targets = [target] if target else []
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
    """PreToolUse hook. A hook input that is not a JSON object is no call the matcher sent, and passes; a call whose
    input it cannot read is refused; a configuration it cannot read is an error, which the hook's onFailure turns into
    a block."""
    parser = argparse.ArgumentParser(description="The project's PreToolUse hook.")
    parser.add_argument("--config", required=True)
    config = project.load(parser.parse_args(argv).config)
    try:
        payload = json.load(sys.stdin)
    except Exception:
        payload = None
    if not isinstance(payload, dict):
        payload = None
    found = decide(payload, config) if payload is not None else None
    if found:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": f"{config.get('display_name') or config['name']}: {found}."}}))
    sys.exit(0)

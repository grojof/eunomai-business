# Proposal

## Why

The unified Claude experience was turned on by default for Team on 2026-12-01, and separate chat and Cowork retire on
2027-02-01. In it every task runs in a virtual machine in Anthropic's cloud ("there's no option to run them locally")
and reaches the person's computer only through Claude Desktop, which links the computer. Decision 1 refuses a task
in the cloud, so from now on the plugin would refuse every task. On a Team computer, observed on 2026-12-02: the
desktop app started the plugin's connector on the computer and relayed its 23 tools to a cloud session; the plugin's
hooks ran in the cloud machine with `CLAUDE_CODE_REMOTE=true`, and a deprecation warning of uv's on standard error was
shown instead of the guard's reason. The link also relays tools of its own that act on the computer without the
connector: a shell (`device_bash`, a Linux machine on the computer with the connected folders mounted writable), a
tool that writes files to the disk, requests for wider permissions and computer use. Business users must stay as
protected as in Cowork on the computer. Sources: [docs/sources.md](../../../docs/sources.md#the-unified-claude-experience).

## What Changes

- **Decision 20, superseding decision 1's refusal of the cloud:** a task in the cloud is accepted, and it touches the
  person's computer only through the connector. Decision 7 holds: nothing runs on the computer but the preview and
  the tests, through the connector.
- **Workspace tools in the connector:** `workspace_files`, `workspace_read`, `workspace_search`, `workspace_write`, `workspace_edit`,
  `workspace_delete`, `workspace_move`. They check on the computer itself that a path stays inside the workspace
  (no link or junction followed, no hard-linked file changed), is not a protected file (`AGENTS.md`, `CLAUDE.md`,
  `.git`, configuration, continuous integration, executables) nor one the organization's `Edit` rules deny, and is
  within size limits; UTF-8 text only, line endings and byte order mark kept.
- **The guard decides by the tool's name,** never by `CLAUDE_CODE_REMOTE`. MCP servers' tools through the link pass
  as on the computer, the connector's by their exact names. Of the computer's own tools only an exact list passes:
  those that only read or copy its files into the cloud machine, and Claude's own stores. `device_bash`,
  `device_commit_files`, `device_request_folder_access`, `device_request_delete_permission`, computer use and any
  unknown one are denied, with a reason that says what to use instead, in every chat of a person with the plugin. Claude's own tools keep the local checks everywhere.
  Prompts and sessions are never blocked.
- **Hooks in the cloud machine:** any Python 3.10 or later, never a download; `uv -q` everywhere; `uv` a command name,
  never a path, which the build refuses.
- **Skills:** check the connector first; guide the person to open Claude Desktop and link the computer when it is
  missing; a workspace's files only with the workspace tools; never the linked computer's own tools; no fixed tool
  prefix; the preview on the computer.
- **Docs, validation checks H27–H35, run-the-validation, CHANGELOG 0.4.0.**

## Capabilities

### New Capabilities

- `linked-cloud-tasks`: how the plugin behaves when a task runs in Anthropic's cloud and reaches the person's
  computer through Claude Desktop: the workspace tools, what the guard lets through from the link, what it tells
  Claude, and what the skills ask of the person.

### Modified Capabilities

(none: there are no specs under `openspec/specs/` yet)

## Impact

- `connector/src/eunomai_business/server.py` and the workspace tools' module, `guard.py`, `hook.py`, `probe.py`,
  `connector/start.py`
- `plugin/hooks/*.template`, `plugin/.mcp.json.template`, `tools/build.py`
- `plugin/skills/specialist*/SKILL.md`, `validate-*`
- `templates/project-plugin/` (hook and server commands, README)
- Docs: decisions, AGENTS.md, architecture, hooks, barriers, configuration, IT guide, compliance, README, sources,
  validation
- Owners keep *Computer access* on; people keep Claude Desktop open with the computer linked; IT keeps uv on the
  system `PATH`.

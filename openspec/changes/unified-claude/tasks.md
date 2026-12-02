# Tasks

## 1. Connector

- [x] 1.1 Workspace tools `workspace_files`, `workspace_read` (in parts), `workspace_search`, `workspace_write`, `workspace_edit`,
  `workspace_delete`, `workspace_move`: by workspace name; paths inside the workspace with links resolved; protected
  files and executables refused; size limits. Tests: the connector's suite

## 2. Guard and hooks

- [x] 2.1 Decide by tool name: of what the linked computer relays only the exact list passes; denials say what to use
  instead; other servers' tools through the link pass; Claude's own tools keep the local checks everywhere; unreadable input refused; prompts and sessions never
  blocked. Tests: `connector/tests/test_guard.py`
- [x] 2.2 Matchers for everything the link relays or turns on, anchored. Tests: `test_guard.py`, `test_build.py`
- [x] 2.3 Hooks on any Python 3.10 or later, never a download; `uv -q`. Tests: `test_build.py`, `test_start.py`
- [x] 2.4 Build: `uv` a command name, never a path. Tests: `test_build.py`
- [x] 2.5 Project-plugin template as the base's hooks. Tests: `templates/project-plugin/server/tests/`

## 3. Diagnostics

- [x] 3.1 Hook log and SessionStart line with the session's kind and where the log is. Tests: `test_hook.py`
- [x] 3.2 `diag_environment`: parent program, start folder, data folder, cloud variables. Tests: `test_server.py`

## 4. Skills

- [x] 4.1 Specialist: connector checked first; linking guided step by step; a workspace's files only with the
  workspace tools; never the linked computer's own tools; no fixed prefix; preview on the computer. Validation skills:
  the workspace tools and the link's tools. Tests: `connector/tests/test_skill.py`

## 5. Independent review

- [x] 5.1 A project plugin's hook checks the base connector's workspace tools; relayed names that are the computer's
  own denied; `workspace__bash` as the shell; `device_stage_files` and the browser pane without the computer's files;
  the workspace tools fail closed without the organization's rules and check the way again before acting; unreadable
  hook input denied for tool calls; both path fields of a write; more protected names; hooks always from the plugin.
  Tests: `connector/tests/`, `templates/project-plugin/server/tests/`

- [x] 5.2 Final review and validation run: literal search within a budget; reading a line at a time, each path once;
  column and text around a result; lines at `\n` only; `.env` never read; `past_end`; the hook log's Python and
  Claude Code versions and start time in the cloud; H6 not applicable in a cloud chat. Tests: `test_workspace_files.py`,
  `test_hook.py`

## 6. Docs and release

- [x] 6.1 Decision 20; AGENTS.md; architecture, hooks, barriers, configuration, IT guide, compliance, README; sources;
  hypotheses H27–H35 and H16; run-the-validation. Tests: the docs check, `test_skill.py`
- [x] 6.2 CHANGELOG 0.4.0
- [x] 6.3 `python tools/test.py`, `python tools/build.py` on the example configuration, docs check, `openspec validate
  unified-claude`

## Workflow follow-up

- Run the validation (H27–H35) with a diagnostics build in a «Claude» chat on Team, then record the results.
- Archive this change when merged.

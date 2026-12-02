# Tasks

## 1. Guard and hooks

- [x] 1.1 Guard: no prompt or session blocked; in the cloud Claude's own tools pass, the linked computer's tools are
  checked (file guard, git, `.git`, the workspaces folder, deny rules); unknown device tools denied; the linked-task
  line for sessions that use the plugin. Tests: `connector/tests/test_guard.py`
- [x] 1.2 Matchers for `^mcp__remote-devices__device_` and the connector's tools as relayed. Tests: `test_guard.py`
  (matchers), `test_build.py`
- [x] 1.3 `uv -q` in the hook and connector commands and in `start.py`; hooks from the source in the cloud. Tests:
  `test_build.py`, `test_start.py`
- [x] 1.4 Build passes `--workspaces-folder` and checks `workspaces_root` ends in a folder name. Tests: `test_build.py`
- [x] 1.5 Project-plugin template: no cloud refusal; `-q`. Tests: `templates/project-plugin/server/tests/`

## 2. Diagnostics

- [x] 2.1 Hook log and SessionStart line with the session's kind and where the log is. Tests: `test_hook.py`
- [x] 2.2 `diag_environment`: parent program, start folder, data folder, cloud variables. Tests: `test_server.py`

## 3. Skills

- [x] 3.1 Specialist and validation skills: «Claude» with the computer linked; no fixed prefix; no workspace work in
  the cloud machine; preview on the computer. Tests: `test_skill.py`, `test_build.py`

## 4. Docs and release

- [x] 4.1 Decision 20; AGENTS.md; architecture, hooks, barriers, configuration, IT guide, compliance; sources;
  hypotheses H27–H31 and H16; run-the-validation. Tests: the docs check, `test_skill.py`
- [x] 4.2 CHANGELOG 0.4.0; version in pyproject, lock and SBOM
- [x] 4.3 `python tools/test.py`, `python tools/build.py` on the example configuration, docs check

## Workflow follow-up

- Run the validation (H27–H31) with a diagnostics build in a «Claude» chat on Team, then record the results.
- Archive this change when merged.

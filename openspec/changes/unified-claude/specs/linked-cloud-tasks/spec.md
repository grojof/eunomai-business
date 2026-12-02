# Spec Delta

## Purpose

How the plugin works when a task runs in Anthropic's cloud (the unified Claude experience) and reaches the person's
computer, where the connector and the workspaces are, through Claude Desktop: only through the connector.

## ADDED Requirements

### Requirement: A task in the cloud is not refused

The guard SHALL never block a prompt or a session start, in the cloud or on the computer. A task in the cloud SHALL
NOT be refused for being in the cloud.

#### Scenario: A prompt in a cloud task

- **WHEN** a prompt is submitted in a session where `CLAUDE_CODE_REMOTE` is `true`
- **THEN** the hook answers no `decision: block` and the prompt goes on

#### Scenario: A session in the cloud that uses this plugin

- **WHEN** a prompt is submitted in a cloud session whose transcript shows this plugin's specialist or its tools, by
  any of their names
- **THEN** the hook adds context for that turn: the connector runs on the person's computer, a workspace changes only
  through the workspace tools, the linked computer's own tools are refused, Claude's own shell and files are the cloud
  machine's, and when the tools are missing the person opens Claude Desktop, keeps it open and links the computer with
  + > Devices

### Requirement: A workspace's files change only through the connector

The connector SHALL offer `workspace_files`, `workspace_read` (whole, or in parts by lines for a large file),
`workspace_search`, `workspace_write`, `workspace_edit`,
`workspace_delete` and `workspace_move`, which name the workspace, never a folder, and SHALL check on the computer
itself every path they touch.

#### Scenario: A path that leads out of the workspace

- **WHEN** a workspace tool is given `../outside.md`, an absolute path, or a path through a link or junction that
  resolves outside the workspace
- **THEN** it refuses and changes nothing

#### Scenario: A protected file

- **WHEN** a workspace tool would write, edit, move or remove `AGENTS.md`, `CLAUDE.md`, anything in `.git`, Claude's or
  the project's configuration, continuous integration, or a file Windows runs on a double click
- **THEN** it refuses and changes nothing

#### Scenario: Too large

- **WHEN** what is read or written is over the connector's size limits
- **THEN** it refuses with a reason

#### Scenario: A search that would take too long

- **WHEN** `workspace_search` is given text that would be a costly regular expression, or the workspace is large
- **THEN** it searches the text literally and stops within its budget, saying why

#### Scenario: Secrets

- **WHEN** `workspace_read` or `workspace_search` would read `.env` or `.env.local`
- **THEN** it refuses or skips the file, and `.env.example` is still read

#### Scenario: The organization's rules cannot be read

- **WHEN** a workspace tool would change a file and the build's `policy.json` cannot be found or read
- **THEN** it changes nothing and returns a report for IT

#### Scenario: A link put in the way after the checks

- **WHEN** a folder on the way is replaced by a link or junction after the checks and before the change
- **THEN** the change is refused and nothing outside the workspace is touched

#### Scenario: A project plugin's rules

- **WHEN** a project plugin denies `Edit(/prices/**)` and `workspace_write`, `workspace_edit`, `workspace_delete` or
  `workspace_move` names `prices/a.csv` in one of its workspaces, by any name the tool takes
- **THEN** the project plugin's hook denies the call

### Requirement: Of the linked computer's own tools, only an exact list passes

The guard SHALL decide by the tool's name alone, never by a variable such as `CLAUDE_CODE_REMOTE`. Of the linked
computer's own tools it SHALL let through only an exact list of names (docs/hooks.md), and SHALL deny every other one
with a reason that names the connector's tools to use instead. An MCP server's tool through the link SHALL pass as on
the computer, the connector's only by its exact names.

#### Scenario: The linked computer's shell

- **WHEN** `mcp__remote-devices__device_bash` is called with any command, in the cloud or not
- **THEN** it is denied, and the reason names the workspace tools, the version tools, `app_preview` and `app_tests`

#### Scenario: Writes and wider permissions on the computer

- **WHEN** `device_commit_files`, `device_request_folder_access`, `device_request_delete_permission`, a `computer_*`
  tool or `enable__mcp__remote-devices__computer` is called
- **THEN** it is denied

#### Scenario: A name under the plugin's that is not one of the connector's tools

- **WHEN** `mcp__remote-devices__plugin_<plugin>_<plugin>__<name>` is called and `<name>` is not one of the
  connector's tools
- **THEN** it is denied

#### Scenario: An unknown tool of the computer

- **WHEN** a flat name under `mcp__remote-devices__` that is not on the list, or any flat name under
  `mcp__claude-device__`, is called
- **THEN** it is denied

#### Scenario: Another server's tool through the link

- **WHEN** `mcp__remote-devices__<server>__<tool>` is called for another plugin's, a project plugin's or the person's
  own server
- **THEN** the guard lets it through, as it does on the computer

#### Scenario: The computer's own tool under a server's name

- **WHEN** a relayed name's server begins with `computer` or `lcl-` in any case, or one of its parts is a device or
  computer-use tool, such as `mcp__claude-device__lcl-abc__device_bash` or `mcp__remote-devices__computer__left_click`
- **THEN** it is denied, and `…__workspace__bash` is checked as the shell

#### Scenario: Files of the computer through allowed tools

- **WHEN** `device_stage_files` names a path in a `.git` folder or artifacts, or the browser pane is asked for
  `file_upload` or a `file:` address
- **THEN** it is denied, and the preview on `http://127.0.0.1` still opens

#### Scenario: The connector, the browser pane and reading

- **WHEN** a connector tool through the link, a `Claude_Browser__` tool, `get_device_info`, `device_list_dir`,
  `list_devices`, `device_stage_files`, or one of Claude's own stores (`list_artifacts`, `list_legacy_live_artifacts`,
  `create_artifact`, `update_artifact`, `project_memory_read`, `project_memory_write`) is called
- **THEN** the guard lets it through

### Requirement: Claude's own tools keep the local checks

Write, Edit, MultiEdit, NotebookEdit, Bash and the sandbox shell SHALL get the file guard, git in a workspace and the
organization's rules wherever the hook runs. A path SHALL be judged as written and as it resolves through links. An
input the guard cannot read SHALL be refused.

#### Scenario: An executable written in the cloud machine

- **WHEN** Claude writes `start.bat` with Write in a cloud task
- **THEN** it is denied, as on the computer

#### Scenario: A command the guard cannot read

- **WHEN** a shell command is longer than the guard reads
- **THEN** it is denied with a reason that says how to write long content

#### Scenario: A hook input that is not JSON

- **WHEN** a tool call's hook input is empty or not JSON
- **THEN** it is denied, while a prompt or a session with the same input goes on

### Requirement: The hooks start anywhere they run

Every hook SHALL run uv quiet on any Python 3.10 or later, never downloading one, and the build SHALL refuse a `uv`
that is not a command name.

#### Scenario: uv warns about a deprecated variable

- **WHEN** a hook runs where `UV_NATIVE_TLS` is set
- **THEN** nothing of uv's reaches standard error, and the guard's JSON answer is what Claude Desktop shows

#### Scenario: A path for uv

- **WHEN** the configuration sets `uv` to `C:/Program Files/uv/uv.exe`
- **THEN** the build lists it as a configuration error

#### Scenario: The connector from a folder

- **WHEN** the configuration sets `connector_source` to `path`
- **THEN** the hooks still run from the plugin's own copy of the connector

### Requirement: The specialist works through the connector

The skills SHALL check first that the connector answers, guide the person to open Claude Desktop and link the
computer when its tools are missing, read and change a workspace's files only with the workspace tools, never use the
linked computer's own tools for a workspace, name no fixed tool prefix, and open the preview on the computer, never
from the cloud machine.

#### Scenario: The connector's tools are missing

- **WHEN** a task has none of the connector's tools, or a call to one fails
- **THEN** the specialist tells the person, step by step and in plain words, to open Claude Desktop on their computer,
  keep it open and link the computer with + > Devices, and does no workspace work in the cloud machine or with the
  linked computer's tools

#### Scenario: A change to a workspace in a chat in the cloud

- **WHEN** the specialist changes a file of the workspace
- **THEN** it uses `workspace_write` or `workspace_edit`, and a copy in the cloud machine is never taken for the
  workspace

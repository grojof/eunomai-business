# Spec Delta

## Purpose

How the plugin works when a task runs in Anthropic's cloud (the unified Claude experience) and reaches the person's
computer, where the connector and the workspaces are, through Claude Desktop.

## ADDED Requirements

### Requirement: A task in the cloud is not refused

The guard SHALL never block a prompt or a session start, in the cloud or on the computer. A task in the cloud SHALL
NOT be refused for being in the cloud.

#### Scenario: A prompt in a cloud task

- **WHEN** a prompt is submitted in a session where `CLAUDE_CODE_REMOTE` is `true` or `CLAUDE_CODE_REMOTE_SESSION_ID`
  is set
- **THEN** the hook answers no `decision: block` and the prompt goes on

#### Scenario: A session in the cloud that uses this plugin

- **WHEN** a prompt is submitted in a cloud session whose transcript shows this plugin's specialist or its tools, by
  any of their names
- **THEN** the hook adds context for that turn: the connector runs on the person's computer, its tools end in
  `<plugin>__<tool>` whatever comes before, Claude's own shell and files are the cloud machine's, the preview is not
  opened from there, and when the tools are missing the person opens Claude Desktop, keeps it open and links the
  computer with + > Devices

#### Scenario: Any other cloud session

- **WHEN** the transcript does not show this plugin
- **THEN** the hook adds nothing

### Requirement: In the cloud only what reaches the computer is checked

In the cloud, Claude's own tools (Write, Edit, MultiEdit, NotebookEdit, Bash, the sandbox shell), the connector's
tools however relayed, the linked computer's browser and other local servers SHALL pass without the deny rules being
read. The linked computer's own tools (`mcp__remote-devices__<name>` with no further `__`) SHALL be checked.

#### Scenario: Writing a protected file in the cloud machine

- **WHEN** Claude writes `AGENTS.md` or `start.bat` with Write in a cloud task
- **THEN** the hook lets it through, even with an unreadable rules file

#### Scenario: A command on the computer writes a protected file

- **WHEN** `device_bash` runs a command that writes `AGENTS.md`, `.github/`, `.git/` or an executable in a folder
  inside the workspaces folder, or an executable anywhere
- **THEN** it is denied with the same reason as on the computer

#### Scenario: git in a workspace on the computer

- **WHEN** `device_bash` runs a git command that can write, in a folder inside the workspaces folder or with a folder
  the text does not show while the command names a workspace
- **THEN** it is denied; reading commands (`git log`) are not

#### Scenario: The workspaces folder itself

- **WHEN** a command removes, moves or makes the workspaces folder or a workspace's own folder
- **THEN** it is denied: only the connector makes, moves and removes them

#### Scenario: Files written to the computer

- **WHEN** `device_stage_files` or `device_commit_files` names a protected path in a workspace, or names a workspace
  and a relative protected path, or an executable anywhere, or an 8.3 short name
- **THEN** it is denied; the fields are read whatever they are called, and what a file contains is not a path

#### Scenario: The organization's rules

- **WHEN** an organization's `Bash(...)` rule matches a `device_bash` command, or an `Edit(...)` rule matches a path a
  device tool writes inside a workspace
- **THEN** it is denied with that rule's reason; asking for a folder's access is not a write

#### Scenario: A tool of the computer the plugin does not know

- **WHEN** a `mcp__remote-devices__device_*` tool is neither a known reader nor a known writer
- **THEN** it is denied with a reason that says so

### Requirement: The guard knows a workspace by the workspaces folder's name

The build SHALL pass the workspaces folder's name to the guard, and SHALL refuse a `workspaces_root` that does not end
in a plain folder name. In the cloud a path SHALL count as in a workspace when it holds that name followed by one more
folder.

#### Scenario: A root that ends in a variable

- **WHEN** `workspaces_root` is `%USERPROFILE%` or `~`
- **THEN** the build lists it as a configuration error

### Requirement: A hook's reason is the first thing on its output

Every command that starts a hook or the connector SHALL run uv quiet, and in the cloud the hooks SHALL run from the
connector's source with the standard library alone, making no environment.

#### Scenario: uv warns about a deprecated variable

- **WHEN** a hook runs where `UV_NATIVE_TLS` is set
- **THEN** nothing of uv's reaches standard error, and the guard's JSON answer is what Claude Desktop shows

### Requirement: The specialist works through the linked computer

The skills SHALL tell Claude to use the connector's tools whatever their prefix, to check first that the connector
answers, to ask the person to open Claude Desktop and link the computer when its tools are missing, never to do a
workspace's work with the cloud machine's shell, and to open the preview on the computer, never from the cloud.

#### Scenario: The connector's tools are missing

- **WHEN** a task in the cloud has none of the connector's tools
- **THEN** the specialist asks the person, in plain words, to open Claude Desktop on their computer, keep it open and
  link the computer with + > Devices, and does not improvise in the cloud

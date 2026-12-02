# Design

## Context

See proposal.md, *Why*. The guard runs as a command hook; in the unified experience hooks run in the cloud machine of
every chat, while the connector runs on the person's computer and is relayed to the task by Claude Desktop. The
linked computer's tools and their inputs are known only from logs and community reports.

## Goals / Non-Goals

**Goals:** keep protecting what can touch the computer; never stop a chat because of the plugin; keep reasons visible.

**Non-Goals:** confining what Claude does in Anthropic's cloud machine; a project plugin's own deny rules on the
linked computer's tools (its workspaces are known only on the computer).

## Decisions

| Decision | Why | Rejected |
|---|---|---|
| Claude's own tools pass in the cloud, with no rule read | They act on a machine with nothing of the person's; hooks run in every chat, so a rule there would reach every conversation | Applying the file guard and the rules there: it would stop unrelated chats and protect nothing |
| The linked computer's tools are mapped onto the computer's checks (`device_bash` as the sandbox shell, file tools by every path in their input) | One set of rules, tested; the fields are not documented, so every string but contents is read as a path | Waiting for documentation: until then the computer would be unguarded |
| A workspace is known by the workspaces folder's name, passed by the build | The register of workspaces is on the computer, out of the hook's reach | Asking the connector over the link: a hook cannot call a tool |
| An unknown `device_*` tool is denied; names that read (`list`, `read`, `get`...) pass | A tool that may write on the computer is refused until known | Allowing unknown tools |
| The workspaces folder and a workspace's folder are not made, moved or removed by a command | Only the connector creates and registers them | Nothing: a `rm -rf` of a workspace would pass the file rules |
| `uv -q` everywhere; in the cloud the hooks run in start.py's process from the source | A uv warning hid the reason; a fresh machine per chat would install the connector's packages before every first tool | Hooks through the connector's environment in the cloud |
| The template's hook decides nothing in the cloud | It cannot know its workspaces there; eunomai-business's guard covers every workspace | Refusing the cloud as before |

## Risks / Trade-offs

- [The device tools' names or fields differ from the reports] → unknown tools are denied; validation H29 notes them.
- [`device_bash` may run in a device VM, not the computer] → it is checked as the computer either way (H29).
- [A command names no workspace and shows no folder] → like the sandbox shell, it is text; `version_save` still
  restores protected files and stops executables.
- [Desktop closed or the computer not linked] → the tools are missing; the skill asks the person to open and link (H31).
- [Team documentation mentions only folders and applications] → whether plugins' local servers are relayed on Team is
  H27, observed once on 2026-12-02.

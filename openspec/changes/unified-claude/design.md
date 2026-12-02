# Design

## Context

See proposal.md, *Why*. The guard runs as a command hook; in the unified experience hooks run in the cloud machine of
every chat, while the connector runs on the person's computer and is relayed to the task by Claude Desktop. The
linked computer's tools were observed in Claude Desktop 18.19841.1's app bundle and logs and in community reports; they
are not documented.

## Goals / Non-Goals

**Goals:** a business user in a chat in the cloud is as protected as in Cowork on the computer; never stop a chat
because of the plugin; keep reasons visible.

**Non-Goals:** confining what Claude does in Anthropic's cloud machine; letting the linked computer's shell through in
any form (that would take a new decision answering decision 7); ruling other MCP servers' tools through the link (they pass as on the computer).

## Decisions

| Decision | Why | Rejected |
|---|---|---|
| A workspace's files change only through the connector's workspace tools, whose checks run on the computer | The connector sees the real disk, resolves links and knows the register of workspaces; a hook in the cloud sees only text | Checking the linked computer's file tools by the text of their input: an independent review found it bypassable |
| Of the linked computer's own tools only an exact list of names passes, and every other one is denied with a reason that names the connector's tools; MCP servers' tools through the link pass as on the computer, the connector's by exact name | A tool renamed or added is a refusal, not a way in | Letting unknown tools through until documented; allowing `device_bash` for reading |
| The guard decides by the tool's name, never by `CLAUDE_CODE_REMOTE` | A variable says where the hook runs, not what the tool touches | Deciding by the variable, as the first version did |
| Claude's own tools keep the local checks wherever the hook runs | By name they are the tools that write on the computer in Cowork and Claude Code; in the cloud machine no workspace is registered, so only what is refused everywhere applies | Letting them through in the cloud by the variable |
| Hooks on any Python 3.10 or later, never a download; `uv -q`; `uv` a command name | The cloud machine could not download a pinned Python and every message was blocked; a uv warning hid the reason; a path of the computer does not exist there | A pinned Python for hooks; a configurable path for uv |
| The skills use the workspace tools everywhere, and name no fixed prefix | One way on the computer and in the cloud; the same tool has different prefixes | Own file tools on the computer and workspace tools only in the cloud |

## Risks / Trade-offs

- [The linked computer's names or behaviour change] → unknown names are denied; validation H29 and H33 record them.
- [Hooks do not run in some sessions (a community report on the Windows app's "legacy mode")] → the workspace tools'
  checks and the save's hold without hooks; H35.
- [Desktop closed or the computer not linked] → the tools are missing; the skill guides the person to open and link
  (H31).
- [Team documentation mentions only folders and applications] → whether plugins' local servers are relayed on Team is
  H27, observed on 2026-12-02.
- [The connector does not know a project plugin's own deny rules] → the project plugin's hook checks every path the
  workspace tools name; where hooks do not run (H35) they do not hold for those tools.
- [A file larger than one answer (100 KB)] → `workspace_read` gives it in parts by lines (`next_line`), a line at a
  time, and `workspace_search` finds a place in it, literally and within a budget of time, bytes and files; only a
  file over 20 MB or not UTF-8 text is not read, and of a line longer than an answer only its start (`line_cut`).
- [What is read in a task in the cloud leaves the computer] → `.env` files are never read or searched.
- [Between the check for links and the write, a link could be planted (a time-of-check gap)] → the write goes through
  a temporary file and a replace inside the checked folder, and `version_save` checks everything again; still open.
- [`device_stage_files` copies the computer's files into the cloud machine] → it is a read; reads are not ruled by the
  guard, and what the link reaches is what the person connected.

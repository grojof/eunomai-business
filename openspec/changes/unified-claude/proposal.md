# Proposal

## Why

The unified Claude experience was turned on by default for Team on 2026-12-01, and separate chat and Cowork retire on
2027-02-01. In it every task runs in a virtual machine in Anthropic's cloud ("there's no option to run them locally")
and reaches the person's computer only through Claude Desktop, which links the computer. Decision 1 refuses a task
in the cloud, so from now on the plugin would refuse every task. On a Team computer (Claude Desktop 6.28899.6, MSIX),
observed on 2026-12-02: the desktop app started the plugin's connector on the computer and relayed its 23 tools to a
cloud session (`[localMcpBridge] announcing ...: 23 tool(s)`); the plugin's hooks ran in the cloud machine with
`CLAUDE_CODE_REMOTE=true`, and a deprecation warning of uv's on standard error was shown instead of the guard's
reason. Sources: [docs/sources.md](../../../docs/sources.md#the-unified-claude-experience).

## What Changes

- **New decision 20, superseding decision 1's refusal of the cloud** (AGENTS.md direction "Only Cowork tasks on the
  user's computer"): a task in the cloud is accepted; it reaches the connector, the workspaces, git and the preview
  through the linked computer, with Claude Desktop open. The connector still runs only on the computer.
- **The guard** never blocks a prompt or a session. In the cloud, Claude's own tools (Write, Edit, Bash, the sandbox
  shell) act on the cloud machine and pass; the linked computer's tools (`mcp__remote-devices__device_*`) are
  checked as the computer's own shell and file tools: file guard, git and `.git`, the organization's deny rules, and
  the workspaces folder itself. A device tool it does not know is refused. A session that uses the plugin is told,
  each turn, how to work in a linked task.
- **Matchers** add the linked computer's tools and the connector's tools as the link relays them, anchored.
- **Every reason visible:** `uv -q` in every hook and connector command; in the cloud the hooks run from the source
  with the standard library, without installing the connector's packages in each chat's machine.
- **Build:** the guard receives the workspaces folder's name; `workspaces_root` must end in a plain folder name.
- **Skills:** the person uses «Claude» in Claude Desktop with the computer linked and the app open; no fixed tool
  prefix; the cloud machine's shell is never the workspace; the preview opens on the computer.
- **Project-plugin template:** its hook no longer refuses the cloud; it decides nothing there.
- **Diagnostics:** the hook log and the connector's environment report what a linked task shows.
- **Docs, validation checks H27–H31, run-the-validation, CHANGELOG 0.4.0.**

## Capabilities

### New Capabilities

- `linked-cloud-tasks`: how the plugin behaves when a task runs in Anthropic's cloud and reaches the person's
  computer through Claude Desktop: what the guard lets through, what it checks, what it tells Claude, and what the
  skills ask of the person.

### Modified Capabilities

(none: there are no specs under `openspec/specs/` yet)

## Impact

- `connector/src/eunomai_business/guard.py`, `hook.py`, `probe.py`, `connector/start.py`
- `plugin/hooks/*.template`, `plugin/.mcp.json.template`, `tools/build.py`
- `plugin/skills/specialist*/SKILL.md`, `validate-*`
- `templates/project-plugin/` (guard, hook and server commands, README)
- Docs: decisions, AGENTS.md, architecture, hooks, barriers, configuration, IT guide, compliance, sources, validation
- Owners must keep *Computer access* on; people keep Claude Desktop open with the computer linked.

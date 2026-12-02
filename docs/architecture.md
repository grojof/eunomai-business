---
type: explanation
title: Architecture
description: "How eunomai-business is split into plugin, local connector and build tool, what is generic and what depends on the git hosting, and what is planned."
tags: [architecture, git, sign-in]
audience: [it, developers]
related: [decisions.md, barriers.md]
---

# Architecture

How eunomai-business is split, what is generic and what depends on a particular server. Each part is marked
**built** or **planned**.

## At runtime

Three places are involved. Claude works inside Cowork's sandbox; the local connector runs on the user's
computer, outside it; the organization's servers stay inside the corporate network. The workspace folder is the
only thing the sandbox and the connector share.

```mermaid
flowchart LR
    user([Business user])
    subgraph computer["User's computer"]
        subgraph sandbox["Cowork sandbox"]
            claude["Claude<br/>file tools, shell"]
        end
        workspace[("Workspace folder<br/>clone of the repository")]
        connector["Local connector<br/>sign-in, versions, barriers"]
        store[("Encrypted sign-in records")]
        browser["Browser"]
    end
    subgraph org["Organization's network"]
        idp["Identity provider<br/>Entra ID, git server"]
        git["Git server"]
    end
    reviewer([IT reviewer])

    user --> claude
    claude -- "edits files" --> workspace
    claude -- "MCP tools" --> connector
    connector -- "saves, sends" --> workspace
    connector --> store
    connector -- "opens sign-in" --> browser
    browser --> idp
    connector -- "HTTPS, user's token" --> git
    reviewer -- "reviews pull requests" --> git

    classDef action fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef safeguard fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef data fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef external fill:#f3f4f6,stroke:#6b7280,color:#111827
    class claude,browser action
    class connector safeguard
    class workspace,store data
    class idp,git external
```

### A task in the cloud

In the unified Claude experience the brain is in the cloud and the hands are on the computer: the task runs in a
machine in Anthropic's cloud, and touches the person's computer only through the connector, which Claude Desktop, open
on the computer, starts there and relays to the task through the linked computer
([decision 20](decisions.md#20--a-task-in-the-cloud-reaches-the-computer-through-claude-desktop)). Claude's own shell
and files are the cloud machine's: nothing there is the person's, and nothing written there reaches the computer.

```mermaid
flowchart LR
    user([Business user])
    subgraph cloud["Anthropic's cloud: the brain"]
        claude["Claude<br/>its own shell and files"]
        guard["Guard hook<br/>by tool name"]
    end
    subgraph computer["User's computer: the hands"]
        desktop["Claude Desktop<br/>open, computer linked"]
        connector["Local connector<br/>workspace tools, versions,<br/>preview, sign-in"]
        workspace[("Workspace folder")]
        browser["Browser"]
        shell["The computer's shell<br/>and file tools"]
    end
    git["Git server"]

    user --> claude
    claude -- "every tool of the link" --> guard
    guard -- "connector's tools,<br/>browser pane, read-only" --> desktop
    guard -. "denied" .-> shell
    desktop -- "starts, relays" --> connector
    connector -- "reads, writes, checks" --> workspace
    connector -- "preview, sign-in" --> browser
    connector -- "HTTPS, user's token" --> git

    classDef action fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef safeguard fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef data fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef external fill:#f3f4f6,stroke:#6b7280,color:#111827
    classDef halt fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    class claude,browser,desktop action
    class connector,guard safeguard
    class workspace data
    class git external
    class shell halt
```

| Tools the task has | Act on | The guard |
|---|---|---|
| The connector's, through the link (`workspace_*`, `version_*`, `app_*`, sign-in) | The computer, through the connector and its barriers | Pass, by their exact names |
| Other MCP servers' tools through the link: the browser pane (`Claude_Browser__*`), other plugins, project plugins, the person's own servers | Where those servers act, as on the computer | Pass: the guard never rules other servers' tools. Except a name that is the computer's own under a server's (a server `computer…` or `lcl-…`, a part `device_*` or `computer*`), denied; `workspace__bash`, checked as the shell; and the browser pane's `file_upload` or a `file:` address, denied |
| Tools that only read on the computer, or copy its files into the cloud machine (`get_device_info`, `device_list_dir`, `list_devices`, `device_stage_files`); Claude's own stores (artifacts, project memory) | Read on the computer; Anthropic's side | Pass, by their exact names; `device_stage_files` only with paths, none in a `.git` folder, and never with artifacts |
| The linked computer's shell, writes and permissions (`device_bash`, `device_commit_files`, `device_request_folder_access`, `device_request_delete_permission`), computer use (`computer_*`), any other of the computer's own tools | The computer, outside the connector | Denied, with a reason that names the connector's tools to use instead |
| Claude's own (Write, Edit, Bash) | The cloud machine | Checked as everywhere: by name they are the tools that write on the computer in Cowork and Claude Code |

## How a version reaches a pull request

The user asks for a change in plain language; Claude edits the files and calls the connector, which does every
git operation and enforces the barriers.

```mermaid
sequenceDiagram
    actor User as Business user
    participant Claude as Claude (Cowork)
    participant Connector as Local connector
    participant Git as Git server
    actor IT as IT reviewer

    User->>Claude: Describe the change
    Claude->>Connector: version_create
    Note over Connector: never on the main branch
    Claude->>Claude: Edit files in the workspace
    Claude->>Connector: version_save
    Note over Connector: hooks off, .git/config checked
    Claude->>Connector: version_send
    Note over Connector: refused unless the audit allows what is saved
    Connector->>Git: Push the version (HTTPS, user's token)
    Claude->>Connector: version_propose
    Connector->>Git: Open the pull request
    Git-->>IT: Review, then merge into main
```

## Several people, several computers

Each version belongs to one person: its name ends with their account, which the connector writes
(`alta-de-pedidos--jdoe`). The main branch is the only thing people share, and what reaches it has been reviewed.

| Situation | What happens |
|---|---|
| Two people on one project | Each works on their own versions; neither can send to the other's. When one is merged, the other's next `workspace_update` brings it in |
| Both changed the same page of knowledge | Joined line by line when their changes are on other lines; otherwise, and for any other file, it stops for IT |
| One person, another computer | `version_continue` lists their versions on the server and brings the chosen one; back on the first computer, `workspace_update` catches up first |
| Saves on two computers, not sent from one of them | Stops for IT: both are kept |

## Bringing the latest changes

`workspace_update` decides on its own, and stops whenever it is not certain. The full rules are in
[barriers.md](barriers.md#bringing-the-latest-changes).

```mermaid
flowchart TD
    start([workspace_update]) --> keep["Save unsaved changes<br/>(new version if on main)"]
    keep --> fetch["Fetch the server's branches"]
    fetch --> where{"On the main branch?"}
    where -- yes --> ff{"Fast-forward<br/>possible?"}
    ff -- yes --> moved["Back up, then move to the<br/>latest main branch"]
    ff -- no --> stop
    where -- no --> elsewhere{"Own version sent further<br/>from another computer?"}
    elsewhere -- yes --> catch["Back up, catch up with it<br/>(checked like a send)"]
    catch --> saved
    elsewhere -- no --> saved{"Anything saved<br/>in the version?"}
    saved -- no --> moved
    saved -- yes --> accepted{"Version accepted?<br/>in main, or its PR merged"}
    accepted -- yes --> retire["Back up, back to the main<br/>branch, retire the version"]
    accepted -- no --> clean{"No file changed on both sides,<br/>or only pages, on other lines?"}
    clean -- yes --> combine["Back up, add the latest<br/>main changes to the version"]
    clean -- no --> stop["Stop: nothing changes<br/>user message + report for IT"]

    classDef action fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef decision fill:#f3e8ff,stroke:#9333ea,color:#581c87
    classDef safeguard fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef halt fill:#fee2e2,stroke:#dc2626,color:#7f1d1d
    class keep,fetch,catch action
    class where,elsewhere,saved,ff,accepted,clean decision
    class moved,retire,combine safeguard
    class stop halt
```

## Sign-in

Once per provider, and again only if the stored record is lost or revoked. Refreshing an expired token needs no
browser.

```mermaid
sequenceDiagram
    participant Connector as Local connector
    participant Browser
    participant IdP as Identity provider

    Connector->>Browser: Open the authorization page (PKCE challenge, state)
    Browser->>IdP: User signs in (single sign-on when available)
    IdP-->>Browser: Redirect to 127.0.0.1 or localhost with a code
    Browser->>Connector: Code and state, on the loopback port
    Connector->>IdP: Exchange the code with the PKCE verifier
    IdP-->>Connector: Access and refresh tokens
    Note over Connector: stored encrypted per user and provider, never shown to Claude
```

## Pieces

| Piece | What it is | Status |
|---|---|---|
| Plugin (`plugin/`) | What Claude Desktop installs: the connector's launch settings, the `specialist` skill with one skill per stage (`specialist-understand` to `specialist-deliver`), the `review-skills` skill and the file guard hook, plus validation skills and measurement hooks when diagnostics are on. Built per organization from its configuration | Built |
| Local connector (`connector/`) | A Python program started with `uv run --frozen` on the user's computer. Claude talks to it through MCP; it runs outside Claude's sandbox ([decision 1](decisions.md#1--a-local-connector-on-the-users-computer)) | Built |
| Build tool | `tools/build.py`: organization configuration + source → `<plugin_name>.zip`, after validating the configuration | Built |
| Bill of materials | `tools/sbom.py` → `connector/sbom.cdx.json`, regenerated whenever `connector/uv.lock` changes | Built |
| Maintenance | GitHub workflows: tests (Linux, Windows) started by hand and for each dependency update, the whole suite having run on a computer before each push; a weekly dependency update (`tools/update_dependencies.py`) | Built |
| Tests | `connector/tests/`: sign-in, workspaces, versions, updates, barriers, the file guard, the dependency check and audit, the hooks, the build and the tool list, against a fake git server (`uv run --frozen --group dev pytest` in `connector/`). Those marked `preview` start real processes with uv | Built |

## Connector modules

| Module | Does | Depends on |
|---|---|---|
| `auth` | Sign-in with any OAuth 2.0 provider (authorization code + PKCE, loopback redirect), token refresh | Standard OAuth 2.0; nothing server-specific |
| `store` | Keeps sign-in records encrypted per user | The operating system (DPAPI on Windows, keyring elsewhere) |
| `gitops` | Workspaces, versions, save points, sending, pull requests | Standard git over HTTPS (dulwich); pull requests and reviews through `hosting` |
| `hosting` | The git hosting's own API: open and update a pull request, find a version's, read its reviews | One interface, one class per platform: Gitea; GitHub and GitLab refused until they have their class |
| `server` | Exposes the tools to Claude (MCP over stdio): `sign_in_*`, `whoami`, `sign_out`, `workspace_*` (the workspace's files included: `workspace_files`, `workspace_read`, `workspace_search`, `workspace_write`, `workspace_edit`, `workspace_delete`, `workspace_move`), `version_*`, `specialist_settings`, `dependency_check`, `dependency_audit`, `app_preview`, `app_preview_stop`, `app_tests`, `project_request`, `project_request_done`, `project_request_withdraw`; `diag_*` only with diagnostics. Turns every stop into a plain message for the user and a report for IT | MCP |
| `preview` | `app_preview`, off by default: the saved version in a temporary folder, audited, run through uv on 127.0.0.1, found again by any connector, with its whole process tree stopped on request and after 60 minutes ([barriers](barriers.md#the-preview-on-the-persons-computer)) | uv; a job object on Windows, a process group elsewhere |
| `project_tests` | `app_tests`, off by default: the project's tests on the person's computer through the preview's watcher, gate and environment, the whole suite or only some test files where the project declares `some`; counts and at most ten failures back, the output kept for IT | As `preview` |
| `watcher` | What owns a preview: a detached process with the standard library alone, which starts its steps, holds its tree, enforces the limit and cleans up | A job object on Windows |
| `support` | The stop: the user's message, IT's report, the e-mail link (RFC 6068, one function for every message to IT) | — |
| `project_request` | A request for a new project: a fixed message for IT in the organization's documentation language, shown on a page in the person's browser that copies it and starts the e-mail (`message_page`), and a copy kept, pending until the project is cloned or the request is withdrawn ([decision 15](decisions.md#15--a-business-person-never-creates-a-repository)) | — |
| `settings` | The specialist's settings: languages, the organization's context and skills, where code may be written, and what a project declares, the preview included | — |
| `deps` | `dependency_check`: which package version may be used; `dependency_audit`: every package a workspace pins | PyPI, npm and OSV public APIs; the source repositories' web addresses |
| `guard` | The file guard: the PreToolUse hook, and the rules `version_save` enforces | — |
| `hook` | Measurement hook (diagnostics only): logs each tool call and denies two guard-test markers | — |
| `probe` | Diagnostic measurements (`diag_environment`, `diag_reach`) | — |

## Facts the design relies on

- **The workspace is named by its path.** Under the current MCP protocol (`2026-07-28`) the client does not share
  its folders with the connector (roots are deprecated), so the connector cannot discover the folder selected in
  Cowork. It keeps workspaces in its own folder and returns their path; in a local Cowork session on Windows,
  Claude's file tools and the connector see the same path. A task opened without the folder asks Cowork for it and
  carries on (H23).
- **Per-user data lives in `%LOCALAPPDATA%\<plugin_name>`** (`eunomai-business` by default), not in `CLAUDE_PLUGIN_DATA`, which points inside
  each task's folder and does not outlive the task. Claude Desktop installed as a Windows package (MSIX) redirects
  that folder for the processes it starts unless it already exists ([where](data-on-computers.md)).
- **A task in the cloud reaches the computer through Claude Desktop.** In the unified experience every task runs in
  Anthropic's cloud; the cloud machine cannot reach private addresses, so the internal git servers, the workspaces
  and the preview are reached only through the connector, relayed by the linked computer, with Claude Desktop open
  ([sources](sources.md#the-unified-claude-experience)). Such a task has no folder of the workspace: the workspace
  tools name it in each call (H27, H32 in [validation](validation/hypotheses.md)).
- **No fixed tool names.** On the computer the connector's tools are `mcp__plugin_<plugin>_<plugin>__<tool>`;
  relayed to a task in the cloud they were seen as `mcp__remote-devices__<server>__<tool>`. The guard matches every
  form, anchored, and lets through, of what the link relays, only the exact names it knows; the skills use the names a
  task lists.
- **Decided by name.** A hook receives the tool's name in every case; a variable such as `CLAUDE_CODE_REMOTE` says
  where the hook runs, not what the tool touches. The guard decides by the name alone.
- **Full paths.** Claude Desktop starts local servers in a fixed folder (the system folder under a Windows-package
  install): the connector's command is `uv`, found on the `PATH` IT set or at the absolute path the build was given;
  its arguments are absolute (`${CLAUDE_PLUGIN_ROOT}`); uv reads no project or configuration from the folder it
  starts in (`--no-project --no-config`, an explicit `--python`).

## What is tied to a git hosting

| Part | Today | Generic? |
|---|---|---|
| Clone, send, branches, save points | Standard git over HTTPS | Yes |
| Git sign-in | OAuth 2.0 public client with PKCE; user endpoint and login field configurable | Yes in principle; tested only with Gitea |
| Sending the token | HTTP basic auth (login + OAuth token) | Works with Gitea; to be checked per hosting |
| Pull request, its merged state, its reviews | Through `hosting.Hosting`: Gitea's API (`/api/v1/repos/.../pulls`, the 250 most recently updated) | One class per platform; Gitea's is written. Without it, an accepted version is recognized only by its history (not after a squash merge) |
| Check that the token only goes to the git host | Compares the repository's origin (scheme, host, port) with the `userinfo_url` origin | Works when both share an origin (Gitea); GitHub uses a separate API host |

The platform is the build's `platform` setting ([configuration](configuration.md#the-git-hosting-platform)).
GitHub, GitHub Enterprise and GitLab need their class of `Hosting`, written against their official API and tested
against a real server; until then the build refuses them, so no organization ships a plugin that would fail when a
person proposes a version. The token check and the sign-in rows above are the other parts to look at for them.

## Hooks

Hooks run on the user's computer in Cowork, not in its sandbox: through Git Bash if installed, PowerShell otherwise.
In a task in the cloud they run in Anthropic's machine, with uv there and any Python 3.10 or later it finds, never a
download: they use the standard library only and make no environment. Every command runs uv quiet (`-q`), so nothing
of uv's comes before a hook's reason ([hooks and rules](hooks.md#what-ships)).

**Built: file guard** (`eunomai-business-guard`, in every build). A PreToolUse hook on the file tools (`Write`,
`Edit`, `MultiEdit`, `NotebookEdit`) and the shell (`Bash`, `mcp__workspace__bash`) that denies, with a reason
Claude can act on:

| Kind | Files | Where | Why |
|---|---|---|---|
| Executables | `.bat`, `.cmd`, `.ps1`, `.vbs`, `.lnk`, `.exe`, `.jar`, `.chm`, `.msi` and other files Windows runs, installs or follows on a double click | Everywhere Claude writes | The files are on the user's computer: a double click would run what the sandbox wrote |
| Project context | `AGENTS.md`, `CLAUDE.md` | In workspaces | IT keeps them; the specialist reads the project's context from the server ([decision 8](decisions.md#8--the-projects-context-belongs-to-it)) |
| Configuration | `.claude/`, `.mcp.json`, `.git/`, the project's declaration (`.eunomai/`), and continuous integration (`.gitea/`, `.github/`, `.forgejo/`, `.gitlab-ci.yml`...) | In workspaces | They configure Claude, the repository, or what runs on IT's servers |

A path is a workspace's when one of its folders has a registered workspace's name. Names Windows treats as the
same file count as protected too: trailing dots and spaces, alternate streams (`run.bat::x`), 8.3 short names.
The guard is set to `onFailure: "block"`: a guard that cannot run stops the write instead of letting it through.

From the shell it also denies git commands that can write in a workspace, and anything that writes or removes inside
its `.git`: the sandbox cannot delete what git leaves there, and the next save stops
([hooks and rules](hooks.md#git-from-the-sandbox-shell)).

`version_save` enforces the same rules on the host, where the sandbox cannot reach: every path must be valid on
Windows and stay inside the workspace; context and configuration files go back to how the last save point has them
(matched regardless of case, never through a link); adding or changing an executable stops the save (removing one
is allowed); and the tree actually committed is checked again, so a file written in the meantime undoes the save
point. A prototype page is saved only with a Content-Security-Policy that loads nothing from other sites. The hook
keeps dangerous files off the computer; the save keeps them out of the repository.

**What the link relays** (`mcp__remote-devices__…`) is decided by name ([the list](hooks.md#what-the-linked-computer-relays)).
An MCP server's tool (`<server>__<tool>`) passes as on the computer, except a name under the plugin's that is not one
of the connector's tools. Of the computer's own tools only those that read, copy a file into the task, or use
Claude's own stores pass; its shell, the tool that writes to its disk, the requests for wider permissions, computer
use and any unknown one are denied with a reason that names the connector's tools to use instead. A workspace's files change through the connector's workspace tools, whose checks run on the
computer itself, where the disk and the register of workspaces are, and hold whether or not a hook ran
([barriers](barriers.md#a-workspaces-files-through-the-connector)).

**Claude's own tools** are checked wherever the task runs, by the rules above. In a task in the cloud they act on the
cloud machine, where no workspace is registered, so only what is refused everywhere applies there: an executable, a
`Bash` rule. A path is followed through links before it is judged, and an input the guard cannot read (no path, a
command longer than 100,000 characters) is refused, never skipped.

**Built: measurement hooks** (diagnostics only): they log each tool call and deny two guard-test markers (H9).

**Built: organization rules** (`deny` in the build's configuration). After the fixed rules above, the guard
applies IT's rules, written like Claude Code's permission rules: `Bash(<command>)` anywhere, `Edit(<path>)` in
workspaces. They add to the fixed rules and can never remove them ([hooks and rules](hooks.md),
[decision 12](decisions.md#12--organization-rules-in-claude-codes-permission-syntax-applied-by-the-guard)).

**Planned:** default rules for common sensitive files (`.env`, keys, certificates, credential files) in the
example configuration.

**Limits:**

- A hook sees a shell command as text: a plain write to a protected name is caught, a command built to hide it
  is not. The save repeats the check for the repository; nothing repeats it for the disk.
- Script sources that Windows opens with an interpreter (`.js` through Windows Script Host, `.py` through the
  Python launcher) cannot be refused without refusing every web application. Disabling Windows Script Host on
  business users' computers is an operating-system control for IT ([barriers](barriers.md#what-eunomai-business-does-not-protect)).
- The guard reduces mistakes and casual exposure; the real boundary for secrets is not putting them where Claude
  works.

## Plugin per project

eunomai-business holds what is valid for everyone; a project brings its own capabilities (tools over its data,
procedures that use them, hooks for its own folders) as a **project plugin** that depends on eunomai-business, and
its context in `AGENTS.md` ([decision 10](decisions.md#10--a-base-that-holds-for-everyone-projects-bring-their-own-capabilities)).
A project plugin's hook cannot undo eunomai-business's deny; its own hooks act only on its project's workspaces, where
they also check every path eunomai-business's workspace tools name, and its tools carry their own limits. Like every hook, its rules prevent mistakes; the permission is the git server's (see
[project-practices.md](project-practices.md#who-can-read-and-change-what)). In Cowork it loads only while eunomai-business is
on (H10, [research](../research/project-plugin/README.md)). It is made from a
[template](../templates/project-plugin/README.md): a local server with the project's tools, a hook for its deny rules,
and a skill ([decision 11](decisions.md#11--project-plugins-from-a-template-a-project-declares-its-own-development)).

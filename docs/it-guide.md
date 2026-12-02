---
type: how-to
title: Setting it up, for IT
description: "Everything IT does, in order: its computer, the git server, the sign-in clients, the plugin, the organization's template, projects from requests, reviews, deployment and keeping it all up to date. Each step links to the page that holds the detail."
tags: [it, setup, guide]
audience: [it]
related: [configuration.md, project-practices.md, data-on-computers.md]
---

# Setting it up, for IT

The order IT follows, once, and then for each project. Each step says what to do and links to the page that holds the
detail; nothing here repeats a setting's description.

```mermaid
flowchart LR
    s[1-3 · Computer, git server,<br/>sign-in clients] --> p[4 · Build and publish<br/>the plugin]
    p --> t[5 · The organization's<br/>template]
    t --> n[6 · A project<br/>from a request]
    n --> r[7 · Review what<br/>is proposed]
    r --> d[8 · Deploy]
    d --> u[9 · Keep it up to date]
    classDef step fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    class s,p,t,n,r,d,u step
```

## 1. IT's computer, and people's

| Who | Needs |
|---|---|
| IT | git, [uv](https://docs.astral.sh/uv/) and the connector's Python through it (`uv python install`, in `connector/`); Edge or Chrome to run a template's browser tests; a clone of this repository and of [eunomai-business-app-base](https://github.com/grojof/eunomai-business-app-base) |
| People who use it | Claude Desktop on a Team or Enterprise plan, open while they work, with the computer linked to their chats in «Claude» (the unified experience, where tasks run in the cloud; the owner keeps *Computer access* on), or Cowork on the computer where it still exists; uv, deployed by IT; nothing else: no git, no Python. See [what users need](configuration.md#what-users-need-on-their-computer) and [installing uv in an organization](configuration.md#installing-uv-in-an-organization) |

## 2. The git server

On Gitea (the platform this version supports; GitHub and GitLab are refused until each has its own code):

1. **An organization** for the applications, which owns the template and every project.
2. **People cannot create repositories** in it: IT creates each project from a request (step 6). Members get write
   access to their own project only.
3. **The OAuth application** for the plugin's sign-in: [Gitea (`git`)](configuration.md#gitea-git).
4. **An account for IT's tools**, owner of the organization, and a token for `tools/new_project.py`, kept in a file
   only IT reads (`header_file`). The token creates repositories in the organization from the template, commits a
   file, protects `main`, adds a collaborator and changes a repository's settings: give it write access to
   repositories and to the organization. Check it with `--dry-run` (step 6) before the first real project.
5. **Actions:** with no runner, `actions: false` in `new_project.local.json` turns them off in each project; with
   one, require approval for workflows from people's branches ([checks on the server](project-practices.md#checks-on-the-server)).

## 3. Directory sign-in (optional)

Only if the validation's directory checks are wanted: [Entra ID (`directory`)](configuration.md#entra-id-directory).
The applications themselves never sign people in: their identity proxy does (step 8).

## 4. Build and publish the plugin

1. `config.example.json` to `config.local.json`, filled in: [settings](configuration.md#settings). At least the git
   provider; for applications, `app_preview`, `app_tests`, the organization's context and skills, and
   `dependency_exceptions` with the three packages the base needs (`colorama`, `httpx2-jsfetch`, `execnet`).
2. `python tools/build.py` writes `dist/<plugin_name>.zip`. Several plugins for one organization (applications,
   web): [variants](configuration.md#several-plugins-on-one-computer).
3. Publish the zip to the Claude organization (an Owner, *Organization settings*), or upload it on one computer to
   try it: *Customize → Plugins → Upload plugin*.
4. **A new version:** build again and publish the new zip in its place. On each computer the connector's Python
   environment lives in `%LOCALAPPDATA%\<plugin_name>\environments`, outside the plugin's folder, so Claude
   Desktop can replace or remove the plugin while the connector runs ([data on computers](data-on-computers.md)).
5. **Tell whoever runs the computers' endpoint protection.** The first start of each plugin version writes a new
   Python environment, `python.exe` included, under `%LOCALAPPDATA%\<plugin_name>\environments\` (with Claude
   Desktop installed as a Windows package, under `%LOCALAPPDATA%\Packages\Claude_<id>\LocalCache\Local\`), and runs
   it at once, started by `uv` from a hook or from Claude Desktop. Behaviour-based protection can flag that as
   suspicious. Where it does, an exclusion for that folder and uv's cache, or a rule for uv's own signed executable,
   is that team's decision; the folder holds only the locked packages the audit allows.
6. **For the unified Claude experience** (Team, on by default since 2026-12-01), an Owner checks once:

   | Setting | Why |
   |---|---|
   | *Computer access* on | When off, tasks in the cloud cannot use a person's linked computer, and the connector, the workspaces and the preview are there |
   | Trusted devices, if the organization limits them, include the people's computers | A computer that cannot be linked cannot be reached |
   | People told to keep Claude Desktop open and to link the computer with **+ > Devices** | The connector starts with Claude Desktop; with it closed a task cannot reach the computer |
   | `uv` in the configuration is a command name on the system `PATH`, never a Windows path | The hooks also run in Anthropic's cloud machine, on the uv Anthropic puts there; a path of the computer does not exist there, and the build refuses one |

   **Know this before making the plugin Required:** hooks run in every chat of the unified experience, so for a
   person who has the plugin the linked computer's shell (`device_bash`), its writes (`device_commit_files`), the
   widening of its permissions and computer use are refused in every chat in «Claude», not only in the plugin's, and
   the organization's `Bash` rules reach Claude's own shell in every chat's cloud machine. Other MCP servers' tools,
   other plugins' and project plugins' included, pass as on the computer. A workspace changes only through the
   connector ([decision 20](decisions.md#20--a-task-in-the-cloud-reaches-the-computer-through-claude-desktop)).

   **Settings of Claude Desktop that touch this** (from its changelog and app bundle, v18.19841.1;
   [sources](sources.md#the-unified-claude-experience)):

   | Setting | What it does here |
   |---|---|
   | `allowManagedHooksOnly: true` in managed settings | Switches the plugin's hooks off: do not set it |
   | `allowedWorkspaceFolders` with `mode: ro` | Limits Claude's own file tools on the computer, not the linked computer's shell (`device_bash`): it does not replace the guard |
   | The organization capability `device_tools_enabled` | Read by the app; no documented switch for it. Ask Anthropic before relying on it |
   | Hooks in some interactive sessions in the cloud | They do not always run ([anthropics/claude-code#107077](https://github.com/anthropics/claude-code/issues/107077), open; H35): the connector's own checks are what always holds |
   | A call through the link | The server limits it (`local_mcp_rpc_timeout_ms`, about 60 s). The connector's tools answer within that: a search stops after 20 s; `app_preview` and `app_tests` answer within 40 s with `starting` or `running` and are called again in the same turn, so a 12-minute test run finished through the link in a validation run. That shows many short calls work, not that one call may last longer |

## 5. The organization's template

Made, never edited by hand: the base plus the organization's layer (brand, languages, CI).

1. **The layer**, a small repository of its own: `layer.toml` and `files/`
   ([an organization's template](https://github.com/grojof/eunomai-business-app-base/blob/main/docs/base/specification.md#an-organizations-template)).
2. **The template repository**, in the organization, created once with a `main` branch, marked as a template
   (*Settings → Template repository*), with `main` protected.
3. **Make it**, from a clone of the base at the version wanted, into a clone of the template repository:
   `uv run --frozen python tools/make_template.py --layer <layer> --out <template clone> --ref <tag or commit>`.
   It runs the template's own tests and writes `.template-source`.
4. **Audit it** with the organization's exceptions, from this repository:
   `uv run --project connector --frozen python tools/audit.py <template clone>`. A template the audit blocks blocks
   every project made from it.
5. **Publish it** through a pull request in the template repository, reviewed like any change.

## 6. A project from a request

A person's request reaches IT by e-mail, from a page the plugin opens for them.

1. `new_project.example.json` to `new_project.local.json`: the server, the organization, the template, the token's
   file, Actions and `main`'s protection ([creating a project from the template](project-practices.md#creating-a-project-from-the-template)).
2. Save the e-mail as it arrived, then
   `python tools/new_project.py --request <file> --title "<Application name>" --dry-run`, and again without
   `--dry-run`. It creates the repository from the template, commits the application's name, protects `main`, sets
   merged branches to be deleted, gives the requester write access (their git account must exist), turns Actions off
   where there is no runner, checks it all, and prints the reply for the requester. Add `--static` for a
   [static project](project-practices.md#a-static-project): the request says which kind the person asked for, and IT
   decides.
3. Reply with that text, and the answers to the request's open questions.

## 7. Review what is proposed

The specialist sends a pull request with a fixed summary ([what the reviewer receives](guided-flows.md#what-the-reviewer-receives))
and, below it, the connector's own checks, which the model does not write: the dependency audit, whether `main`
declares the project static, the last whole-suite run of the tests on the person's computer for that commit, and what
the application knows. That block is always the
last one; a summary cannot use its heading. Anything it quotes from the pages (a tag, a path, a requirement's name)
is shown as code, cut short: it was written by the assistant, and the block only points at it.

| Check | Where |
|---|---|
| The summary's *Not settled* and *Skipped* say nothing IT cannot accept | The summary |
| What the business said is filed: context, words, decisions, open questions; assumptions IT can accept; roles, no names | The diff of `docs/`, and *Not settled* |
| The tests passed **for this commit** | *Checks by the connector*; the whole output stays on the person's computer, `<data>\tests\` |
| The audit allowed it | *Checks by the connector* |
| *Knowledge*: the pages of each kind and the requirements, with what to look at: tags outside the organization's vocabulary, a kind's tag on another `type`, requirements with no source line, requirements built on an assumption (each one IT accepts, or asks the person to settle), files the check did not read. *Nothing to look at* says only that none of these was found; the counts say whether anything was filed | *Checks by the connector*, then the diff of `docs/` and `openspec/` |
| Nothing outside the project's place: the base's files, `.eunomai/project.toml`, the CI | The pull request's files |
| Access rules and personal data as agreed | The specs in `openspec/` and their tests |
| The tests run where IT runs them | CI, or the suite on IT's computer: `uv run --frozen python tools/test.py` |
| *Declared static* **yes**: the version brings no database, migrations, identity, sessions or server routes, and the export ends with no reasons | *Checks by the connector*, the diff, and the export on IT's computer: `uv run --frozen python tools/export_static.py <folder>` |

Merge it, or ask for changes in the pull request: the person brings them back to the specialist.

## 8. Deploy

[Deployment](https://github.com/grojof/eunomai-business-app-base/blob/main/docs/base/deployment.md) in the base: the
server's needs, `uv sync` and the migration, the settings, a service unit and the identity proxy in front, with its
headers and roles from groups.

A static project is deployed as files: what the export wrote in `<folder>/site/`, served at the root of a host of
its own, behind the same sign-in proxy as any application, with every header in `<folder>/headers.json`. There is
no application process, database or settings to run; the proxy still decides who may open it.

## 9. Keep it up to date

| What | How |
|---|---|
| This repository's and the base's dependencies | A weekly workflow opens a pull request; IT reviews and merges it |
| The organization's template | Step 5 again, from a newer base |
| An application | From the newer template: `tools/update_application.py --template <template repository> --check`, then without `--check`: a branch with the template's change merged and the application's kept, for a pull request. Add to its description a line `Note-for-people: <what it means to them, in their words>`, such as "Your application has the organization's new look. Nothing to do.": merged, it is what the people working on the application are told ([updating an application](https://github.com/grojof/eunomai-business-app-base/blob/main/docs/base/specification.md#updating-an-application)) |
| The plugin | Step 4 again |

## 10. When the connector writes to IT

The connector stops where going on could lose someone's work or let through what it checks, and the specialist offers
the person an e-mail to IT with the report already written: the problem and the facts it needs, such as the workspace
and its folder, the version and its commit, the files or packages involved, and the connector's version. Before an
update moves anything, it keeps where each branch was in `refs/eunomai/backup/<time>/<branch>`.

| The report says | What IT does |
|---|---|
| The version and the main branch changed the same files | The connector joins two edits of one page of knowledge when they are on other lines; it never joins code, or the same lines, by itself. In the workspace's folder, on the version: a branch where it is now (to come back to), then `git merge --no-commit origin/<main>`. Git's own three-way merge often joins them with no conflict (an update of the template and the person's text in different places of a file): read the result, resolve what it could not, run the application's tests, commit. Then the person asks for the latest again; what arrived is in the folder already, so tell them the note IT wrote for that change. To have fewer of these: the base's `tools/update_application.py --check` names, before a template's update reaches the main branch, the versions on the server that change the same files |
| The version on the server has changes this computer does not have, or diverged from its copy on the server | Compare both in the folder; keep the person's work in one of them. Never resolve on the server a version that has saves not sent yet (`git log origin/<version>..<version>` in the folder): the two copies would diverge again |
| The dependency audit refused a version | If the main branch already changed what the project uses, the specialist brings it in first (the answer says `newer_on_main`). If not, a newer allowed version of the package, from the template or in the application |
| A protected or executable file, or a malformed object, in a saved version | Something wrote in the version outside the specialist's saves: look at that commit in the folder before anything else, and never send it as it is |
| The workspace changed during an update, or its local main branch diverged from the server | The person tries again once. A local main branch with commits the server lacks: keep them on a branch, then move main to the server's |
| Untracked files in the way | Files on disk the update would overwrite: move them aside, and ask for the latest again |
| No common history, or a main branch rewritten on the server | The project's history changed on the server: bring the person's commits across on top of the new main branch |

## 11. Uninstalling

[Data on computers and servers](data-on-computers.md#uninstalling): what stays on a computer and how to remove it.

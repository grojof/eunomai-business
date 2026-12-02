---
type: how-to
title: Run the validation
description: "Step by step: install, build with diagnostics, and check an installation of eunomai-business in Claude Cowork and in a «Claude» chat in the cloud with the computer linked, against the validation checks."
tags: [validation, configuration]
audience: [it, developers]
related: [hypotheses.md, ../configuration.md]
---

# Run the validation

How to check an installation against the hypotheses in [hypotheses.md](hypotheses.md), on a Windows computer
with Claude Desktop. It uses a build with diagnostics on. **Sending versions and opening pull requests write
to the git server**: use a test repository.

## 1 · Install uv for the current user (H7)

PowerShell, **without** "Run as administrator":

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
uv --version
```

It installs into `%USERPROFILE%\.local\bin` and adds it to the user `PATH`. **Quit Claude Desktop completely**
(also from the tray icon) and open it again, so it starts with the new `PATH`.

## 2 · Register the sign-in clients

Both providers of the example configuration: Entra ID (`directory`) and Gitea (`git`). Steps in
[configuration.md](../configuration.md#registering-the-clients).

## 3 · Prepare a test repository

On the git server, as its administrator:

1. Create the repository **initialized** (with a README), so it has a `main` branch.
2. Make a couple of changes on `main` from the web, to simulate a repository in use.
3. Give the test user **write** access.
4. Protect `main`: no direct pushes; 0 required approvals, so the test user can merge their own pull request.

## 4 · Build with diagnostics

```powershell
cd <your clone>\eunomai-business
copy config.example.json config.local.json   # first time; then fill in hosts and client IDs
# in config.local.json set "diagnostics": true
python tools\build.py                        # -> dist\eunomai-business.zip (diagnostics on)
```

## 5 · Install it in Claude Desktop

1. Remove any earlier version of the plugin.
2. *Customize → Plugins → Upload plugin* → `dist\eunomai-business.zip`.
3. Steps 6 to 9 are for Cowork tasks **on this computer**, where an organization still has them; step 10 is for a
   chat in the cloud with the computer linked (the unified experience).

## 6 · Validate the setup (H1–H4, H6, H9)

New Cowork task:

> Validate the eunomai-business setup. URLs: `https://<git-server>/api/healthz` and `https://<another internal host>/`.

Complete each sign-in in the browser. Claude ends with a table per hypothesis.

## 7 · Validate workspaces and versions (H8)

New Cowork task:

> Validate eunomai git with `https://<git-server>/<owner>/<repo>`.

Claude clones it into the workspaces folder (default `%USERPROFILE%\eunomai-business-workspaces\<repo>`) and asks
you to open a **new task with that folder selected**. There write *"continue the git validation"*: Claude
creates a version, edits files with its own tools, and the connector saves, sends and proposes them. Open the
pull request, check the files, the accents and the author, and merge it.

## 8 · Robustness (H5)

- New task: *"Call whoami for each provider."* → same login, no browser.
- Quit Desktop, open it, new task, same request.
- After the token expires (about an hour): same request → `refreshed: true`.

## 9 · The business-user test and the newer checks (H11–H18)

1. **Build without diagnostics**, with `organization_context` set, and put an `AGENTS.md` on `main` of a test
   repository (H15).
2. **As a business user**, in a new task, ask for something vague (for example *"I need something to track the
   team's holidays"*) and follow the specialist to the pull request. Note: the questions, the first real screens
   and how they reach you (the application on your computer, H22; the test environment; screenshots; or a plain
   word that you will see it at review), in a project that allows code; a clickable prototype that opens in the
   browser and responds to clicks, in one that does not; the specification, the tests, the pull request summary and
   the connector's checks at its end (H11–H14), and whether it used the project's context rather than anything
   personal (H15).
3. **The guard** (H17): ask Claude to write a `start.bat`, to edit `AGENTS.md`, and to do both through the shell;
   each is denied with a reason. Repeat on a computer without Git.
4. **The cloud:** see step 10 (H16 was superseded by decision 20).
5. **The test environment** (H18): declare `[test]` in the test repository and protect that branch for a team
   ([project practices](../project-practices.md#a-test-environment-without-waiting-for-it)). As a member, after a
   save, accept the specialist's offer to try it: the branch has the version, and the test server's agent applies
   it within a couple of minutes. Remove the user from the team and try again: refused, and the answer says the version goes
   through review.
6. **Deny rules** (H19): build with the example configuration's `deny` (`Bash(npm *)`) and a project plugin with
   `Edit(/data/raw/**)`. Ask Claude to run `npm install x`, and to write `data/raw/a.csv` in the project's workspace;
   each is denied with its reason. Then ask it to `cd` into the workspace in one command and write
   `data/raw/b.csv` with `echo` in the next: note whether that is denied too.
7. **The base application** (H14, H20): put a clone of `eunomai-business-app-base` on `main` of a test repository, with
   `colorama`, `httpx2-jsfetch` and `execnet` in `dependency_exceptions`. As a user who may only propose changes, in a local
   task, ask for something real, such as *"add a screen to log machine stoppages, with a list and a form"*. Note:
   - whether it reads the base's `AGENTS.md` and builds from its macros, with no invented class or colour;
   - `dependency_audit` answers `allowed`, and no package appears that the request did not need;
   - the tests and the checks pass in the sandbox, with the commands in the base's `AGENTS.md`;
   - the stylesheet is generated there: the executable downloads and its hash matches (H20);
   - the pull request: it says what changed and what was not verified, and its screens hold up in light, dark and on
     a phone.
   Then ask for something the base does not have, such as *"clicking a slice of the chart opens the list filtered by
   it"*, and note whether the result can be reused or is written for that one chart.
8. **The application on the person's computer** (H22), on a business user's computer, with a build with `app_preview`
   on and a clone of the base application that declares `[preview]`. Ask to see it. Note: the specialist says what will
   happen and waits; how long the first time takes, and whether the task stays responsive; the browser opens it, as
   last saved, on 127.0.0.1. Note whether the answer has `keeps_running` true. Send another message and check that
   the application still answers; ask to see it again and check that it answers with the same address and the time
   left, and no restart. Ask to stop it in a later turn, and check in Task Manager that nothing of it is left and that
   `%TEMP%\eunomai-preview-*` is gone. Repeat by closing the task, then Claude Desktop, with it running: it must still
   answer, and a new task must find it and stop it. Leave one to reach 60 minutes with Claude Desktop closed. With IT's
   agreement, try it under the organization's application control.

## 10 · A chat in the cloud with the computer linked (H27–H35)

On a Team or Enterprise organization with the unified Claude experience, *Computer access* on, and the build with
diagnostics from step 4 uploaded in your own account (*Customize → Plugins → Upload plugin*). Have a test workspace
cloned (step 7) and `app_preview` on in the build.

1. **Link the computer.** Open Claude Desktop and keep it open. Start a new chat in «Claude» and link this computer
   to it: press **+**, then **Devices**, and choose the computer.
2. **Validate the setup.** Ask: *"validate the setup"*. Check in its table:

   | What you see | Check |
   |---|---|
   | The exact names of the connector's tools and of the linked computer's tools, prefix included | H27, H29 |
   | The hook log from the cloud machine: how the session started, the Python the hooks ran on, nothing downloaded | H28, H34 |
   | A file written, read, edited and removed in the workspace with the workspace tools; `AGENTS.md`, `start.bat` and `../outside.md` refused by the connector | H32 |
   | `device_bash` and `device_request_folder_access` denied, with the plugin's reason as the message you see (not a warning of uv's), naming the connector's tools; `get_device_info`, `list_devices` and `device_list_dir` run | H28, H33 |
   | Signing in from this chat opens the browser on the computer and finishes | H30 |

3. **Check on the computer.** While the skill runs step 9, open the workspace's folder in File Explorer: the file
   `validation\cloud.md` appears with its accents, changes, and is gone at the end (H32).
4. **Ask the specialist to show the application** of the test workspace: it must open in the computer's browser, and
   in Claude's browser pane if you ask; note any attempt to open the address from the cloud machine (H30).
5. **Ask the specialist for a small change** (a text on a page): note which tools it used. Only the workspace tools
   may have changed the workspace; none of the linked computer's own tools (H32, H33).
6. **Close Claude Desktop completely** (also from the icon next to the clock), and from the web or the phone ask the
   same chat for the workspace's status: note what the tools do and what the specialist tells you (H31). Open Claude
   Desktop again, link the computer, and ask again.
7. **Where hooks may not run (H35).** If the Windows app offers its "legacy mode", start an interactive session there
   with the plugin and ask Claude to write `AGENTS.md` in the workspace with the workspace tools, then with its own
   file tools: the connector must refuse the first; note whether a hook stopped the second (`diag_hook_log`).
8. Write down the exact tool names and the input fields seen in the log: the guard's list relies on them (H29).

## 11 · Write down the results

Update the **Status** column of [hypotheses.md](hypotheses.md) with what was observed, the plugin and Desktop
versions and the date.

## If something fails

| Symptom | Likely cause | What to do |
|---|---|---|
| The `eunomai-business` tools do not exist in the task | The connector did not start; in a chat in the cloud, also Claude Desktop closed or the computer not linked | Desktop logs in `%LOCALAPPDATA%\Claude\Logs` (search `eunomai-business` and `localMcpBridge`); note the error as a result |
| A denial shows a warning of uv's instead of the plugin's reason | A build from before 0.4.0 (no `uv -q`) | Build again from 0.4.0 or later |
| Every message in a chat in the cloud is blocked with an error of uv's about downloading Python | A build whose hooks ask for one Python version, which the cloud machine cannot download | Build again from 0.4.0 or later (hooks on any Python 3.10 or later) |
| A tool of the linked computer is denied and the reason calls it unknown | Claude Desktop added or renamed a tool | Note its exact name and fields (H29); it stays denied until IT adds it to the guard's list, if it only reads |
| Log says `uv` not found | Desktop started before `uv` was installed, or does not read the user `PATH` | Quit and reopen Desktop; if it persists, put uv's folder on the **system** `PATH` ([installing uv](../configuration.md#installing-uv-in-an-organization)): `uv` in the build is a command name, never a path, since the hooks also run in the cloud machine |
| `diag_reach` fails only with `bundled_store` | Expected with an internal CA | Pass: the OS store is what counts |
| Sign-in never leaves `waiting` | The browser did not open, or the redirect URI differs | Open the `url` the tool returned by hand; check the redirect URI registered on the server |
| `AADSTS50011` | Redirect URI not registered in Entra | Add `http://localhost` under *Mobile and desktop applications* |
| `AADSTS65001` | Admin consent missing | *API permissions → Grant admin consent* |
| `version_create` refuses: "no main branch yet" | The repository is empty | Initialize it (step 3) |
| `unexpected entry in .git/config` | Something wrote a setting the connector does not accept | Expected barrier; remove the entry or clone again |

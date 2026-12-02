---
name: validate-git
description: Validate {{PLUGIN}} workspaces end to end (H8) - clone a repository with the local connector, then edit files through it, save and send them as a version (branch) and propose it with a pull request, without Git installed. Only present in builds with diagnostics enabled. Use when the user asks to validate git, run the git test or the H8 test.
---

# Validate workspaces and versions (H8)

Reply in the language the user writes in; keep tool names, hypothesis numbers and error texts as they are.
Never print tokens. Never run `git commit`, `git push` or any command that changes the repository from a shell:
every change goes through the connector's `workspace_*` and `version_*` tools. Report error texts verbatim.

## Part A · Join the repository (any task)

1. `whoami("git")`. If not signed in: `sign_in_start("git")`, then `sign_in_status("git")` until
   it is no longer `waiting`.
2. `workspace_list`. If the repository is not there, `workspace_clone(repo_url)` (ask for the URL if the
   user did not give it). Note `path`, `branch`, `head`, `files`, `empty_repository`, `remote_branches` and `main_branch`.
   If `empty_repository` is true, stop: the repository must be initialized with a `main` branch by whoever
   manages it before versions can be created.
3. Tell the user: start a **new task** in Cowork with the folder `path` selected as the working folder, and
   write there "continue the git validation" (in their language). Stop here unless that folder is already shared
   with this task. In a chat that runs in the cloud with the computer linked there is no folder to select: go on in
   this chat, naming the workspace in each call.

## Part B · Version, save, send, propose (in a task with the workspace folder selected, or the chat in the cloud)

The workspace's files are read and changed only with the connector's workspace tools (`workspace_files`,
`workspace_read`, `workspace_write`, `workspace_edit`), never with the linked computer's shell or file tools.

4. `workspace_files(workspace)`. In Cowork, also list the selected folder with your own file tools, note the path
   **you** see for it, and compare it with the connector's `path` from `workspace_list`. Note the names of the tools
   you used.
5. `version_create(workspace, "test/<yyyymmdd-hhmm>")` with the current date and time.
6. With `workspace_edit`, add one line at the end of an existing file (`README.md` if there is one); with
   `workspace_write`, create `validation/hello.md` with three lines that include accented characters (for example:
   "Prueba de guardado", "Año, canción, pingüino", the date).
7. `workspace_status(workspace)`: the connector must list exactly the files you created or changed, and
   `crlf_in_changed_files` must be empty.
8. `version_save(workspace, "eunomai validation: first save point")`. Note `commit` and `files`.
9. `version_send(workspace)`. Note `web_url`.
10. `version_propose(workspace=<workspace>, title="eunomai validation: proposal from Cowork", description="<one line saying what changed>")`.
    Give the user the pull request `url` and ask them to open it, check the changes, the accents and the author,
    and merge it if they agree.
11. Read-only observation, only in Cowork, where your shell sees the folder: `git -C <your path> log --oneline -3`. Report the output or the
    error as it is. Nothing else in git from the shell: most of it writes into `.git`, which the sandbox then cannot
    clean, and the guard denies it.
12. `version_save(workspace, "nothing")` again: expected `saved: false` (nothing changed).

## Part C · After the pull request is merged (H8f)

13. When the user says the pull request was merged: `workspace_update(workspace)`. Expected: `status`
    "updated", `branch` is the main branch, `retired_version` is the version, and the files from the pull request
    are in the folder. Show the user only `user_message`.
14. `workspace_update(workspace)` again: expected "up_to_date".

## Report

One table: step, what was observed, pass / fail. Then a verdict on each part of H8:

| # | Part | Passes when |
|---|---|---|
| H8a | Claude's edits through the workspace tools are what the connector sees | step 7 lists exactly the edited files, no CRLF |
| H8b | Version and save point without Git installed, sent with the sign-in token | steps 5, 8 and 9 succeed |
| H8c | Text survives intact | accents correct and LF line endings on the server (the user confirms in step 10) |
| H8d | The sandbox and the host do not trip over each other's `.git` | step 11 output, or "no shell" (a chat in the cloud) |
| H8e | A user joining a repository in progress proposes changes through a pull request | step 2 clones `main` with its files; step 10 opens the pull request against `main` |
| H8f | After the merge, the user is brought back to the updated main branch on their own | step 13 as expected, step 14 up to date |

Facts only; mark anything inferred as inferred.

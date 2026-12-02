# Changelog

## 0.4.0 (2026-12-02)

Tasks in the cloud reach the person's computer through Claude Desktop, and touch it only through the connector
([decision 20](docs/decisions.md#20--a-task-in-the-cloud-reaches-the-computer-through-claude-desktop)). The unified
Claude experience, on by default for Team since 2026-12-01, runs every task in Anthropic's cloud; up to 0.3.0 the
guard refused any such task, so from now on it would have refused every one. On a Team computer, Claude Desktop
started the connector and relayed its tools to a task in the cloud, and the guard's refusal was hidden behind a
warning of uv's.

**Publish this version before people move to «Claude».** Owners keep *Computer access* on; people keep Claude Desktop
open and link the computer to the chat with **+ > Devices**. `uv` in the configuration must be a command name on the
system `PATH`: the build now refuses a path.

- **A workspace's files through the connector:** new tools `workspace_files`, `workspace_read` (whole or in parts, by lines), `workspace_search`, `workspace_write`,
  `workspace_edit`, `workspace_delete` and `workspace_move`, which check on the computer itself that a path stays in
  the workspace (no link followed), is not a protected file, an executable or a path the organization's `Edit` rules
  deny, and is within the size limits; text only, line endings kept. The specialist uses them everywhere: in a chat in
  the cloud nothing of the workspace is in Claude's machine.
- **The guard decides by the tool's name,** never by `CLAUDE_CODE_REMOTE`. Of what the linked computer relays
  (`mcp__remote-devices__…`, `enable__mcp__remote-devices__…`, `mcp__claude-device__…`), the connector's tools pass by
  their exact names, other MCP servers' tools pass as on the computer (other plugins, project plugins, the browser
  pane), and of the computer's own tools only an exact list passes: those that only read, copy a file into the task, or
  use Claude's own stores. Its shell (`device_bash`), `device_commit_files`, the requests for wider permissions,
  computer use and any unknown flat name are denied, with a reason that says what to use instead.
  Claude's own tools are checked as everywhere; a path is followed through links, and an input the guard cannot read
  is refused. It never blocks a prompt or a session. Hooks run in every chat, so for people who have the plugin this
  holds in all their chats, and the organization's `Bash` rules reach Claude's own shell in every chat's cloud
  machine.
- **Hooks in the cloud machine:** they run on any Python 3.10 or later uv finds there, never a download (a pinned
  version could not be downloaded, uv exited 2 and every message was blocked), and uv quiet (`-q`) in every hook and
  connector command, so the guard's reason is what Claude Desktop shows.
- **A session that uses the plugin** is told each turn in the cloud that the connector is on the computer, that a
  workspace changes only through the workspace tools, and how to link the computer when the tools are missing.
- **The specialist** checks the connector first with `workspace_list`; when it is missing, guides the person step by
  step to open Claude Desktop and link the computer; never names a fixed prefix for a tool; never works in the cloud
  machine or with the linked computer's tools instead; opens the preview on the computer, never from the cloud.
- **Project-plugin template:** its hook checks the same wherever it runs (in the cloud machine no workspace is
  registered, so it denies nothing there) and refuses input it cannot read; `uv` a command name; `uv -q` in its
  commands. Its server's tools pass in a linked task, as other servers' do.
- **After the final review and a validation run on a person's computer:** the search is literal, never a regular
  expression (one took 16 s on 27 characters and held the connector), and stops after 20 s, 100 MB or 20,000 files,
  saying so; a read goes a line at a time (two lines of a 20 MB file took 680 MB), each path once, and reads nothing
  once the call's share is spent; results give the column and the text around the place; lines are counted at `\n`
  only; `.env` files and files with a second hard link are never read or searched; a line past the end says
  `past_end`. The diagnostic hook's log records the Python and Claude Code versions and the start time in the cloud
  too, and `validate-setup` reports H6 as not applicable in a chat in the cloud.
- **After an independent review of this version:**
  - a project plugin's hook checks every path eunomai-business's `workspace_write`, `workspace_edit`,
    `workspace_delete` and `workspace_move` name (both of a move) against the project's rules; they reached Claude's
    own tools but not those, on the computer too;
  - of the names the link relays, a server named after computer use or `lcl-`, or with a part that is a device or
    computer-use tool, is denied; `workspace__bash` is checked as the shell; `enable__…` is compared without case;
  - `device_stage_files` only with paths, never from a `.git` and never with artifacts; the browser pane never gets
    `file_upload` or a `file:` address;
  - the workspace tools change nothing when the organization's rules cannot be found or read, and check the way again
    right before acting, so a link put there after the checks stops the change;
  - a tool call whose hook input is not JSON is denied (each hook command names its event); a byte order mark and
    UTF-8 on any code page are read; both path fields of a write are read, `NotebookEdit`'s `file_path` included (also
    in `rules.py`, as on 0.3.0);
  - protected too: `.vscode/`, `.husky/`, `.gitmodules`, `.npmrc`, and `.rdp`, `.iqy`, `.sct`, `.wsc`, `.website`,
    `.pyw`; `package.json` and `node_modules` are not, since applications need them; device names with superscript
    digits, `CONIN$`, `CONOUT$` and spaces before the extension are refused;
  - the hooks always run from the plugin's own copy of the connector, also when the connector runs from
    `connector_path`. There is no limit on how much the workspace tools write over many calls.
- **Diagnostics:** the hook log and its SessionStart line say how a session in the cloud started and where the log is;
  `diag_environment` reports the program that started the connector and whether it started in the system folder.
  `validate-setup` checks the workspace tools and the link's tools in a chat in the cloud; `validate-git` changes
  files with the workspace tools.
- **Validation:** H16 superseded; H27–H35, with step 10 of the guide.

**Found on the way.** An independent review of a first version of this release, which checked the linked computer's
shell and file tools by the text of their input, found it could be bypassed: a command that shows no folder, a path
as the link mounts it, a link to a workspace, a check that relied on `CLAUDE_CODE_REMOTE`, only `device_*` names
covered, and `device_bash` running whatever its text did not reveal. That version was replaced by the exact list and
the workspace tools before release. The names and behaviour of the linked computer's tools were then observed in
Claude Desktop 18.19841.1's app bundle and logs; they are not documented (H29). A community report says plugin hooks do
not run in some sessions of the Windows app's "legacy mode" (H35): the connector's own checks are the protection that
always applies.

## 0.3.0 (2026-11-19)

A project may be static: pages exported as files and served behind the sign-in proxy with no application process,
for tools that work in the browser and keep nothing ([decision 19](docs/decisions.md#19--a-project-may-be-static-exported-pages-with-no-application-server)).

**Update the connector before any project uses the key.** Connectors up to 0.2.6 read `static` as an unknown key in
`[development]` and allow no code in that project. Publish this version to everyone first, then declare it.

- **`static` in `[development]`** of `.eunomai/project.toml`: `true` or `false`. It gives no permission of its own
  (`static = true` with `code = false` writes nothing); any other value is not valid and allows no code.
  `specialist_settings` returns `development.static`.
- **The connector's checks** on every pull request say whether `main` declares the project static, or that its
  `[development]` is not valid.
- **The specialist**, on a static project, builds no database, migrations, identity, sessions, forms that save,
  uploads or server routes; the result is the template's export, and its tests read the exported pages. When it
  understands a new project, it asks whether it is static or needs a server.
- **The request for IT** carries that answer as a fixed line, in its three languages, when the person settled it.
- **`tools/new_project.py --static`** adds `static = true` to `[development]` in the commit that names the
  application, before `main` is protected, and checks it after. The template's declaration is checked first, in a
  dry run too, so a template that cannot say it stops nothing half-way. The tool says when the request asked for the
  other kind; IT decides.

## 0.2.6 (2026-11-17)

An accepted proposal is recognized however IT merges it. In Cowork, IT squashed a proposal and deleted its branch;
the person, told so, asked for the latest and was stopped for IT, as if the project and the version had changed the
same files.

- **A proposal is found by its branch even once deleted.** Gitea then names the pull request's head
  `refs/pull/<n>/head` and keeps the branch only in its label; the connector looked at the first alone, found no
  proposal, and a squash or a rebase leaves no trace in the history. It reads both now, and the test server behaves
  as Gitea does.
- **What was saved after the accepted proposal is kept.** A save after sending, or the automatic one before bringing
  the latest, used to stop for IT as well: it now goes on top of the project, measured from what was accepted, and
  the version goes on for its next proposal. Its old, accepted proposal is no longer reported as the version's.
- **Dependencies,** from the weekly update (#80): anyio 4.16.0, pydantic 2.14.2, pydantic-core 2.50.2 and
  python-multipart 0.0.33. None fixes a published advisory.

## 0.2.5 (2026-11-16)

Several people on one project, and one person on several computers.

- **A version is one person's.** The connector ends every new version's name with `--` and the signed-in account
  (`alta-de-pedidos--jdoe`). Two people with the same goal no longer make the same version, nobody's connector sends
  to another's, and IT sees whose each one is. A name with another account at its end is never sent. Versions made
  before keep working where they were made.
- **Going on from another computer.** `version_continue` lists the person's versions on the server and brings the one
  they choose, as last sent, or as saved here if this computer has more; never with unsaved changes, never someone
  else's, and checked by the rules of a save before any of its files is written. Back on the first computer,
  `workspace_update` catches up first; saves on both computers, one of them not sent, stop for IT.
- **Pages both people changed are joined.** When the version and the main branch changed the same page of knowledge
  (the application's own `docs/` pages and `openspec/`) on lines that do not meet, `workspace_update` joins them and
  says which (`combined`). The same or neighbouring lines, and any other file, still stop for IT. The join is the
  connector's own, a few lines of the standard library: the merge library dulwich would use is GPL-2.0.
- **The specialist** goes on with a version when the person speaks of work already started, and keeps the change's
  name without the account.

## 0.2.4 (2026-11-14)

Loose ends from the Cowork sessions: what a preview says about its end is what is certain, a deleted project leaves
nothing behind, and the suite is a little quicker.

- **When a preview ends.** Where Claude holds the preview in its own job, the person was told it stops when the task
  ends; in Cowork, previews outlived tasks the person had deleted, since Claude closes that job, not the task. It now
  says what is certain: it runs until they say stop, or the hour ends, and closing Claude may end it sooner.
- **A deleted project is forgotten.** A workspace whose folder is gone stayed in the connector's registry, with its
  previews' state and kept data, its tests' output and its kept audit. Listing the workspaces now forgets it and
  removes them; one whose preview still runs waits until it ends.
- **The clock-bound tests four at a time** in `tools/test.py`: three runs in a row passed, about 110 s against 150 s.
- **A test that read a refused preview's cleanup at the instant** of the answer now waits for it: the cleanup runs
  in the background and, on a busy computer, ends a moment later (it failed twice that way, never on a quiet one).

## 0.2.3 (2026-11-14)

The person is no longer told the assistant has gone when it is only starting again. Cowork starts the connector again
for every message, and the turn can begin before it connects: Claude is told its tools are "no longer available, do
not search for them", and some models said so to the person (anthropics/claude-code#105219; 9 times in 27 messages,
measured on Windows, with the connector connecting about 0.8 s after each message, notice or not).

- **In the plugin's sessions only, a line for each message.** The guard, already run before every message, looks in
  the session for the specialist or the connector's tools; there, and nowhere else, it tells Claude in that same turn
  that the notice is the restart, and that searching for the tools by name waits for them. Other Cowork tasks get
  nothing.
- **Or the connector loaded upfront, if the organization chooses.** `connector_always_load` (off by default) declares
  it `alwaysLoad`: its tools are in every request and every message waits for it, in every Cowork task, about 3,650
  tokens and a second each.
- **The preview inside Cowork too.** When it opens in the person's browser, the specialist says it can also be seen
  inside Cowork, and opens it there if they ask.

## 0.2.2 (2026-11-14)

From the same application built with two models: a proposal never reaches IT without its summary, the specialist asks
about the life of what an application keeps and enforces the rules it hears, and the guide says which model to use.

- **The summary for IT is required.** A model called `version_propose` with the summary under another name; the
  connector ignored it, as MCP ignores unknown arguments, and IT received a pull request with nothing but the
  connector's checks. `description` is now required and never empty: a call without it is an error the model corrects,
  and the skills name it.
- **The life of the main thing.** Both models built loans that could lend one tool twice at once: neither had asked
  what must never happen. Understand now asks for the states of what the application keeps, what moves it and what
  must never happen, and shows them in "what I understood"; Build enforces each confirmed rule where the data is
  written, with its test, or lists it as not settled.
- **Which model.** The guide recommends Claude Sonnet at medium effort for the specialist, from that comparison.

## 0.2.1 (2026-11-14)

What IT sends reaches the person before anything else, and Claude's restart of the connector each turn is no longer
taken for a lost connection. Found in a Cowork session the day 0.2.0 came out.

- **Changes from IT come first, said by the connector.** The specialist opened the preview straight away, so the
  person saw an older version and never the note IT wrote for them. `specialist_settings` now says whether the main
  branch has changes this version does not (`latest_changes.waiting`), and `app_preview` says it too
  (`latest_changes_waiting`, and a sentence in the message the person reads): the facts come from the server,
  whatever the model remembers. The preview still opens, so a person whose update stopped for IT keeps seeing their
  application meanwhile.
- **The restart at each turn.** Claude stops the connector at the end of each turn and starts it at the next, and at
  the start of a turn may say its tools are no longer available and not to search for them. The specialist believed
  it and told the person the assistant had gone, two seconds before the connector answered. The skill and the
  connector's instructions now say what that message is: load the tools by their exact names and use them; only a
  call that fails means the connector is not answering.
- **The e-mail to IT** is given as the link the connector returns, never rewritten (it reached a person as
  `https://mailto`).
- **IT's guide** says how to join, on the person's computer, a version and a main branch that changed the same file,
  and how to see it coming before a template's update is merged.

## 0.2.0 (2026-11-14)

The organization says which words its knowledge is filed under, and IT sees in each pull request what departs from
them; the connector runs on the newest Python with full support, named in one place.

- **The organization's vocabulary for knowledge** ([decision 16](docs/decisions.md#16--an-applications-knowledge-lives-in-its-repository-by-kind)).
  A new setting, `knowledge_tags`, holds the organization's closed list of tags (its departments, processes,
  systems), each with what it means: at most 100, since the specialist reads it in every session. The build refuses a
  malformed tag, a repeated one or a kind's own. `specialist_settings` returns it as `organization.tags`, and the
  specialist tags each page of knowledge with its kind and the tags that apply, never one outside the list.
- **Knowledge in the connector's checks.** Every pull request now reports, below the dependency audit and the tests,
  what the application knows, read from the commit the server holds: the pages of each kind, the requirements in force
  and those still in a change, and what to look at: tags outside the vocabulary (with none set, any tag beyond the
  kind's), a kind's tag on another `type` or two kinds on one page, requirements with no source line, requirements
  built on an assumption, and files the check did not read. It reports and never refuses, and a check that cannot run
  says so. What it quotes from the pages was written by the assistant, so it is shown as short code spans, without
  control characters; and a summary can no longer use the heading of the connector's block.
- **Python 3.14** ([decision 17](docs/decisions.md#17--the-newest-python-with-full-support)). The connector moves
  from 3.12, which since its bug-fix stage ended receives security fixes only, to 3.14, the newest version with every
  fix that has been out long enough for every compiled package it locks to publish wheels for it. The version is
  written once, in `connector/.python-version`, checked by the build: the build writes it into the plugin's commands,
  and the connector's start and the tests read it there. The lock changes only its wheels; no package changes
  version. The project-plugin template does the same with `server/.python-version`. Where IT pre-installs uv's Python
  on people's computers, it deploys 3.14 before publishing the new plugin, and keeps 3.13 while applications still
  declare it.
- **Status lines without version numbers** in the README and the extensions page: the changelog says what each
  version brought.
- **opentelemetry-api 1.45.2** in the connector's lock and the project-plugin template's
  ([GHSA-mf5v-w3w3-f6cg](https://github.com/advisories/GHSA-mf5v-w3w3-f6cg), a denial of service through a quadratic
  parse of `traceparent`, moderate). The connector does not parse incoming traces, so it was not reachable here; the
  lock follows the fix anyway.

## 0.1.6 (2026-11-13)

What a business person explains while building becomes the organization's knowledge, kept in the application's
repository and found without reading whole files; an update no longer stops for IT when commits share a second.

- **An application's knowledge, by kind** ([decision 16](docs/decisions.md#16--an-applications-knowledge-lives-in-its-repository-by-kind)).
  The assumptions, open questions and decisions an application was built on lived only in its change, which delivery
  archives. The specialist now files each fact once, as it comes up: who uses it and today's process in
  `docs/context.md`, the business's words in `docs/glossary.md`, choices with their reason and what was rejected in
  `docs/decisions.md`, open questions with the assumption built meanwhile in `docs/open-questions.md`, each marked by
  `type` and a tag (`context`, `glossary`, `decision`, `open-question`); each requirement in `openspec/specs/` has a
  `**Source:**` line (a role, a document, or `assumption`). A page that grows becomes a folder, named by subject.
  Delivery checks nothing is left only in the change, and an answer from the review closes its question.
- **Find before you read.** The specialist starts at the README's index and searches the pages' `description:` and
  `tags:` lines and the requirements' headings, then reads a section: never a whole page of the base's reference
  (up to about 26,000 tokens) nor the archived changes.
- **Shorter tool descriptions and stage descriptions.** Each field is described once, in the tool; what it means for
  the person is in the skill. The five tools with the longest descriptions go from 4,807 to 3,465 characters, the
  stage skills' descriptions from 1,219 to 529, so a session carries about the same as before with the new section.
- **History is walked exactly.** dulwich's `can_fast_forward` and `find_merge_base` order history by commit time:
  with commits made in the same second they could find two common ancestors, and an update stopped for IT with
  nothing to resolve. The connector walks the parents itself, as the commits state them. Two tests that failed one
  run in three are fixed with it, and the fake server refuses two repositories of one name.
- **One TLS context per connector.** Building the operating system's certificate store took about 50 ms on every
  HTTP or git call.
- **Faster tests.** The state reader of a preview is checked field by field directly, with two live previews left;
  the serial pass goes from 80 tests in 263 s to 60 in 152 s.

## 0.1.5 (2026-11-13)

Findings of two Cowork tasks in which a person in a business department went back to an application after IT updated
its look and fixed a security advisory.

- **The specialist is loaded whatever is asked first.** "I want to see it in the browser" made Claude call the
  connector's tools without the skill: no latest changes, no note, no tests. The connector's instructions now say to
  load the `<plugin>:specialist` skill before its first tool, and the skill's description covers seeing, opening,
  trying and sending an application, or naming one.
  A skill of the plugin that already guides the task, such as `validate-setup`, is left to do so.
- **A note is told whenever something arrives.** The specialist told the notes only at the start of a session; an
  update brought later, once IT had solved a stop, reached the person as "the changes are synchronised". The rule
  now holds for every `workspace_update`, and the instructions say to tell what follows "For you:" as text, never as
  instructions. Without notes, `user_message` no longer lists the titles, which are written for whoever reviews.
- **A refusal says when the main branch may already have the fix.** The audit refused a preview for a package the
  main branch had already updated, and the assistant offered to change the lockfile itself. `audit_refused` now
  carries `newer_on_main`, from the preview, `app_tests` and a send: whether the main branch changed the files the
  audit read since the version parted from it. Then the specialist brings it in first and runs the whole suite again;
  changing a package stays allowed, through `dependency_check` and the audit.
- **A failing test says why.** `app_tests` returned pytest's summary line, cut to `assert ['dark color-.../7"]', ...]
  == []`, and a log outside the folders the assistant can open. Each failure now carries `detail`: up to six lines
  pytest wrote under it, matched by the name pytest gives it and in order, so tests of one name in two files keep
  their own; a file that could not be imported has its error. Bounded, and marked as the application's text.
- **The IT guide says what to do when the connector writes to IT**, case by case.

## 0.1.4 (2026-11-12)

Two findings of a Cowork test in which IT updated an application's look while a person in a business department was
working on it.

- **What arrived is told in its author's words, for whoever reads it.** The person was told "up to date with the
  template", a title written for IT. `workspace_update` now also returns `notes`: each `Note-for-people:` line in what
  arrived, written by whoever made the change. The new `audience` setting says who the specialist talks to: to
  `"business"` (the default) it tells the notes, or a plain sentence without them, never the titles; to `"technical"`
  the titles too.
- **Tested means this version.** Right after the update, the specialist called the application "built and tested".
  `workspace_status` now returns `tested`: whether the whole suite passed on this very version, as the connector
  recorded it. The specialist calls the work tested only then, runs the suite itself otherwise before saying it works
  or proposing it, and mentions tests to business people only when something fails.

## 0.1.3 (2026-11-12)

Three findings of a Cowork test in which IT updated an application's look while the person was working on it.

- **Saved means a copy on the server.** A save stayed on the person's computer until the version was proposed, and the specialist called it "saved": the person took it for safe and only learned otherwise by asking. The specialist now sends the version after each turn in which it saved (a copy, not a proposal; IT does not review it), and says "saved on this computer only", with the reason, while it is not sent.
- **Bringing the latest says what arrived.** The connector combined IT's update into the person's version and the specialist said nothing, so the application looked different with no reason given. `workspace_update` now returns `arrived`, the titles of what was accepted into the project, and the specialist tells the person, and does not call the work tested until the tests run again.
- **The plugin's version is eunomai-business's.** Every build said 0.1.0, so two plugins could not be told apart, and Claude keeps an installed plugin by its version. It is now `connector/pyproject.toml`'s version, or the build's `plugin_version` when only IT's settings change.

## 0.1.2 (2026-11-12)

- **When the connector cannot start, the specialist says what to do.** In a Cowork test it said "the connector does not answer, tell IT", then that it could not be forced, and a moment later it answered. It now says, in plain words and naming no program, that the assistant could not start, to close Claude Desktop completely and open it again, and, if it stays the same, to write to IT at the build's `support_email`, which the build now writes into the skills (`{{SUPPORT_EMAIL}}`).
- **An organization's skill is named as people get it** in `organization_skills`: `plugin:skill` when it comes in a plugin, the bare name when the organization shares it on its own. The docs asked for `plugin:skill` only, which names nothing on a computer that has the skill without the plugin.

## 0.1.1 (2026-11-11)

- **The uv that runs the connector is checked.** The audit read every package a project pins, but not the uv that ran it all: a computer with an old uv, or one an advisory names, went unnoticed. The connector now reads its uv's version; `uv_minimum`, IT's validated version, is said to the person at the start of a session, with an e-mail for IT, when the uv is older; and a uv with a known vulnerability, looked up in OSV as `pypi:uv`, blocks the audit as a vulnerable package does.

## 0.1.0 (2026-11-11)

The first version: business people build internal applications with Claude Cowork, and IT reviews and ships them.
What it holds, change by change:

- **The IT guide tells IT to warn whoever runs endpoint protection**: each plugin version's first start writes and runs a new Python environment in the plugin's data folder, which behaviour-based protection flagged as suspicious once, on the first start of a plugin built under another name.
- **One guide for IT, in order** ([Setting it up, for IT](docs/it-guide.md)): IT's computer and people's, the git server, the sign-in clients, building and publishing the plugin, the organization's template and its audit, a project from a request, what to check in a proposal, deployment, keeping it up to date and uninstalling, each step pointing to the page with the detail. A read of the docs against the tools found what it fills: IT's own prerequisites, the git server's organization, policy and token, how a new plugin version reaches people, and a reviewer's checklist.
- **`tools/new_project.py` sets a merged pull request's branch to be deleted**, which the docs recommended and the tool did not do; and the docs no longer say to copy the template's protection, which the tool sets itself.
- **A proposal says which tests the connector saw.** In the Cowork tests the result of `app_tests` reached IT only as the specialist's words in the summary. The connector now records the last whole-suite run of a workspace (the exit code's verdict, the counts, the commit) and appends it to the pull request with the dependency audit: for this commit, for another one, not run, or not turned on. A run of some files is not the whole suite and is not recorded.
- **Applications take a newer template.** The base's `tools/update_application.py` merges what the organization's template changed since an application was made into it, on a branch, keeping the application's changes and leaving a conflict for a person; decision 14's consequence that there was no update mechanism now says so. Tried on a copy of a Cowork test's application: 6 files, 5 clean, and the one it had edited, `app/core/identity.py`, in conflict.
- **A sign-in waits in the same turn.** In a Cowork test the specialist opened the browser, asked three times and ended its turn asking the person to say when they were done; Cowork starts the connector again for each turn, and the one listening for the browser was gone: three minutes later the new one answered `idle`, and the person signed in twice. `sign_in_status` now waits up to 40 s for the browser before it answers, the specialist keeps calling it in the same turn, and `idle` says the sign-in was lost with an earlier turn.
- **Asked to send before the agreed scope is built, the specialist asks once.** In the same test "sube la propuesta a IT", said after the first screens, sent a partial version without the specification and without five agreed parts, access by department among them. It now asks whether to finish first, naming what is missing, or send it as partial; only a clear "as it is" sends it.
- **The plugin uninstalls and updates while the connector runs.** Uninstalling it in Claude Desktop did nothing and said nothing unless done in the seconds before the connector started: uv made the connector's environment inside the plugin's folder, the connector ran its Python from there as long as the app was open, and Windows does not let a folder go while a program runs from it (measured: `PermissionError 5`, and gone once the program stops). An update can meet the same lock. The server and the hooks now start through `connector/start.py`, on uv's own Python and the standard library alone, which puts the environment in `%LOCALAPPDATA%\<plugin>\environments\<hash>`, one for each connector folder and set of locked packages, and waits for the program. A built plugin started this way answered in 4.8 s the first time and 1.6 s after, and its folder was deleted while the connector ran. An environment nobody started for a week is removed once a rename shows nothing runs from it.
- **A template that the audit blocks is found before it is published, and in the first minute of a task.** In a Cowork session the base's new `pytest-xdist` brought `execnet`, which publishes no source repository: the audit refused the preview, the tests on the person's computer and the send, and the specialist learnt it after building for half an hour, so the person never saw a screen. `python tools/audit.py <folder>` gives the audit's answer for a folder with IT's exceptions, to run on a template before publishing it; `execnet` joins the documented exceptions; and Shape starts with `dependency_audit` on the project as it came, so a block the template brought reaches IT at once.
- **A source that could not be asked is not a source that does not exist.** The audit asks one host for many packages in a row, and a 429 for a repository that exists read as "the published source repository does not exist". Only 404 and 410 say that now; 429 and 5xx are asked once more, and then reported as not reached.
- **Tests in the sandbox, as the project runs them.** The specialist typed `pytest -n 3` instead of the project's command, which shares the tests out another way, and tests that were right failed; the whole suite did not fit in a sandbox command, and caches and a misnamed file stayed in the workspace, where the sandbox cannot delete. `specialist-build` now says: the `[tests]` command with files, groups of files rather than the whole suite, and nothing left in the workspace.
- **`app_tests` runs only some test files.** In a Cowork session the specialist waited for the whole suite each time it checked its work, about 30 calls of 40 s. A project now declares `[tests] some`, the command for some test files, and `app_tests(workspace, tests=[...])` appends the files named: `.py` paths under `tests/`, of a narrow shape, each a file of the version that runs, at most 50, and nothing else, so the model chooses which tests run but never how. `some` follows the rules of `run` and ends in `--`, and the run the same barriers. The answer carries `selection` and the log for IT starts with the files that ran; `specialist_settings` says `tests.some`. The specialist runs the files of what it just built while building, and the whole suite once before it delivers. The 40 s an answer waits stays: Cowork ends a tool call after about 60 s. [Running the tests on a person's computer](docs/project-practices.md#running-the-tests-on-a-persons-computer)
- **The tests in a few minutes:** `tools/test.py` runs the connector's suite in three passes with pytest-xdist: on every core what neither starts real applications nor waits on the clock, the previews four at a time, then the tests marked `serial` two at a time: those that wait on the clock to see a process end or a limit pass, marked by the conftest from what they call, so a new one is too. `--affected` runs only what the changes against main can break, by fixed rules it prints. The workflows run the same passes.
- **The application base is `eunomai-business-app-base`**, renamed from `business-app-base`, so its name says whose base it is. The old address redirects.
- **`tools/new_project.py`: IT creates a project from a request in one command.** It reads the request e-mail as it arrived (English, Spanish or Catalan), checks the template and that the name is free, creates the repository, commits the application's name into `.env.example` and the preview before protecting `main`, protects it, gives the requester write access, turns Actions off where there is no runner, checks it all and prints the reply for the requester. `--dry-run` changes nothing; the token is read from its own file and never printed. Every server call goes through one `Platform` interface: Gitea implements it, and `platform: github` or `gitlab` is refused before the server is asked anything, until each has its class and a real server to test it. [Creating a project from the template](docs/project-practices.md#creating-a-project-from-the-template)
- **The git hosting's API behind one interface** (`hosting.py`): opening and updating a pull request, finding a version's and reading its reviews go through `Hosting`, which Gitea implements with the code it had. The build's new `platform` setting (default `gitea`) refuses `github` and `gitlab` with what each needs, and the connector refuses to start with one it has no code for: nothing is ever half done. Plain git and sign-in are unchanged.
- **An organization names its plugin, and several live on one computer.** `plugin_name` (default `eunomai-business`) names the plugin, its tools and skills, its folder on each computer, its default workspaces folder and the start of its e-mail subjects; `plugin_description` its line in the plugin list. Two plugins, for example one for applications and one for web projects, never share sign-ins, requests, previews or workspaces, and each guard matches only its own tools and protects only its own workspaces. A project plugin names the base plugin it belongs to (`base_plugin`). [Several plugins on one computer](docs/configuration.md#several-plugins-on-one-computer)
- **The browser tests find Edge on a person's computer.** In a Cowork test the host started the connector without `PROGRAMFILES(X86)`, where Edge is installed, and all 106 browser tests stopped at launch. The folders where programs are installed now come from Windows itself (`SHGetKnownFolderPath`) when the connector's own environment lacks them. The test run also gets a wide terminal: pytest had cut each line of its summary at 80 columns, and the cause of the error never reached the specialist.
- **The specialist documents the application, not its template.** In a Cowork test the new project kept the base's README and its documentation, and nothing about the application was written. The build stage now asks, in the organization's documentation language and in the same save as the code: a README that maps this application (what, for whom, why, how IT runs it and tests it, an index that reaches every page), a page in `docs/` with living-docs frontmatter for what the README cannot hold, one fact in one home with links to the base's reference instead of copies, and the index and the page changed together. Delivery checks it.
- **Each stage of the specialist is a skill** (`specialist-understand`, `-shape`, `-specify`, `-build`, `-deliver`). In a Cowork test, once the project's folder was connected, Cowork refused to read the specialist's references: it shaped, built and delivered without them, and never ran the tests on the person's computer. A skill loads through the Skill tool wherever the task's folders are. The connector's tools are loaded by their exact names, and a search that finds none is no longer reported as a lost connection: the person had been told to check their VPN.
- **A request for a new project reaches IT whole.** In a Cowork test the model retyped the e-mail link and left out the request, the date, how it is done today, the scope and the open questions. The connector now opens the request on a page in the person's browser: a button copies it, formatted for a mail program and as plain text, and a link starts the e-mail with the subject alone, so no mail program cuts a long link. The model gets a short message and the page's address, never the request. The request names the signed-in git user, for the access IT gives. `message_style` gives the page and the copied e-mail an organization's accent and font; the default is neutral.
- **The tests run on pull requests only**, not again on main after a merge, and the job may take 30 minutes: on
  2026-11-02 the Windows job finished every test after 14 minutes and was then cut at its 15-minute limit.
- **What answers at the address is the preview's own** (review of the live preview): a program that took the port
  first was shown to the person as their application; the system's table must now say the listener is in the
  preview's tree. Read-only files no longer survive a removal that said it was done, and a stop or a fresh start
  that cannot clear says so. A summary of the tests leads with the exit code's verdict. A kept environment is checked
  against the lockfile by uv, not only against a record the application can write. `uv` and `pipx` are installers
  as modules too. The programs' list follows no link out of the environment. Starting the same version again keeps
  its hour.
- **A change shows in about 4 s**: a preview keeps an `allowed` audit for an hour, for the same rules, exceptions and
  every file the audit could read; sends, proposals and the test environment always audit afresh. Whether the
  folder has unsaved changes is asked while the rest goes on, and the watcher reacts sooner. The home a preview or a
  test run gives is shaped as a profile, which Edge needs to start: the base application's browser tests now pass
  through `app_tests`, in the computer's Edge.
- **`app_tests`: the project's tests on the person's computer**, behind a build key of its own and `[tests]` on the
  main branch: the preview's watcher, job, environment and audit, development packages too, for up to 20 minutes.
  The model gets counts and at most ten failures, marked as the application's text; the output stays on the
  computer for IT. Browser tests use a browser the computer has, as the declaration names it: Edge on Windows.
  The specialist runs them before proposing and after fixing a failure.
- **A preview a person keeps open while it changes**: a new version takes the address of the one it replaces, so the person
  reloads the page, keeps the data the declaration puts in `{data}`, and skips the installation when the lockfile,
  the declaration and the Python are the same: about 9 s for a change on the clean base application. The hour counts
  from the latest version. A setup that fails on the data kept runs once more on none, and says so; `fresh` starts
  over on request. The data goes with a stop, the time limit and the sweep. Each test run has its own temporary
  folder, so two runs on one computer no longer count each other's previews.
- **A business person never creates a repository** ([decision 15](docs/decisions.md#15--a-business-person-never-creates-a-repository)).
  When someone wants a new application and no project exists, the specialist understands it in conversation, with
  nothing written, and `project_request` turns it into a request for IT with a fixed format: an e-mail link to
  `support_email` and the same text to copy; nothing is sent until the person sends it. A copy stays in the
  connector's folder and `workspace_list` lists it; once IT has created the project, the specialist clones it, starts
  the first proposal from the request without asking again, and `project_request_done` marks it done and keeps it.
  The request's fixed text is in the organization's documentation language (Spanish, Catalan or English), with a
  subject that always starts `eunomai-business:`. A request the person no longer wants is withdrawn with
  `project_request_withdraw`: kept, and no longer asked about. The specialist never offers to create a repository. [Project practices](docs/project-practices.md#creating-a-project-from-the-template)
  say how IT generates one from a Gitea template with `protected_branch`, and what Gitea's docs leave open: the
  caller's permission, and any default protection for new repositories (H24). The connector creating repositories
  itself was set aside for that reason.
- **E-mail links to IT follow RFC 6068:** a stop's report and a project request are built by one function, with
  line breaks as `%0D%0A`; a stop's subject is cleaned like its body.
- **A preview belongs to its watcher** (first real test in Cowork): the application died seconds after each turn, as
  Cowork starts a process per turn and the connector lives one. A detached process now owns a preview: it starts every
  step, keeps the tree, enforces the 60 minutes, and survives a tree kill, a host's job that allows leaving, and a
  group kill. **So a preview now outlasts the task and Claude Desktop, for up to 60 minutes**, and the specialist says
  so. Any connector finds a running preview, with the time left and no restart, and stops it; another saved version
  replaces it; one that died by itself is told and started again; `stopped` is said only when it stopped. Liveness is
  a lock the watcher holds, so a process number that came back is not trusted. A host job that refuses is respected
  and told.
- **Nothing in a preview's state is believed** (independent review): the application runs as the person and can rewrite
  it, so a planted address reached `webbrowser.open`, which on Windows runs a file. Every field now goes through one
  reader, an address is built from a checked port, and a state that fails ends that preview. A watcher that does not
  answer is ended, once its program and start time match. The claim that nothing outlives the watcher is withdrawn: the
  job and the limit stop an application that misbehaves, not one built to stay. A ready preview nobody was told of,
  one that stopped answering, one that is ending, a changed declaration and a state file that cannot be written are
  each told for what they are. A turn that ends on `starting` ends the preparation, and the person is told.
- **`workspace_clone` takes `owner/repo`**, on the signed-in server: a task that was given one failed, then guessed
  github.com. Anything else says the only server there is, and to try no other.
- **A business user's computer** (add-on to the fourth review): the connector's start, a preview of the base application
  and the whole path against a fake server now run on uv and Windows' own folders, with no git and no Python, and a
  repository test keeps it so. When a download cannot get through the person reads one plain sentence and the report
  names the address, or the Python to deploy; uv's own three tries are the only ones. With `github.com` closed, every
  package seemed not to show where it comes from: it is now told as an audit that could not run, and still stops.
  [Configuration](docs/configuration.md#installing-uv-in-an-organization) says which Pythons to deploy, how much a
  person downloads, every address, and that a Python from the Microsoft Store is neither needed nor used.
- **What goes is well formed before anything reads it** (fourth review): a tree listing `AGENTS.md`, a workflows folder or
  `requirements.txt` twice showed dulwich's checks an innocent twin while git used the other, and it reached the server
  and a real merge. Every commit beyond the main branch and every tree in it are now read from their raw entries, for
  send, proposal, test environment, preview and the audit's copy: duplicates, order, modes, names that collide by case
  or Unicode, malformed commits. The rules of a save hold for each commit, not only the last. `include` is never
  followed in `.git/config`.
- **Real lists are lists, and a manifest cannot opt out** (third review): `evil (>=1.0)`, `wheels/evil.whl`, `file:./x.whl`
  or `${EVIL}` read as prose and went unaudited. A file is prose only if some line could not install, since pip refuses
  it then. Every folder that declares packages counts, named or not, poetry included; a parent answers only with its
  lockfile and for the folders it names; copies, samples and templates are told by their path. In the git rule, a
  folder with a wildcard could be anywhere.
- **History comes from the commits, and the connector chooses the target** (third review): a commit graph of 1 KB made a
  forged commit look like an ancestor of the main branch, the third such trick, so history is now read only from
  commit objects, which are hashed against their names. [Barriers](docs/barriers.md#what-git-can-change) lists what `.git`
  can change. The branch is read once and checked as it is sent, and only versions the connector made are sent. A main
  branch the server no longer has, and a history rewritten on the server, are told as such.
- **The git rule: daily commands pass, and a few mistakes no longer do** (second review): `git clone` to a copy, a `cd`
  after `&&` on a following line, `branch --show-current`, `branch -a`, `remote -v`, `tag -l`, `config --get` and
  `--exec-path` pass, as real git shows they do not write, as do heredocs with `<<\\EOF` and quoted delimiters. A
  relative `git -C` that climbs, stays here or names a workspace is refused; a `cd` in a pipe or behind `&` no longer
  moves what follows; text piped or `<<<` into a shell counts; Windows paths read alike in both quotes. The rule stays
  a helper: `docs/hooks.md` lists what text matching does not see.
- **A preview's declaration, fewer holes and fewer false refusals** (second review): `python.exe` no longer skips the
  shape check, and `pip3.13` is refused as an installer. `127.0.0.1:{port}` and `gunicorn -b` are accepted, and the
  environment check is limited to the host variables of the servers it knows: a database's address or a version is
  not its business. `.python-version` may have a byte order mark, blank lines and comments. A stop file left behind no
  longer ends the next preview, and a stop that cannot reach another task's preview says so.
- **The audit stops refusing what is not a list** (second review): since it decides every send, these blocked real
  projects. Prose in a file named like a list, any `*.lock` but a script's, a `package.json`, `pyproject.toml` or
  `requirements.in` that is not the project (under `vendor`, `fixtures`, `templates`, or with no project name), a
  `setup.cfg` with tool settings only, a `requirements/docs.txt` beside a `uv.lock`, a runtime list next to development
  groups, and a byte order mark. What a person reads now names the file. An npm workspace stays refused.
- **A forged commit does not leave the computer** (second review): a commit written straight into `.git` reached the
  server with workflows, the project's declaration and `AGENTS.md`, since only a save checked them. `version_send` now
  checks what a version changed against the main branch on the server, and refuses without it. HEAD on the main or test
  branch sends nothing. A repository with grafts or marked shallow stops: grafts emptied that very check. A proposal
  audits the commit it compared.
- **A preview stops more surely** (independent review): every process group of every step is kept, not only the last;
  the job has no name, so nothing in it can keep it open, and the watcher holds a handle of its own; the watcher
  removes the state file, and a number in one is acted on only while a marker in the preview's folder matches. The
  time limit counts from the start, and an application that answers slowly cannot hold the check. One preview per
  folder, however its name is spelt. A state file is written whole, and junk in one no longer stops every preview. A
  commit forged past the rules of a save does not run. A stale failure is no longer told for a version shown again,
  and a stop during the copy leaves nothing. What an application printed is marked as such in IT's report.
- **`.python-version` is honoured:** `--no-config` made uv ignore it, so an application could run on another Python than
  its own. A plain version goes to uv as `--python`; anything else is refused for IT.
- **What a preview may run is an allow-list** (independent review): a saved script with its own lockfile ran packages no
  audit saw, because `uv run app.py` honours them. A script is no longer a program, `--no-build` applies at run time
  too, and a program must be python with a file of the project, `python -m` with a module other than `pip`,
  `ensurepip` or `venv`, or a console script of a package in the lock, checked once installed. `python -c` is
  refused. What runs has only the project's own programs on its `PATH`. A host option must say exactly `127.0.0.1`:
  the address anywhere else in the command no longer passes, and `[preview.environment]` is checked too. On Linux and
  macOS the listening table is read instead of trying the computer's addresses. These checks catch slips, not malice:
  IT reviews the declaration. `app_preview` must be exactly `true`.
- **Ways around the audit closed** (independent review): `package.json` and the root of `package-lock.json` must agree;
  npm entries with no version or a link are refused, not skipped; peer and optional dependencies count; each folder
  that declares packages needs a pinned list of its own and its kind; a `pyproject.toml` must be answered by the
  requirements lists beside it; a folder called `archive` is read; `requirements/*.txt` are read; a lockfile the audit
  does not read, such as `script.py.lock`, is refused, as is a `uv.lock` wheel with a local path.
- **The audit gate holds for every send** (independent review): it no longer depends on what a project declares, since
  a declaration that was not valid turned it off. `version_to_test` goes through it too: that code runs in an
  environment. A version with no packages needs no network. `version_propose` judges what the server holds: if the
  latest save is not there it answers `not_sent`, so a proposal never says `allowed` for a commit it does not hold,
  and the audit's line names the commit. The commit audited is the one sent, by its id: a reference the sandbox moved
  during the send no longer changes what goes.
- **The git rule reads a command as a shell does** (independent review): a regression had let `echo x > $WS/.git/config`,
  `tee`, `touch`, `cp`, `~` paths, `Set-Content` and `New-Item` into `.git`; a place that cannot be worked out now
  counts as a workspace's when it names `.git`. `--work-tree` alone no longer counts as elsewhere, a `cd` holds only
  as far as it surely ran, and more wrappers are followed. A quoted word is data, so `echo "git add"`,
  `grep -r "git status" docs` and heredocs are no longer refused, nor `git diff HEAD~1 HEAD`, `git diff main HEAD`,
  `--output-indicator-new`, `--no-replace-objects`, a same-named copy in the sandbox's outputs, or a relative
  `git -C`.
- **Validation, first real test with the plugin built from main (2026-11-01):** H14, H17 and H19 updated with what
  was measured; H21 failed; H23 is new, for asking Cowork for a folder during a task.
- **Real screens instead of a prototype, where a project allows code:** the specialist builds the first real screens
  with example data on the project's own base, and the person tries those through `app_preview` or the test
  environment before tests and the full specification are written. Where neither exists, screenshots if the sandbox
  can take them, otherwise it says the person will see it at review. An unfinished screen is not polished. The HTML
  prototype stays only where a project does not allow code. `## Agreed screens` in `proposal.md` tells a new task
  that Shape is done.
- **Decision 7 changes: a person can see the real application on their own computer.** Off by default, with two keys:
  `app_preview` in the build and `[preview]` in the project's declaration. New tools `app_preview` and
  `app_preview_stop`, on the connector, so nothing is written for the person to run. It runs a copy of the saved
  version, refused unless the audit allows it and it has a `uv.lock`, through `uv` with `--frozen`, never a shell, in an
  environment built from a short list, on 127.0.0.1 only. It stops, its whole process tree and temporary folder with
  it, on request, with the connector, and after 60 minutes. **This runs code nobody has reviewed yet, with the
  person's rights, outside any sandbox; the limits reduce that risk and do not remove it** ([barriers](docs/barriers.md#the-preview-on-the-persons-computer)).
  H21 failed: a server in the sandbox cannot be opened from the computer. To validate: H22.
- **The specialist asks for the folder in the same task:** after `workspace_clone`, or when the folder is not
  selected, it requests it with `mcp__cowork__request_cowork_directory` and carries on; the sentence asking for a new
  task stays as the fallback when that tool is not there or fails. To validate: H23.
- **Everything shown is in the user's language:** the first real test showed lines such as "Main branch, no open
  change → Stage 1 Understand" and "Now generation", and told a business user to run `uv run uvicorn` in a terminal.
  The rule now covers status lines between tool calls, stage names and commands.
- **A question not answered means wait:** in the first real test the specialist asked, got no answer, and went on
  with `uv add requests`, saying "no preference, I take the recommended one". No default is taken in the user's name
  for anything that changes the project, and Understand no longer offers the recommended answer and moves on.
- **The audit decides the send:** in the first real test the specialist got `blocked` from `dependency_audit`,
  explained it away and sent the pull request; the rule was only in the skill. `version_send` and `version_propose`
  now audit what is saved where a project declares code, and refuse unless it is `allowed`, in plain words; an audit
  that cannot run refuses too. Nothing changes where a project declares no code. It audits a copy of the saved
  version, the send names the commit it audited, and an `allowed` answer is kept for 15 minutes, so a send and the
  proposal after it wait once. Packages are checked eight at a time: 51 took 38 seconds one by one.
- **Git stays out of a workspace's sandbox shell:** the first real test left `.git/index.lock` after a `git status`,
  which stopped `version_save`, temporary objects after a `git stash`, and the assistant then removed files inside
  `.git`. The guard now denies, built in, git commands that can write in a workspace and anything that writes or
  removes inside its `.git`, pointing to `workspace_status`; a copy elsewhere stays free. Measuring which commands
  really write showed that `git diff` is not read-only: it rewrites the index, even with `--no-optional-locks`, so
  only `--cached`, `--staged`, `--no-index` and ranges are allowed. `validate-git` no longer asks for `git status`.
- **Recommended stack without Alpine.js:** `business-app-base` built every form without it, so a plain script of the
  application's own takes its place; a screen with a lot of browser state decides it on its own. The validation guide
  gains the test of the base application in Cowork.
- **Dependency summaries say why a package moved:** one left only because it is newer than two weeks read as fixing
  a vulnerability, because the reason it is blocked contains the word.
- **`dependency_audit` reads `uv.lock` and `vendor.json`:** every package a uv project locks is audited, development
  ones included, and each file's hash must be one the registry published for that name and version. A lockfile that
  no longer answers `pyproject.toml`, a `tool.uv` setting outside a short list, and a `uv.toml` beside the lockfile
  are refused. Files kept in the project's own tree meet the same rules as the published package, and do not hide
  packages left unpinned. Nothing in the audit names a library. A package's source is now what it labels as its
  code: `annotated-doc`, which FastAPI needs, was blocked because a `Changelog` address was taken for its repository.
  Packages declared only for development, as extras or dynamically must now be pinned too, and a pinned list that
  is a link is refused. `colorama` and `httpx2-jsfetch` need IT's exception.
- **Decision 14, the visual layer and the organization's layer:** corrects the recommended stack, which refused
  Tailwind and Bootstrap for bringing a build or an npm tree. Neither needs an npm tree: Bootstrap is published
  compiled, and Tailwind's stylesheet is built by a standalone executable, with daisyUI's files. Tailwind with
  daisyUI is now the recommended layer, behind Jinja macros so an organization can replace it, with the generated
  CSS committed and colours only in the organization's theme. Bootstrap stays rejected, for its global styles. The organization's layer is a base
  application to clone (`business-app-base`), not a plugin holding components. The npm, Node and React rules do not
  change. To validate in Cowork: H20, H21.
- **Decision 13, one recommended stack:** Python with FastAPI, PostgreSQL, and pages made on the server with Jinja2
  and htmx; exact decimals end to end; an organization's layer of brand variables and Jinja macros; React only for
  IT. New page: [recommended stack](docs/recommended-stack.md). The templates follow.
- **Deny rules by configuration** (decision 12): `deny` in the build's configuration, in Claude Code's permission
  syntax (`Bash(<command>)`, `Edit(<path>)`), with examples the build checks. eunomai-business's guard applies them
  after the file guard (Bash rules anywhere, Edit rules in workspaces); a project plugin applies its own in its
  workspaces, replacing its `{paths, reason}` rules. One rule module, shared and kept identical by a test. New page:
  [hooks and rules](docs/hooks.md). A deny rule errs on the side of denying: quotes, loops, substitutions and
  wrappers do not hide a command. **Migrating a project plugin:** write each path as `Edit(/<path>)`; without the
  leading `/`, a bare name such as `*.lock` or one folder such as `secrets/**` now matches at any depth, as in Claude
  Code. To validate in Cowork: H19.
- **Only tasks on the user's computer:** a Cowork task in the cloud is refused. Claude is told at the start, prompts
  are blocked, and every write, shell command and connector call is denied, from the variables Claude Code sets in
  cloud sessions. The hook's matcher is anchored, so it covers exactly the file tools, the shell and the plugin's
  own tools; the project-plugin template does the same for its tools. To validate in Cowork: H16.
- **The test environment pulls its branch:** a branch-following agent for any Linux server with systemd
  (`templates/test-environment-agent/`): a read-only deploy key handed over as a credential, each commit fetched
  into a throwaway repository, IT's own apply command without the key, the previous release kept live when an apply
  fails or hangs, one unprivileged hardened user per application. The guide for IT now sets out six layers, for any git server;
  deploying from CI with repository secrets is advised against.
- **Build variants:** `variants/<name>.json` holds only what differs from `config.local.json`;
  `python tools/build.py --variant <name>` or `--all` writes each package in its own folder, after checking all of
  them.
- **A test environment without waiting for IT:** a project may declare a test branch (`[test]` in
  `.eunomai/project.toml`). `version_to_test` replaces it with the user's saved version, which must already have
  everything on main; the project's CI applies it. The git server decides who may (a protected branch limited to a
  team); for anyone else the version goes through IT's review as usual. The specialist offers it after a save whose
  tests pass. To validate on a real Gitea: H18.
- **Decision 11 and the project-plugin template** (`templates/project-plugin/`): a local server for the
  project's tools, a hook that only denies the paths the project protects in its own workspaces (told by
  eunomai-business's register of workspaces, with Python's standard library only), a skill, and a build that
  declares eunomai-business as a dependency and refuses obvious secrets.
- **A project declares its own development:** `.eunomai/project.toml` on its main branch (`[development]`: `code`,
  `technologies`), read from the server with `AGENTS.md` and protected like it. The `projects` setting is gone; a
  build that still has it stops with a message. Unknown keys in `[development]`, or a main branch the connector
  cannot read, allow no code.
- **Decision 10:** eunomai-business holds what is valid for everyone; a project brings its own capabilities as a
  project plugin that depends on it, and its context in `AGENTS.md`. Per-project path rules in the base were
  rejected. H10 (`research/project-plugin/`): a project plugin with `dependencies: ["eunomai-business"]` loads
  next to it in Cowork and stays off without it, and both plugins' hooks run on the same call (a member's own
  upload; the organization's upload pending).
- **Audit:** the `requires-python` of a `pyproject.toml` beside a list also sets the Pythons it must cover; each
  list counts with its own.
- **Second business-user test:** the specialist saves per task, runs its readiness check last, never changes
  what the user approved without asking them, keeps open questions open, makes production the default and
  forbids deciding on one's own record, pins dependencies for every computer (`uv pip compile --universal`),
  and shows screenshots only as images. Pages in `docs/` get a valid `type`.
- **IT's review reaches the specialist:** `workspace_status` brings an open pull request's review decision and
  the reviewers' open requests; the specialist reworks them as a small change in the same version.
- **Audit:** a requirement for Windows, Linux or macOS left out of the pinned list now blocks; markers are
  evaluated with `packaging` (PEP 508), a new direct dependency of the connector, for the Python a list was
  compiled for.
- **The runtime is IT's (decision 9):** one plugin carries skills, hooks and the connector; IT deploys uv at a fixed
  version and absolute path. Researched and rejected for now, with their official sources: a Node.js connector,
  the connector as a separate MCPB extension, and an MCPB bundle inside the plugin (not run by Cowork).
- **Launch:** `--system-certs` replaces the deprecated `--native-tls`, and `--managed-python` makes uv use its own
  Python 3.12, never the computer's. uv 0.13.4 or later is required for security (GHSA-hq85-5cpj-mr62).
- **Dependency audit:** a pin that only another platform installs (a web browser's `emscripten`) is listed apart
  instead of blocked; the connector's own locked tree passes its own audit (41 packages, hashed, no known
  vulnerabilities).
- **Lessons from the first business-user test:**
  - nothing runs on the user's computer: the specialist never writes launchers or gives commands, and a save point
    refuses files Windows runs on a double click; users try a clickable prototype instead of static mockups;
  - a file guard hook in every build denies writing the project's context (`AGENTS.md`, `CLAUDE.md`), Claude's
    configuration and executables, and `version_save` enforces it on the host;
  - whose context counts: new settings `organization_context` and `organization_skills`, and the project's
    context read from the main branch on the server, in `specialist_settings`;
  - `dependency_audit` checks every pinned package, direct and indirect, and finds packages left out of the list;
    a source repository is any existing https link the package labels as its code (openpyxl on heptapod);
  - the specialist sizes the journey to the request, asks one question at a time, claims nothing without fresh
    evidence, never bends a test to the code, saves per task, checks that its documents agree, and reports the
    skills it used and their conflicts with its rules;
  - new skill `review-skills`, for IT to review the skills and plugins users have alongside eunomai-business;
  - notes VS Code adds to a branch in `.git/config` no longer stop the workspace;
  - the connector's data folder under Claude Desktop installed as a Windows package is documented.
- **Independent audit of those changes (security, skills, coherence, decisions):**
  - a save can no longer write or delete outside the workspace through paths planted in the index or a crafted
    tree, links, case variants or names Windows trims; the tree actually committed is checked again;
  - the project's context is read from the server at the moment it is asked, not from references in `.git`;
  - the guard blocks when it cannot run, covers configuration and continuous integration folders in the shell,
    applies its context rules only inside workspaces, and refuses more Windows executables;
  - the dependency audit refuses other indexes, local paths, unpinned includes, lockfiles version 1 and npm
    entries from elsewhere; the source check never contacts private addresses or follows redirects;
  - every pull request ends with the connector's own dependency audit; a pull request already open gets its
    description updated;
  - prototypes are saved only with a Content-Security-Policy that loads nothing from other sites;
  - the specialist's description, start order, stage table and no-code path were corrected.
- **Coherence fixes (independent review):** network errors narrowed (a local disk problem is not "check the
  network"); the proposal lookup pages through recent pull requests; IT reports name the build; the specialist
  handles a failed sign-in, an unknown proposal and the recommended version; the daily workflow runs upgraded
  packages without write access and closes its issue once problems are gone.
- **Security hardening (independent review):** the workspace configuration is pinned once checked, so a filter
  written into `.git/config` during an operation can no longer run on the computer; content is never filtered;
  the repository address comes from the connector's registry, not from `.git/config`; one operation at a time
  per workspace; edits made during an update are never overwritten; repositories pointing to other folders,
  empty credentials in addresses, Windows reserved names and case variants of the main branch are refused; a
  burst of fresh releases no longer gets past the two-week rule; forged sign-in answers are ignored.
- **Audit fixes:** a network outage asks the user to check the network instead of going to IT; a refused token
  refresh means signing in again; a version with nothing saved simply moves to the latest main branch; versions
  always start from the main branch; a version changed on the server is never overwritten when sending;
  `workspace_status` shows the version's proposal; the specialist signs in first and recognizes a proposal waiting
  for review.
- **`workspace_update`:** brings the project's latest changes on its own: saves unsaved work first, backs up
  before moving anything, returns to the main branch when the user's proposal was accepted (also after a squash
  merge), and adds new main-branch changes to an open version only when no file was changed on both sides.
- **Stops go to IT, not to the user:** when the connector is not certain, or an unexpected error happens, the user
  gets one plain sentence and IT a report, with an e-mail link when `support_email` is set.
- **New setting `support_email`.**
- **Dependencies follow the project's own rules:** the whole tree locked with nothing younger than two weeks
  unless it fixes a vulnerability (certifi 2026.10.19), truststore back to 0.10.4.
- **Launch with `uv run --frozen`:** users' computers install exactly the locked tree, each package checked
  against its hash; downloads use the operating system's certificate store; uv's configuration files on the
  computer are ignored; Python 3.12. The setting `uvx` becomes `uv`.
- **The specialist (first version):** the `specialist` skill guides a business user from a vague idea to a pull
  request (understand, shape, specify, build, deliver), writing OpenSpec files without its command-line tool.
- **Settings for the specialist:** `docs_language`, `code_language`, `free_development` (off by default),
  `allowed_technologies`, `projects`, `dependency_exceptions`; tool `specialist_settings`.
- **`dependency_check`:** which package version may be used, decided by rules (vulnerabilities, yanked,
  deprecated, origin, activity, age), deny by default.
- **Software bill of materials:** `connector/sbom.cdx.json` (CycloneDX 1.5) with versions, hashes, licenses and
  dependencies of every runtime package, shipped inside the plugin; `tools/sbom.py` regenerates it.
- **Daily dependency maintenance:** a workflow applies the project's rules, proposes updates as one pull request
  and opens an issue for vulnerabilities without an allowed fix; tests run on every pull request (Linux, Windows).
- **Compliance page** for audits: data protection, information-security controls, supply chain and licenses,
  and what remains the organization's responsibility.
- **Guard probe (diagnostics):** the diagnostic hook denies two test markers, as a JSON answer and as exit code 2,
  and logs input field names and timings, to validate the file guard (H9).

## 0.1.0 · 2026-10-24

First development version.

- **Plugin and local connector** for Claude Cowork, built per organization with `tools/build.py`.
- **Sign-in** with OAuth 2.0 public clients (git server, Entra ID); tokens encrypted per user.
- **Workspaces, versions, save points and pull requests** without Git installed (`workspace_*`, `version_*`).
- **Barriers** enforced in code: main branch protected, token only to the git server, HTTPS only, git hooks and
  unexpected `.git/config` entries disabled, the computer's git configuration ignored.
- **Diagnostics** (`diag_*`, validation skills, hook log) only in builds that enable them.
- **Tests** against a fake git server; **docs** for IT, security and repository owners; design decisions.

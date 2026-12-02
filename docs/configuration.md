---
type: reference
title: Configuration
description: "Every setting IT sets when building the plugin, how to register the sign-in clients, and what users need on their computer."
tags: [configuration, sign-in, it]
audience: [it]
related: [barriers.md, data-on-computers.md]
---

# Configuration

Everything that varies between organizations is set **once, by IT, when building the plugin**. Users install the
plugin and sign in; they configure nothing. Why: [decision 4](decisions.md#4--configuration-at-build-time-by-it).

## How it works

1. Copy `config.example.json` to `config.local.json` and fill it in. Git ignores `config.local.json`.
2. Run `python tools/build.py` (Python 3.10 or later, standard library only). It checks the configuration,
   reports every problem at once, and writes `dist/<plugin_name>.zip` (by default `dist/eunomai-business.zip`) with your values built in.
3. Publish the zip to your Claude organization (Team or Enterprise, by an Owner), or install it on one computer
   for testing: *Customize → Plugins → Upload plugin*.

Nothing in the file is a secret: every sign-in client is public (no client secret, no certificate). It does
contain internal host names, so keep the built zip inside the organization.

### Several packages from one configuration

A **variant** is a small file in `variants/` (git-ignored) with only what differs from `config.local.json`; objects
such as `providers` merge key by key. For example `variants/tests.json`:

```json
{ "diagnostics": true, "providers": { "git": { "client_id": "<the test server's client>" } } }
```

```powershell
python tools\build.py --variant tests   # -> dist\tests\<plugin_name>.zip
python tools\build.py --all             # the configuration and every variant, each in its own folder
```

| Good to know | |
|---|---|
| Checks | Every build is checked before any is written |
| Limits | A variant adds or changes settings; to remove one, use another configuration (`--config`). It cannot have the name of the configuration's own plugin, whose folder is already in `dist/` |
| What it is for | A test installation, a test server, another organization. A variant is the configuration's plugin, with its name, unless it sets a `plugin_name` of its own; it is not a way to give some people a different base plugin |
| Not for | Where code may be written: each project declares that ([project practices](project-practices.md#where-code-may-be-written)) |

## Settings

| Key | Default | What it does |
|---|---|---|
| `uv` | `uv` | Command that starts the connector and the hooks: a command name found on the `PATH`, never a path, which the build refuses. The hooks also run in Anthropic's cloud machine of every task of the unified experience, where the uv is Anthropic's and a path of this computer does not exist; the tool-call hook would then block Claude's own tools in every chat. Put IT's uv on the system `PATH` ([installing uv](#installing-uv-in-an-organization)). |
| `connector_source` | `bundled` | `bundled`: the connector ships inside the zip. `path`: it runs from `connector_path` (development only); the zip still carries a copy, from which the hooks always run, since a folder of this computer does not exist in the cloud machine. Any other value is an error. |
| `connector_path` | — | Folder of the connector source; required when `connector_source` is `path`. |
| `plugin_name` | `eunomai-business` | The plugin's name: what people install and see, the prefix of its tools (`mcp__plugin_<name>_<name>__<tool>`) and skills (`<name>:specialist`), its folder on each computer (`%LOCALAPPDATA%\<name>`), its default workspaces folder and the start of every e-mail subject it prepares. 1 to 40 lowercase ASCII letters, digits and hyphens. See [several plugins on one computer](#several-plugins-on-one-computer). |
| `plugin_description` | eunomai-business's own | What the plugin is for, in the list of plugins. Up to 300 characters. |
| `workspaces_root` | `~/<plugin_name>-workspaces` | Where each user's workspaces (local clones) go. `~` is the user's profile; `%VAR%` is expanded. Must be absolute after expansion. Two plugins never share it. |
| `support_email` | — | The address users send to when the connector stops and needs IT, and where a request for a new project goes ([decision 15](decisions.md#15--a-business-person-never-creates-a-repository)). Optional; without it users get the report or the request to copy, but no e-mail link. |
| `message_style` | neutral | The look of the request for a new project, on its page and in the e-mail it copies: `accent`, a colour such as `#1f4e79`, and `font`, font names separated by commas. Both optional; anything else is refused when building. |
| `diagnostics` | `false` | `true` adds the diagnostic tools (`diag_*`), the validation skills and a hook log. For validating an installation; keep `false` for users. |
| `platform` | `gitea` | The git hosting's platform, whose API opens pull requests and reads their reviews. `github` and `gitlab` are refused when building, until the connector has their code: see [the git hosting platform](#the-git-hosting-platform). |
| `providers` | — | Sign-in providers, by name. Must include `git`. See below. |

### The specialist

| Key | Default | What it does |
|---|---|---|
| `docs_language` | `en` | Language of documentation, specifications and pull request summaries (`es`, `en`, ...) |
| `code_language` | the documentation's | Language of identifiers and comments. Technical terms stay in English |
| `free_development` | `false` | `true` lets the specialist write code in any workspace, with `allowed_technologies`. It applies to everyone who installs this build: for IT, make a separate build |
| `allowed_technologies` | `[]` | With free development, the technologies allowed; empty means any |
| `deny` | `[]` | `{"rule": "Bash(<command>)" or "Edit(<path>)", "reason": "...", "examples": {"denied": [...], "allowed": [...]}}`: what Claude may not do, in Claude Code's permission syntax. `Bash` rules apply anywhere, `Edit` rules in workspaces; the build checks the examples ([hooks and rules](hooks.md)) |
| `app_preview` | `false` | `true` lets people see the real application on their own computer, through the connector, where a project declares it. It runs code nobody has reviewed yet, with the person's rights, outside any sandbox: [read this first](#seeing-the-application-on-a-persons-computer). It applies to everyone who installs this build |
| `connector_always_load` | `false` | `true` declares the connector `alwaysLoad`: its tools (about 3,650 tokens) are in the context of every request of **every** Cowork task of whoever has the plugin, and each message waits for the connector to connect (about a second; up to 5 s if it cannot), whether the task is about an application or not. In exchange Claude never sees the connector as gone while it starts again at a new message ([sources](sources.md#platform-issues-to-watch)). Off, the guard tells Claude so in the same turn, in the plugin's sessions only |
| `app_tests` | `false` | `true` lets the specialist run a project's tests on the person's computer, through the connector, where the project declares `[tests]`: the same risk and limits as `app_preview`, for up to 20 minutes, and its own key, since tests can need what a preview does not, such as a browser. [Running the tests on a person's computer](#running-the-tests-on-a-persons-computer) |
| `plugin_version` | `""` | The plugin's version, such as `"0.1.4"`. Empty: eunomai-business's own. Claude keeps an installed plugin by its version, so a build that only changes these settings, on the same eunomai-business, needs a higher one to reach people |
| `audience` | `"business"` | Who the specialist talks to. `"business"`: people who are not technical; what the latest changes brought reaches them as the `Note-for-people:` lines their authors wrote, or as a plain sentence, never as a commit's title, and tests are mentioned only when something fails. `"technical"`: IT, who also get the titles |
| `uv_minimum` | `""` | The oldest uv IT validated, such as `"0.13.5"`. A computer whose uv is older is told so at the start of a session, with an e-mail for IT, and keeps working. Whatever this says, a uv with a known vulnerability (OSV, as `pypi:uv`) blocks the dependency audit, and with it every preview, test run and send, until IT updates it |
| `dependency_exceptions` | `[]` | `{"package": "pypi:<name>" or "npm:<name>", "reason": "..."}`: packages IT vetted despite failing the origin or activity rules. A known vulnerability is never excepted. A common case: `colorama`, which `pytest` and `click` need on Windows, has had no release in over three years. Another: `httpx2-jsfetch`, which `httpx2` needs only in a web browser, publishes no source repository. A third: `execnet`, which `pytest-xdist` needs to share the tests out, publishes only its documentation's address. `uv run --project connector --frozen python tools/audit.py <folder>` gives the audit's answer for a folder with these exceptions: run it on a template before publishing it, since a template that is blocked blocks every project made from it. Without these three, a clone of the base application cannot be sent: the [audit decides the send](barriers.md#dependencies), for every project |
| `organization_context` | `""` | Up to 4,000 characters the specialist should know about the organization: what it does, the systems that already exist (so it can propose them before building something new) |
| `organization_skills` | `[]` | `{"skill": "<name>", "use_for": "..."}`: the organization's own skills, by the name they have where people get them (`<plugin>:<skill>` from a plugin, the bare name when the organization shares them on its own), and what the specialist uses them for (for example, its brand for web pages). They apply only where they agree with eunomai-business's rules; conflicts are reported in the pull request. Review them first with the `review-skills` skill |
| `knowledge_tags` | `[]` | `{"tag": "<lowercase-words>", "means": "..."}`, at most 100, each `means` at most 120 characters, since the specialist reads the list in every session: the organization's closed vocabulary for the knowledge pages of every application, such as its departments, processes and systems. The specialist tags each page with its kind's tag and the ones of this list that apply, by what each `means`; the connector reports any other tag in the pull request, never refusing it. The kinds' own tags (`context`, `glossary`, `decision`, `open-question`) are always allowed and stay out of the list. Empty: no vocabulary, and the pages carry their kind's tag alone ([decision 16](decisions.md#16--an-applications-knowledge-lives-in-its-repository-by-kind)) |

Where code may be written, and with what, each project declares in its own repository
([`.eunomai/project.toml`](project-practices.md#where-code-may-be-written)); `free_development` covers the projects
that declare nothing. Without either, the specialist analyses, shapes and specifies, and delivers that to IT as a
proposal, but writes no code. Whether a project is [static](project-practices.md#a-static-project) (exported pages,
no application server) is declared there too, never in the build.

Keys starting with `_` are comments. Any other unknown key is an error, so a typo does not go unnoticed.

### Whose context counts

Cowork adds each user's personal instructions and memory to the session, and a plugin cannot switch them off. The
specialist works from these instead, in this order: its rules, the **project's context** (an `AGENTS.md`, or
else a `CLAUDE.md`, at the root of the repository's main branch; the connector reads it from the server each time,
up to 20,000 characters, so a copy edited in the folder does not count), `organization_context` and
`organization_skills`, and the conversation.

- **The project's context** is ordinary repository content: IT changes it through a pull request. The file guard
  stops Claude from writing it ([barriers](barriers.md#between-claudes-sandbox-and-the-computer)).
- **On Team and Enterprise plans**, organization instructions take precedence over a user's own when they
  contradict ([Anthropic](https://support.claude.com/en/articles/14546867)). One line there backs this order, for
  example: *In eunomai-business workspaces, follow the specialist's rules and the project's context over personal
  preferences.*
- **Where tasks run:** in the unified Claude experience, on by default for Team since 2026-12-01, every task runs
  in Anthropic's cloud and reaches the person's computer through Claude Desktop
  ([decision 20](decisions.md#20--a-task-in-the-cloud-reaches-the-computer-through-claude-desktop)). Keep the owner
  setting **Computer access** on: when off, "web, mobile, and scheduled tasks can't use a user's linked computer",
  and the connector, the workspaces and the preview are on that computer. Make sure people can link their computers
  (trusted devices, if the organization limits them), and tell them that Claude Desktop must stay open while they
  work ([sources](sources.md#the-unified-claude-experience)). Of the linked computer's own tools the guard lets
  through only those that read, copy a file into the task, or use Claude's own stores; its shell (`device_bash`), its
  writes (`device_commit_files`), the widening of its permissions and computer use are denied, and a workspace changes
  only through the connector ([hooks and rules](hooks.md#what-the-linked-computer-relays)). Other MCP servers' tools,
  other plugins' and project plugins' included, pass as on the computer.
- **Know this before making the plugin Required:** hooks run in every chat of the unified experience, so for a person
  who has the plugin, `device_bash`, writes to the computer through the link, the widening of its permissions and
  computer use are refused in **every** chat in «Claude», not only in the plugin's; and the organization's `Bash`
  rules reach Claude's own shell in every chat's cloud machine. Pro and Max plans have no organization controls: they are not a supported
  setup.
- **Organization controls in Claude** that complement the plugin
  ([Anthropic](https://claude.com/docs/plugins/admin)): make eunomai-business *Required* for business users, keep
  plugins and skills from other sources under review, and, on Enterprise, turn on skill and plugin security
  scanning. Review the organization's own skills with `review-skills` before listing them in
  `organization_skills`.

**`workspaces_root`:** avoid folders synced by OneDrive (a synced `.git` folder breaks) and anything under
`AppData` (Claude Desktop may redirect it). The folder holds the users' work; see
[data-on-computers.md](data-on-computers.md).

### Seeing the application on a person's computer

With `app_preview` on, and `[preview]` in a project's declaration
([how a project declares it](project-practices.md#seeing-the-application-on-a-persons-computer)), the specialist can
show the real application in the person's browser. It keeps running until they say stop or 60 minutes pass from its
latest version, even if they close the task or Claude Desktop. Starting the same version again, fresh or after it
stopped answering, keeps the time it had. A new version keeps the address and the data, so the
person reloads the page; the data goes when they say stop or the hour ends.

**The risk is yours to accept.** This runs code an AI wrote and nobody has reviewed yet, on the person's computer,
with their rights, outside any sandbox. It can read what they can read, reach what they can reach and act as them on
the git server. The [barriers](barriers.md#the-preview-on-the-persons-computer) reduce that risk and do not remove it:
they keep a mistake from becoming an incident, and do not stop code written to do harm. Leave it off unless the
people who will use it, and what they can reach, make that acceptable.

| Before turning it on | Why |
|---|---|
| A [test environment](project-practices.md#a-test-environment-without-waiting-for-it) | If a project has one, try versions there: it needs none of this on people's computers |
| A limited account for the people who use it | What the code can do is what they can do |
| Knowing it outlasts the task | Closing Claude Desktop does not stop it: for up to 60 minutes the application runs on, with the person's rights. The specialist says so every time |
| A separate build for them, if only some should have it | The setting applies to everyone who installs the build; on Enterprise a plugin can be limited to a group |
| Application control | It runs Python from a temporary folder, `%TEMP%\eunomai-preview-*`. A policy that blocks programs there stops it, which is a good reason to allow it for a group, not for everyone |
| Network | The first preview of a project downloads its packages, and its Python unless it was deployed: allow the [addresses](#installing-uv-in-an-organization) through the proxy, like the connector's |
| `dependency_exceptions` | A preview is refused unless the audit allows the version, whatever the project declares |

### Running the tests on a person's computer

With `app_tests` on, and `[tests]` in a project's declaration
([how a project declares it](project-practices.md#running-the-tests-on-a-persons-computer)), the specialist runs the
project's tests on the person's computer before it proposes a version and after it fixes a failure: the tests a
sandbox cannot run, such as those that need a browser. Everything said above of a preview holds: code nobody has
reviewed, the person's rights, the same [barriers](barriers.md#the-preview-on-the-persons-computer), and a limit, here
20 minutes. Development packages are installed as well, and the audit covers them. A browser is never downloaded: the
tests use one the computer has, as the project's declaration names it. The specialist reads counts and at most ten
failures; the whole output stays on the computer, in `<data>\tests`, for IT.

Where the project also declares `some`, the specialist runs only the test files of what it just built, while
building, and the whole suite once before it delivers. Such a run says so: its answer carries `selection`, and its
log for IT starts with the files that ran.

## Sign-in providers

Each entry under `providers` is one OAuth 2.0 authorization-code client with PKCE.

| Field | Required | Meaning |
|---|---|---|
| `authorize_url` | yes | Authorization endpoint. `https` |
| `token_url` | yes | Token endpoint. `https` |
| `client_id` | yes | Public client ID |
| `scopes` | no | Space-separated scopes; empty sends none |
| `redirect_uri` | yes | `http://127.0.0.1:<port>/...` or `http://localhost:<port>/...`. The connector listens on that port during sign-in. One port per provider |
| `userinfo_url` | yes | Endpoint that returns the signed-in user (also used to check the token works). `https` |
| `login_field` | no (`login`) | Field of the `userinfo_url` answer shown as the user's login |

Plain `http` is accepted only for `127.0.0.1` and `localhost` (tests): tokens never travel in clear text.

Provider names with a meaning:

| Name | Used by | Needed |
|---|---|---|
| `git` | Workspaces, versions, save points, pull requests. Its host is the only one the git token is sent to | Yes |
| `directory` | The organization's directory (Entra ID). Today only the validation skill uses it | No |

## Registering the clients

### Entra ID (`directory`)

*Entra admin center → App registrations → New registration*

| Setting | Value |
|---|---|
| Supported account types | This organization only |
| Platform | Mobile and desktop applications |
| Redirect URI | `http://localhost` (Entra accepts any port on `localhost`) |
| API permissions | Microsoft Graph, delegated: `openid`, `profile`, `offline_access`, `User.Read`; then *Grant admin consent* |
| Secrets and certificates | None |

Optional: *Enterprise applications → the app → Properties → Assignment required = Yes*, and assign a group, to
limit who can sign in.

`authorize_url` and `token_url` are
`https://login.microsoftonline.com/<tenant id>/oauth2/v2.0/authorize` and `.../token`.

### Gitea (`git`)

*Site Administration → Integrations → Applications*, so the application belongs to the instance, not to a
person. Create one named `eunomai-business`; do not reuse the applications Gitea ships with (such as
`git-credential-oauth`): users would authorize another tool's name, and Gitea's own configuration controls them.

| Setting | Value |
|---|---|
| Redirect URI | Exactly the `redirect_uri` of the `git` provider, for example `http://127.0.0.1:53682/callback` |
| Confidential client | **Unchecked** |

`authorize_url`, `token_url` and `userinfo_url` are `https://<gitea>/login/oauth/authorize`,
`.../login/oauth/access_token` and `https://<gitea>/api/v1/user`. Leave `scopes` empty.

The git sign-in belongs to whoever is signed in to the git server in the browser. With single sign-on that is
the user's own account; on a shared or test browser, check who is signed in first.

### The git hosting platform

Plain git (clone, fetch, send) is standard HTTPS, the same on every hosting, and sign-in is OAuth, set per provider.
What differs is each platform's API, which the connector needs for what git cannot do: open a pull request, update
it, and read its reviews. Every call to it goes through one interface, `Hosting` in
`connector/src/eunomai_business/hosting.py`, with one class per platform.

| `platform` | State |
|---|---|
| `gitea` (the default) | Works, tested against a fake and a real Gitea |
| `github`, `gitlab` | Refused by the build, and by the connector when it starts, with what an implementation needs |

To add a platform: write its class with every operation of `Hosting`, against its official API, test it against a
real server of that platform, list it in `hosting.PLATFORMS` and in the build's `PLATFORMS`, and register its OAuth
client as for Gitea. A test checks that the interface is every operation the connector asks for, that a platform
that works implements all of them, and that no hosting API is called anywhere else. See
[architecture.md](architecture.md#what-is-tied-to-a-git-hosting).

## What users need on their computer

- **uv**, deployed by IT; users install nothing themselves (see
  [Installing uv](#installing-uv-in-an-organization) and
  [decision 9](decisions.md#9--it-provides-the-runtime-the-plugin-carries-everything-else)). It fetches its own
  Python and the connector's packages.
- **A model for the specialist.** Cowork lets each person choose. Tested with the same application and the same
  answers: Claude Sonnet at medium effort asked about the rules, named what was missing and wrote IT a full summary,
  in less time and fewer tokens; Claude Haiku took more turns, asked less and skipped steps at low effort. Recommend
  Sonnet at medium effort; Haiku for small changes.
- **Claude Desktop open, with the computer linked.** In the unified experience a person works in «Claude» and links
  the computer to the chat (**+ > Devices**); the connector starts on the computer with Claude Desktop, and with the
  app closed a task in the cloud cannot reach it.
- **Nothing else.** Git is not needed: the connector carries its own git implementation and ignores any Git
  installed on the computer ([decision 3](decisions.md#3--git-inside-the-connector-independent-of-any-git-on-the-computer)).
- Network access (office or VPN) to the configured hosts. The connector trusts the Windows certificate store, so
  an internal CA works without extra steps.

## Installing uv in an organization

The connector starts with `uv run --frozen --no-dev --no-config --system-certs --managed-python --python <version>`
from the plugin's lock: hashes verified, uv's configuration files ignored, the operating system's certificates,
and uv's own Python, of the version in `connector/.python-version`
([decision 17](decisions.md#17--the-newest-python-with-full-support)), never the computer's ([barriers](barriers.md#dependencies)). Claude Desktop does not
provide uv to a plugin, so IT deploys it ([decision 9](decisions.md#9--it-provides-the-runtime-the-plugin-carries-everything-else)).

| Topic | Recommendation |
|---|---|
| How to deploy | uv is one executable. IT distributes the version it has validated with its usual tools (Intune, Group Policy, a software catalogue) to a folder application control allows and only IT may change, such as `C:\Program Files\uv\`, and adds that folder to the **system** PATH, keeping `uv` as it is in the build. Windows puts the system PATH before each user's, so IT's uv comes before any a person installed in their profile. A full path in `uv` is refused by the build: the hooks run in the cloud machine too, where only a command name is found. **Use uv 0.13.4 or later**: earlier versions are affected by [GHSA-hq85-5cpj-mr62](https://github.com/astral-sh/uv/security/advisories/GHSA-hq85-5cpj-mr62) (high). Tested with uv 0.13.5 |
| For a test computer | The official per-user installer (`powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"`), then restart Claude Desktop |
| Python | Always uv's own: **a Python from the Microsoft Store is neither needed nor used**, nor is any other on the computer. The connector runs on the version in its `.python-version`; a preview runs on what the project's `.python-version` says (with no such file, the newest Python uv has), and the base application follows the same rule ([decision 17](decisions.md#17--the-newest-python-with-full-support)). So IT does one of two things: deploys those versions, run as each person since the folder is per user (`uv python install <version>`), or allows the addresses below |
| What a person downloads the first time | Measured on a computer with empty uv folders, connector and base application: 22 MB for each Python, 69 MB on disk, and 18 MB and 20 MB of packages, 50 MB and 70 MB in uv's cache. In all about 82 MB down and 257 MB on disk. Every audit also reads about 12 MB of package information, for 51 packages |
| Network | Through the proxy, for uv: `files.pythonhosted.org` for packages, `pypi.org` for what builds the connector, and, unless the Pythons are deployed, `releases.astral.sh`, or else `github.com` with `release-assets.githubusercontent.com`. For the audit: `pypi.org`, `api.osv.dev`, `registry.npmjs.org` for npm packages, and the source repositories' hosts, mostly `github.com`. When one is closed, the person is told in plain words and the report for IT names it. A preview's installation receives the proxy variables and no `UV_` ones, so a mirror set there does not reach it |
| Application control | Policies such as AppLocker often block programs in the user's profile. Allow uv where it is deployed |
| Updates | IT updates uv like any other tool, after checking it against the connector's tests. A uv too old for an option the plugin uses fails to start the connector, with the error in Claude Desktop's logs |
| In the cloud machine | In a task of the unified experience the hooks run in Anthropic's machine, on the uv and Python it has: any Python 3.10 or later, never a download (`--python-preference managed --python ">=3.10"`). Nothing there is IT's to deploy; whether it still has them is a check on every update ([validation](validation/hypotheses.md), H34) |
| Computers that already have uv | Developers and IT keep their own uv: with IT's on the system PATH, the connector uses it; `where.exe uv` shows which comes first. The download cache is shared, which is harmless. Environment variables starting with `UV_` still apply: do not set them globally on business users' computers |

## Several plugins on one computer

An organization may build more than one plugin from eunomai-business, one per kind of project: for example
`acme-apps` for applications made from its application template, and `acme-web` for its web projects. Each is a
configuration of its own, with its own `plugin_name`, and a person installs those they need.

| Each plugin has its own | Why |
|---|---|
| Name, tools and skills | Claude tells them apart by name: the specialist of one never calls the tools of another |
| Folder on the computer (`%LOCALAPPDATA%\<name>`) | Sign-ins, project requests, previews and logs never mix |
| Workspaces folder | A project belongs to the plugin that cloned it |
| Guard | Each guard protects the workspaces its own connector registered, and only matches its own tools |
| `allowed_technologies`, `deny`, `support_email`, `organization_context` | What fits one kind of project, the rules it needs and the team that supports it |

The program is the same in every plugin: only the name the build gives it changes. A plugin built before names were
configurable is `eunomai-business`, and keeps its folder, sign-ins and workspaces.

## Environment variables the plugin sets for its connector

Set by the plugin from the build; listed so nothing is hidden. Users never set them.

| Variable | Content |
|---|---|
| `EUNOMAI_PLUGIN` | `plugin_name`: whose folder, sign-ins and workspaces the connector uses. The hooks get it as `--plugin` |
| `EUNOMAI_PLATFORM` | `platform`: whose API opens pull requests and reads their reviews. An unknown or unsupported one stops the connector as it starts |
| `EUNOMAI_PROVIDERS` | The `providers` object, as JSON |
| `EUNOMAI_WORKSPACES_ROOT` | `workspaces_root` |
| `EUNOMAI_POLICY` | The organization's deny rules (`policy.json` in the plugin), which the workspace tools apply as the guard does; without it, the `policy.json` beside the bundled connector. If neither can be read, the workspace tools change nothing |
| `EUNOMAI_DIAGNOSTICS` | `1` or `0`, from `diagnostics` |
| `EUNOMAI_SUPPORT_EMAIL` | `support_email` |
| `EUNOMAI_SPECIALIST` | The specialist's settings, as JSON |
| `EUNOMAI_BUILD` | The source commit the plugin was built from, named in reports for IT |
| `EUNOMAI_EXPANSION_PROBE` | Lets the diagnostics check that `${CLAUDE_PLUGIN_ROOT}` is expanded |

The connector also changes `GIT_CONFIG_SYSTEM`, `GIT_CONFIG_NOSYSTEM` and `GIT_CONFIG_GLOBAL` **for its own
process only**, so the computer's Git configuration never applies.

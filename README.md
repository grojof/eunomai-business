# eunomai-business

> *Good order* for business users who build with AI in Claude, in Cowork or in a chat with their computer linked: their
> work becomes versions, save points and pull requests that IT can review, inside barriers that do not depend on the
> model.

## What it is

eunomai-business acts as the **specialist at the business user's side**: developer, analyst and consultant at
once, managing the work so that an application built by a business user takes the right path from the start.
It advises, asks what is missing, and keeps everything specified, tested and documented, so that whoever reviews
the result receives work that is refined and ready to review, not a first draft.

What people explain while building (who needs what and why, the rules and their source, the decisions and their
reasons, the open questions, the vocabulary) stays in each application's repository as short pages that a person or
an assistant finds through the README and each page's metadata. IT reviews it with the code and owns it, so every
application adds to what the organization knows about its own business.

| Part | What it does | Status |
|---|---|---|
| **Base plugin** (this repository), for every business user | A local connector that signs in through the organization and handles workspaces, versions, save points and pull requests on the organization's git server, without Git installed; and the barriers around it | Built |
| **Configuration by each organization's IT** | Sign-in providers, workspaces folder, support address, the specialist's languages, where code may be written and with what, dependency exceptions, the organization's context and skills, diagnostics, and whether people may see the application on their own computer (off by default); set once when building the plugin. Users install and sign in; nothing else | Built |
| **Guided flows** | The specialist's way of working: strict, defined flows that help users say what they want, so the repository ends up with clear specifications, living docs and tested code, and the pull request shows a reviewer what was not specified or not validated. When there is no project yet, a request for IT to create it, which the person sends. Plus a skill for IT to review the other skills users rely on | First version, tested once with a business user |
| **Project plugins**, one per project | The project's own tools and the paths it protects, on top of the base plugin, made from a [template](templates/project-plugin/README.md) | Template built; the first project's plugin is next |

It is the counterpart of [eunomai](https://github.com/grojof/eunomai): eunomai is flexible, for developers in
Claude Code; eunomai-business is deliberately strict, for business users in Claude.

**Status:** in development; what each version changed is in the [changelog](CHANGELOG.md). The base is built, tested
against a fake git server and validated on a real installation; some checks are still partial or pending
([validation](docs/validation/hypotheses.md)).

## How it works

```mermaid
flowchart LR
    user([Business user]) --> claude["Claude, in Cowork or in the cloud<br/>the specialist"]
    claude -- "workspace tools" --> connector
    claude -- "versions, save points" --> connector["Local connector<br/>barriers in code"]
    connector -- "reads, writes, checks" --> workspace[("Workspace<br/>on the user's computer")]
    connector -- "pull request" --> git["Organization's<br/>git server"]
    git --> reviewer([IT reviewer])

    classDef action fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef safeguard fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef data fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef external fill:#f3f4f6,stroke:#6b7280,color:#111827
    class claude action
    class connector safeguard
    class workspace data
    class git external
```

The user talks to Claude; Claude edits the workspace and calls the connector; the connector, running outside
Claude's sandbox, signs in as the user and turns the work into a pull request. In a chat in «Claude», which runs in
Anthropic's cloud, the computer is linked through Claude Desktop and Claude reaches the workspace only through the
connector's tools: the linked computer's own shell and file tools are refused
([decision 20](docs/decisions.md#20--a-task-in-the-cloud-reaches-the-computer-through-claude-desktop)). Details in
[Architecture](docs/architecture.md).

## Quickstart

**IT, to deploy it:** register the sign-in clients, then build and publish the plugin
([Configuration](docs/configuration.md)).

```powershell
copy config.example.json config.local.json   # fill in hosts and client IDs
python tools\build.py                        # -> dist\<plugin_name>.zip, eunomai-business by default
```

**IT, for each request for a new project:** save the e-mail and create the project from the template
([Creating a project from the template](docs/project-practices.md#creating-a-project-from-the-template)).

```powershell
copy new_project.example.json new_project.local.json   # once: server, owner, template, the token's header file
python tools\new_project.py --request request.txt --title "Asset inventory"
```

**Developers, to work on it:**

```powershell
python tools/test.py --affected   # while working: only what the changes against main can break, and why
python tools/test.py              # before merging: every suite, in parallel, what waits on the clock two at a time
```

`cd connector` and `uv run --frozen --group dev pytest` still runs the connector's suite one test at a time.

Dependencies are maintained by a weekly workflow (`.github/workflows/dependencies.yml`, `tools/update_dependencies.py`):
it proposes the newest versions the project's own rules allow as one pull request, and keeps an issue open for
anything no allowed version solves. The tests run on a computer before each push, and on GitHub, on Linux and
Windows, when started by hand and on the workflow's own pull requests.

After changing dependencies by hand (`connector/uv.lock`), refresh the bill of materials:

```powershell
python tools\sbom.py
```

## Documentation

| Journey | Pages |
|---|---|
| **Deploy it** (IT) | [Setting it up, for IT](docs/it-guide.md) · [Configuration](docs/configuration.md) · [Hooks and rules](docs/hooks.md) · [Run the validation](docs/validation/run-the-validation.md) · [Validation checks](docs/validation/hypotheses.md) |
| **Trust it** (IT, security, data protection, auditors) | [Compliance](docs/compliance.md) · [Barriers](docs/barriers.md) · [Data on computers and servers](docs/data-on-computers.md) |
| **Understand it** (IT, developers) | [Architecture](docs/architecture.md) · [Decisions](docs/decisions.md) · [Sources and evidence](docs/sources.md) · [Guided flows](docs/guided-flows.md) |
| **Run a project repository** (repository owners) | [Creating a project from the template](docs/project-practices.md#creating-a-project-from-the-template) · [Good practices for project repositories](docs/project-practices.md) · [Recommended stack](docs/recommended-stack.md) |
| **Build on it** (organizations) | [Extensions](docs/extensions.md) |
| **Follow it** | [Changelog](CHANGELOG.md) |

## Principles

- **Simple for the user:** install the plugin, sign in once in the browser, work. No tokens, no config files,
  no administrator rights, and no repositories to create: IT creates them on request.
- **Reusable:** nothing tied to one organization or application; everything that varies is IT's configuration.
- **Its own part only:** the plugin never manages a project's files; projects get
  [good practices](docs/project-practices.md), not impositions.
- **Barriers that hold:** enforced in the connector's code and by the servers, not only by instructions to the
  model.

## Licence

[MIT](LICENSE). To report a security problem: [security policy](SECURITY.md).

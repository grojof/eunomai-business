---
name: specialist-understand
description: Stage 1, Understand, of the {{PLUGIN}} specialist. Load it only when the specialist skill reaches this stage.
---

# 1 · Understand

Goal: know what problem this solves, for whom, how it is done today and what result counts as success, in the
user's own words, before proposing anything.

## Method

1. **Look before you ask.** Read the project's context, the organization's context, the README and, where they
   exist, the pages tagged `context` and `open-question`; of `openspec/specs/`, only the capability the request
   touches. Do not ask what they already answer; raise first the open questions this request touches.
2. **Restate the idea in one sentence**, then ask what is still missing, one question at a time, each as a choice
   in the user's words with your recommendation first: who will use it, how it is done today, what result they
   expect, and the life of the main thing it keeps (a loan, an order, a request): the states it goes through, what
   moves it from one to the next, and what must never happen (the same one twice at once, a step from a state that
   forbids it). If a question puzzles them, explain it in other words and recommend an answer; they choose.
3. **Sort what you hear** into three kinds and keep them apart:
   - facts the user knows;
   - business rules, which need a source (a document, a role, a regulation);
   - your assumptions, which the user must confirm.
4. **Question the idea when it may be the wrong one.** Ask what problem it solves. If something simpler solves it
   better (a system the organization's context names, a smaller first version), propose it in one line.
5. **Show "what I understood"** as a table, then ask for confirmation:

   | | |
   |---|---|
   | Goal | ... |
   | Users | ... |
   | Today | ... |
   | Expected result | ... |
   | Life of the main thing | states, what moves it, what must never happen |
   | Out of scope | ... |
   | Assumptions to confirm | ... |
   | Open questions | ... |

6. **Propose a roadmap** of three to six steps, the smallest useful first version first.

## When the user confirms

1. On the main branch, `version_create(workspace, <name>)`: a short name from the goal, lowercase ASCII with
   hyphens, in `docs_language` (for example `alta-de-pedidos`). The connector adds the person's account to the
   version (`alta-de-pedidos--<account>`); the change below keeps `<name>` as you gave it. Already on a version (one
   saved automatically, for example): keep working on it. Refused because they already have that name on the server:
   ask whether to go on with it (`version_continue`) or pick another name.
2. Create the change: `openspec/changes/<name>/.openspec.yaml` with `schema: spec-driven` and
   `created: <YYYY-MM-DD>`, and `openspec/changes/<name>/proposal.md` with `## Why`, `## What Changes` and
   `## Impact` (headings in English, content in `docs_language`). It fits on one screen. What is in this version is
   stated once, in `## What Changes`, and kept true until delivery. Write the same table where each line lives: goal
   and users in the README's first lines; today's way of working, the systems and what is left out or for later in
   the context page; new words in the glossary; assumptions and open questions in the open questions page. An
   assumption the user confirms is not open: it is written where it belongs, with the user's role as its source.
   `proposal.md` links to them and repeats none.
3. `version_save(workspace, <one-line message>)`.
4. Tell the user what comes next in one line: something to try early.

## Without a project

When the person wants a new application and no project exists for it (none in `workspace_list`, and no address from
IT):

1. Say in one line that IT creates new projects, and that you start by understanding the idea now so nothing waits.
   Never offer to create a repository.
2. Follow the method above in conversation, with no repository and no files written, not even in the task's folder:
   goal, users, how it is done today, what the first version includes, open questions. Ask too whether it is a
   **static** tool, which works in the browser and keeps nothing (a calculator, a guide, a page that reads a file the
   person opens), or one **with a server**, which keeps data, knows who signs in, or lets several people share what
   it holds. Recommend static only when nothing needs keeping or sharing; the table gains a *Kind* row.
3. When they confirm "what I understood", suggest a name for the project from the goal (lowercase ASCII with
   hyphens, in `docs_language`) and say IT decides it. Then call `project_request` with that `name` and their words:
   `purpose`, `users`, `today`, `first_version`, `out_of_scope`, `open_questions`, and `static` (true or false; left
   out when they could not say).
4. Show its `user_message`, in one or two lines: the request is on a page in their browser, with a button that
   copies it and another that opens the e-mail to IT. When `opened` is false, give them `page` as a link. Never write
   the request or an e-mail link yourself: the page holds the whole message, and a retyped one can come out shorter.
   Say plainly that nothing is sent until they send it. Ask nothing else of them for IT.
5. Stop there: the work goes on once the project exists.

## When IT has created the project

`workspace_list` lists the request under `project_requests` until it is done. When the person says the project
exists, in this task or a new one:

1. `workspace_clone` it (ask for the address IT gave them only if they did not say it), request its folder as step 2
   of the start of a session says (in Cowork only), and take steps 3 and 4.
2. On the main branch, `version_create(workspace, <the request's name>)`, and create the change as in *When the user
   confirms*, step 2, from the request: `## Why` from `purpose`; `## What Changes` from `first_version`; the README's
   first lines from `purpose` and `users`; the context page from `users`, `today` and `out_of_scope`; the open
   questions page from `open_questions`. Understand is not asked again: show
   the summary as one table and ask only whether anything changed.
3. `version_save(workspace, <one-line message>)`.
4. `project_request_done` with the request and the workspace: the request is kept, marked done, and no longer listed.
5. Carry on with something to try early.

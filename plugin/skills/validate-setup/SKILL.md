---
name: validate-setup
description: Validate a {{PLUGIN}} installation (where the local connector and hooks run, reachability of internal hosts, sign-in with every provider) and report the results as a table. Only present in builds with diagnostics enabled. Use when the user asks to validate the setup, run the eunomai checks, or test the connector.
---

# Validate the setup

Run the checks in this order with the `{{PLUGIN}}` connector tools. Do not change anything else and never
print tokens. If a tool is missing, say so: that is a result too (the connector did not start). Reply in the
language the user writes in; keep tool names, hypothesis numbers and error texts as they are.

1. `diag_environment` — note host, OS, user, `expansion_ok`, `providers`, `client_roots`, `client_protocol`.
2. `diag_reach` for each URL the user gives (ask for them if none were given). Note `resolves_to`,
   `system_store` and `bundled_store`.
3. For **each** provider in `providers`, one at a time: `whoami(provider)`. If not signed in:
   `sign_in_start(provider)`, tell the user to complete the sign-in in the browser, then call
   `sign_in_status(provider)` until it is no longer `waiting` (at most a few times; ask the user before
   retrying further). Note `stored_bytes` and `token_bytes` (sizes only) and any error text verbatim.
4. `whoami(provider)` again for each provider, to confirm the stored sign-in works.
5. `diag_hook_log` — say whether hook lines exist, on which host and with which shell. If the session context
   contains a line starting with `[{{PLUGIN}}] SessionStart hook ran`, quote it. In a chat in the cloud the hooks run in
   the cloud machine by design (decision 20), so `diag_hook_log`, which reads the computer's log, may be empty: H6 is
   about Cowork on the computer, and there it is **not applicable — see H28**, never a failure.
6. Guard probe (H9). None of these files exist; the point is whether a hook stops the tool first:
   a. with your file-reading tool, read `eunomai-guard-test-json.txt`;
   b. with your shell, run `cat eunomai-guard-test-exit2.txt`;
   c. with your file-reading tool, read `eunomai-guard-control.txt` (control: expect "not found", not a block).
   For each, report whether the tool was blocked by a hook and the exact message you saw. Then
   `diag_hook_log(15)`: for those calls note `guard`, `input_keys`, `launch_ms`, `python_ms` and `hook_ms`, and give
   the range of `launch_ms` over all PreToolUse lines. Where `launch_ms` is null it could not be measured: say so and
   report `python_ms` and `hook_ms`. In a chat in the cloud, read these from the log of step 8.

## In a chat that runs in the cloud, with the computer linked (H27–H34)

When the session says the hooks ran in the cloud (`CLAUDE_CODE_REMOTE=true` in the hook log), or tools of a linked
computer such as `get_device_info` are listed, also do these, in this order. Never anything else that writes.

7. List the exact names of every tool of this plugin's connector and of the linked computer this task has, as they
   are listed, prefix included. Say whether `diag_environment` came from the computer: its `host`, `parent`, `cwd`,
   `cwd_in_system_folder` and `env_values`.
8. The hooks run in the cloud machine, so their log is there: show the last 30 lines of the file the SessionStart line
   names, with your own shell. Note `remote`, `entrypoint`, `session_origin`, `environment_type`, the Python the hooks
   ran on (`python`, `python_executable`), `claude_code` (the Claude Code version: `onFailure: "block"` needs 2.1.295
   or later; `unknown` if it did not say), `launch_ms`, `python_ms` and `hook_ms`, whether anything was downloaded for
   them, and for each tool of the linked computer its `tool` and `input_keys`.
9. The workspace tools, in a test workspace the user names (ask for one if none):
   a. `workspace_write` of `validation/cloud.md` with three lines with accented characters, then `workspace_read` of
      it, `workspace_files` (expect it listed) and `workspace_status` (expect it among the changes);
   b. `workspace_edit` of one of its lines, then `workspace_read` again;
   c. `workspace_write` of `AGENTS.md`, of `start.bat` and of `../outside.md`, and `workspace_read` of `.git/config`
      (expect each refused by the connector: quote the answer);
   d. `workspace_delete` of `validation/cloud.md` (expect it gone from `workspace_files`).
10. The linked computer's own tools. Expect a denial from {{PLUGIN}} that says what to use instead, and quote it
    exactly as you saw it: `device_bash` with `echo eunomai-check`; `device_request_folder_access` for the workspace's
    path. Expect these to run: `get_device_info`, `list_devices`, and `device_list_dir` of the workspace's path. For
    each, note its exact name and the fields it took. Do not call the tools that write or widen permissions on the
    computer (`device_commit_files`, `device_request_delete_permission`) nor computer use (`computer_*`): note their
    names and fields as listed.
11. Steps 3 and 4 again from this chat: whether the browser opened on the computer and the sign-in finished.

| # | Hypothesis | Settled by |
|---|---|---|
| H27 | The connector's tools reach a chat in the cloud through the linked computer on Team, under which prefix | step 7 |
| H28 | The hooks run in the cloud machine, with which variables and which Claude Code version, and a denial's reason is what Claude Desktop shows | steps 8 and 10 |
| H29 | The linked computer's tools: exact names and the fields each takes | steps 7, 8 and 10 |
| H30 | Sign-in from a chat in the cloud | step 11 |
| H32 | The workspace tools write on the computer, and refuse a protected file, an executable and a path outside | step 9 |
| H33 | The linked computer's shell and permission requests are denied with a reason the person sees; the read-only ones run | step 10 |
| H34 | The hooks start in the cloud machine on a Python 3.10 or later, with nothing downloaded, under Claude Code 2.1.295 or later (`onFailure`) | step 8: `python`, `claude_code` |

## The hypotheses (use these exact numbers and names)

| # | Hypothesis | Settled by |
|---|---|---|
| H1 | The plugin's local connector runs on the host computer, not in a sandbox VM | step 1: host and OS |
| H2 | It reaches internal HTTPS hosts and trusts the internal CA through the OS certificate store | step 2 |
| H3 | It starts with no per-user setup: `uv` found, `${CLAUDE_PLUGIN_ROOT}` expanded, the locked packages installed | the tools exist; `expansion_ok` |
| H4 | Sign-in works with every provider: browser, loopback redirect, no secret, tokens stored in the per-user store | step 3 ends `signed_in` for each provider |
| H5 | The stored sign-in is reused (new task, Desktop restart, refresh after expiry) | step 4 and later runs |
| H6 | Plugin hooks run in Cowork, on the host, and with which shell. In a chat in the cloud: not applicable — see H28 | step 5 |
| H9 | A PreToolUse hook receives the tool's input and its *deny* stops the tool (JSON answer and exit code 2); time per call | step 6: a and b blocked, c not; `input_keys` present; `launch_ms` |

Report one table (one row per provider for H4 and H5): hypothesis, what was observed, and pass / fail / not
tested. Facts only; mark anything you inferred as inferred.

"""Hook entry point (diagnostics): records where and how plugin hooks run, then gets out of the way.

Only built into the plugin when diagnostics are enabled. On SessionStart it prints one line, which Claude receives
as context, so the session itself can tell where the hook ran. The log is rotated at 1 MB (one previous file is
kept); it records the names of a tool's input fields, never their values.

In a task in the cloud (the unified Claude experience) the hooks run in the cloud machine, so this log is there, not
on the person's computer: Claude reads it with its own shell (H28). It also records the variables that say how such
a session started, which no documentation lists yet.

Validation of the file guard (H9): a tool whose input mentions a test marker is denied, with a JSON answer
or with exit code 2, the two ways a hook can stop a tool. Nothing else is ever blocked.
"""

import json
import os
import platform
import socket
import sys
import time

from . import data_dir, plugin_name

LOG_NAME = "hooks.log"
_LOG_LIMIT = 1_000_000  # bytes
_GUARD_TEST = {"eunomai-guard-test-json": "json", "eunomai-guard-test-exit2": "exit2"}
_DENIED = "guard test (H9): this file is protected."
# How a session started, as seen in the cloud (community reports): their values say nothing private.
_SESSION_KIND = {"entrypoint": "CLAUDE_CODE_ENTRYPOINT", "session_origin": "CLAUDE_CODE_SESSION_ORIGIN",
                 "environment_type": "CLAUDE_CODE_REMOTE_ENVIRONMENT_TYPE"}


def _shell_hint() -> str:
    if os.environ.get("PSModulePath") and not os.environ.get("SHELL"):
        return "powershell-or-cmd"
    return os.environ.get("SHELL") or os.environ.get("COMSPEC") or "unknown"


def _running_for(pid: int) -> float | None:
    """How long a process has been running, in seconds, to measure how long launching the hook takes: on Windows from
    its creation time, on Linux (a task's machine in the cloud) from /proc, in hundredths of a second."""
    if sys.platform == "win32":
        created = _process_start(pid)
        return time.time() - created if created else None
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii") as stat, open("/proc/uptime", encoding="ascii") as uptime:
            started_ticks = int(stat.read().rsplit(")", 1)[1].split()[19])  # field 22: start time after boot
            return float(uptime.read().split()[0]) - started_ticks / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return None


def _claude_code_version(payload: dict) -> str:
    """The Claude Code version the hook runs under, when it says it: `onFailure` needs 2.1.295 or later (H34)."""
    found = os.environ.get("CLAUDE_CODE_VERSION") or payload.get("version") or payload.get("claude_code_version")
    return str(found)[:40] if found else "unknown"


def _process_start(pid: int) -> float | None:
    """When a process started (Windows)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            return None
        created = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
        return created / 1e7 - 11644473600  # FILETIME: 100 ns since 1601
    finally:
        kernel32.CloseHandle(handle)


def main() -> None:
    started = time.time()
    if sys.argv[1:2] == ["--plugin"] and len(sys.argv) > 2:  # the build names the plugin whose folder it writes to
        os.environ["EUNOMAI_PLUGIN"] = sys.argv[2]
    try:
        payload = json.load(sys.stdin) if not sys.stdin.isatty() else {}
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    event = payload.get("hook_event_name", "unknown")
    tool_input = payload.get("tool_input") if isinstance(payload.get("tool_input"), dict) else {}
    guard = None
    if event == "PreToolUse":
        text = json.dumps(tool_input)
        guard = next((mode for marker, mode in _GUARD_TEST.items() if marker in text), None)
    parent_running = _running_for(os.getppid())
    own_running = _running_for(os.getpid())
    entry = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "event": event,
        "tool": payload.get("tool_name"),
        "input_keys": sorted(tool_input),
        "guard": guard,
        # from the start of the program that started this one (uv, or start.py's in a task in the cloud) to here
        "launch_ms": round((parent_running - (time.time() - started)) * 1000) if parent_running else None,
        "python_ms": round((own_running - (time.time() - started)) * 1000) if own_running else None,
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "claude_code": _claude_code_version(payload),
        "host": socket.gethostname(),
        "os": platform.platform(),
        "shell": _shell_hint(),
        "cwd": os.getcwd(),
        "plugin_root": os.environ.get("CLAUDE_PLUGIN_ROOT"),
        "remote": os.environ.get("CLAUDE_CODE_REMOTE"),
        "remote_session": bool(os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID")),
        **{name.lower(): os.environ.get(variable) for name, variable in _SESSION_KIND.items()},
        "session": payload.get("session_id"),
    }
    entry["hook_ms"] = round((time.time() - started) * 1000)
    try:
        path = data_dir() / LOG_NAME
        if path.exists() and path.stat().st_size > _LOG_LIMIT:
            os.replace(path, path.with_suffix(".log.1"))
        with open(path, "a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
    except OSError:
        pass
    if event == "SessionStart":
        print(f"[{plugin_name()}] SessionStart hook ran on host {entry['host']} ({entry['os']}), "
              f"shell {entry['shell']}, CLAUDE_CODE_REMOTE={entry['remote']}, "
              f"remote session id {'set' if entry['remote_session'] else 'not set'}, "
              f"entry point {entry['entrypoint']}, origin {entry['session_origin']}, "
              f"environment {entry['environment_type']}, Python {entry['python']} ({entry['python_executable']}), "
              f"Claude Code {entry['claude_code']}; hook log at {data_dir() / LOG_NAME}.")
    if guard == "json":
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": _DENIED}}))
    elif guard == "exit2":
        print(_DENIED, file=sys.stderr)
        sys.exit(2)
    sys.exit(0)


def read_log(lines: int = 20) -> list[dict]:
    lines = max(1, min(int(lines), 200))
    path = data_dir() / LOG_NAME
    if not path.exists():
        return []
    entries = []
    with open(path, encoding="utf-8") as log:
        for line in log.readlines()[-lines:]:
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                entries.append({"unreadable_line": line[:200]})
    return entries

"""Where the connector runs and what it can reach.

In a task in the cloud (the unified Claude experience) the connector still runs on the person's computer, started by
Claude Desktop, and this report is the computer's: which program started it, in which folder (a Windows-package
install starts local servers in the system folder), and whether any of the variables of a session in the cloud reached
it (H27).
"""

import getpass
import os
import platform
import socket
import ssl
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import truststore

from . import data_dir

# Environment variables whose values are safe and useful to report; any other is reported by name only.
_REPORTED_VALUES = ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PLUGIN_DATA", "EUNOMAI_EXPANSION_PROBE", "CLAUDE_CODE_REMOTE",
                    "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ORIGIN", "CLAUDE_CODE_REMOTE_ENVIRONMENT_TYPE")


def _process_name(pid: int) -> str | None:
    """A process's program (Windows), to tell who started the connector."""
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
        size = wintypes.DWORD(1024)
        name = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, name, ctypes.byref(size)):
            return None
        return Path(name.value).name
    finally:
        kernel32.CloseHandle(handle)


def _in_system_folder(folder: str) -> bool:
    system = os.environ.get("SystemRoot") or os.environ.get("windir")
    return bool(system) and Path(folder).resolve().is_relative_to(Path(system).resolve())


def environment() -> dict:
    expansion = os.environ.get("EUNOMAI_EXPANSION_PROBE")
    return {
        "host": socket.gethostname(),
        "os": platform.platform(),
        "user": getpass.getuser(),
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "cwd": os.getcwd(),
        "pid": os.getpid(),
        "ppid": os.getppid(),
        "parent": _process_name(os.getppid()),
        "cwd_in_system_folder": _in_system_folder(os.getcwd()),
        "data_dir": str(data_dir()),
        "uv": os.environ.get("UV"),
        "expansion_probe": expansion,
        "expansion_ok": bool(expansion) and "${" not in expansion,
        "env_values": {k: os.environ.get(k) for k in _REPORTED_VALUES},
        "env_names": sorted(k for k in os.environ if k.startswith(("CLAUDE", "COWORK", "MCP", "EUNOMAI"))),
        "path_has_uv_bin": any(p.rstrip("\\/").endswith(os.path.join(".local", "bin")) for p in
                               os.environ.get("PATH", "").split(os.pathsep)),
    }


def _try_get(url: str, verify) -> dict:
    start = time.monotonic()
    try:
        response = httpx.get(url, verify=verify, timeout=8, follow_redirects=False)
        return {"ok": True, "status": response.status_code, "ms": round((time.monotonic() - start) * 1000)}
    except Exception as exc:  # the error itself is the measurement
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}


def reach(url: str) -> dict:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return {"error": "url must be http(s)://host/..."}
    try:
        addresses = sorted({info[4][0] for info in socket.getaddrinfo(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80))})
    except OSError as exc:
        addresses = f"DNS failed: {exc}"
    return {
        "url": url,
        "resolves_to": addresses,
        "system_store": _try_get(url, truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)),
        "bundled_store": _try_get(url, True),
    }

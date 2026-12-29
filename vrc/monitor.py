"""Stable application identities for monitor audio capture.

The user picks applications by executable path, never by process ID: Windows reuses
PIDs, and an update can restart the app with another one. Every time capture starts,
the saved identity is resolved again against the visible windows it owns.
"""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from pathlib import Path

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
TH32CS_SNAPPROCESS = 0x00000002
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
MAX_APPS = 8
_KERNEL32 = None
_KERNEL32_LOCK = threading.Lock()


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def _kernel32():
    """Load kernel32 once and install the shared ctypes prototypes."""
    global _KERNEL32
    if _KERNEL32 is None:
        with _KERNEL32_LOCK:
            if _KERNEL32 is None:
                kernel32 = ctypes.windll.kernel32
                kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                kernel32.OpenProcess.restype = wintypes.HANDLE
                kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
                kernel32.CloseHandle.restype = wintypes.BOOL
                kernel32.QueryFullProcessImageNameW.argtypes = [
                    wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
                kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
                kernel32.GetProcessTimes.argtypes = [
                    wintypes.HANDLE,
                    ctypes.POINTER(wintypes.FILETIME),
                    ctypes.POINTER(wintypes.FILETIME),
                    ctypes.POINTER(wintypes.FILETIME),
                    ctypes.POINTER(wintypes.FILETIME),
                ]
                kernel32.GetProcessTimes.restype = wintypes.BOOL
                kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
                kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
                kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
                kernel32.Process32FirstW.restype = wintypes.BOOL
                kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
                kernel32.Process32NextW.restype = wintypes.BOOL
                _KERNEL32 = kernel32
    return _KERNEL32


def app_identity(path: str) -> str:
    """The saved key: the executable path, case-folded for Windows comparisons."""
    return str(path).replace("/", "\\").strip().casefold()


def app_name(path: str) -> str:
    return Path(path).stem or Path(path).name or str(path)


def process_path(pid: int) -> str:
    """The executable path of one running process, or "" when Windows hides it."""
    if sys.platform != "win32" or pid <= 0:
        return ""
    kernel32 = _kernel32()
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return buffer.value
        return ""
    finally:
        kernel32.CloseHandle(handle)


def process_creation_time(pid: int) -> int:
    """64-bit FILETIME creation timestamp for one process, or 0 when unavailable."""
    if sys.platform != "win32" or pid <= 0:
        return 0
    kernel32 = _kernel32()
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return 0
    try:
        created, exited, kernel, user = (wintypes.FILETIME(), wintypes.FILETIME(),
                                         wintypes.FILETIME(), wintypes.FILETIME())
        if not kernel32.GetProcessTimes(handle, ctypes.byref(created), ctypes.byref(exited),
                                        ctypes.byref(kernel), ctypes.byref(user)):
            return 0
        return (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
    finally:
        kernel32.CloseHandle(handle)


def process_parents() -> dict[int, int]:
    """Snapshot of {pid: parent_pid} on Windows."""
    if sys.platform != "win32":
        return {}
    kernel32 = _kernel32()
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snap or snap == INVALID_HANDLE_VALUE:
        return {}
    parents: dict[int, int] = {}
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
        return parents
    finally:
        kernel32.CloseHandle(snap)


def _find_ancestor(pid: int, candidate_pids: dict[int, dict], parents: dict[int, int],
                   created_cache: dict[int, int]) -> dict | None:
    """Return an active ancestor entry if `pid` sits inside its process tree."""
    def created_of(target_pid: int) -> int:
        if target_pid not in created_cache:
            created_cache[target_pid] = process_creation_time(target_pid)
        return created_cache[target_pid]

    child_created = created_of(pid)
    cur = pid
    visited = {pid}
    while cur in parents:
        ppid = parents[cur]
        if ppid <= 0 or ppid in visited:
            break
        visited.add(ppid)
        parent_created = created_of(ppid)
        if parent_created and child_created and parent_created > child_created:
            # Parent PID was reused after the child started; stop walking this branch.
            break
        ancestor = candidate_pids.get(ppid)
        if ancestor is not None:
            anc_created = ancestor.get("created") or parent_created
            if anc_created and child_created and anc_created <= child_created:
                return ancestor
        cur = ppid
    return None


def running_monitor_apps() -> list[dict]:
    """Visible applications with a stable executable identity, one entry per program."""
    from .music import running_apps
    parents = process_parents()
    created_cache: dict[int, int] = {}
    found: dict[str, dict] = {}
    for pid, title in running_apps():
        path = process_path(pid)
        if not path:
            continue
        created = process_creation_time(pid)
        if not created:
            continue
        created_cache[pid] = created
        identity = app_identity(path)
        entry = {"id": identity, "name": app_name(path), "pid": pid, "created": created, "title": title}
        existing = found.get(identity)
        if existing is None:
            found[identity] = entry
        elif _find_ancestor(existing["pid"], {pid: entry}, parents, created_cache) is not None:
            # Prefer the parent process of the same executable so tree loopback covers all children.
            found[identity] = entry
    return sorted(found.values(), key=lambda app: (app["name"].casefold(), app["id"]))


def supported() -> bool:
    """Process-specific loopback is a Windows 11 feature in this app, like the mixer."""
    if sys.platform != "win32":
        return False
    try:
        from .music import requires_device_routing
    except Exception:      # the mixer's optional resampling package is unavailable
        return False
    if requires_device_routing():
        return False
    try:
        from . import audio
    except Exception:
        return False
    return getattr(audio, "ProcessAudioCapture", None) is not None


def resolve(selected: list[dict]) -> tuple[dict[str, dict], dict[str, str]]:
    """(running identities, why each missing/overlapped one cannot be captured)."""
    running = {app["id"]: app for app in running_monitor_apps()}
    active: dict[str, dict] = {}
    problems: dict[str, str] = {}
    for entry in selected:
        identity = app_identity(entry.get("id", "")) if isinstance(entry, dict) else ""
        if not identity:
            continue
        app = running.get(identity)
        if app is None:
            problems[identity] = "not running"
        elif not app.get("pid") or not app.get("created"):
            problems[identity] = "process identity unavailable"
        else:
            active[identity] = app
    if len(active) > 1:
        parents = process_parents()
        created_cache = {app["pid"]: app["created"] for app in active.values()}
        by_pid = {app["pid"]: app for app in active.values()}
        for identity, app in list(active.items()):
            others = {pid: other for pid, other in by_pid.items() if other["id"] != identity}
            ancestor = _find_ancestor(app["pid"], others, parents, created_cache)
            if ancestor is not None:
                active.pop(identity, None)
                problems[identity] = f"included in {ancestor['name']}"
    return active, problems

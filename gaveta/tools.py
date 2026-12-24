"""The other drawers: things Windows does not do, or hides well.

Everything here only looks, except renaming (which can be undone) and snapshots
(which write only inside Dona Gaveta's own folder or a new folder).
Nothing closes a program, deletes a file or changes a Windows setting.
"""
from __future__ import annotations

import ctypes
import hashlib
import heapq
import json
import os
import shutil
import socket
import stat
import struct
import sys
import time
import uuid
from collections import defaultdict
from ctypes import wintypes
from pathlib import Path

from .core import Move, _digest, next_record

WINDOWS = sys.platform == "win32"
SKIP_FOLDERS = {"appdata", "node_modules", ".git", "$recycle.bin", "__pycache__", ".venv", "venv"}


def human_size(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} TB"


# ---------- space ----------
def walk(root: Path):
    """Yield (path, info) for ordinary files. Never follows links or cloud-only files."""
    pending = [root]
    while pending:
        try:
            entries = list(os.scandir(pending.pop()))
        except OSError:
            continue
        for entry in entries:
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                continue
            if stat.S_ISDIR(info.st_mode):
                if entry.name.lower() not in SKIP_FOLDERS:
                    pending.append(entry.path)
            elif stat.S_ISREG(info.st_mode):
                yield Path(entry.path), info


def biggest_files(root: Path, count: int = 60) -> list[tuple[int, Path]]:
    found = heapq.nlargest(count, ((info.st_size, str(path)) for path, info in walk(root)))
    return [(size, Path(path)) for size, path in found]


def duplicate_groups(root: Path, minimum: int = 1024 * 1024) -> list[tuple[int, list[Path]]]:
    """Groups of identical files, the ones wasting most space first."""
    by_size = defaultdict(list)
    for path, info in walk(root):
        if info.st_size >= minimum:
            by_size[info.st_size].append(path)
    groups = []
    for size, paths in by_size.items():
        if len(paths) < 2:
            continue
        by_digest = defaultdict(list)
        for path in paths:
            digest = _digest(path)
            if digest:
                by_digest[digest].append(path)
        groups += [(size, sorted(same)) for same in by_digest.values() if len(same) > 1]
    groups.sort(key=lambda g: -g[0] * (len(g[1]) - 1))
    return groups


# ---------- processes ----------
def process_name(pid: int) -> str:
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return "Windows" if pid in (0, 4) else "?"
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return Path(buffer.value).name
        return "?"
    finally:
        kernel.CloseHandle(handle)


class _UniqueProcess(ctypes.Structure):
    _fields_ = [("pid", wintypes.DWORD), ("started", wintypes.FILETIME)]


class _ProcessInfo(ctypes.Structure):
    _fields_ = [("process", _UniqueProcess), ("name", wintypes.WCHAR * 256),
                ("service", wintypes.WCHAR * 64), ("type", ctypes.c_int),
                ("status", wintypes.ULONG), ("session", wintypes.DWORD),
                ("restartable", wintypes.BOOL)]


def who_uses(path: Path) -> list[tuple[int, str]]:
    """Programs that keep a file open, asked through the Windows Restart Manager."""
    manager = ctypes.WinDLL("rstrtmgr")
    session, key = wintypes.DWORD(), ctypes.create_unicode_buffer(33)
    error = manager.RmStartSession(ctypes.byref(session), 0, key)
    if error:
        raise OSError(error, "RmStartSession")
    try:
        files = (wintypes.LPCWSTR * 1)(str(path))
        error = manager.RmRegisterResources(session, 1, files, 0, None, 0, None)
        if error:
            raise OSError(error, "RmRegisterResources")
        needed, count, reasons = wintypes.UINT(), wintypes.UINT(0), wintypes.DWORD()
        array = None
        for _ in range(5):  # the list may grow between two calls
            error = manager.RmGetList(session, ctypes.byref(needed), ctypes.byref(count),
                                      array, ctypes.byref(reasons))
            if error != 234:  # ERROR_MORE_DATA
                break
            count = wintypes.UINT(needed.value + 4)
            array = (_ProcessInfo * count.value)()
        if error:
            raise OSError(error, "RmGetList")
        return [(array[i].process.pid, array[i].name) for i in range(count.value)] if array else []
    finally:
        manager.RmEndSession(session)


def listening_ports() -> list[tuple[int, str, int, str]]:
    """(port, address, process id, program) for every TCP port waiting for connections."""
    get_table = ctypes.WinDLL("iphlpapi").GetExtendedTcpTable
    rows = set()
    for family, row_size in ((socket.AF_INET, 24), (socket.AF_INET6, 56)):
        size, buffer, error = wintypes.DWORD(0), None, 122
        for _ in range(5):
            error = get_table(buffer, ctypes.byref(size), False, int(family), 3, 0)
            if error != 122:  # ERROR_INSUFFICIENT_BUFFER
                break
            buffer = ctypes.create_string_buffer(size.value)
        if error or buffer is None:
            continue
        for index in range(struct.unpack_from("<I", buffer.raw)[0]):
            row = buffer.raw[4 + index * row_size:4 + (index + 1) * row_size]
            if family == socket.AF_INET:
                address, port, pid = row[4:8], row[8:10], row[20:24]
            else:
                address, port, pid = row[0:16], row[20:22], row[52:56]
            rows.add((struct.unpack(">H", port)[0], socket.inet_ntop(family, address),
                      struct.unpack("<I", pid)[0]))
    names = {pid: process_name(pid) for _, _, pid in rows}
    return sorted((port, address, pid, names[pid]) for port, address, pid in rows)


# ---------- what starts with Windows ----------
def startup_entries() -> dict[str, str]:
    import winreg
    found = {}
    run = r"Software\Microsoft\Windows\CurrentVersion\Run"
    for hive, view, label in ((winreg.HKEY_CURRENT_USER, 0, "user"),
                              (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY, "all"),
                              (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY, "all 32")):
        try:
            with winreg.OpenKey(hive, run, 0, winreg.KEY_READ | view) as key:
                for index in range(winreg.QueryInfoKey(key)[1]):
                    name, command, _ = winreg.EnumValue(key, index)
                    found[f"{name} ({label})"] = str(command)
        except OSError:
            continue
    for base in ("APPDATA", "PROGRAMDATA"):
        folder = Path(os.environ.get(base, ""), "Microsoft/Windows/Start Menu/Programs/Startup")
        if os.environ.get(base) and folder.is_dir():
            for item in folder.iterdir():
                if item.name.lower() != "desktop.ini":
                    found[f"{item.name} ({base.lower()})"] = str(item)
    return found


def startup_changes(current: dict[str, str], memory: Path) -> tuple[list[str], bool]:
    """Names added or changed since last time, and whether this is the first look."""
    try:
        before = json.loads(memory.read_text(encoding="utf-8"))
        first = not isinstance(before, dict)
    except (OSError, ValueError):
        before, first = {}, True
    memory.write_text(json.dumps(current, ensure_ascii=False), encoding="utf-8")
    return ([] if first else sorted(n for n, c in current.items() if before.get(n) != c)), first


def keep_awake(on: bool) -> bool:
    """Must always be called from the same thread. Ends by itself when the program closes."""
    flags = 0x80000000 | (0x1 | 0x2 if on else 0)
    set_state = ctypes.windll.kernel32.SetThreadExecutionState
    set_state.argtypes, set_state.restype = (wintypes.DWORD,), wintypes.DWORD
    return bool(set_state(flags))


# ---------- renaming ----------
def rename_plan(folder: Path, find: str, replace: str, number: bool) -> tuple[list[Move], list[str]]:
    """Returns the moves and the names left out because of a conflict or an invalid name."""
    files = sorted((p for p in folder.iterdir() if p.is_file() and not p.name.startswith(".")
                    and p.name.lower() != "desktop.ini"), key=lambda p: p.name.lower())
    width = max(2, len(str(len(files))))
    existing = {p.name.lower() for p in folder.iterdir()}
    plan, skipped, taken, counter = [], [], set(), 0
    for path in files:
        if find and find not in path.stem:
            continue
        counter += 1
        stem = path.stem.replace(find, replace) if find else path.stem
        if number:
            stem = f"{counter:0{width}} {stem}".rstrip()
        name = stem + path.suffix
        if name == path.name:
            continue
        key = name.lower()
        bad = (not stem.strip() or stem != stem.strip() or any(c in '<>:"/\\|?*' for c in name)
               or any(ord(c) < 32 for c in name))
        if bad or key in taken or key in existing:
            skipped.append(path.name)
            continue
        taken.add(key)
        plan.append(Move(path, folder / name, "rename"))
    return plan, skipped


# ---------- time machine ----------
class Snapshots:
    """Keeps old versions of a folder. Identical content is stored only once."""

    BIGGEST = 100 * 1024 * 1024

    def __init__(self, home: Path):
        self.home, self.objects, self.lists = home, home / "objects", home / "lists"
        self.objects.mkdir(parents=True, exist_ok=True)
        self.lists.mkdir(exist_ok=True)

    def _store(self, path: Path) -> str:
        """Copy first and hash the copy, so a file changing meanwhile cannot corrupt it."""
        temporary = self.objects / f"writing-{uuid.uuid4().hex}"
        sha = hashlib.sha256()
        try:
            with path.open("rb") as source, temporary.open("wb") as target:
                while chunk := source.read(1024 * 1024):
                    sha.update(chunk)
                    target.write(chunk)
            digest = sha.hexdigest()
            if (self.objects / digest).exists():
                temporary.unlink()
            else:
                os.replace(temporary, self.objects / digest)
            return digest
        except OSError:
            temporary.unlink(missing_ok=True)
            raise

    def take(self, folder: Path) -> tuple[int, list[str]]:
        folder = folder.resolve()
        home = self.home.resolve()
        if home == folder or folder in home.parents:
            raise ValueError("This folder contains the snapshots themselves.")
        files, skipped = {}, []
        for path, info in walk(folder):
            name = path.relative_to(folder).as_posix()
            if info.st_size > self.BIGGEST:
                skipped.append(name)
                continue
            try:
                files[name] = self._store(path)
            except OSError:
                skipped.append(name)
        record = {"folder": str(folder), "time": time.time(), "files": files, "skipped": skipped}
        target = next_record(self.lists)
        temporary = target.with_suffix(".writing")
        temporary.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, target)
        return len(files), skipped

    def all(self) -> list[tuple[Path, dict]]:
        found = []
        for path in sorted(self.lists.glob("*.json"), reverse=True):
            try:
                found.append((path, json.loads(path.read_text(encoding="utf-8"))))
            except (OSError, ValueError):
                continue
        return found

    def restore(self, snapshot: Path) -> tuple[Path, int]:
        """Always writes to a new folder beside the original, never on top of it."""
        record = json.loads(snapshot.read_text(encoding="utf-8"))
        original = Path(record["folder"])
        moment = time.strftime("%Y-%m-%d %Hh%M", time.localtime(record["time"]))
        base = original.with_name(f"{original.name} ({moment})")
        target, number = base, 2
        while target.exists():
            target = base.with_name(f"{base.name} {number}")
            number += 1
        target.mkdir(parents=True)
        limit = target.resolve()
        for name, digest in record["files"].items():
            path = (target / name).resolve()
            if limit not in path.parents:
                raise ValueError(f"Unsafe name in snapshot: {name}")
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.objects / digest, path)
        return target, len(record["files"])

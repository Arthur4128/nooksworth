"""File-tidying engine. No interface code here, so every rule can be tested.

Promises this module keeps:
  * it never deletes a file;
  * it never overwrites a file;
  * it never touches folders, shortcuts, hidden files or unfinished downloads;
  * every move is written to a journal BEFORE it happens, so it can be undone.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

CATEGORIES = {
    "images": "jpg jpeg png gif webp bmp svg heic tif tiff ico avif",
    "videos": "mp4 mov mkv avi webm wmv m4v",
    "audio": "mp3 wav m4a ogg flac aac wma opus",
    "documents": "pdf doc docx odt rtf txt md epub ppt pptx odp",
    "sheets": "xls xlsx csv ods tsv",
    "archives": "zip rar 7z tar gz bz2 xz",
    "installers": "exe msi msix appx dmg apk iso",
}
EXTENSION_TO_CATEGORY = {
    "." + ext: name for name, exts in CATEGORIES.items() for ext in exts.split()
}

FOLDER_NAMES = {
    "pt": {
        "images": "Imagens", "videos": "Vídeos", "audio": "Áudios",
        "documents": "Documentos", "sheets": "Planilhas", "archives": "Compactados",
        "installers": "Instaladores", "others": "Outros", "duplicates": "Repetidos",
    },
    "en": {
        "images": "Images", "videos": "Videos", "audio": "Audio",
        "documents": "Documents", "sheets": "Spreadsheets", "archives": "Archives",
        "installers": "Installers", "others": "Others", "duplicates": "Duplicates",
    },
}

UNFINISHED = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload"}
LEAVE_ALONE = {".lnk", ".url", ".ini", ".website"}
SETTLE_SECONDS = 60


@dataclass(frozen=True)
class Move:
    source: Path
    target: Path
    category: str


def _is_hidden(path: Path, info: os.stat_result) -> bool:
    if path.name.startswith((".", "~$")):
        return True
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM))


def loose_files(folder: Path, now: float | None = None) -> list[tuple[Path, os.stat_result]]:
    """Files sitting directly in `folder` that are safe to move."""
    now = time.time() if now is None else now
    found = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        try:
            info = path.lstat()
        except OSError:
            continue
        if not stat.S_ISREG(info.st_mode) or _is_hidden(path, info):
            continue
        # OneDrive "online only" files: reading them would trigger a download.
        if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            continue
        if path.suffix.lower() in UNFINISHED | LEAVE_ALONE:
            continue
        # Just created or still being written: leave it for the next round.
        if now - max(info.st_mtime, info.st_ctime) < SETTLE_SECONDS:
            continue
        found.append((path, info))
    return found


def _digest(path: Path) -> str | None:
    sha = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                sha.update(chunk)
    except OSError:
        return None
    return sha.hexdigest()


def find_duplicates(files: list[tuple[Path, os.stat_result]]) -> set[Path]:
    """Exact copies only. The oldest file (then the shortest name) is the original."""
    by_size = defaultdict(list)
    for path, info in files:
        if info.st_size:
            by_size[info.st_size].append((path, info))
    copies: set[Path] = set()
    for group in by_size.values():
        if len(group) < 2:
            continue
        by_digest = defaultdict(list)
        for path, info in group:
            digest = _digest(path)
            if digest:
                by_digest[digest].append((path, info))
        for same in by_digest.values():
            same.sort(key=lambda item: (item[1].st_mtime, len(item[0].name), item[0].name))
            copies.update(path for path, _ in same[1:])
    return copies


def _free_name(target: Path, taken: set[str]) -> Path:
    candidate, number = target, 2
    while os.path.lexists(candidate) or str(candidate).lower() in taken:
        candidate = target.with_name(f"{target.stem} ({number}){target.suffix}")
        number += 1
    taken.add(str(candidate).lower())
    return candidate


def make_plan(folder: Path, language: str = "en", now: float | None = None) -> list[Move]:
    """Decide what goes where. Changes nothing on disk."""
    names = FOLDER_NAMES[language]
    files = loose_files(folder, now)
    copies = find_duplicates(files)
    taken: set[str] = set()
    plan = []
    for path, _ in files:
        category = (
            "duplicates" if path in copies
            else EXTENSION_TO_CATEGORY.get(path.suffix.lower(), "others")
        )
        target = _free_name(folder / names[category] / path.name, taken)
        plan.append(Move(path, target, category))
    return plan


def _move_without_overwriting(source: Path, target: Path) -> None:
    if os.path.lexists(target):
        raise FileExistsError(target)
    # On Windows os.rename itself also refuses to replace an existing file.
    os.rename(source, target)


def next_record(folder: Path) -> Path:
    """A name that always sorts after the existing ones, even if the clock did not move."""
    used = [int(p.stem) for p in folder.glob("*.json") if p.stem.isdigit()]
    return folder / f"{max([time.time_ns(), *(n + 1 for n in used)]):020d}.json"


class Journal:
    """One JSON file per tidy-up. Lets any of them be undone, newest first."""

    def __init__(self, folder: Path):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def _write(self, path: Path, record: dict) -> None:
        temporary = path.with_suffix(".writing")
        temporary.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporary, path)

    def _open_records(self) -> list[tuple[Path, dict]]:
        records = []
        for path in sorted(self.folder.glob("*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
                if record["moves"] and not record["undone"]:
                    records.append((path, record))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return records

    def can_undo(self) -> bool:
        return bool(self._open_records())

    def apply(self, plan: list[Move]) -> tuple[int, list[str]]:
        """Run a plan. Returns how many files moved and the names that could not."""
        if not plan:
            return 0, []
        path = next_record(self.folder)
        record = {
            "undone": False,
            "moves": [{"from": str(m.source), "to": str(m.target)} for m in plan],
        }
        self._write(path, record)
        done, failed = [], []
        for move, entry in zip(plan, record["moves"]):
            try:
                move.target.parent.mkdir(exist_ok=True)
                _move_without_overwriting(move.source, move.target)
                done.append(entry)
            except OSError:
                failed.append(move.source.name)
        record["moves"] = done
        self._write(path, record)
        return len(done), failed

    def undo_last(self) -> tuple[int, list[str]]:
        """Put the newest tidy-up back. Files that cannot return stay in the journal."""
        records = self._open_records()
        if not records:
            return 0, []
        path, record = records[-1]
        restored, remaining, failed, folders = 0, [], [], set()
        for entry in reversed(record["moves"]):
            original, current = Path(entry["from"]), Path(entry["to"])
            folders.add(current.parent)
            if not os.path.lexists(current):
                # Moved or deleted by the person since then, or never moved
                # because the program was interrupted. Nothing to bring back.
                if not os.path.lexists(original):
                    failed.append(current.name)
                continue
            try:
                _move_without_overwriting(current, original)
                restored += 1
            except OSError:
                remaining.append(entry)
                failed.append(current.name)
        for folder in folders:
            try:
                folder.rmdir()  # only succeeds when the folder is empty
            except OSError:
                pass
        record["moves"] = list(reversed(remaining))
        record["undone"] = not remaining
        self._write(path, record)
        return restored, failed

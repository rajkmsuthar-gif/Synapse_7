import os
import stat
from itertools import islice
from dataclasses import dataclass, field
from pathlib import Path


IGNORED_FOLDERS = frozenset({".git", ".hg", ".svn", "__pycache__", "node_modules", ".venv"})


@dataclass(frozen=True)
class Item:
    relative: Path
    length: int
    directory: bool

    @property
    def at_root(self):
        return len(self.relative.parts) == 1


@dataclass(frozen=True)
class ScanProblem:
    relative: Path
    operation: str
    reason: str


@dataclass
class Inventory:
    root: Path
    entries: list[Item] = field(default_factory=list)
    ignored_folders: list[Path] = field(default_factory=list)
    skipped_links: list[Path] = field(default_factory=list)
    skipped_special: list[Path] = field(default_factory=list)
    folders_read: int = 0
    entry_limit_reached: bool = False
    source_truncated: bool = False
    problems: list[ScanProblem] = field(default_factory=list)

    @property
    def files(self):
        return [item for item in self.entries if not item.directory]


def path_order(relative):
    text = relative.as_posix()
    return text.casefold(), text


def describe(exc):
    if isinstance(exc, FileNotFoundError):
        return "entry disappeared"
    if isinstance(exc, PermissionError):
        return "permission denied"
    return exc.strerror or type(exc).__name__


def read_folder(folder, remaining=None):
    with os.scandir(folder) as items:
        return sorted(items if remaining is None else islice(items, remaining + 1), key=lambda item: (item.name.casefold(), item.name))


def normal_folder(path):
    # I used to check only is_symlink here. A mapped folder looked ordinary.
    return path.resolve() == path


def add_entry(result, entry, queue):
    path = Path(entry.path)
    relative = path.relative_to(result.root)
    try:
        if entry.is_symlink():
            result.skipped_links.append(relative)
            return

        details = entry.stat(follow_symlinks=False)
        if stat.S_ISDIR(details.st_mode):
            if entry.name.casefold() in IGNORED_FOLDERS:
                result.ignored_folders.append(relative)
                return
            if not normal_folder(path):
                result.skipped_links.append(relative)
                return
            result.entries.append(Item(relative, details.st_size, True))
            queue.append(path)
        elif stat.S_ISREG(details.st_mode):
            if relative == Path(".git"):
                return
            result.entries.append(Item(relative, details.st_size, False))
        else:
            result.skipped_special.append(relative)
    except OSError as exc:
        result.problems.append(ScanProblem(relative, "read details", describe(exc)))
    except RuntimeError:
        result.skipped_links.append(relative)


def collect(root, *, max_entries=None):
    remaining = max_entries
    inventory = Inventory(root)
    pending = [root]
    while pending:
        folder = pending.pop()
        try:
            entries = read_folder(folder, remaining)
        except OSError as exc:
            if folder == root:
                raise
            inventory.problems.append(
                ScanProblem(folder.relative_to(root), "list folder", describe(exc))
            )
            continue

        inventory.folders_read += 1
        if remaining is not None:
            if len(entries) > remaining:
                inventory.entry_limit_reached = True
                entries = entries[:remaining]
            remaining -= len(entries)
        next_folders = []
        for entry in entries:
            add_entry(inventory, entry, next_folders)
        if inventory.entry_limit_reached:
            break
        pending.extend(reversed(next_folders))

    inventory.entries.sort(key=lambda item: path_order(item.relative))
    inventory.problems.sort(key=lambda problem: path_order(problem.relative))
    for paths in (inventory.ignored_folders, inventory.skipped_links, inventory.skipped_special):
        paths.sort(key=path_order)
    return inventory

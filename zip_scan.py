"""Inspect a bounded ZIP central directory without opening archive members."""

import io
import re
import stat
import struct
import unicodedata
import zipfile
from pathlib import PurePosixPath

from checks import review
from git_files import Revision
from inventory import IGNORED_FOLDERS, Inventory, Item, path_order

MAX_ARCHIVE = 12 * 1024 * 1024
MAX_CENTRAL = 2 * 1024 * 1024
MAX_EXPANDED = 256 * 1024 * 1024
MAX_RATIO = 200
RESERVED_NAME = re.compile(r"^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9\u00b9\u00b2\u00b3]|LPT[1-9\u00b9\u00b2\u00b3])$", re.I)
END = struct.Struct("<4s4H2LH")


class ArchiveError(ValueError):
    pass


def verify_directory(data, max_entries):
    index = data.rfind(b"PK\x05\x06", max(0, len(data) - 65557))
    if index < 0 or len(data) - index < END.size:
        raise ArchiveError("Invalid ZIP directory")
    _, disk, directory_disk, disk_count, count, directory_size, directory_offset, comment = END.unpack_from(data, index)
    if (
        disk or directory_disk or count != disk_count or count > max_entries
        or directory_size > MAX_CENTRAL or directory_offset + directory_size != index
        or index + END.size + comment != len(data)
    ):
        raise ArchiveError("Unsupported ZIP layout or archive directory limit exceeded")
    # Verify the declared record count before ZipFile allocates member objects.
    offset = directory_offset
    for _ in range(count):
        if offset + 46 > index or data[offset:offset + 4] != b"PK\x01\x02":
            raise ArchiveError("Invalid ZIP directory entry")
        name, extra, note = struct.unpack_from("<3H", data, offset + 28)
        offset += 46 + name + extra + note
    if offset != index:
        raise ArchiveError("ZIP directory entry count mismatch")


def safe_parts(info):
    name = info.orig_filename.removesuffix("/")
    parts = name.split("/")
    if (
        len(name) > 512 or len(parts) > 40
        or any(
            part in {"", ".", ".."} or part.endswith((" ", "."))
            or any(ch in '\\:<>|?*"' or unicodedata.category(ch) in {"Cc", "Cf", "Cs"} for ch in part)
            or RESERVED_NAME.fullmatch(part.split(".", 1)[0].rstrip())
            for part in parts
        )
    ):
        raise ArchiveError("Archive contains an unsafe path")
    return tuple(parts)


def scan_archive(data, filename, *, max_entries):
    if len(data) > MAX_ARCHIVE:
        raise ArchiveError("ZIP exceeds the upload size limit")
    if not filename.lower().endswith(".zip"):
        raise ArchiveError("Choose a .zip archive")
    name = filename[:-4].strip()
    if not re.fullmatch(r"[\w .-]{1,100}", name) or name in {".", ".."}:
        raise ArchiveError("Use a simple ZIP filename of up to 100 characters")
    verify_directory(data, max_entries)
    inventory = Inventory(PurePosixPath(name))
    entries = {}
    directory_spellings = {}
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for member in archive.infolist():
                parts = safe_parts(member)
                key = tuple(unicodedata.normalize("NFC", part).casefold() for part in parts)
                mode = stat.S_IFMT(member.external_attr >> 16)
                directory = member.is_dir()
                if key in entries or member.flag_bits & 1 or mode not in {0, stat.S_IFREG, stat.S_IFDIR}:
                    raise ArchiveError("Archive contains duplicate, encrypted, linked, or special entries")
                if mode and directory != (mode == stat.S_IFDIR):
                    raise ArchiveError("Archive contains inconsistent entry types")
                if member.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
                    raise ArchiveError("Use a standard stored or deflated ZIP archive")
                if member.file_size > MAX_RATIO * max(1, member.compress_size):
                    raise ArchiveError("Archive exceeds the compression ratio limit")
                total += member.file_size
                if total > MAX_EXPANDED:
                    raise ArchiveError("Archive exceeds the declared expanded size limit")
                entries[key] = (parts, directory, member.file_size)
                for index in range(1, len(key) + int(directory)):
                    prefix = key[:index]
                    spelling = parts[:index]
                    if directory_spellings.setdefault(prefix, spelling) != spelling:
                        raise ArchiveError("Archive contains conflicting directory names")
                    if len(directory_spellings) > max_entries:
                        raise ArchiveError("Archive exceeds the logical directory limit")
    except (zipfile.BadZipFile, UnicodeError, NotImplementedError, struct.error) as exc:
        raise ArchiveError("Invalid ZIP archive") from exc

    for key in entries:
        if any(prefix in entries and not entries[prefix][1] for prefix in (key[:i] for i in range(1, len(key)))):
            raise ArchiveError("Archive paths conflict with file entries")
    roots = {key[0] for key in entries}
    unwrap = len(roots) == 1 and any(len(key) > 1 for key in entries) and all(
        len(key) > 1 or directory for key, (_, directory, _) in entries.items()
    )
    directories = set()
    ignored = set()
    for parts, directory, size in entries.values():
        parts = parts[1:] if unwrap else parts
        if not parts:
            continue
        folder_count = len(parts) if directory else len(parts) - 1
        for index in range(folder_count):
            folder = PurePosixPath(*parts[:index + 1])
            if parts[index].casefold() in IGNORED_FOLDERS:
                ignored.add(folder)
                break
            directories.add(folder)
            if len(directories) + len(inventory.entries) > max_entries:
                raise ArchiveError("Archive exceeds the logical entry limit")
        else:
            if not directory and parts != (".git",):
                inventory.entries.append(Item(PurePosixPath(*parts), size, False))
                if len(directories) + len(inventory.entries) > max_entries:
                    raise ArchiveError("Archive exceeds the logical entry limit")
    inventory.entries.extend(Item(path, 0, True) for path in directories)
    inventory.entries.sort(key=lambda item: path_order(item.relative))
    inventory.ignored_folders = sorted(ignored, key=path_order)
    return review(inventory, revision=Revision((), "ZIP metadata only. Git status is unknown."))

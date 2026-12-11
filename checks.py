
from dataclasses import dataclass
from pathlib import Path

from git_files import Revision, committed_env, env_name
from inventory import Inventory, Item, path_order


ONE_MIB = 1024 * 1024

README_NAMES = (
    "readme.md",
    "readme",
    "readme.rst",
    "readme.txt",
    "readme.adoc",
    "readme.markdown",
)

LICENSE_NAMES = (
    "license",
    "license.md",
    "license.txt",
    "license.rst",
    "licence",
    "licence.md",
    "licence.txt",
    "licence.rst",
    "copying",
    "copying.txt",
)


@dataclass(frozen=True)
class RootChecks:
    readme: Path | None
    license: Path | None
    gitignore: Path | None

    @property
    def count(self):
        return sum(
            path is not None
            for path in (
                self.readme,
                self.license,
                self.gitignore,
            )
        )


@dataclass(frozen=True)
class SizeChecks:
    candidates: int
    largest: int
    on_disk: int
    regular_count: int
    empty: list[Item]
    over_limit: list[Item]


@dataclass(frozen=True)
class EnvChecks:
    revision: Revision
    on_disk_only: list[Path]
    committed_only: list[Path]
    both: list[Path]
    unverified: list[Path]


@dataclass(frozen=True)
class Findings:
    inventory: Inventory
    root_checks: RootChecks
    size_checks: SizeChecks
    env_checks: EnvChecks


def root_docs(files):
    root_files = {
        item.relative.name: item.relative
        for item in files
        if item.at_root
    }

    casefolded = {}

    for name, relative in root_files.items():
        casefolded.setdefault(name.casefold(), relative)

    readme = next(
        (
            casefolded[name]
            for name in README_NAMES
            if name in casefolded
        ),
        None,
    )

    license_path = next(
        (
            casefolded[name]
            for name in LICENSE_NAMES
            if name in casefolded
        ),
        None,
    )

    return RootChecks(
        readme=readme,
        license=license_path,
        gitignore=root_files.get(".gitignore"),
    )


def size_notes(entries, files):
    largest = max(
        (item.length for item in files),
        default=0,
    )

    oversized = [
        item
        for item in files
        if item.length > ONE_MIB
    ]

    oversized.sort(
        key=lambda item: (
            -item.length,
            path_order(item.relative),
        )
    )

    empty = [
        item
        for item in files
        if item.length == 0
    ]

    return SizeChecks(
        candidates=len(files),
        largest=largest,
        on_disk=sum(item.length for item in files),
        regular_count=len(files),
        empty=empty,
        over_limit=oversized,
    )


def env_notes(root, files, *, inspect_git=True, revision=None, working_tree=True):
    if revision is None:
        revision = committed_env(root) if inspect_git else Revision((), "Git HEAD is not inspected for bundled samples.")

    present = {
        item.relative
        for item in files
        if env_name(item.relative)
    }

    committed = set(revision.env_paths)

    return EnvChecks(
        revision=revision,
        unverified=sorted(present, key=path_order) if not revision.available else [],
        on_disk_only=sorted(
            present - committed if revision.available else (),
            key=path_order,
        ),
        committed_only=sorted(
            committed - present if working_tree else committed,
            key=path_order,
        ),
        both=sorted(
            committed & present if working_tree else (),
            key=path_order,
        ),
    )


def review(inventory, *, inspect_git=True, revision=None, working_tree=True):
    files = inventory.files

    return Findings(
        inventory=inventory,
        root_checks=root_docs(files),
        size_checks=size_notes(
            inventory.entries,
            files,
        ),
        env_checks=env_notes(
            inventory.root,
            files,
            inspect_git=inspect_git,
            revision=revision,
            working_tree=working_tree,
        ),
    )

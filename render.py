from pathlib import Path

from checks import Findings


DETAIL_LIMIT = 10


def display(path):
    text = path.as_posix()
    return "".join(
        char if char.isprintable() else ascii(char)[1:-1]
        for char in text
    )


def row(title, value):
    return f"  {title:<24} {value}"


def group(title, items, formatter, full):
    if not items:
        return [row(title, "none")]

    lines = [row(title, f"{len(items):,}")]
    visible = items if full else items[:DETAIL_LIMIT]
    for item in visible:
        lines.append(f"    {formatter(item)}")
    remaining = len(items) - len(visible)
    if remaining:
        lines.append(f"    ... and {remaining:,} more (use --full)")
    return lines


def document(path):
    if path is None:
        return "missing"
    return f"found ({display(path)})"


def basic_rows(checks):
    return [
        "Root files",
        row("README", document(checks.readme)),
        row("License", document(checks.license)),
        row(".gitignore", document(checks.gitignore)),
    ]


def file_details(item):
    return f"{display(item.relative)} ({item.length:,} bytes)"


def sizes_rows(checks, full):
    lines = [
        "File sizes",
        row("Entries checked", f"{checks.candidates:,}"),
        row("Largest entry", f"{checks.largest:,} bytes"),
        row("Regular files found", f"{checks.regular_count:,}"),
        row("Regular file bytes", f"{checks.on_disk:,}"),
    ]
    lines.extend(group("Over 1 MiB", checks.over_limit, file_details, full))
    lines.extend(
        group(
            "Empty files",
            checks.empty,
            lambda item: display(item.relative),
            full,
        )
    )
    return lines


def env_rows(env, full):
    lines = ["Environment files"]
    if env.revision.available:
        lines.extend(group("Committed and on disk", env.both, display, full))
        lines.extend(group("Committed; absent locally", env.committed_only, display, full))
        lines.extend(group("On disk only", env.on_disk_only, display, full))
    else:
        lines.append(f"  {env.revision.note}")
        lines.extend(group(".env on disk (Git status unknown)", env.unverified, display, full))
    return lines


def problem_notes(problem):
    return f"{display(problem.relative)}: {problem.operation} ({problem.reason})"


def coverage_rows(inventory, full):
    lines = [
        "Scan coverage",
        row("Folders opened", f"{inventory.folders_read:,}"),
    ]
    rows = (
        ("Skipped folders", inventory.ignored_folders, display),
        ("Skipped links", inventory.skipped_links, display),
        ("Skipped special entries", inventory.skipped_special, display),
        ("Read problems", inventory.problems, problem_notes),
    )
    for title, items, formatter in rows:
        lines.extend(group(title, items, formatter, full))
    return lines


def summary(findings):
    basics = findings.root_checks
    sizes = findings.size_checks
    env = findings.env_checks
    committed = len(env.revision.env_paths)
    versions = f"{committed:,} committed .env" if env.revision.available else "HEAD unavailable"
    return (
        f"Summary: {basics.count}/3 root files, "
        f"{len(sizes.over_limit):,} oversized, {len(sizes.empty):,} empty, "
        f"{versions}, {len(findings.inventory.problems):,} read problems"
    )


def report_text(findings: Findings, full=False):
    root = findings.inventory.root
    name = display(Path(root.name)) if root.name else display(root)
    title = f"Repo health for {name}"
    sections = [
        [title],
        basic_rows(findings.root_checks),
        sizes_rows(findings.size_checks, full),
        env_rows(findings.env_checks, full),
        coverage_rows(findings.inventory, full),
        [summary(findings)],
    ]
    # TODO: I'd rather put the short review notes at the beginning.
    return "\n\n".join("\n".join(section) for section in sections)

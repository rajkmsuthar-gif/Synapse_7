
from datetime import datetime, timezone

from intelligence import analyze
from git_files import is_env_template
from fix_assistant import suggestions as build_fix_suggestions


def build_report(results, *, list_limit=None):
    inventory = results.inventory
    root = results.root_checks
    sizes = results.size_checks
    env = results.env_checks

    intelligence = analyze(results)
    fix_suggestions = build_fix_suggestions(results, intelligence)

    def path_value(path):
        return path.as_posix() if path is not None else None

    def file_data(item):
        return {
            "path": item.relative.as_posix(),
            "size": item.length,
        }

    report = {
        "repository": inventory.root.name,
        "scoring_version": 2,
        "scanned_at": datetime.now(timezone.utc).isoformat(),

        "documentation": {
            "readme": path_value(root.readme),
            "license": path_value(root.license),
            "gitignore": path_value(root.gitignore),
            "available": root.count,
            "total": 3,
        },

        "statistics": {
            "total_files": sizes.regular_count,
            "total_directories": sum(
                item.directory for item in inventory.entries
            ),
            "total_bytes": sizes.on_disk,
            "largest_file_bytes": sizes.largest,
            "oversized_count": len(sizes.over_limit),
            "empty_count": len(sizes.empty),
        },

        "oversized_files": [
            file_data(item)
            for item in sizes.over_limit
        ],

        "empty_files": [
            file_data(item)
            for item in sizes.empty
        ],

        "environment": {
            "git_head_available": env.revision.available,
            "git_note": env.revision.note,

            "committed_and_local": [
                p.as_posix() for p in env.both
            ],

            "committed_only": [
                p.as_posix() for p in env.committed_only
            ],

            "git_status_unknown": [p.as_posix() for p in env.unverified],
            "local_only": [
                p.as_posix() for p in env.on_disk_only
            ],

            "templates": [
                item.relative.as_posix()
                for item in inventory.files
                if is_env_template(item.relative)
            ],
        },

        "coverage": {
            "status": "partial" if inventory.problems or inventory.entry_limit_reached or inventory.source_truncated else "within_scope",
            "entry_limit_reached": inventory.entry_limit_reached,
            "source_truncated": inventory.source_truncated,
            "folders_scanned": inventory.folders_read,

            "ignored_folders": [
                p.as_posix()
                for p in inventory.ignored_folders
            ],

            "skipped_links": [
                p.as_posix()
                for p in inventory.skipped_links
            ],

            "skipped_special": [
                p.as_posix()
                for p in inventory.skipped_special
            ],

            "errors": [
                {
                    "path": problem.relative.as_posix(),
                    "operation": problem.operation,
                    "reason": problem.reason,
                }
                for problem in inventory.problems
            ],
        },

        "intelligence": intelligence,
        "fix_suggestions": fix_suggestions,
    }
    omitted = {}

    def limit_lists(value, path=""):
        if isinstance(value, dict):
            for key, child in value.items():
                limit_lists(child, f"{path}.{key}" if path else key)
        elif isinstance(value, list):
            if len(value) > list_limit:
                omitted[path] = len(value) - list_limit
                del value[list_limit:]
            for index, child in enumerate(value):
                limit_lists(child, f"{path}.{index}")

    if list_limit is not None:
        limit_lists(report)
    report["omitted_items"] = omitted
    return report

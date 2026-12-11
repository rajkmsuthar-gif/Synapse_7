"""Local report persistence and conservative scan comparison."""

import os
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from api_models import Report

DB_PATH = Path(os.environ.get("REPOPULSE_HISTORY_DB", Path(__file__).parent / ".repopulse" / "history.sqlite3"))


@contextmanager
def connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS scans (
                id TEXT PRIMARY KEY, source TEXT NOT NULL, repository TEXT NOT NULL,
                scanned_at TEXT NOT NULL, report TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS scans_by_date ON scans (scanned_at DESC, id DESC)")
            db.execute("CREATE TABLE IF NOT EXISTS scan_owners (scan_id TEXT PRIMARY KEY, owner TEXT NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS owner_scans ON scan_owners(owner)")
            yield db
    finally:
        db.close()


def save_scan(source, report):
    identifier = uuid4().hex
    report = Report.model_validate(report)
    with connection() as db:
        db.execute("INSERT INTO scans VALUES (?, ?, ?, ?, ?)", (
            identifier, source, report.repository, report.scanned_at.isoformat(), report.model_dump_json(),
        ))
        from accounts import owner
        db.execute("INSERT INTO scan_owners VALUES (?,?)", (identifier, owner.get()))
    return identifier


def current_owner():
    from accounts import owner
    return owner.get()


def read_row(row):
    return {"id": row["id"], "source": row["source"], "report": Report.model_validate_json(row["report"])}


def scans(limit, offset):
    with connection() as db:
        rows = db.execute("SELECT scans.* FROM scans JOIN scan_owners ON scans.id=scan_id WHERE owner=? ORDER BY scanned_at DESC, id DESC LIMIT ? OFFSET ?", (current_owner(), limit + 1, offset)).fetchall()
    items = []
    for row in rows[:limit]:
        report = read_row(row)["report"]
        items.append({
            "id": row["id"], "source": row["source"], "repository": report.repository,
            "scanned_at": report.scanned_at, "score": report.intelligence.score.value,
            "severity_counts": report.intelligence.severity_counts, "coverage": report.coverage.status,
            "github_repository_id": report.github_repository_id,
        })
    return {"items": items, "has_more": len(rows) > limit}


def get_scan(identifier):
    with connection() as db:
        row = db.execute("SELECT scans.* FROM scans JOIN scan_owners ON scans.id=scan_id WHERE id=? AND owner=?", (identifier, current_owner())).fetchone()
    return read_row(row) if row else None


def delete_scan(identifier):
    with connection() as db:
        deleted = db.execute("DELETE FROM scan_owners WHERE scan_id=? AND owner=?", (identifier, current_owner())).rowcount
        if deleted:
            db.execute("DELETE FROM scans WHERE id=?", (identifier,))
        return bool(deleted)


CATEGORIES = {
    "DOC": "Documentation", "SEC": "Environment", "GIT": "Environment",
    "QA": "Tests", "SIZE": "Files", "FILE": "Files",
    "SCAN": "Coverage", "REPO": "Coverage",
}


def comparable_identity(scan):
    name = scan["report"].repository
    return scan["source"], name if scan["source"] == "sample" else name.casefold()


def group_findings(report):
    grouped = defaultdict(list)
    for item in report.intelligence.findings:
        path = None
        if item.evidence and item.code in {"FILE001", "SIZE001"}:
            path = item.evidence[0]
            if item.code == "SIZE001":
                path = path.rsplit(" (", 1)[0]
        grouped[item.code, path].append(item)
    return grouped


def scope(report):
    coverage = report.coverage
    return tuple(frozenset(items) for items in (coverage.ignored_folders, coverage.skipped_links, coverage.skipped_special))


def sufficient(report, reference, code):
    if report.coverage.status != "within_scope" or "intelligence.findings" in report.omitted_items:
        return False
    # These rules are withheld when skipped entries can hide their evidence.
    skipped = report.coverage.skipped_links + report.coverage.skipped_special
    if (code.startswith("DOC") and any("/" not in path for path in skipped)
        or code in {"QA001", "REPO001"} and skipped):
        return False
    if code == "SEC003" and not report.environment.git_head_available and report.scoring_version != reference.scoring_version:
        return False
    exclusions = {"coverage.ignored_folders", "coverage.skipped_links", "coverage.skipped_special"}
    if (report.omitted_items.keys() | reference.omitted_items.keys()) & exclusions:
        return False
    if any(current - previous for current, previous in zip(scope(report), scope(reference))):
        return False
    if code in {"SEC001", "SEC002", "SEC003", "GIT001"}:
        return report.environment.git_head_available == reference.environment.git_head_available
    return True


def compare_scans(before, after, identity_confirmed=False):
    if comparable_identity(before) != comparable_identity(after):
        raise ValueError("Choose scans of the same repository and source")
    left, right = before["report"], after["report"]
    identity_basis = "bundled_sample"
    if before["source"] == "github" and left.github_repository_id and right.github_repository_id:
        if left.github_repository_id != right.github_repository_id or left.github_branch != right.github_branch:
            raise ValueError("GitHub snapshots must have the same repository ID and default branch")
        identity_basis = "github_repository_id"
    elif before["source"] != "sample":
        if not identity_confirmed:
            raise ValueError("Confirm that both snapshots represent the same repository revision line")
        identity_basis = "confirmed_by_reviewer"
    if before["id"] == after["id"] or left.scanned_at > right.scanned_at:
        raise ValueError("Choose two different scans in chronological order")
    previous, current = group_findings(left), group_findings(right)
    changes = []
    counts = defaultdict(lambda: {"new": 0, "resolved": 0, "persistent": 0, "unverified": 0})
    for key in dict.fromkeys([*previous, *current]):
        code, path = key
        old, new = previous.get(key, []), current.get(key, [])
        if old and new:
            status = "persistent"
        elif old:
            status = "resolved" if sufficient(right, left, code) else "unverified"
        else:
            status = "new" if sufficient(left, right, code) else "unverified"
        category = CATEGORIES.get(code.rstrip("0123456789"), "Other")
        counts[category][status] += 1
        changes.append({
            "key": code if path is None else f"{code}:{path}",
            "code": code, "category": category, "status": status,
            "before_count": len(old), "after_count": len(new),
            "before": old[0] if old else None, "after": new[0] if new else None,
        })
    confidence = sufficient(right, left, "") and sufficient(left, right, "") and (
        left.environment.git_head_available == right.environment.git_head_available
    )
    return {
        "before_id": before["id"], "after_id": after["id"],
        "score_before": left.intelligence.score.value, "score_after": right.intelligence.score.value,
        "score_delta": (right.intelligence.score.value - left.intelligence.score.value
                        if left.scoring_version == right.scoring_version else None),
        "identity_basis": identity_basis,
        "comparable_coverage": confidence,
        "coverage_before": left.coverage, "coverage_after": right.coverage,
        "severity_before": left.intelligence.severity_counts, "severity_after": right.intelligence.severity_counts,
        "categories": dict(counts), "changes": changes,
    }

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ScanRequest(BaseModel):
    sample: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class Samples(BaseModel):
    samples: list[str]


class Health(BaseModel):
    status: Literal["healthy"]
    engine: Literal["rule-based"]
    external_ai: Literal[False]


class Documentation(BaseModel):
    readme: str | None
    license: str | None
    gitignore: str | None
    available: int
    total: int


class Statistics(BaseModel):
    total_files: int
    total_directories: int
    total_bytes: int
    largest_file_bytes: int
    oversized_count: int
    empty_count: int


class FileData(BaseModel):
    path: str
    size: int


class Environment(BaseModel):
    git_head_available: bool
    git_note: str | None
    committed_and_local: list[str]
    committed_only: list[str]
    local_only: list[str]
    git_status_unknown: list[str]
    templates: list[str]


class ScanError(BaseModel):
    path: str
    operation: str
    reason: str


class Coverage(BaseModel):
    status: Literal["partial", "within_scope"]
    entry_limit_reached: bool
    source_truncated: bool
    folders_scanned: int
    ignored_folders: list[str]
    skipped_links: list[str]
    skipped_special: list[str]
    errors: list[ScanError]


Severity = Literal["critical", "high", "medium", "low", "info"]


class Finding(BaseModel):
    code: str
    severity: Severity
    title: str
    evidence: list[str]
    recommendation: str


class TestDetection(BaseModel):
    detected: bool
    count: int
    paths: list[str]


class Deduction(BaseModel):
    code: str
    reason: str
    points: int


class Score(BaseModel):
    value: int
    maximum: int
    deductions: list[Deduction]


class ReviewerQuestion(BaseModel):
    code: str
    question: str


class Intelligence(BaseModel):
    score: Score
    reviewer_questions: list[ReviewerQuestion]
    total_findings: int
    severity_counts: dict[Severity, int]
    findings: list[Finding]
    test_detection: TestDetection
    next_action: str
    limitations: list[str]


class CheckResult(BaseModel):
    stage: str
    name: str
    status: Literal["passed", "warning", "failed", "unknown", "not applicable"]
    evidence: str


class FixSuggestion(BaseModel):
    id: str
    finding_code: str
    issue: str
    evidence: list[str]
    why_it_matters: str
    recommendation: str
    suggested_path: str | None
    content: str | None
    complexity: str
    potential_score_improvement: int
    manual_verification: str
    requires_confirmation: bool


class Report(BaseModel):
    inspection: list[CheckResult] = Field(default_factory=list)
    fix_suggestions: list[FixSuggestion] = Field(default_factory=list)
    repository: str
    scoring_version: int = 1
    github_repository_id: int | None = None
    github_branch: str | None = None
    scanned_at: datetime
    documentation: Documentation
    statistics: Statistics
    oversized_files: list[FileData]
    empty_files: list[FileData]
    environment: Environment
    coverage: Coverage
    intelligence: Intelligence
    omitted_items: dict[str, int]


Source = Literal["sample", "github", "zip", "folder"]


class ScanResponse(BaseModel):
    success: Literal[True]
    source: Source
    id: str | None = None
    report: Report



class HistoryItem(BaseModel):
    id: str
    source: Source
    repository: str
    scanned_at: datetime
    score: int
    severity_counts: dict[Severity, int]
    github_repository_id: int | None = None
    coverage: Literal["partial", "within_scope"]


class HistoryPage(BaseModel):
    items: list[HistoryItem]
    has_more: bool


class ScanChange(BaseModel):
    key: str
    code: str
    category: str
    status: Literal["new", "resolved", "persistent", "unverified"]
    before_count: int
    after_count: int
    before: Finding | None
    after: Finding | None


class Comparison(BaseModel):
    before_id: str
    after_id: str
    score_before: int
    score_after: int
    score_delta: int | None
    identity_basis: Literal["confirmed_by_reviewer", "github_repository_id", "bundled_sample"]
    comparable_coverage: bool
    coverage_before: Coverage
    coverage_after: Coverage
    severity_before: dict[Severity, int]
    severity_after: dict[Severity, int]
    categories: dict[str, dict[str, int]]
    changes: list[ScanChange]

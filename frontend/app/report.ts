export const levels = ["critical", "high", "medium", "low", "info"] as const;
export type Severity = typeof levels[number];
export type CheckStatus = "passed" | "warning" | "failed" | "unknown" | "not applicable" | "pending";
export type Check = { stage: string; name: string; status: CheckStatus; evidence: string };
export type Finding = { code: string; severity: Severity; title: string; evidence: string[]; recommendation: string };
export type FixSuggestion = {
  id: string;
  finding_code: string;
  issue: string;
  evidence: string[];
  why_it_matters: string;
  recommendation: string;
  suggested_path: string | null;
  content: string | null;
  complexity: string;
  potential_score_improvement: number;
  manual_verification: string;
  requires_confirmation: boolean;
};
export type Report = {
  inspection?: Check[];
  fix_suggestions?: FixSuggestion[];
  repository: string;
  scoring_version?: number;
  github_repository_id?: number | null;
  github_branch?: string | null;
  scanned_at: string;
  documentation: { readme: string | null; license: string | null; gitignore: string | null; available: number; total: number };
  statistics: { total_files: number; total_directories: number; total_bytes: number; largest_file_bytes: number; oversized_count: number; empty_count: number };
  oversized_files: {path: string; size: number}[];
  empty_files: {path: string; size: number}[];
  environment: { git_head_available: boolean; git_note: string | null; committed_and_local: string[]; committed_only: string[]; local_only: string[]; git_status_unknown: string[]; templates: string[] };
  coverage: { status: "partial" | "within_scope"; entry_limit_reached: boolean; source_truncated: boolean; folders_scanned: number; ignored_folders: string[]; skipped_links: string[]; skipped_special: string[]; errors: {path: string; operation: string; reason: string}[] };
  intelligence: { score: { value: number; maximum: number; deductions: { code: string; reason: string; points: number }[] }; reviewer_questions: { code: string; question: string }[]; total_findings: number; severity_counts: Record<Severity, number>; findings: Finding[]; test_detection: { detected: boolean; count: number; paths: string[] }; next_action: string; limitations: string[] };
  omitted_items: Record<string, number>;
};
export const colors: Record<Severity, string> = { critical: "var(--critical)", high: "var(--high)", medium: "var(--amber)", low: "var(--low)", info: "var(--muted)" };
const plain = (value: string) => value.replace(/[\r\n\t]/g, " ");
const safeMarkdown = (value: string) => plain(value).replace(/[\\`*_{}\[\]()<>#+.!|~-]/g, "\\$&");

export function rootDocumentationUnavailable(report: Report) {
  return report.coverage.status === "partial"
    || [...report.coverage.skipped_links, ...report.coverage.skipped_special].some(path => !path.includes("/"));
}

export function reviewerSummary(report: Report) {
  const { intelligence: i, documentation: d, coverage: c } = report;
  return [
    "RepoLens review · " + plain(report.repository),
    "Health score " + i.score.value + "/" + i.score.maximum + " | " + i.total_findings + " findings | " + d.available + "/" + d.total + " root documents",
    "Coverage: " + (c.status === "partial" ? "Partial" : "Finished within scan scope"),
    "",
    "Scope: This metadata score does not certify security or production readiness.",
    "Next action: " + i.next_action,
    ...i.findings.slice(0, 5).map(f => "- [" + f.severity + "] " + f.title + ": " + f.recommendation),
  ].join("\n");
}

export function markdown(report: Report) {
  const { intelligence: i, environment: e, documentation: d, statistics: s, coverage: c } = report;
  const missing = rootDocumentationUnavailable(report) ? "Unverified" : "Missing";
  return [
    "# RepoLens review for " + safeMarkdown(report.repository),
    "", "Scanned " + report.scanned_at, "",
    "## Overview", "",
    "- Scoped metadata score: " + i.score.value + "/" + i.score.maximum + " (scoring version " + (report.scoring_version ?? 1) + ")",
    "- This score does not certify security or production readiness.",
    "- Findings: " + i.total_findings + " (" + levels.map(level => i.severity_counts[level] + " " + level).join(", ") + ")",
    "- Coverage: " + (c.status === "partial" ? "Partial" : "Finished within scan scope"),
    "- Files: " + s.total_files + " | Folders: " + s.total_directories + " | Bytes: " + s.total_bytes,
    "- README: " + safeMarkdown(d.readme ?? missing),
    "- License: " + safeMarkdown(d.license ?? missing),
    "- .gitignore: " + safeMarkdown(d.gitignore ?? missing),
    "- Test candidates: " + i.test_detection.count,
    ...i.test_detection.paths.map(path => "  - " + safeMarkdown(path)),
    "", "## Recommended action", "", safeMarkdown(i.next_action),
    "", "## Score deductions", "",
    ...i.score.deductions.map(deduction => "- " + deduction.points + " points · " + deduction.code + " · " + safeMarkdown(deduction.reason)),
    "", "## Findings", "",
    ...i.findings.flatMap(f => ["### " + f.code + " · " + safeMarkdown(f.title), "", "Severity: " + f.severity, "", ...f.evidence.map(item => "- " + safeMarkdown(item)), "", safeMarkdown(f.recommendation), ""]),
    "## Environment paths", "", safeMarkdown(e.git_note ?? "Git HEAD metadata available"),
    ...Object.entries({ "Committed and present": e.committed_and_local, "Committed only": e.committed_only, "Confirmed local only": e.local_only, "Git status unknown": e.git_status_unknown, "Templates": e.templates }).flatMap(([label, paths]) => ["", "### " + label, "", ...(paths.length ? paths.map(path => "- " + safeMarkdown(path)) : ["None detected"])]),
    "", "## Coverage details", "",
    "- Folders opened: " + c.folders_scanned,
    "- Entry limit reached: " + (c.entry_limit_reached ? "Yes" : "No"),
    "- Upstream tree truncated: " + (c.source_truncated ? "Yes" : "No"),
    ...Object.entries({ "Ignored folder": c.ignored_folders, "Skipped link": c.skipped_links, "Skipped special entry": c.skipped_special }).flatMap(([label, paths]) => paths.map(path => "- " + label + ": " + safeMarkdown(path))),
    ...c.errors.map(error => "- " + safeMarkdown(error.path + ": " + error.operation + " (" + error.reason + ")")),
    ...Object.entries(report.omitted_items).map(([section, count]) => "- " + count + " additional items omitted from " + safeMarkdown(section)),
    "", "## Reviewer questions", "",
    ...i.reviewer_questions.map(q => "- " + safeMarkdown(q.question)),
    "", "## Limitations", "", ...i.limitations.map(item => "- " + safeMarkdown(item)), "",
  ].join("\n");
}

export function getApiBase() {
  const configured = (process.env.NEXT_PUBLIC_REPOPULSE_API_URL || "").replace(/\/$/, "");
  if (typeof window !== "undefined" && !configured) return "";
  if (typeof window === "undefined") return configured;
  try {
    const url = new URL(configured);
    if ((url.hostname === "127.0.0.1" || url.hostname === "localhost") &&
        (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost")) {
      url.hostname = window.location.hostname;
      return url.toString().replace(/\/$/, "");
    }
  } catch {}
  return configured;
}

export function download(report: Report, format: "json" | "md") {
  const value = format === "json" ? JSON.stringify(report, null, 2) : markdown(report);
  const url = URL.createObjectURL(new Blob([value], { type: format === "json" ? "application/json" : "text/markdown" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "repolens-" + report.repository.replace(/[^a-z\d_.-]/gi, "-") + "." + format;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

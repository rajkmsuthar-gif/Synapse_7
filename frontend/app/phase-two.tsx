"use client";

import { useEffect, useState } from "react";
import { ArrowDown, ArrowRight, ArrowUp, ChevronDown, ClipboardList, Clock3, GitCompareArrows, RefreshCw, Trash2, TrendingUp } from "lucide-react";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { colors, levels, type Finding, type Report, type Severity } from "./report";

export type Source = "sample" | "github" | "zip" | "folder";
export type Scan = { id: string | null; source: Source; report: Report };
export type HistoryItem = {
  id: string; source: Source; repository: string; scanned_at: string; score: number;
  github_repository_id?: number | null;
  coverage: Report["coverage"]["status"]; severity_counts: Record<Severity, number>;
};
type ChangeStatus = "new" | "resolved" | "persistent" | "unverified";
type Change = {
  key: string; code: string; category: string; status: ChangeStatus; before_count: number; after_count: number;
  before: Finding | null; after: Finding | null;
};
export type Comparison = {
  before_id: string; after_id: string; score_before: number; score_after: number; score_delta: number | null;
  identity_basis: "confirmed_by_reviewer" | "github_repository_id" | "bundled_sample";
  comparable_coverage: boolean; coverage_before: Report["coverage"]; coverage_after: Report["coverage"];
  severity_before: Record<Severity, number>; severity_after: Record<Severity, number>;
  categories: Record<string, Record<ChangeStatus, number>>; changes: Change[];
};

export const sourceLabels: Record<Source, string> = {
  sample: "Bundled sample", github: "GitHub committed tree", zip: "ZIP metadata", folder: "Browser folder metadata"
};
const statuses: Record<ChangeStatus, string> = {
  new: "Newly detected", resolved: "Resolved", persistent: "Persistent", unverified: "Unverified change"
};
const signed = (value: number) => value > 0 ? "+" + value : String(value);
const date = (value: string) => new Date(value).toLocaleString();
const identity = (item: HistoryItem) => item.source + ":" + (item.source === "sample" ? item.repository : item.repository.toLowerCase());

export async function apiRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { credentials: "include", cache: "no-store", signal: AbortSignal.timeout(30_000), ...init, headers: { ...init?.headers, ...(init?.method && init.method !== "GET" ? {"X-RepoLens":"1"} : {}) } });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new Error(typeof data?.detail === "string" ? data.detail : "Request failed (HTTP " + response.status + ").");
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export function History({ api, revision, activeRepository, activeSource, onOpen, onRescan }: { api: string; revision: number; activeRepository?: string; activeSource?: Source; onOpen: (scan: Scan) => void; onRescan?: (item: HistoryItem) => void }) {
  const [rows, setRows] = useState<HistoryItem[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [comparison, setComparison] = useState<Comparison | null>(null);
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState(false);
  const [more, setMore] = useState(false);
  const [page, setPage] = useState(0);
  const [generation, setGeneration] = useState(0);
  const [confirm, setConfirm] = useState<string | null>(null);
  const [confirmedPair, setConfirmedPair] = useState("");
  const pairKey = [...selected].sort().join(":");
  const chosen = rows.filter(row => selected.includes(row.id));
  const needsConfirmation = chosen.length === 2 && chosen.some(row =>
    row.source === "zip" || row.source === "folder" || (row.source === "github" && !row.github_repository_id));
  const [filter, setFilter] = useState<ChangeStatus | "all">("all");

  useEffect(() => {
    if (!api) return;
    let active = true;
    apiRequest<{items: HistoryItem[]; has_more: boolean}>(api + "/api/history?offset=" + page * 20)
      .then(result => {
        if (!active) return;
        setRows(result.items);
        setMore(result.has_more);
        setSelected([]);
        setLoading(false);
      })
      .catch(error => { if (active) { setMessage(error instanceof TypeError ? "History connection unavailable. Refresh after the API is online." : error.message); setLoading(false); } });
    return () => { active = false; };
  }, [api, revision, page, generation]);

  function updatePage(next: number) {
    setPage(next); setSelected([]); setComparison(null); setLoading(true); setMessage("");
  }

  async function operation(task: () => Promise<void>) {
    setAction(true); setMessage("");
    try { await task(); }
    catch (error) { setMessage(error instanceof Error ? error.message : "History request failed."); }
    finally { setAction(false); }
  }

  function toggle(item: HistoryItem) {
    setComparison(null);
    setConfirmedPair("");
    if (selected.includes(item.id)) {
      setSelected(selected.filter(id => id !== item.id));
      setMessage("");
      return;
    }
    const first = rows.find(row => row.id === selected[0]);
    if (first && identity(first) !== identity(item)) {
      setMessage("Choose two scans of the same repository and source.");
      return;
    }
    setMessage("");
    setSelected(previous => [...previous.slice(-1), item.id]);
  }

  async function compare() {
    const pair = rows.filter(row => selected.includes(row.id)).sort((a, b) => a.scanned_at.localeCompare(b.scanned_at));
    if (pair.length !== 2 || (needsConfirmation && confirmedPair !== pairKey)) return;
    await operation(async () => {
      const result = await apiRequest<Comparison>(api + "/api/history/compare?before=" + pair[0].id + "&after=" + pair[1].id + "&identity_confirmed=" + String(needsConfirmation && confirmedPair === pairKey));
      setFilter("all");
      setComparison(result);
    });
  }

  return <section className="panel history-panel" id="history">
    <div className="section-title" id="compare">
      <div><h2><Clock3 size={19} /> Scan history</h2><p className="muted">Compare two saved scans of the same repository and source.</p></div>
      <button disabled={selected.length !== 2 || action || loading || (needsConfirmation && confirmedPair !== pairKey)} onClick={compare}><GitCompareArrows size={16} /> Compare selected ({selected.length}/2)</button>
    </div>
    {needsConfirmation && <label className="identity-confirm"><input type="checkbox" checked={confirmedPair === pairKey} onChange={event => { setConfirmedPair(event.target.checked ? pairKey : ""); setComparison(null); }} /><span><strong>I confirm these are snapshots of the same repository.</strong><small>{chosen[0].source === "zip" ? "Matching archive names cannot verify repository identity." : "One of these saved scans has no verified GitHub repository ID."}</small></span></label>}
    {message && <div className="notice history-notice" role="alert">{message}<button disabled={loading} onClick={() => { setLoading(true); setMessage(""); setGeneration(value => value + 1); }}>Refresh history</button></div>}
    {loading ? <div className="scan-loading" role="status">Loading scan history…</div> : rows.length === 0 && !message ? <div className="empty-state">No scans on this page. Completed scans appear here automatically.</div> : (
      <ul className="history-list">{rows.map(item => <li key={item.id}>
        <label className="history-pick"><input type="checkbox" checked={selected.includes(item.id)} onChange={() => toggle(item)} aria-label={"Select " + item.repository + " at " + date(item.scanned_at)} /><span><strong>{item.repository}</strong><small>{sourceLabels[item.source]} · {date(item.scanned_at)}</small></span></label>
        <span className="history-score">{item.score}<small>/100</small></span>
        <span className="status-chip">{item.coverage === "partial" ? "Partial scope" : "Within scope"}</span>
        <div className="actions">
          {onRescan && <button disabled={action} onClick={() => onRescan(item)}><RefreshCw size={14} /> Rescan</button>}
          <button disabled={action} onClick={() => operation(async () => onOpen(await apiRequest<Scan>(api + "/api/history/" + item.id)))}>Reopen <ArrowRight size={14} /></button>
          {confirm === item.id ? <>
            <button className="danger" disabled={action} onClick={() => operation(async () => {
              await apiRequest<void>(api + "/api/history/" + item.id, { method: "DELETE" });
              setConfirm(null); setComparison(null); setSelected([]); setLoading(true);
              if (rows.length === 1 && page > 0) updatePage(page - 1);
              else setGeneration(value => value + 1);
            })}>Delete saved scan</button>
            <button onClick={() => setConfirm(null)}>Cancel</button>
          </> : <button disabled={action} aria-label={"Delete scan for " + item.repository} onClick={() => setConfirm(item.id)}><Trash2 size={15} /></button>}
        </div>
      </li>)}</ul>
    )}
    {(page > 0 || more) && <div className="paging"><button disabled={page === 0 || loading} onClick={() => updatePage(page - 1)}>Previous</button><span>Page {page + 1}</span><button disabled={!more || loading} onClick={() => updatePage(page + 1)}>Next</button></div>}
    {rows.length > 0 && (() => {
      const repoRows = activeRepository
        ? rows.filter(item => item.repository.toLowerCase() === activeRepository.toLowerCase() && (!activeSource || item.source === activeSource))
        : [];
      const seriesSource = repoRows.length >= 2 ? repoRows : rows.slice(0, 12);
      const points = [...seriesSource].reverse().map(item => ({
        id: item.id,
        label: new Date(item.scanned_at).toLocaleDateString(undefined, { month: "short", day: "numeric" }),
        time: date(item.scanned_at),
        repository: item.repository,
        score: item.score,
      }));
      if (points.length < 2) return null;
      return (
        <div className="timeline-section" id="timeline">
          <div className="section-title">
            <div>
              <h3><TrendingUp size={16} /> Repository health timeline</h3>
              <p className="muted">{repoRows.length >= 2 ? `Chronological score progression for ${activeRepository}` : "Chronological score progression across recent scans"}</p>
            </div>
          </div>
          <div className="timeline-chart">
            <ResponsiveContainer width="100%" height={160}>
              <AreaChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
                <XAxis dataKey="label" tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis domain={[0, 100]} tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--border)", borderRadius: 6 }} />
                <Area type="monotone" dataKey="score" name="Health score" stroke="var(--accent)" fill="var(--hint)" strokeWidth={2} isAnimationActive={false} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      );
    })()}
    {comparison && <div className="comparison" aria-live="polite">
      <div className="section-title"><h2><GitCompareArrows size={19} /> Before and after</h2><span className="status-chip">{comparison.comparable_coverage ? "Comparable coverage" : "Coverage differs"}</span></div>
      <div className="compare-score">
        <div><small>Before</small><strong>{comparison.score_before}</strong><ScoreBar value={comparison.score_before} /></div><ArrowRight size={24} />
        <div><small>After</small><strong>{comparison.score_after}</strong><ScoreBar value={comparison.score_after} /></div>
        {comparison.score_delta === null ? <span className="status-chip">Different scoring versions</span> :
          <span className={comparison.score_delta < 0 ? "delta negative" : "delta"}>{comparison.score_delta < 0 ? <ArrowDown size={16} /> : <ArrowUp size={16} />}{signed(comparison.score_delta)} points</span>}
      </div>
      {comparison.identity_basis === "confirmed_by_reviewer" && <p className="muted">Repository identity confirmed by the reviewer.</p>}
      {!comparison.comparable_coverage && <p className="notice">Scores describe the two observed reports. Coverage gaps can affect the difference. Findings with insufficient evidence are marked unverified.</p>}
      <div className="comparison-grid">
        <div><h3>Severity changes</h3><ul className="compare-list">{levels.map(level => <li key={level}><span style={{color: colors[level]}}>{level}</span><span>{comparison.severity_before[level]} → {comparison.severity_after[level]}</span><strong>{signed(comparison.severity_after[level] - comparison.severity_before[level])}</strong></li>)}</ul></div>
        <div><h3>Coverage differences</h3><ul className="compare-list"><li><span>Status</span><strong>{comparison.coverage_before.status === "partial" ? "Partial" : "Within scope"} → {comparison.coverage_after.status === "partial" ? "Partial" : "Within scope"}</strong></li>
          {(["ignored_folders", "skipped_links", "skipped_special", "errors"] as const).map((key, index) => <li key={key}><span>{["Ignored folders", "Skipped links", "Special entries", "Read errors"][index]}</span><strong>{comparison.coverage_before[key].length} → {comparison.coverage_after[key].length}</strong></li>)}
          <li><span>Limits reached</span><strong>{comparison.coverage_before.source_truncated || comparison.coverage_before.entry_limit_reached ? "Yes" : "No"} → {comparison.coverage_after.source_truncated || comparison.coverage_after.entry_limit_reached ? "Yes" : "No"}</strong></li></ul></div>
      </div>
      <h3>Changes by category</h3>
      <div className="category-grid">{Object.entries(comparison.categories).map(([category, counts]) => <div key={category}><strong>{category}</strong><span>{counts.resolved} resolved · {counts.new} new</span><small>{counts.persistent} persistent · {counts.unverified} unverified</small></div>)}</div>
      <label className="filter-label">Finding status <select value={filter} onChange={event => setFilter(event.target.value as ChangeStatus | "all")}><option value="all">All changes</option>{Object.entries(statuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      {comparison.changes.filter(item => filter === "all" || item.status === filter).map(item => <details className="finding" key={item.key}>
        <summary><span className={"change-tag " + item.status}>{statuses[item.status]}</span><span>{(item.after ?? item.before)?.title}<small>{item.code}</small></span><ChevronDown size={16} /></summary>
        <div className="comparison-grid finding-body">{([["Before", item.before, item.before_count], ["After", item.after, item.after_count]] as const).map(([label, finding, count]) => <div key={label}><h3>{label} · {count} listed</h3>{finding ? <><span style={{color: colors[finding.severity]}}>{finding.severity}</span><Evidence finding={finding} /></> : <p className="muted">No visible finding for this rule.</p>}</div>)}</div>
      </details>)}
      {!comparison.changes.some(item => filter === "all" || item.status === filter) && <p className="empty-state">No findings match this filter.</p>}
    </div>}
  </section>;
}

function ScoreBar({ value }: { value: number }) {
  return <meter className="compare-meter" aria-label="Observed health score" min={0} max={100} value={value} />;
}

function Evidence({ finding }: { finding: Finding }) {
  return <ul className="paths">{finding.evidence.map((value, index) => <li key={index}><code>{value}</code></li>)}</ul>;
}

export function Roadmap({ report }: { report: Report }) {
  const [selected, setSelected] = useState<string[]>([]);
  const { score, findings, reviewer_questions } = report.intelligence;
  const byCode = new Map<string, Finding[]>();
  for (const finding of findings) byCode.set(finding.code, [...(byCode.get(finding.code) ?? []), finding]);
  const groups = [
    { title: "Review now", severities: ["critical", "high"] },
    { title: "Fix next", severities: ["medium"] },
    { title: "Improve later", severities: ["low", "info"] },
  ];
  const estimated = Math.max(0, score.maximum - score.deductions.reduce((total, item) => total + (selected.includes(item.code) ? 0 : item.points), 0));
  return <section className="panel roadmap-panel" id="roadmap">
    <div className="section-title"><div><h2><ClipboardList size={19} /> Improvement roadmap</h2><p className="muted">Select rules to estimate the effect of addressing every instance. Selections are a planning aid.</p></div></div>
    <div className="simulator" aria-live="polite"><div><strong>Estimated score simulator</strong><small>Hypothetical · A new scan is needed to verify fixes.</small></div><div><span>{score.value} → </span><strong>{estimated}/{score.maximum}</strong><span> ({signed(estimated - score.value)})</span></div>{selected.length > 0 && <button onClick={() => setSelected([])}>Reset estimate</button>}</div>
    <div className="roadmap-grid">{groups.map(group => <div key={group.title}><h3>{group.title}</h3>
      {[...byCode].filter(([, items]) => group.severities.includes(items[0].severity)).map(([code, items]) => {
        const finding = items[0];
        const points = score.deductions.find(item => item.code === code)?.points ?? 0;
        return <div className="roadmap-item" key={code}><label><input type="checkbox" checked={selected.includes(code)} onChange={() => setSelected(values => values.includes(code) ? values.filter(value => value !== code) : [...values, code])} /><span>{finding.title}<small>{code} · {points} estimated points</small></span></label>
          <details><summary>Evidence and action <ChevronDown size={14} /></summary>{items.map((item, index) => <Evidence key={index} finding={item} />)}<p>{finding.recommendation}</p><p className="muted">{reviewer_questions.find(item => item.code === code)?.question}</p></details></div>;
      })}
      {![...byCode.values()].some(items => group.severities.includes(items[0].severity)) && <p className="muted">No findings in this group.</p>}
    </div>)}</div>
  </section>;
}

export function PrintReport({ scan, onClose }: { scan: Scan; onClose: () => void }) {
  const { report, source } = scan;
  const review = report.intelligence;
  return <article className="print-report">
    <div className="print-controls actions"><button onClick={onClose}>Back to dashboard</button><button className="primary" onClick={() => window.print()}>Print or save as PDF</button></div>
    <header><p>RepoLens repository review</p><h1>{report.repository}</h1><p>{sourceLabels[source]} · {date(report.scanned_at)}</p></header>
    <section><h2>Health assessment</h2><p>{review.score.value}/{review.score.maximum} · {review.total_findings} findings · {report.documentation.available}/{report.documentation.total} root documents</p><p>{review.next_action}</p><p>Scoped metadata score. A score of 100 does not certify security or production readiness.</p></section>
    <section><h2>Prioritized findings</h2>{review.findings.map((finding, index) => <div className="print-finding" key={index}><h3>{finding.code} · {finding.severity} · {finding.title}</h3><Evidence finding={finding} /><p>{finding.recommendation}</p></div>)}
      {!review.findings.length && <p>No findings within the available scan evidence.</p>}</section>
    <section><h2>Scoring methodology</h2><p>Start at 100. Deduct once per distinct rule code. Critical −30, high −15, medium −7, low −2 and informational 0. Scores have a floor of zero. Current scoring excludes coverage and Git-status warnings from deductions; saved reports retain their original rules.</p><ul>{review.score.deductions.map(item => <li key={item.code}>{item.code} · {item.reason} · −{item.points}</li>)}</ul></section>
    <section><h2>Coverage and limitations</h2><p>{report.coverage.status === "partial" ? "Partial scan" : "Finished within scan scope"}. {report.statistics.total_files} regular files. {report.coverage.ignored_folders.length} listed ignored folders, {report.coverage.skipped_links.length} listed skipped links, {report.coverage.skipped_special.length} listed special entries and {report.coverage.errors.length} listed read errors.</p>
      {report.coverage.entry_limit_reached && <p>Scan entry limit reached.</p>}{report.coverage.source_truncated && <p>Upstream tree was truncated.</p>}
      <p>{report.environment.git_note}</p>
      <ul>{[...report.coverage.ignored_folders, ...report.coverage.skipped_links, ...report.coverage.skipped_special, ...report.coverage.errors.map(error => error.path + " · " + error.reason)].map((item, index) => <li key={index}>{item}</li>)}</ul>
      <ul>{review.limitations.map(item => <li key={item}>{item}</li>)}</ul>{Object.entries(report.omitted_items).map(([key, count]) => <p key={key}>{count} additional items omitted from {key}.</p>)}</section>
    <section><h2>Reviewer questions</h2><ul>{review.reviewer_questions.map(item => <li key={item.code}>{item.question}</li>)}</ul></section>
  </article>;
}

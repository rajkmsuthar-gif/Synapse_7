"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  Award,
  BookOpen,
  Check,
  ChevronDown,
  CircleAlert,
  Clipboard,
  Code2,
  FileText,
  FlaskConical,
  FolderGit2,
  GitBranch,
  Layers3,
  ListChecks,
  Play,
  Printer,
  RefreshCw,
  ScanLine,
  ShieldCheck,
  WifiOff,
  X,
} from "lucide-react";
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { CheckList, FolderPicker, liveScan, type Selection, type Update } from "./intake";
import { apiRequest, History, PrintReport, Roadmap, sourceLabels, type Scan, type Source } from "./phase-two";
import { AccountMenu, Appearance, type Identity } from "./portal";
import { colors, download, getApiBase, levels, reviewerSummary, rootDocumentationUnavailable, type Check as InspectionCheck } from "./report";
import { FixAssistant } from "./fix-assistant";
import { Brand, Inspector, WorkspaceNav } from "./workbench";

const sampleLabels: Record<string, string> = {
  good: "Documented project",
  bad: "Sparse project with local configuration",
  messy: "Partial documentation",
};

const pendingChecks: InspectionCheck[] = [
  { stage: "Core", name: "README", status: "pending", evidence: "Waiting for metadata collection…" },
  { stage: "Core", name: "License", status: "pending", evidence: "Waiting for metadata collection…" },
  { stage: "Core", name: "Ignore rules", status: "pending", evidence: "Waiting for metadata collection…" },
  { stage: "Core", name: "Environment filenames", status: "pending", evidence: "Waiting for metadata collection…" },
  { stage: "Core", name: "Git HEAD paths", status: "pending", evidence: "Waiting for metadata collection…" },
  { stage: "Core", name: "Coverage", status: "pending", evidence: "Waiting for metadata collection…" },
  { stage: "Advanced", name: "Test candidates", status: "pending", evidence: "Queued after core rules" },
  { stage: "Advanced", name: "Ecosystem", status: "pending", evidence: "Queued after core rules" },
  { stage: "Advanced", name: "Dependency manifests", status: "pending", evidence: "Queued after core rules" },
  { stage: "Advanced", name: "CI workflows", status: "pending", evidence: "Queued after core rules" },
];

function Panel({ title, icon, children, id }: { title: string; icon: ReactNode; children: ReactNode; id?: string }) {
  return <section className="panel" id={id}><h2>{icon}{title}</h2>{children}</section>;
}

function Paths({ values, empty = "None detected" }: { values: string[]; empty?: string }) {
  return values.length ? <ul className="paths">{values.map((path, index) => <li key={index}><code>{path}</code></li>)}</ul> : <p className="muted">{empty}</p>;
}

function bytes(value: number) {
  if (value < 1024) return value + " B";
  if (value < 1024 * 1024) return (value / 1024).toFixed(1) + " KiB";
  return (value / (1024 * 1024)).toFixed(1) + " MiB";
}

function parseGitHub(raw: string) {
  const match = /^(?:https:\/\/github\.com\/)?([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)\/([A-Za-z0-9_.-]+?)\/?$/i.exec(raw.trim());
  const slug = match?.[2].replace(/\.git$/i, "") ?? "";
  if (!match || match[1].length > 39 || !slug || slug.length > 100 || slug === "." || slug === "..") return null;
  return { owner: match[1], repo: slug };
}

export default function Workspace({
  initialSection,
  savedId,
}: {
  initialSection?: "scan-input" | "history" | "compare";
  savedId?: string;
} = {}) {
  const [api, setApi] = useState("");
  const [user, setUser] = useState<Identity | null>(null);
  const [authNeeded, setAuthNeeded] = useState(false);

  const [samples, setSamples] = useState<string[]>([]);
  const [sample, setSample] = useState("");
  const [source, setSource] = useState<Source>("folder");
  const [github, setGithub] = useState("");
  const [archive, setArchive] = useState<File | null>(null);
  const [folder, setFolder] = useState<Selection | null>(null);

  const [scanResult, setScanResult] = useState<Scan | null>(null);
  const [revision, setRevision] = useState(0);
  const [printView, setPrintView] = useState(false);

  const [catalog, setCatalog] = useState<"loading" | "online" | "offline">("loading");
  const [busy, setBusy] = useState(false);
  const [liveUpdate, setLiveUpdate] = useState<Update | null>(null);
  const [inspectionComplete, setInspectionComplete] = useState(false);
  const [showReport, setShowReport] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState("");
  const [rescanPrompt, setRescanPrompt] = useState("");
  const abortRef = useRef<AbortController | null>(null);

  const report = scanResult?.report ?? null;
  const reportSource = scanResult?.source;

  const bootstrap = useCallback(async (baseUrl: string) => {
    try {
      const sampleRes = await apiRequest<{ samples: string[] }>(baseUrl + "/api/samples");
      setSamples(sampleRes.samples);
      setSample(current => sampleRes.samples.includes(current) ? current : sampleRes.samples[0] ?? "");
      setCatalog("online");
    } catch {
      setCatalog("offline");
      return;
    }

    try {
      const me = await apiRequest<Identity>(baseUrl + "/api/auth/me");
      setUser(me);
      setAuthNeeded(false);
      setRevision(value => value + 1);
      if (savedId) {
        try {
          const saved = await apiRequest<Scan>(baseUrl + "/api/history/" + encodeURIComponent(savedId));
          setScanResult(saved);
          setInspectionComplete(true);
          setShowReport(true);
          window.setTimeout(() => document.getElementById("overview")?.scrollIntoView(), 60);
        } catch (cause) {
          setError(cause instanceof Error ? cause.message : "Could not load saved scan.");
        }
      }
    } catch {
      setUser(null);
      setAuthNeeded(true);
    }
  }, [savedId]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const baseUrl = getApiBase();
      setApi(baseUrl);

      const params = new URLSearchParams(window.location.search);
      const paramSource = params.get("source") as Source | null;
      const paramRepo = params.get("repo") ?? "";
      if (paramSource && ["folder", "github", "zip", "sample"].includes(paramSource)) {
        setSource(paramSource);
        if (paramSource === "github" && paramRepo) setGithub(paramRepo);
        else if (paramSource === "sample" && paramRepo) setSample(paramRepo);
        else if ((paramSource === "folder" || paramSource === "zip") && paramRepo) {
          setRescanPrompt(`Ready to rescan ${paramRepo}. Choose the ${paramSource === "zip" ? "ZIP archive" : "local folder"} below to run a fresh check.`);
        }
      }

      void bootstrap(baseUrl);
      if (initialSection) {
        window.setTimeout(() => {
          document.getElementById(initialSection)?.scrollIntoView();
        }, 120);
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [bootstrap, initialSection]);

  async function executeScan(targetSource: Source, targetInput?: { githubValue?: string; sampleValue?: string }) {
    if (busy) return;
    if (targetSource === "sample" && !(targetInput?.sampleValue ?? sample)) return;
    if (targetSource === "zip" && !archive) return;
    if (targetSource === "folder" && !folder) return;

    const parsedGh = targetSource === "github" ? parseGitHub(targetInput?.githubValue ?? github) : null;
    if (targetSource === "github" && !parsedGh) {
      setError("Enter a public GitHub repository as owner/name or https://github.com/owner/name.");
      return;
    }
    if (targetSource === "zip" && archive && (archive.size > 12 * 1024 * 1024 || !archive.name.toLowerCase().endsWith(".zip"))) {
      setError("Choose a ZIP archive no larger than 12 MiB.");
      return;
    }

    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setBusy(true);
    setError("");
    setFeedback("");
    setRescanPrompt("");
    setInspectionComplete(false);
    setShowReport(false);
    setScanResult(null);
    setLiveUpdate({ stage: "Intake", detail: "Starting metadata inspection…", elapsed: 0, checks: pendingChecks });

    try {
      let body: BodyInit;
      let contentType = "application/json";
      let url = api + "/api/live/" + targetSource;

      if (targetSource === "zip" && archive) {
        url += "?filename=" + encodeURIComponent(archive.name);
        contentType = "application/zip";
        body = archive;
      } else if (targetSource === "folder" && folder) {
        if (folder.files.length === 0) {
          throw Error("The selected folder contains no readable regular files.");
        }
        body = JSON.stringify(folder);
      } else if (targetSource === "github" && parsedGh) {
        body = JSON.stringify(parsedGh);
      } else {
        body = JSON.stringify({ sample: targetInput?.sampleValue ?? sample });
      }

      const result = await liveScan(url, body, contentType, controller.signal, event => {
        setLiveUpdate(prev => ({
          ...event,
          checks: event.checks ?? prev?.checks,
        }));
      });
      if (targetSource === "folder" && folder) {
        if (result.source !== "folder" || result.report.repository !== folder.name) {
          throw Error("The completed report did not match the selected folder.");
        }
        if (result.report.statistics.total_files !== folder.files.length) {
          throw Error("The completed report inventory does not match the selected folder.");
        }
      }
      setScanResult(result);
      setLiveUpdate(prev => ({
        stage: "Inspection complete",
        detail: "All applicable checks have been evaluated.",
        elapsed: prev?.elapsed ?? 0,
        checks: prev?.checks ?? result.report.inspection,
      }));
      setInspectionComplete(true);
      setRevision(value => value + 1);
    } catch (cause) {
      if (cause instanceof Error && cause.name === "AbortError") {
        setFeedback("Inspection cancelled.");
      } else {
        setError(cause instanceof TypeError ? "Could not reach the backend. Start it and retry." : cause instanceof Error ? cause.message : "The scan failed.");
      }
    } finally {
      setBusy(false);
      abortRef.current = null;
    }
  }

  async function scan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await executeScan(source);
  }

  function handleRescan(item: { source: Source; repository: string }) {
    setError("");
    setSource(item.source);
    if (item.source === "github") {
      setGithub(item.repository);
      void executeScan("github", { githubValue: item.repository });
    } else if (item.source === "sample") {
      setSample(item.repository);
      void executeScan("sample", { sampleValue: item.repository });
    } else {
      setRescanPrompt(`Ready to rescan ${item.repository}. Re-select the ${item.source === "zip" ? "ZIP archive" : "local folder"} below.`);
      document.getElementById("scan-input")?.scrollIntoView();
    }
  }

  async function copy() {
    if (!report) return;
    try {
      await navigator.clipboard.writeText(reviewerSummary(report));
      setFeedback("Reviewer summary copied.");
    } catch {
      setFeedback("Clipboard access is unavailable. Select the summary text below to copy it.");
    }
  }

  const intelligence = report?.intelligence;
  const ecosystemCheck = report?.inspection?.find(c => c.name === "Ecosystem");
  const canSubmit = !busy && catalog === "online" && !authNeeded && (
    source === "sample" ? !!sample
      : source === "github" ? !!github.trim()
      : source === "zip" ? !!archive
      : !!folder
  );

  return <>
    <div className="shell" hidden={printView}>
      <WorkspaceNav ready={showReport && !!report} actions={[
        ...(showReport && report ? [
          { label: "Download JSON", run: () => download(report, "json") },
          { label: "Download Markdown", run: () => download(report, "md") },
          { label: "Print report", run: () => setPrintView(true) },
        ] : []),
      ]} />
      <main>
        <a className="skip-target" href="#scan-input">Skip to scan controls</a>
        <header className="topbar">
          <span className="mobile-brand"><Brand />repolens.</span>
          <span className="workspace-crumb">
            <GitBranch size={16} />
            <Link href="/dashboard">Dashboard</Link>
            <span className="slash">/</span>
            <span>Repository inspection</span>
          </span>
          <div className="topbar-right">
            <span className={"connection " + catalog}><i />{catalog === "online" ? "API connected" : catalog === "loading" ? "Connecting" : "API offline"}</span>
            {user ? <AccountMenu user={user} /> : <Appearance />}
          </div>
        </header>
        <div className="content">
          {authNeeded && (
            <div className="notice auth-banner" role="region" aria-label="Guest workspace required">
              <ShieldCheck size={19} />
              <p>Enter a display name to start a local guest session and save personal history.</p>
              <div className="actions">
                <Link href="/login"><button type="button" className="primary">Enter display name</button></Link>
              </div>
            </div>
          )}

          <section className="hero" id="scan-input">
            <h1>Let’s check your repository</h1>
            <p className="tagline">See beyond your code.</p>
            <p className="hero-description">Metadata-only inspection. Your source code is never executed and sensitive environment contents are never read.</p>
            <form className="scan-form" onSubmit={scan}>
              <div className="source-switch" role="group" aria-label="Scan source">
                <button type="button" aria-pressed={source === "folder"} disabled={busy} onClick={() => { setSource("folder"); setError(""); }}>Local folder</button>
                <button type="button" aria-pressed={source === "github"} disabled={busy} onClick={() => { setSource("github"); setError(""); }}>Public GitHub</button>
                <button type="button" aria-pressed={source === "zip"} disabled={busy} onClick={() => { if (source !== "zip") setArchive(null); setSource("zip"); setError(""); }}>ZIP archive</button>
                <button type="button" aria-pressed={source === "sample"} disabled={busy} onClick={() => { setSource("sample"); setError(""); }}>Demo repositories</button>
              </div>
              <label htmlFor={source}>
                {source === "folder" ? "Local project folder"
                  : source === "github" ? "Public GitHub repository URL or owner/name"
                  : source === "zip" ? "Project ZIP archive"
                  : "Bundled demo repository"}
              </label>
              <div className="controls">
                {source === "folder" ? (
                  <FolderPicker selection={folder} disabled={busy || catalog !== "online"} onSelect={setFolder} />
                ) : source === "sample" ? (
                  <div className="select-wrap">
                    <FolderGit2 size={18} />
                    <select id="sample" value={sample} onChange={event => setSample(event.target.value)} disabled={catalog !== "online" || busy || !samples.length}>
                      {!samples.length && <option value="">{catalog === "loading" ? "Loading demos…" : "No demos available"}</option>}
                      {samples.map(value => <option value={value} key={value}>{sampleLabels[value] ?? value}</option>)}
                    </select>
                    <ChevronDown size={15} />
                  </div>
                ) : source === "github" ? (
                  <input
                    id="github"
                    type="text"
                    className="repository-input"
                    value={github}
                    onChange={event => setGithub(event.target.value)}
                    placeholder="owner/repository or https://github.com/owner/repository"
                    disabled={busy || catalog !== "online"}
                    maxLength={200}
                    required
                  />
                ) : (
                  <input
                    id="zip"
                    type="file"
                    className="repository-input upload-input"
                    accept=".zip,application/zip"
                    onChange={event => setArchive(event.target.files?.[0] ?? null)}
                    disabled={busy || catalog !== "online"}
                    required
                    aria-describedby="zip-scope"
                  />
                )}
                <button className="primary" disabled={!canSubmit}>
                  <Play size={15} />
                  {busy ? "Inspecting…" : error ? "Retry scan" : "Run inspection"}
                </button>
                {busy && (
                  <button type="button" onClick={() => abortRef.current?.abort()}>
                    <X size={15} /> Cancel
                  </button>
                )}
              </div>
              {source === "zip" && <p id="zip-scope" className="field-note">12 MiB maximum. Only archive central-directory metadata is analyzed. Git status remains unknown.</p>}
              {rescanPrompt && <p className="field-note">{rescanPrompt}</p>}
            </form>
          </section>

          <div aria-live="polite">
            {catalog === "offline" && <div className="notice"><WifiOff size={19} /><p>Backend unavailable at <code>{api}</code>.</p><button onClick={() => { setCatalog("loading"); void bootstrap(api); }}>Retry connection</button></div>}
            {error && <div className="notice" role="alert"><CircleAlert size={19} /><p>{error}</p></div>}
            {source === "sample" && catalog === "online" && !samples.length && <div className="notice">The backend has no bundled samples.</div>}
            {busy && liveUpdate && (
              <section className="panel live-inspection" role="status">
                <div className="section-title">
                  <div className="live-stage">
                    <span aria-hidden="true" className="scan-spinner" />
                    <div>
                      <h2>Live inspection · {liveUpdate.stage}</h2>
                      <p className="muted">{liveUpdate.detail} ({liveUpdate.elapsed.toFixed(2)}s)</p>
                    </div>
                  </div>
                </div>
                {liveUpdate.checks && <CheckList checks={liveUpdate.checks} />}
              </section>
            )}
            {!busy && inspectionComplete && liveUpdate?.checks && (
              <section className="panel inspection-complete" role="status" aria-live="polite">
                <div className="section-title">
                  <div>
                    <h2><Check size={18} /> Inspection complete</h2>
                    <p className="muted">The repository metadata scan finished. Review the checklist, then open the detailed report.</p>
                  </div>
                  <button
                    type="button"
                    className="primary"
                    onClick={() => {
                      setShowReport(true);
                      window.setTimeout(() => {
                        window.location.hash = "overview";
                        document.getElementById("overview")?.scrollIntoView();
                      }, 40);
                    }}
                  >
                    <ArrowRight size={16} /> View detailed report
                  </button>
                </div>
                {(() => {
                  const checks = liveUpdate.checks ?? [];
                  const counts = {
                    passed: checks.filter(item => item.status === "passed").length,
                    failed: checks.filter(item => item.status === "failed").length,
                    warning: checks.filter(item => item.status === "warning").length,
                    unknown: checks.filter(item => item.status === "unknown" || item.status === "not applicable").length,
                  };
                  return (
                    <div className="inspection-counts" aria-label="Inspection summary">
                      <span><strong>{counts.passed}</strong> passed</span>
                      <span><strong>{counts.failed}</strong> failed</span>
                      <span><strong>{counts.warning}</strong> warning</span>
                      <span><strong>{counts.unknown}</strong> unknown</span>
                    </div>
                  );
                })()}
                <CheckList checks={liveUpdate.checks} />
              </section>
            )}
          </div>

          {showReport && report && intelligence && <>
            <div className="report-head" id="overview">
              <div>
                <h2><FolderGit2 size={22} />{report.repository}</h2>
                <p className="muted">{reportSource && sourceLabels[reportSource]} · {new Date(report.scanned_at).toLocaleString()}</p>
              </div>
              <div className="actions">
                {reportSource && <button onClick={() => handleRescan({ source: reportSource, repository: report.repository })}><RefreshCw size={15} /> Smart rescan</button>}
                <button onClick={() => setPrintView(true)}><Printer size={15} /> Print report</button>
                <button onClick={() => download(report, "json")}><ArrowDownToLine size={15} /> JSON</button>
                <button onClick={() => download(report, "md")}><ArrowDownToLine size={15} /> Markdown</button>
              </div>
            </div>

            {scanResult?.id === null && <div className="notice">This report could not be saved to local history. You can still export it.</div>}
            {report.statistics.total_files === 0 && report.coverage.status !== "partial" && <div className="notice"><CircleAlert size={19} />No regular files were found in the scan scope.</div>}
            {report.coverage.status === "partial" && <div className="notice"><CircleAlert size={19} />Partial scan. Review coverage before relying on the score.</div>}

            <section className="panel passport-panel" aria-label="Project Passport">
              <div className="section-title">
                <div><h2><Award size={18} /> Project passport</h2><p className="muted">Verified metadata identity and inspection scope summary</p></div>
                <span className="status-chip">Scoring v{report.scoring_version ?? 2}</span>
              </div>
              <dl className="passport-grid">
                <div><dt>Repository</dt><dd><code>{report.repository}</code></dd></div>
                <div><dt>Source</dt><dd>{reportSource ? sourceLabels[reportSource] : "Metadata"}</dd></div>
                <div><dt>Ecosystem</dt><dd>{ecosystemCheck?.evidence || "Not identified"}</dd></div>
                <div><dt>Git HEAD evidence</dt><dd>{report.environment.git_head_available ? "Available" : "Unavailable"}</dd></div>
                <div><dt>Coverage</dt><dd>{report.coverage.status === "partial" ? "Partial scope" : "Within scope"}</dd></div>
                <div><dt>Tests detected</dt><dd>{intelligence.test_detection.count} candidate(s)</dd></div>
              </dl>
            </section>

            <div className="overview-grid">
              <Panel title="Health score" icon={<Activity size={18} />}>
                <div className="score">{intelligence.score.value}<span> / {intelligence.score.maximum}</span></div>
                <p className="score-caption">Scoped metadata score. A score of 100 does not certify readiness.</p>
                <meter aria-label="Repository health score" min={0} max={intelligence.score.maximum} value={intelligence.score.value} />
                <details className="disclosure"><summary>Score deductions<ChevronDown size={15} /></summary>
                  {intelligence.score.deductions.length ? <ul>{intelligence.score.deductions.map(item => <li key={item.code}><span>{item.reason}</span><strong>−{item.points}</strong></li>)}</ul> : <p className="muted">No deductions.</p>}
                </details>
              </Panel>
              <Panel title="Severity distribution" icon={<Layers3 size={18} />}>
                <div className="chart"><ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 320, height: 128 }}>
                  <BarChart data={levels.map(level => ({ level, count: intelligence.severity_counts[level] }))} margin={{ top: 5, right: 8, bottom: 0, left: 0 }}>
                    <XAxis dataKey="level" tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis allowDecimals={false} domain={[0, Math.max(1, ...Object.values(intelligence.severity_counts))]} width={24} tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ background: "var(--panel)", border: "1px solid var(--border)", borderRadius: 8 }} />
                    <Bar dataKey="count" name="Findings" radius={[5, 5, 0, 0]} isAnimationActive={false}>{levels.map(level => <Cell key={level} fill={colors[level]} />)}</Bar>
                  </BarChart>
                </ResponsiveContainer></div>
                <ul className="legend">{levels.map(level => <li key={level} style={{ color: colors[level] }}>{level} {intelligence.severity_counts[level]}</li>)}</ul>
              </Panel>
              <Panel title="Documentation" icon={<BookOpen size={18} />}>
                <p className="muted">{report.documentation.available} of {report.documentation.total} root documents found</p>
                <ul className="document-list">{([["README", report.documentation.readme], ["License", report.documentation.license], [".gitignore", report.documentation.gitignore]] as const).map(([name, value]) => <li key={name}><span>{name}</span>{value ? <span className="present"><Check size={14} /><code>{value}</code></span> : <span className="muted">{rootDocumentationUnavailable(report) ? "Unverified" : "Missing"}</span>}</li>)}</ul>
              </Panel>
            </div>

            {!!report.inspection?.length && (
              <Panel title="Inspection checks · Core & advanced" icon={<ShieldCheck size={18} />}>
                <CheckList checks={report.inspection} />
              </Panel>
            )}

            <Panel id="findings" title={"Prioritized findings · " + intelligence.total_findings} icon={<ListChecks size={18} />}>
              <div className="next"><ArrowRight size={18} /><div><strong>Recommended next action</strong><p>{intelligence.next_action}</p></div></div>
              <Inspector key={report.scanned_at} report={report} />
            </Panel>

            <FixAssistant
              report={report}
              onRescan={() => {
                if (reportSource) handleRescan({ source: reportSource, repository: report.repository });
                document.getElementById("scan-input")?.scrollIntoView();
              }}
            />

            <div className="details-grid" id="details">
              <Panel title="Environment paths" icon={<ShieldCheck size={18} />}>
                <p className="muted">{report.environment.git_note || (reportSource === "github" ? "GitHub default-branch tree checked. Local paths are unavailable." : "Git HEAD checked")}</p>
                {Object.entries({ "Committed and present": report.environment.committed_and_local, [reportSource === "github" ? "Committed in default branch" : "Committed only"]: report.environment.committed_only, "Confirmed local only": report.environment.local_only, "Git status unknown": report.environment.git_status_unknown, "Templates": report.environment.templates }).map(([label, values]) => <div className="sub-list" key={label}><h3>{label}</h3><Paths values={values} empty={label !== "Templates" && label !== "Git status unknown" && !report.environment.git_head_available ? "Unavailable without Git HEAD evidence" : "None detected"} /></div>)}
              </Panel>
              <Panel title="Test detection" icon={<FlaskConical size={18} />}><p className="muted">{intelligence.test_detection.count} visible test candidate(s)</p><Paths values={intelligence.test_detection.paths} /><p className="muted">Candidates are identified by path patterns.</p></Panel>
              <Panel title="File statistics" icon={<Code2 size={18} />}>
                <dl className="document-list">{Object.entries({ "Files": report.statistics.total_files, "Directories": report.statistics.total_directories, "Total size": bytes(report.statistics.total_bytes), "Largest file": bytes(report.statistics.largest_file_bytes), "Oversized files": report.statistics.oversized_count, "Empty files": report.statistics.empty_count }).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
                {!!report.oversized_files.length && <Paths values={report.oversized_files.map(file => file.path + " (" + bytes(file.size) + ")")} />}
                {!!report.empty_files.length && <Paths values={report.empty_files.map(file => file.path + " (empty)")} />}
              </Panel>
              <Panel title="Scan coverage" icon={<ScanLine size={18} />}>
                <p>{report.coverage.status === "partial" ? "Partial scan" : "Finished within scan scope"}</p><p className="muted">{reportSource === "github" ? "Default-branch tree metadata" : reportSource === "zip" ? "ZIP central-directory metadata" : report.coverage.folders_scanned + " folders opened"}</p>
                {report.coverage.entry_limit_reached && <p>Scan entry limit reached.</p>}
                {report.coverage.source_truncated && <p>GitHub returned a truncated tree.</p>}
                {Object.entries({ "Ignored folders": report.coverage.ignored_folders, "Skipped links": report.coverage.skipped_links, "Skipped special entries": report.coverage.skipped_special, "Read errors": report.coverage.errors.map(item => item.path + " · " + item.operation + " · " + item.reason) }).map(([label, values]) => <div className="sub-list" key={label}><h3>{label}</h3><Paths values={values} /></div>)}
                {!!Object.keys(report.omitted_items).length && <div className="sub-list"><h3>Report lists shortened</h3><Paths values={Object.entries(report.omitted_items).map(([label, count]) => label + " · " + count + " omitted")} /></div>}
              </Panel>
            </div>

            <Roadmap key={scanResult?.id ?? report.scanned_at} report={report} />

            <Panel title="Reports and reviewer notes" id="review" icon={<FileText size={18} />}>
              <h3>Questions for the team</h3><ul className="questions">{intelligence.reviewer_questions.map(item => <li key={item.code}>{item.question}</li>)}</ul>
              <div className="summary-title"><h3>Reviewer summary</h3><button onClick={copy}><Clipboard size={15} /> Copy summary</button></div><p role="status" className="muted">{feedback}</p>
              <pre className="summary">{reviewerSummary(report)}</pre>
              <details className="disclosure"><summary>Scan limitations<ChevronDown size={15} /></summary><ul className="questions">{intelligence.limitations.map(item => <li key={item}>{item}</li>)}</ul></details>
            </Panel>
          </>}

          <History
            api={api}
            revision={revision}
            activeRepository={report?.repository}
            activeSource={reportSource}
            onRescan={handleRescan}
            onOpen={saved => {
              setScanResult(saved);
              setInspectionComplete(true);
              setShowReport(true);
              setError("");
              setFeedback("");
              window.location.hash = "overview";
              document.getElementById("overview")?.scrollIntoView();
            }}
          />
        </div>
      </main>
    </div>
    {printView && scanResult && <PrintReport scan={scanResult} onClose={() => setPrintView(false)} />}
  </>;
}

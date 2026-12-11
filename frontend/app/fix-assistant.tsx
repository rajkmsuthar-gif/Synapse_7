"use client";

import { useState } from "react";
import { ArrowDownToLine, Check, Clipboard, FileCode2, RefreshCw, ShieldCheck, Sparkles } from "lucide-react";
import type { FixSuggestion, Report } from "./report";

function saveFile(filename: string, value: string, type: string) {
  const url = URL.createObjectURL(new Blob([value], { type }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function downloadName(path: string | null, extension = "txt") {
  const safePath = path?.replace(/[^a-z\d/_.-]/gi, "-").replace(/^\/+|\/+$/g, "");
  return safePath || `repolens-repair.${extension}`;
}

function plan(report: Report, fixes: FixSuggestion[], confirmed: string[]) {
  return {
    format: "RepoLens rule-based repair plan",
    repository: report.repository,
    scanned_at: report.scanned_at,
    observed_score: report.intelligence.score.value,
    coverage: report.coverage.status,
    note: "Suggestions are generated from supported metadata findings. Review and apply manually; no repository files are changed.",
    fixes: fixes.map(({ content, ...item }) => ({
      ...item,
      proposed_content: item.requires_confirmation && !confirmed.includes(item.id) ? null : content,
      confirmation_required: item.requires_confirmation && !confirmed.includes(item.id),
    })),
  };
}

export function FixAssistant({ report, onRescan }: { report: Report; onRescan: () => void }) {
  const fixes = report.fix_suggestions ?? [];
  const [confirmed, setConfirmed] = useState<string[]>([]);
  const [feedback, setFeedback] = useState("");

  async function copy(fix: FixSuggestion) {
    if (!fix.content || (fix.requires_confirmation && !confirmed.includes(fix.id))) return;
    try {
      await navigator.clipboard.writeText(fix.content);
      setFeedback(`Copied suggested content for ${fix.suggested_path}.`);
    } catch {
      setFeedback("Clipboard is unavailable. Expand Preview fix and copy the text manually.");
    }
  }

  function downloadFix(fix: FixSuggestion) {
    if (!fix.content || (fix.requires_confirmation && !confirmed.includes(fix.id))) return;
    saveFile(downloadName(fix.suggested_path), fix.content, "text/plain;charset=utf-8");
  }

  function downloadPlan() {
    saveFile(
      `repolens-${report.repository.replace(/[^a-z\d_.-]/gi, "-")}-repair-plan.json`,
      JSON.stringify(plan(report, fixes, confirmed), null, 2),
      "application/json",
    );
  }

  const hasContent = fixes.some(fix => fix.content);

  return (
    <section className="panel fix-assistant" id="fix-assistant">
      <div className="section-title">
        <div>
          <h2><Sparkles size={18} /> RepoLens Fix Assistant</h2>
          <p className="muted">Deterministic suggestions tied to this scan&apos;s findings. Nothing is applied automatically.</p>
        </div>
        <div className="actions">
          {fixes.length > 0 && <button type="button" onClick={downloadPlan}><ArrowDownToLine size={15} /> Download repair plan</button>}
          <button type="button" onClick={onRescan}><RefreshCw size={15} /> Rescan after changes</button>
        </div>
      </div>
      {fixes.length === 0 ? (
        <div className="fix-empty"><ShieldCheck size={18} /><p>No supported repair suggestions were verified for this report. Review findings and scan coverage manually.</p></div>
      ) : (
        <>
          <div className="fix-assistant-note">
            Suggestions use available paths and file metadata only. They are not code-level diagnoses. Downloaded files are previews; review them before adding to your project.
          </div>
          <div className="fix-list">
            {fixes.map(fix => {
              const isConfirmed = confirmed.includes(fix.id);
              const blocked = fix.requires_confirmation && !isConfirmed;
              return (
                <article className="fix-card" key={fix.id}>
                  <div className="fix-card-head">
                    <div>
                      <span className="fix-code">{fix.finding_code}</span>
                      <h3>{fix.issue}</h3>
                    </div>
                    <span className="fix-complexity">{fix.complexity}</span>
                  </div>
                  <p className="fix-evidence"><strong>Evidence:</strong> {fix.evidence.join(" · ")}</p>
                  <p>{fix.why_it_matters}</p>
                  <p><strong>Suggested action:</strong> {fix.recommendation}</p>
                  {fix.suggested_path && <p><strong>Suggested file:</strong> <code>{fix.suggested_path}</code></p>}
                  <p className="fix-score">Potential score improvement: +{fix.potential_score_improvement} points, hypothetical. Only a later scan can verify any improvement.</p>
                  {fix.requires_confirmation && (
                    <label className="fix-confirm">
                      <input
                        type="checkbox"
                        checked={isConfirmed}
                        onChange={event => setConfirmed(current =>
                          event.target.checked ? [...current, fix.id] : current.filter(id => id !== fix.id)
                        )}
                      />
                      I will select and review the project&apos;s license; this template grants no license.
                    </label>
                  )}
                  <details className="fix-explanation">
                    <summary>Explain issue</summary>
                    <p>{fix.issue} is based on the evidence above. RepoLens scanned names and sizes, not source contents or secret values.</p>
                  </details>
                  {fix.content && !blocked && (
                    <details className="fix-preview">
                      <summary><FileCode2 size={14} /> Preview fix</summary>
                      <pre>{fix.content}</pre>
                    </details>
                  )}
                  {fix.content && blocked && <p className="muted">Preview is available after confirming that the project owner will choose and review a license.</p>}
                  <p className="fix-verify"><strong>Manual verification:</strong> {fix.manual_verification}</p>
                  <div className="actions fix-actions">
                    {fix.content && <>
                      <button type="button" disabled={blocked} onClick={() => void copy(fix)}><Clipboard size={14} /> Copy fix</button>
                      <button type="button" disabled={blocked} onClick={() => downloadFix(fix)}><ArrowDownToLine size={14} /> Download suggested file</button>
                    </>}
                    {fix.requires_confirmation && blocked && <span className="muted">Confirm review before downloading the placeholder.</span>}
                    {isConfirmed && <span className="fix-confirmed"><Check size={14} /> Confirmed for preview</span>}
                  </div>
                </article>
              );
            })}
          </div>
          {hasContent && (
            <button
              type="button"
              onClick={() => {
                const eligible = fixes.filter(fix => fix.content && (!fix.requires_confirmation || confirmed.includes(fix.id)));
                if (!eligible.length) {
                  setFeedback("Confirm the license decision before including its placeholder.");
                  return;
                }
                saveFile(
                  `repolens-${report.repository.replace(/[^a-z\d_.-]/gi, "-")}-repair-bundle.json`,
                  JSON.stringify(plan(report, eligible, confirmed), null, 2),
                  "application/json",
                );
              }}
            >
              <ArrowDownToLine size={15} /> Download repair bundle
            </button>
          )}
          <p className="muted" role="status">{feedback}</p>
        </>
      )}
    </section>
  );
}

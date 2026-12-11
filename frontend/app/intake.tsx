"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, CircleDashed, FolderOpen, X, XCircle } from "lucide-react";
import type { Scan } from "./phase-two";
import type { Check, CheckStatus } from "./report";

export type Selection = { name: string; files: { path: string; size: number }[] };

type Entry = {
  name: string;
  isFile: boolean;
  isDirectory: boolean;
  file: (ok: (f: File) => void, bad: (e: Error) => void) => void;
  createReader: () => { readEntries: (ok: (entries: Entry[]) => void, bad: (e: Error) => void) => void };
};

const ignored = new Set([".git", ".svn", ".hg", "node_modules", ".venv", "__pycache__"]);

export function FolderPicker({
  selection,
  disabled = false,
  onSelect,
}: {
  selection?: Selection | null;
  disabled?: boolean;
  onSelect: (s: Selection | null) => void;
}) {
  const [error, setError] = useState("");

  function select(files: FileList | null) {
    setError("");
    onSelect(null);
    if (!files?.length) return;
    const firstParts = files[0].webkitRelativePath ? files[0].webkitRelativePath.split("/") : [files[0].name];
    const name = firstParts.length > 1 ? firstParts[0] : "selected-folder";
    const list: Selection["files"] = [];
    for (const f of Array.from(files)) {
      const rawParts = f.webkitRelativePath ? f.webkitRelativePath.split("/") : [f.name];
      const parts = rawParts.length > 1 ? rawParts.slice(1) : rawParts;
      if (!parts.length || parts.some(p => !p)) continue;
      if (parts.slice(0, -1).some(p => ignored.has(p.toLowerCase()))) continue;
      list.push({ path: parts.join("/"), size: f.size });
      if (list.length > 5000) {
        setError("Choose a folder with at most 5,000 reviewable files.");
        return;
      }
    }
    onSelect({ name, files: list });
  }

  async function drop(root: Entry | null) {
    if (disabled) return;
    onSelect(null);
    setError("");
    if (!root?.isDirectory) {
      setError("Use the directory picker or drop a folder.");
      return;
    }
    const files: Selection["files"] = [];
    let visited = 0;

    async function walk(entry: Entry, prefix: string) {
      if (++visited > 5001) throw Error("Folder exceeds the entry limit.");
      if (entry.isFile) {
        const f = await new Promise<File>((ok, bad) => entry.file(ok, bad));
        files.push({ path: prefix, size: f.size });
      } else {
        const reader = entry.createReader();
        while (true) {
          const batch = await new Promise<Entry[]>((ok, bad) => reader.readEntries(ok, bad));
          if (!batch.length) break;
          for (const child of batch) {
            if (child.isDirectory && ignored.has(child.name.toLowerCase())) continue;
            await walk(child, prefix ? prefix + "/" + child.name : child.name);
          }
        }
      }
    }

    try {
      await walk(root, "");
      onSelect({ name: root.name, files });
    } catch (e) {
      setError(e instanceof Error ? e.message : "Folder unavailable");
    }
  }

  return (
    <div
      className="folder-pick"
      onDragOver={e => e.preventDefault()}
      onDrop={e => {
        e.preventDefault();
        void drop(e.dataTransfer.items[0]?.webkitGetAsEntry?.() as unknown as Entry | null);
      }}
    >
      <label className="folder-pick-label">
        <span><FolderOpen size={16} /> Choose or drop a local folder</span>
        <input
          type="file"
          multiple
          disabled={disabled}
          {...{ webkitdirectory: "" }}
          onChange={e => select(e.target.files)}
        />
      </label>
      {selection && (
        <div className="folder-selected">
          <span>
            Selected <strong>{selection.name}</strong> · {selection.files.length} reviewable file{selection.files.length === 1 ? "" : "s"}
          </span>
          <button type="button" onClick={() => onSelect(null)} disabled={disabled} aria-label="Clear selected folder">
            <X size={14} /> Clear
          </button>
        </div>
      )}
      <small>
        Metadata-only inspection: only relative paths and byte sizes are sent. Sensitive environment files are never opened and code is never executed.
      </small>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

export type Update = {
  stage: string;
  detail: string;
  elapsed: number;
  checks?: Check[];
  result?: Scan;
  error?: string;
};

export async function liveScan(
  url: string,
  body: BodyInit,
  type: string,
  signal: AbortSignal,
  onEvent: (event: Update) => void
) {
  const res = await fetch(url, {
    method: "POST",
    credentials: "include",
    headers: { "Content-Type": type, "X-RepoLens": "1" },
    body,
    signal,
  });
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw Error(typeof data?.detail === "string" ? data.detail : "Scan request failed");
  }
  if (!res.body) throw Error("Inspection stream unavailable");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    pending += value;
    let end;
    while ((end = pending.indexOf("\n\n")) >= 0) {
      const frame = pending.slice(0, end);
      pending = pending.slice(end + 2);
      if (!frame.startsWith("data: ")) continue;
      const event: Update = JSON.parse(frame.slice(6));
      if (event.error) throw Error(event.error);
      onEvent(event);
      if (event.result) return event.result;
    }
  }
  throw Error("Connection interrupted before the completed report arrived. Check history before retrying.");
}

function StatusIcon({ status }: { status: CheckStatus }) {
  if (status === "passed") return <CheckCircle2 size={16} aria-hidden="true" />;
  if (status === "failed") return <XCircle size={16} aria-hidden="true" />;
  if (status === "warning") return <AlertTriangle size={16} aria-hidden="true" />;
  return <CircleDashed size={16} aria-hidden="true" />;
}

const statusLabels: Record<CheckStatus, string> = {
  passed: "Passed",
  failed: "Failed",
  warning: "Warning",
  unknown: "Unknown",
  "not applicable": "Unavailable",
  pending: "Pending",
};

export function CheckList({ checks }: { checks: Check[] }) {
  const core = checks.filter(item => item.stage.toLowerCase() === "core");
  const advanced = checks.filter(item => item.stage.toLowerCase() !== "core");
  const completedCount = checks.filter(item => item.status !== "pending").length;
  const passedCount = checks.filter(item => item.status === "passed").length;
  const warningCount = checks.filter(item => item.status === "warning").length;
  const failedCount = checks.filter(item => item.status === "failed").length;

  function renderGroup(title: string, items: Check[]) {
    if (!items.length) return null;
    return (
      <div className="check-group">
        <h3>{title} <span>({items.length})</span></h3>
        <div className="check-list">
          {items.map(item => (
            <div key={item.stage + ":" + item.name} data-status={item.status}>
              <span className="check-icon" data-status={item.status}><StatusIcon status={item.status} /></span>
              <strong>{item.name}</strong>
              <small>{item.evidence}</small>
              <b data-status={item.status}>{statusLabels[item.status] ?? item.status}</b>
            </div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="check-groups">
      <div className="check-summary">
        <span>{completedCount} of {checks.length} checks evaluated</span>
        <span>
          <b data-status="passed">{passedCount} passed</b> ·{" "}
          <b data-status="warning">{warningCount} warnings</b> ·{" "}
          <b data-status="failed">{failedCount} failed</b>
        </span>
      </div>
      {renderGroup("Mandatory core checks", core)}
      {renderGroup("Advanced workflow checks", advanced)}
    </div>
  );
}

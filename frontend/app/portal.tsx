"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { apiRequest, sourceLabels, type Source } from "./phase-two";
import { getApiBase } from "./report";
import { Brand } from "./workbench";

export type Identity = { id: string; name: string; provider: string; email: string | null };

type Project = {
  id: string;
  source: Source;
  repository: string;
  scanned_at: string;
  score: number;
  count: number;
  findings: number;
  next_action: string;
  previous_score: number | null;
  history?: { id: string; scanned_at: string; score: number; findings: number }[];
};

type Dashboard = { projects: Project[]; recent: Project[]; total: number };

const post = (path: string, body: object = {}) =>
  apiRequest(getApiBase() + path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

export function Appearance() {
  const [value, setValue] = useState("system");
  useEffect(() => {
    const media = matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const choice = localStorage.getItem("repopulse-theme") || "system";
      setValue(choice);
      document.documentElement.dataset.theme = choice === "system" ? (media.matches ? "dark" : "light") : choice;
    };
    const t = setTimeout(apply, 0);
    media.addEventListener("change", apply);
    return () => {
      clearTimeout(t);
      media.removeEventListener("change", apply);
    };
  }, []);

  return (
    <select
      aria-label="Appearance"
      className="appearance"
      value={value}
      onChange={e => {
        const v = e.target.value;
        setValue(v);
        localStorage.setItem("repopulse-theme", v);
        document.documentElement.dataset.theme = v === "system" ? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : v;
      }}
    >
      <option value="system">System theme</option>
      <option value="light">Light theme</option>
      <option value="dark">Dark theme</option>
    </select>
  );
}

function Mark() {
  return (
    <Link href="/" className="wordmark">
      <Brand />
      <b>RepoLens</b>
    </Link>
  );
}

function AmbientNodes() {
  const [reduceMotion, setReduceMotion] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setReduceMotion(media.matches);
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);

  return (
    <div className="cinematic-landing-bg" aria-hidden="true">
      <div className="landing-light" />
      <div className="perspective-grid" />
      <svg className="repository-network" viewBox="0 0 1200 720" preserveAspectRatio="xMidYMid slice">
        <g className="network-lines" fill="none">
          <path d="M90 148 C260 112 328 228 470 202 S740 126 1110 188" />
          <path d="M148 548 C300 470 430 590 610 500 S910 356 1138 432" />
          <path d="M238 74 L365 194 L318 398 L548 518" />
          <path d="M722 82 L858 242 L790 456 L1012 574" />
          <path d="M470 202 C610 248 650 352 790 456" />
          <path d="M365 194 C520 166 604 112 722 82" />
        </g>
        <g className="network-pulses">
          <circle r="3.5">
            {!reduceMotion && <animateMotion dur="8s" repeatCount="indefinite" path="M90 148 C260 112 328 228 470 202 S740 126 1110 188" />}
          </circle>
          <circle r="3">
            {!reduceMotion && <animateMotion dur="10.5s" begin="-3s" repeatCount="indefinite" path="M148 548 C300 470 430 590 610 500 S910 356 1138 432" />}
          </circle>
          <circle r="2.8">
            {!reduceMotion && <animateMotion dur="7.5s" begin="-1.5s" repeatCount="indefinite" path="M238 74 L365 194 L318 398 L548 518" />}
          </circle>
        </g>
        <g className="repository-nodes">
          {[
            [90, 148], [470, 202], [722, 82], [1110, 188],
            [148, 548], [610, 500], [790, 456], [1138, 432],
            [365, 194], [318, 398], [548, 518], [858, 242],
          ].map(([cx, cy]) => (
            <g key={`${cx}-${cy}`} transform={`translate(${cx} ${cy})`}>
              <circle className="node-ring" r="10" />
              <circle className="node-core" r="3.5" />
            </g>
          ))}
        </g>
        <path className="scan-beam" d="M0 360 C330 330 760 390 1200 350" />
      </svg>
      <div className="repo-label repo-label-one">README.md</div>
      <div className="repo-label repo-label-two">LICENSE</div>
      <div className="repo-label repo-label-three">tests/</div>
      <div className="repo-label repo-label-four">.gitignore</div>
      <div className="repo-label repo-label-five">package.json</div>
    </div>
  );
}

function Diagram() {
  return (
    <div className="repository-visual" aria-hidden="true">
      <div className="visual-orbit visual-orbit-one" />
      <div className="visual-orbit visual-orbit-two" />
      <svg className="lens-diagram" viewBox="0 0 360 300">
        <g fill="none" stroke="currentColor" strokeOpacity="0.48" strokeWidth="1.5">
          <path d="M18 78h78l38 38h72l44-44h92M16 214h70l48-48h92l48 48h70M46 18v52l70 70m86 26 48 48v68" />
          <path d="M134 116l46 46 50-50" strokeDasharray="3 7" />
        </g>
        <g className="visual-node-glow" fill="var(--panel)" stroke="currentColor" strokeWidth="2">
          <circle cx="180" cy="150" r="58" />
          <circle cx="96" cy="116" r="7" />
          <circle cx="250" cy="116" r="7" />
          <circle cx="134" cy="214" r="7" />
          <circle cx="274" cy="214" r="7" />
        </g>
        <g fill="none" stroke="var(--accent)" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.5">
          <path d="m124 154 18 0 12-24 18 48 16-31 15 7h29" />
          <path d="m206 205 25 25" strokeOpacity="0.7" />
        </g>
      </svg>
      <div className="visual-file visual-file-readme">README.md</div>
      <div className="visual-file visual-file-tests">tests/</div>
    </div>
  );
}

export function Landing() {
  const router = useRouter();
  const landingRef = useRef<HTMLElement>(null);
  const [exiting, setExiting] = useState(false);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    if (media.matches) return;
    const root = landingRef.current;
    if (!root) return;
    const updateParallax = (event: PointerEvent) => {
      if (event.pointerType === "touch") return;
      const x = (event.clientX / window.innerWidth - 0.5) * 2;
      const y = (event.clientY / window.innerHeight - 0.5) * 2;
      root.style.setProperty("--pointer-x", x.toFixed(3));
      root.style.setProperty("--pointer-y", y.toFixed(3));
    };
    window.addEventListener("pointermove", updateParallax, { passive: true });
    return () => window.removeEventListener("pointermove", updateParallax);
  }, []);

  function startWorkspace() {
    if (exiting) return;
    setExiting(true);
    window.setTimeout(() => router.push("/login"), 220);
  }

  return (
    <main ref={landingRef} className={"portal landing-portal" + (exiting ? " landing-exiting" : "")}>
      <AmbientNodes />
      <header className="landing-nav">
        <Mark />
        <div className="header-actions">
          <Appearance />
        </div>
      </header>
      <section className="welcome">
        <div className="landing-copy">
          <h1>
            <span>Good code deserves</span>
            <span>a closer look.</span>
          </h1>
          <p>Inspect your repository. Understand what matters. Build better with every review.</p>
          <div className="welcome-actions">
            <button type="button" className="cta landing-cta" onClick={startWorkspace}>
              <span>Let&apos;s get started</span>
              <span className="landing-arrow" aria-hidden="true">→</span>
            </button>
          </div>
        </div>
        <Diagram />
      </section>
    </main>
  );
}

export function AuthForm({ register = false }: { register?: boolean }) {
  void register;
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = Object.fromEntries(new FormData(e.currentTarget));
    const name = String(fields.name ?? "").trim();
    if (!name) {
      setError("Enter a valid display name.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await post("/api/auth/guest", { name });
      router.replace("/dashboard");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start your workspace.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="portal">
      <header>
        <Mark />
        <Appearance />
      </header>
      <section className="auth-layout">
        <aside>
          <Diagram />
          <h1>See beyond your code.</h1>
          <p>Your repository reviews, health timelines, and before-and-after comparisons in one workspace.</p>
        </aside>
        <div className="auth-box">
          <h2>Welcome to your workspace</h2>
          <p>Your work stays in this browser session. This is a local guest workspace, not username-based account authentication.</p>
          <form onSubmit={submit}>
            <label>
              Username or display name
              <input required name="name" maxLength={80} autoComplete="nickname" />
            </label>
            <button className="primary" disabled={busy}>{busy ? "Opening workspace…" : "Let’s get started"}</button>
          </form>
          <small>Privacy: scans and display names are stored locally and remain isolated by your secure guest session.</small>
          {error && <p className="portal-error" role="alert">{error}</p>}
        </div>
      </section>
    </main>
  );
}

export function AccountMenu({ user }: { user: Identity }) {
  const [error, setError] = useState("");
  const detailsRef = useRef<HTMLDetailsElement>(null);

  useEffect(() => {
    const onPointer = (event: MouseEvent) => {
      if (detailsRef.current?.open && !detailsRef.current.contains(event.target as Node)) {
        detailsRef.current.open = false;
      }
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape" && detailsRef.current?.open) {
        detailsRef.current.open = false;
      }
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, []);

  const initials = user.name.trim().slice(0, 2).toUpperCase() || "RL";

  return (
    <details className="account-menu" ref={detailsRef}>
      <summary>
        <b>{initials}</b> <span>{user.name}</span>
      </summary>
      <div>
        <strong>{user.name}</strong>
        <small>{user.email || "Guest workspace"} · {user.provider}</small>
        <Link href="/dashboard" onClick={() => { if (detailsRef.current) detailsRef.current.open = false; }}>Personal dashboard</Link>
        <Link href="/projects" onClick={() => { if (detailsRef.current) detailsRef.current.open = false; }}>Projects</Link>
        <Link href="/scan/new" onClick={() => { if (detailsRef.current) detailsRef.current.open = false; }}>Let’s check</Link>
        <Link href="/settings" onClick={() => { if (detailsRef.current) detailsRef.current.open = false; }}>Profile settings</Link>
        <Appearance />
        <button
          type="button"
          onClick={async () => {
            try {
              await post("/api/auth/logout");
              location.replace("/login");
            } catch {
              setError("Could not sign out. Retry.");
            }
          }}
        >
          Log out
        </button>
        {error && <p className="portal-error" role="alert">{error}</p>}
      </div>
    </details>
  );
}

export function Personal({ view = "dashboard" }: { view?: "dashboard" | "projects" | "settings" }) {
  const [user, setUser] = useState<Identity | null>(null);
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [unauthenticated, setUnauthenticated] = useState(false);
  const [name, setName] = useState("");
  const [feedback, setFeedback] = useState("");

  async function loadWorkspace() {
    const baseUrl = getApiBase();
    setError("");
    setUnauthenticated(false);
    try {
      const me = await apiRequest<Identity>(baseUrl + "/api/auth/me");
      setUser(me);
      setName(me.name);
      const stats = await apiRequest<Dashboard>(baseUrl + "/api/dashboard");
      setData(stats);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Connection unavailable";
      if (message.toLowerCase().includes("sign in")) {
        setUnauthenticated(true);
      } else {
        setError(message);
      }
    }
  }

  useEffect(() => {
    const timer = window.setTimeout(() => void loadWorkspace(), 0);
    return () => window.clearTimeout(timer);
  }, []);

  async function save(e: FormEvent) {
    e.preventDefault();
    try {
      const me = (await post("/api/auth/profile", { name })) as Identity;
      setUser(me);
      setFeedback("Profile saved.");
    } catch (e) {
      setFeedback(e instanceof Error ? e.message : "Update failed");
    }
  }

  const avgScore = data?.projects.length
    ? Math.round(data.projects.reduce((sum, item) => sum + item.score, 0) / data.projects.length)
    : null;
  const openFindings = data?.projects.reduce((sum, item) => sum + item.findings, 0) ?? 0;

  return (
    <main className="portal">
      <header>
        <Mark />
        {user ? <AccountMenu user={user} /> : <Appearance />}
      </header>
      {unauthenticated && (
        <section className="auth-box guest-prompt">
          <h2>Welcome to your workspace</h2>
          <p>Enter a display name to open a private local guest workspace and access saved repository checks.</p>
          <div className="welcome-actions">
            <Link className="cta" href="/login">Enter display name →</Link>
          </div>
        </section>
      )}
      {error && (
        <p className="portal-error" role="alert">
          {error} <Link href="/login">Open workspace</Link>
        </p>
      )}
      {user && data ? (
        <section className="personal">
          <nav aria-label="Workspace views">
            <Link href="/dashboard" aria-current={view === "dashboard" ? "page" : undefined}>Dashboard</Link>
            <Link href="/projects" aria-current={view === "projects" ? "page" : undefined}>Projects</Link>
            <Link href="/scan/new">Let’s check</Link>
            <Link href="/history">History</Link>
            <Link href="/compare">Compare</Link>
            <Link href="/settings" aria-current={view === "settings" ? "page" : undefined}>Settings</Link>
          </nav>

          {view === "settings" ? (
            <form className="auth-box" onSubmit={save}>
              <h1>Profile settings</h1>
              <p>{user.provider} account · {user.email || "Guest workspace"}</p>
              <label>
                Display name
                <input value={name} onChange={e => setName(e.target.value)} required maxLength={80} />
              </label>
              <label>
                Theme preference
                <Appearance />
              </label>
              <button className="primary">Save profile</button>
              <span role="status">{feedback}</span>
            </form>
          ) : (
            <>
              <div className="personal-head">
                <div>
                  <h1>
                    {view === "projects"
                      ? "Your projects"
                      : "Good " + (new Date().getHours() < 12 ? "morning" : new Date().getHours() < 18 ? "afternoon" : "evening") + ", " + user.name}
                  </h1>
                  <p>{data.projects.length} repositories reviewed · {data.total} completed scans · API connected</p>
                </div>
                <Link className="cta" href="/scan/new">Let’s check →</Link>
              </div>

              <div className="stats-strip" aria-label="Project statistics">
                <div><small>Repositories reviewed</small><strong>{data.projects.length}</strong></div>
                <div><small>Completed scans</small><strong>{data.total}</strong></div>
                <div><small>Average latest score</small><strong>{avgScore !== null ? `${avgScore}/100` : "—"}</strong></div>
                <div><small>Open findings (latest)</small><strong>{openFindings}</strong></div>
              </div>

              {!data.total ? (
                <section className="empty-state">
                  <h2>Your first review starts here</h2>
                  <p>Choose a local folder, public GitHub repository, ZIP archive, or bundled demo to inspect metadata safely.</p>
                  <Link className="cta" href="/scan/new">Start your first check →</Link>
                </section>
              ) : (
                <>
                  <h2>{view === "projects" ? "Reviewed repositories" : "Recent scans"}</h2>
                  {(view === "projects" ? data.projects : data.recent).map(item => (
                    <div className="project-row" key={item.id}>
                      <div>
                        <Link href={"/scan/" + item.id} prefetch={false}>{item.repository}</Link>
                        <small>
                          {sourceLabels[item.source] ?? item.source} · {new Date(item.scanned_at).toLocaleString()} · {item.findings} finding(s)
                          {typeof item.previous_score === "number" ? ` · Δ ${item.score - item.previous_score >= 0 ? "+" : ""}${item.score - item.previous_score}` : ""}
                        </small>
                      </div>
                      <strong>{item.score}/100</strong>
                      <div className="row-actions">
                        <Link href={"/scan/" + item.id} prefetch={false}>Open</Link>
                        <Link href={"/scan/new?source=" + item.source + "&repo=" + encodeURIComponent(item.repository)}>Rescan</Link>
                      </div>
                    </div>
                  ))}
                  <h2>Latest review priorities</h2>
                  {data.projects.slice(0, 6).map(item => (
                    <div className="project-row" key={item.id + "-priority"}>
                      <div>
                        <strong>{item.repository}</strong>
                        <p>{item.next_action}</p>
                      </div>
                      <span>
                        {item.findings} findings
                        {typeof item.previous_score === "number" ? ` · Δ ${item.score - item.previous_score >= 0 ? "+" : ""}${item.score - item.previous_score}` : ""}
                      </span>
                    </div>
                  ))}
                </>
              )}
            </>
          )}
        </section>
      ) : (
        !error && !unauthenticated && <p role="status">Opening your workspace…</p>
      )}
    </main>
  );
}

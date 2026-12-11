# RepoLens final report

## Problem statement and solution

PS-07 asks for a first-pass repository review that helps a reviewer locate setup information, spot files that need attention, and ask informed questions before opening the source. RepoPulse keeps the original folder scanner and adds an evidence-first web workflow for bundled folders, public GitHub trees, and ZIP metadata.

## Compliance and implementation evidence

Reviewed against [PS.md](PS.md), [START-HERE.md](START-HERE.md), the original [development notes](DEVLOG.md), and the starter walkthrough. No mandatory requirement was found missing after the final implementation.

| Challenge requirement | RepoPulse implementation | Observed evidence |
| --- | --- | --- |
| Run on a project folder the reviewer is allowed to inspect | The original CLI accepts a local folder. The browser offers bundled samples, ZIP uploads, and public GitHub trees. | Ran the CLI against `samples/bad` and all three bundled samples in the browser. |
| Locate setup and review signals without opening the source | `inventory.py` and `checks.py` identify recognized root documentation, file metadata, test-path candidates, and environment filenames. | `good` reported 3 of 3 root documents. `messy` recognized lowercase `license.md`. `bad` surfaced the environment path with Git status unknown. |
| Deliver a meaningful improvement that changes the next action | `intelligence.py` adds ranked findings with evidence, next actions, and reviewer questions. The dashboard provides an improvement roadmap and review exports. | `bad` prioritized adding a README, with the missing root README shown as evidence. The roadmap estimated a 15-point change for addressing that rule. |
| Explain what the tool establishes and what needs human review | The report shows source, coverage, skipped entries, Git status, scoring deductions, and review questions. The comparison engine distinguishes confirmed changes from unverified ones. | The browser required explicit ZIP identity confirmation before comparing. Regression tests withheld missing-item findings when scan coverage could conceal evidence. |
| Explain behavior on incomplete input | Sparse folders produce actionable metadata findings. An empty folder produces zero file counts and an empty-repository finding. Partial coverage is disclosed and missing-item scoring is withheld. | The bundled sparse project was scanned live. Tests covered empty folders, access failures, entry limits, and unverified comparisons when evidence disappears. |

## Architecture and core innovations

Next.js, TypeScript, Tailwind CSS, Lucide, and Recharts provide the dashboard. FastAPI and Pydantic validate inputs and shape responses. Python adapters normalize local inventory, public GitHub tree metadata, and ZIP central-directory records into the shared rule engine. SQLite stores typed snapshots for history and comparison. JSON, Markdown, a copyable reviewer note, and a print-friendly view share the same saved or live report.

The main innovation is **coverage-aware, evidence-backed comparison**. A reduction in visible findings does not alone establish improvement. Repository identity, source, scoring version, and scan coverage inform what the dashboard can claim. The roadmap provides a separate, explicitly hypothetical estimate.

## Scoring

Start at 100 and deduct once per distinct scored rule. Critical deducts 30, high 15, medium 7, low 2, and informational 0. The score floors at zero. Coverage and unknown Git status warnings do not deduct points under the current rules. Missing-item checks are withheld when excluded entries or partial coverage could hide their evidence. A 100/100 score describes the covered rubric and does not certify readiness. Saved scans retain their scoring version and the app suppresses numerical differences across scoring versions.

## Security and privacy

The scanner does not read environment file contents or execute scanned code. It uses no AI service. GitHub requests use a fixed HTTPS REST host, validated repository identifiers, no redirects, and bounded metadata responses. ZIP scanning reads central-directory metadata without extracting or opening members. It rejects unsafe paths and links, encrypted or duplicate entries, and excessive file counts, declared expanded sizes, and compression ratios. The backend binds to loopback by default, validates the Host header, applies an exact-origin CORS allowlist, and accepts no arbitrary filesystem paths over HTTP. SQLite history and guest sessions are stored locally and excluded from Git. Display names are not account identities and do not authorize access to another guest session.

## Actual verification

| Check | Result |
| --- | --- |
| Python backend and CLI suite | 33 passed and 1 inherited symlink test skipped, 34 total. |
| Frontend checks | ESLint, TypeScript, and the Next.js production build passed. |
| Inspection UX | Browser verification confirmed that live scanning stays on the completed inspection checklist until “View detailed report” is selected. |
| Bundled browser scans | `good` 93/100, `messy` 71/100, and `bad` 64/100. |
| Live GitHub scan | `octocat/Hello-World` returned a committed-tree report with three findings after invalid-host input was rejected. |
| ZIP and history | Unsafe ZIP rejected. Two valid snapshots survived reload and compared at 64 → 100 after explicit identity confirmation. |
| UX and exports | Clicked navigation, expanded evidence, simulated a rule deduction, reopened history, triggered JSON and Markdown downloads, and verified offline recovery and 390 px layout. |
| Print and PDF | Print-friendly view rendered. PDF saving was attempted. The in-app browser did not expose an automatable save dialog, and no PDF file was produced. |
| Repository hygiene | Diff check passed. Dependencies, caches, generated builds, and the local database are ignored. The intentionally tracked challenge fixture was left untouched. |

## Limits

Metadata-based checks cannot prove that documentation is correct, tests pass, secrets are present, or a project is production-ready. GitHub is subject to network and unauthenticated rate limits. ZIP archives do not establish Git status or repository identity. ZIP payload integrity is outside the metadata scan. History is local to a trusted workstation with no multi-user authorization. Comparison selection is limited to reports on the current history page.

## Startup

See [README.md](README.md) for dependency installation. From the repository root, run `.\start.ps1 -Python .\.venv\Scripts\python.exe`. Open the [dashboard](http://127.0.0.1:3000) and [API docs](http://127.0.0.1:8001/docs). Use [DEMO_GUIDE.md](DEMO_GUIDE.md) for a reproducible offline demonstration. The launcher prints alternative ports when needed.

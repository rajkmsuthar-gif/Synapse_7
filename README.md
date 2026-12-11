# RepoLens

RepoPulse is an evidence-based first pass for PS-07, Repo Health Checker. It gives reviewers a ranked list of findings, filename evidence, a rule-based score, and questions to ask the team.

## Setup on Windows

Use Python 3.10 or newer and a working Node.js installation compatible with Next.js 16 (Node 20.9 or newer). From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Push-Location frontend
npm.cmd ci
Pop-Location
.\start.ps1 -Python .\.venv\Scripts\python.exe
```

The launcher builds the dashboard and starts both services. Open the dashboard URL it prints. It prefers [port 3000](http://127.0.0.1:3000) for the dashboard and [port 8001](http://127.0.0.1:8001/docs) for the API, and selects free alternatives when needed. Press Ctrl+C in the startup terminal to stop that instance.

### Start separately

In the repository root:

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn api:app --host 127.0.0.1 --port 8001
```

In a separate terminal:

```powershell
Set-Location frontend
$env:NEXT_PUBLIC_REPOPULSE_API_URL = 'http://127.0.0.1:8001'
npm.cmd run dev -- --hostname 127.0.0.1 --port 3000
```

Set `REPOPULSE_ORIGINS` before starting Python if the dashboard uses a different origin. It is a comma-separated list of exact frontend origins. Set `NEXT_PUBLIC_REPOPULSE_API_URL` before `npm.cmd run build` for a production build because Next.js embeds public variables in the browser bundle. Run `npm.cmd start` to serve the built frontend.

For production, use the Next.js `/api/*` rewrite instead of exposing a browser-direct backend when the frontend and backend are deployed together. Leave `NEXT_PUBLIC_REPOPULSE_API_URL` unset and set `REPOPULSE_BACKEND_URL` to the private or public FastAPI origin. The rewrite sends `/api/*` requests to FastAPI while keeping cookies on the frontend origin.

### Local guest workspace

The current entry flow asks only for a username or display name. It creates or reuses an opaque HttpOnly backend session and stores the display name for that guest workspace. The username is not an account identity: an identical name in another browser session does not grant access to the other session's history.

Email/password accounts and OAuth routes remain in the backend for compatibility, but they are not shown in the user-facing entry flow. The product should be described as a local guest workspace, not as secure username-only authentication. OAuth provider variables are therefore not required for normal use.

The standalone CLI accepts authorized local folders. Git is optional for this command:

```powershell
python -B repocheck.py samples/good
python -B repocheck.py samples/bad --full
```

The browser API supports bundled samples, public GitHub repositories, and ZIP metadata scans. Local paths are accepted only by the CLI.

## Phase 2 workflow

1. Select a local folder, public GitHub repository, ZIP archive, or bundled demo. The live inspection page evaluates mandatory and advanced checks and remains on the checklist after completion.
2. Choose **View detailed report** to open the detailed report. The report is not opened automatically from a scan completion.
3. Use **Scan history** to reopen or delete a report. Select two reports from the same repository and source on the current page to compare them. ZIP pairs and older GitHub scans without an upstream repository ID require explicit identity confirmation. The earlier scan is **Before**.
4. Use **Improvement roadmap** to explore a hypothetical score by selecting rule deductions. The observed report and stored score remain unchanged.
5. Use **Print report** to open the print layout, then **Print or save as PDF** to use the browser print dialog. JSON and Markdown downloads are still available.

### RepoLens Fix Assistant

The detailed report includes deterministic repair suggestions only when a supported finding is matched against the scanned inventory. Suggestions can include README, ignore-file, license, test-structure, dependency/build-manifest, CI, environment-path, oversized-file, and empty-file guidance. Generated templates are previews with TODOs; RepoLens never changes repository files or executes uploaded code. Missing CI and manifest suggestions are informational and do not affect the health score. License templates are withheld until the user confirms they will choose and review a license; the placeholder is not a license grant. The assistant does not infer dependencies or code-level fixes from filenames and sizes.

Use the per-finding **Explain issue**, **Preview fix**, **Copy fix**, and **Download suggested file** actions where content is available. The repair plan and repair bundle are JSON downloads, not auto-applied patches. Review them manually, apply changes in your own repository, then use **Rescan after changes** and compare saved results to verify what changed.

The local database defaults to `.repopulse/history.sqlite3` relative to the backend source and is excluded from Git. Set `REPOPULSE_HISTORY_DB` to use a different path. History stores paths, findings, timestamps, scores, and coverage locally. If storage is unavailable, scans still return their reports and the dashboard shows a save warning. Scan records are isolated by the opaque guest session and ownership is checked by the backend. History is designed for a trusted local workstation; display names are not authentication credentials.

## Architecture and API

- `inventory.py` and `git_files.py` collect local filesystem metadata and optional Git HEAD filenames. `checks.py` evaluates root documents, sizes, and environment path status.
- `github_scan.py` requests public repository metadata and the recursive default-branch Git tree from GitHub. It validates the repository identity, reads paths and sizes, and passes those into the same rules.
- `intelligence.py` ranks findings and generates deductions and reviewer questions. `report_json.py` serializes the report. `api_models.py` defines the typed FastAPI responses.
- `zip_scan.py` validates ZIP central-directory metadata. `scan_history.py` persists report snapshots and compares matching scans.
- `frontend/` contains the Next.js dashboard, comparison, roadmap, and exports.

| Method | Route | Input and result |
| --- | --- | --- |
| GET | `/api/health` | Rule-engine status |
| GET | `/api/samples` | Bundled sample identifiers |
| POST | `/api/scan/sample` | `{"sample":"bad"}` → typed report |
| POST | `/api/scan/github` | `{"owner":"octocat","repo":"Hello-World"}` → typed report |
| POST | `/api/scan/zip?filename=demo.zip` | Raw ZIP bytes with `Content-Type: application/zip` returning a typed report |
| GET | `/api/history` | Paginated scan summaries via `limit` and `offset` |
| GET | `/api/history/{id}` | Saved report |
| DELETE | `/api/history/{id}` | Delete one saved report |
| GET | `/api/history/compare?before={id}&after={id}` | Comparison for two compatible saved reports |
| GET | `/docs` | Interactive API documentation |

Sample validation failures return 422, unknown repositories return 404, and sample read failures return 500. GitHub rate limits or denials return 503, unexpected upstream responses return 502, and a GitHub timeout returns 504.

## Score and coverage

Start at 100. Deduct once per distinct finding code: 30 for critical, 15 for high, 7 for medium, 2 for low, and 0 for informational. Clamp the result to zero. The report shows every deduction and its finding code. Coverage warnings and unknown Git status do not deduct points. Missing-item checks are withheld when partial coverage or skipped entries could conceal their evidence. Saved reports retain the scoring version used when scanned. Repeated instances of the same finding contribute to the severity chart and evidence without repeatedly lowering the score. The priorities use severity first and promote committed environment paths and partial coverage within a severity.

`within_scope` means the scanner finished its defined scope without a recorded read error or truncation. Links, special entries, and ignored folders are reported separately. `partial` means a read error, entry cap, or upstream truncation affected coverage. Findings and scores on partial scans reflect the available metadata. Test detection uses path conventions and says nothing about whether the tests pass.

Comparisons match by source and repository identity. GitHub checks the upstream repository ID and default branch when both snapshots have that information. ZIP basenames filter candidate pairs and never verify identity. The reviewer must explicitly confirm ZIP comparisons. Bundled samples use their built-in identifiers. Rule-based findings are matched by code, with oversized and empty files additionally matched by path. Missing evidence from partial scans, extra excluded paths, unavailable Git status changes, or shortened finding lists can leave changes unverified. Score differences are calculated only for reports with the same scoring version. The simulator uses the same deductions and represents a hypothetical result.

## Privacy and limits

- ZIP uploads are limited to 12 MiB, 5,000 entries, 2 MiB of directory metadata, 256 MiB declared expanded size, and a 200:1 per-entry declared compression ratio. Unsafe member paths, duplicates, links, encrypted entries, and unsupported archive formats are rejected. A single wrapper folder may be removed for root checks. Member data is never extracted, so content integrity and archive payloads are outside the scan scope. ZIP scans have no verified Git status.
- The scanner reads names and metadata. It does not read environment file contents, clone public repositories, fetch blobs, or run scanned code.
- GitHub requests go only to GitHub’s public REST API. Bundled sample scanning runs locally. There are no external AI/ML APIs.
- Environment paths are classified separately as committed, confirmed local-only, or Git status unknown. Template names are listed separately. A filename signal cannot establish whether secrets are present.
- API scans consider at most 5,000 entries and show up to 30 items per report list. Omitted counts are included. The GitHub response body is capped at 8 MB. Public GitHub scans are subject to upstream availability and unauthenticated limits. A 1 MiB threshold flags oversized files.
- The app is designed for local review. The backend rejects non-loopback Host names and applies an exact-origin CORS allowlist. Reports describe repository metadata and do not replace a manual review or security audit.

## Public deployment

This application is designed for two web services: a Next.js frontend and a Python/FastAPI backend. A same-origin Next.js `/api/*` proxy is the preferred layout; it avoids browser cross-origin cookie issues while the backend remains isolated behind the frontend.

Required backend settings:

- `REPOPULSE_HISTORY_DB`: absolute writable SQLite path on a persistent disk.
- `REPOPULSE_ALLOWED_HOSTS`: comma-separated public backend host names.
- `REPOPULSE_ORIGINS`: comma-separated exact HTTPS frontend origins allowed by CORS.
- `REPOLENS_API_URL`: public HTTPS API URL.
- `REPOLENS_UI_URL`: public HTTPS frontend URL.
- `REPOLENS_OAUTH_SESSION_SECRET`: optional; no OAuth provider is required for the simplified guest flow.

Required frontend settings:

- `REPOPULSE_BACKEND_URL`: FastAPI service origin for the `/api/*` proxy.

SQLite history requires a persistent mounted disk or managed persistent volume. Do not deploy it to an ephemeral serverless filesystem if preserving history matters. The included [render.yaml](render.yaml) is a starter blueprint for persistent-disk hosting; replace placeholder URLs and service names with the final public hostnames before deploying.

Example placeholders are available in [.env.example](.env.example). Never add real credentials or database files to this repository.

## Demo and verification

See [DEMO_GUIDE.md](DEMO_GUIDE.md) for a timed walkthrough and reproducible ZIP demo fixtures.

1. Scan `good` to show complete root documentation and test discovery limits.
2. Scan `bad` to show the README finding, the environment path with unknown Git status, and the exact score deductions.
3. Scan `messy` to show case-insensitive license detection. Expand finding evidence, copy the reviewer summary, and download JSON and Markdown.
4. Choose **Public GitHub** and enter a public `owner/repository` when GitHub is reachable.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
python -B -m unittest discover -s tests -v
Push-Location frontend
npm.cmd run lint
npm.cmd run build
Pop-Location
```

The test suite uses temporary folders for the empty repository and scanner failure cases. GitHub tests stub the REST responses. The inherited symlink test is skipped unless explicitly enabled by changing its test marker.

# RepoPulse demo guide

## Preparation

Start RepoLens with `.\start.ps1`. See [README](README.md) for dependencies and the two-terminal fallback. Open the landing page at [http://127.0.0.1:3000](http://127.0.0.1:3000) or [API docs](http://127.0.0.1:8001/docs).

Generate two synthetic demo snapshots with the same ZIP basename. These commands create new temporary files and do not run any project code.

```powershell
$demoRoot = Join-Path ([IO.Path]::GetTempPath()) ("repopulse-demo-" + [guid]::NewGuid().ToString("N"))
$before = Join-Path $demoRoot 'before'
$after = Join-Path $demoRoot 'after'
New-Item -ItemType Directory -Path "$before\project","$after\project\tests" | Out-Null
Set-Content -LiteralPath "$before\project\app.py" -Value '# Demo project'
Copy-Item -LiteralPath "$before\project\app.py" -Destination "$after\project\app.py"
Set-Content -LiteralPath "$after\project\README.md" -Value '# Demo project setup'
Set-Content -LiteralPath "$after\project\LICENSE" -Value 'Demo license notice'
Set-Content -LiteralPath "$after\project\.gitignore" -Value '__pycache__/'
Set-Content -LiteralPath "$after\project\tests\test_app.py" -Value '# Demo test filename'
Compress-Archive -Path "$before\project" -DestinationPath "$before\demo.zip"
Compress-Archive -Path "$after\project" -DestinationPath "$after\demo.zip"
Write-Output "$before\demo.zip", "$after\demo.zip"
```

## Three minutes

| Time | Show | Explain |
| --- | --- | --- |
| 0:00–0:20 | Select **Let's get started**, enter a display name, and open the personal dashboard. | This creates or reuses an isolated local guest session. The name is display-only, not account authentication. |
| 0:20–0:50 | Choose **Let's check**, select **Demo repositories**, scan **Sparse project with local configuration** (`bad`), and expand **Missing README** before opening the roadmap. | Filenames and metadata provide concrete review priorities. A detected environment filename has unknown commit status in a sample. |
| 0:40–1:10 | Select **Missing README** in the roadmap. Point to the 64/100 observed score and the 79/100 estimate. | The simulator removes the selected deduction. A new scan is required to verify a change. |
| 1:10–2:20 | Upload the before and after ZIPs in order. Open **Scan history**, select both `demo` ZIP scans, confirm they are snapshots of the same repository, and choose **Compare selected**. Filter to **Resolved** and expand one finding. | The second archive adds root docs and a test candidate. The checked demo pair increased from 64 to 100 within scope. A finding with missing coverage is marked unverified. |
| 2:20–3:00 | Reopen the newer scan, choose **Print report**, and show **Print or save as PDF**. | The shareable report includes the score rules and coverage. JSON and Markdown remain available. |

Use the bundled sample and ZIP pair for a demo without an internet connection.

## Likely judge questions

**What is new?** RepoPulse turns file-level observations into a review workflow. It stores reports, distinguishes verified absences from missing evidence, and shows which rule deductions account for the score.

**What does resolved mean?** A previously observed rule or file finding is absent in a sufficiently comparable scan. The score measures the file-based rubric. Actual test execution and security verification require separate review. A scoped score of 100 does not certify readiness.

**Are ZIP uploads extracted?** The API accepts a bounded binary upload and reads directory metadata only. It rejects unsafe paths, encrypted or linked entries, and excessive entry counts, expanded size, or compression ratios. The upload is discarded after analysis. SQLite stores only the report.

**Why can't a ZIP be compared with GitHub?** GitHub represents a committed default-branch tree. A ZIP has unknown Git context. Comparisons require matching source and repository identity.

**Which implementation runs this?** Next.js renders the dashboard. FastAPI validates requests and calls shared Python rules. SQLite stores typed local report snapshots. The deterministic rule engine uses no AI service.

**What are the tradeoffs?** A matching ZIP basename only identifies candidate scans. The reviewer must confirm that they are from the same project. Report lists are capped, archive member bytes are never validated, and history is local to the machine.

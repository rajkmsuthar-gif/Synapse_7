# Submission checklist

## Verified

- [x] Original challenge instructions reviewed and mapped to implementation evidence in [FINAL_REPORT.md](FINAL_REPORT.md).
- [x] Existing starter history and intentional challenge fixtures are preserved.
- [x] Backend and CLI suite ran with 33 passes and one inherited skip.
- [x] Frontend lint and production build passed.
- [x] Bundled samples, live GitHub, ZIP validation, history comparison, roadmap, exports, and offline recovery verified in the browser.
- [x] Print-friendly view and phone-width layout verified. PDF saving limitation is documented.
- [x] Demo scan verified with the dedicated completion checklist and manual “View detailed report” navigation.
- [x] Dependencies, caches, local history, virtual environments, and build outputs are excluded. Lockfile and source files are retained.
- [x] A timed, reproducible demo is documented in [DEMO_GUIDE.md](DEMO_GUIDE.md).

## Before submitting

- [ ] Open the dashboard and confirm that the API connects on the submission machine.
- [ ] Generate the demo ZIP pair and rehearse the three-minute walkthrough. Use bundled samples when the network is unavailable.
- [ ] Review the branch, staged filenames, and staged diff. Leave private configuration, archives, local databases, and temporary output unstaged.
- [ ] Commit and push manually, then submit through the event's required workflow.

Suggested commands from the existing repository after reviewing the files:

```powershell
git status --short --branch
git diff --check
git add -- .gitignore README.md DEMO_GUIDE.md FINAL_REPORT.md SUBMISSION_CHECKLIST.md
git add -- api.py api_models.py checks.py github_scan.py git_files.py intelligence.py inventory.py render.py repocheck.py report_json.py requirements.txt scan_history.py start.ps1 zip_scan.py
git add -- frontend tests
git diff --cached --stat
git diff --cached --check
git commit -m "Complete RepoPulse hackathon submission"
git push -u origin feature/core-upgrade
```

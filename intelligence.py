
PRIORITY = {"SEC001": 0, "SCAN001": 1, "REPO001": 2, "SEC002": 3, "SEC003": 3}
POINTS = {"critical": 30, "high": 15, "medium": 7, "low": 2, "info": 0}
QUESTIONS = {
    "DOC001": "Where can a new contributor find setup instructions?",
    "DOC002": "Which license applies to this project?",
    "DOC003": "How do you keep local and generated files out of commits?",
    "SEC001": "Have the environment paths in Git HEAD been reviewed for sensitive configuration?",
    "SEC002": "Are local environment paths covered by the intended ignore rules?",
    "SEC003": "Can the team confirm the Git status of the detected environment paths?",
    "GIT001": "Which checkout can be used to verify committed paths?",
    "SIZE001": "Which large files are required to build or run the project?",
    "FILE001": "Which empty files are intentional?",
    "QA001": "How can a reviewer find and run the automated tests?",
    "CFG001": "Which dependency or build manifest is appropriate for this project?",
    "CI001": "Which checks should run automatically for this repository?",
    "SCAN001": "How can a reviewer cover what the scan missed?",
    "REPO001": "Is this the intended project root?",
}
TEST_EXTENSIONS = set(".py .js .jsx .ts .tsx .mjs .cjs .go .java .kt .rb .rs .php .cs .swift .cpp .cc .cxx .h .hpp".split())


def is_test_path(path):
    stem = path.stem.casefold()
    if path.suffix.casefold() not in TEST_EXTENSIONS or stem in {"__init__", "conftest", "helpers", "fixtures"}:
        return False
    return (
        stem.startswith(("test_", "test."))
        or stem.endswith(("_test", ".test", ".spec", "_spec"))
        or path.stem.endswith(("Test", "Tests", "Spec", "Specs"))
        or (path.suffix.casefold() == ".py" and stem == "tests")
        or any(part.casefold() == "__tests__" for part in path.parts[:-1])
    )


SEVERITY_ORDER = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}


def analyze(findings):
    issues = []
    inventory = findings.inventory
    files = inventory.files
    partial = bool(inventory.problems or inventory.entry_limit_reached or inventory.source_truncated)
    root_listing_uncertain = partial or any(path.parent.as_posix() == "." for path in inventory.skipped_links + inventory.skipped_special)
    test_listing_uncertain = partial or bool(inventory.skipped_links or inventory.skipped_special)

    def add(code, severity, title, evidence, recommendation):
        issues.append({
            "code": code,
            "severity": severity,
            "title": title,
            "evidence": evidence,
            "recommendation": recommendation,
        })

    root = findings.root_checks

    if not root.readme and not root_listing_uncertain:
        add(
            "DOC001", "high",
            "Missing README",
            ["No recognized README in repository root"],
            "Add setup instructions, project overview and usage examples."
        )

    if not root.license and not root_listing_uncertain:
        add(
            "DOC002", "medium",
            "Missing license",
            ["No recognized license in repository root"],
            "Choose and document an appropriate license."
        )

    if not root.gitignore and not root_listing_uncertain:
        add(
            "DOC003", "medium",
            "Missing .gitignore",
            ["No .gitignore in repository root"],
            "Add ignore rules for dependencies, build files and local configuration."
        )

    env = findings.env_checks

    committed = env.both + env.committed_only

    if committed:
        add(
            "SEC001", "high",
            "Environment files present in Git HEAD",
            [p.as_posix() for p in committed],
            "Review these files for secrets. Remove sensitive values and rotate exposed credentials if confirmed."
        )

    if env.on_disk_only:
        add(
            "SEC002", "medium",
            "Local environment files detected",
            [p.as_posix() for p in env.on_disk_only],
            "Verify that sensitive configuration is excluded from commits."
        )

    if env.unverified:
        add(
            "SEC003", "info", "Environment paths with unknown Git status",
            [p.as_posix() for p in env.unverified],
            "Verify which environment paths are committed and check ignore rules.",
        )

    if not env.revision.available:
        add(
            "GIT001", "info",
            "Git HEAD unavailable",
            [env.revision.note or "Revision unavailable"],
            "Inspect a Git checkout to verify committed environment paths."
        )

    for item in findings.size_checks.over_limit:
        add(
            "SIZE001", "medium",
            "Oversized file",
            [f"{item.relative.as_posix()} ({item.length} bytes)"],
            "Review whether this file belongs in the repository."
        )

    for item in findings.size_checks.empty:
        add(
            "FILE001", "low",
            "Empty file",
            [item.relative.as_posix()],
            "Check whether this file is an intentional placeholder."
        )

    test_files = [item.relative.as_posix() for item in files if is_test_path(item.relative)]

    if not test_files and not test_listing_uncertain:
        add(
            "QA001", "medium",
            "No recognizable test files detected",
            ["No matching test paths in scanned files"],
            "Add automated tests or document the existing testing process."
        )

    if not partial:
        names = {item.relative.name.casefold() for item in files}
        suffixes = {item.relative.suffix.casefold() for item in files}
        ecosystem_manifests = {
            "Python": {"pyproject.toml", "requirements.txt", "setup.py"},
            "JavaScript": {"package.json"},
            "TypeScript": {"package.json"},
            "Java": {"pom.xml", "build.gradle", "build.gradle.kts"},
            "C++": {"cmakelists.txt"},
            "C#": {"*.csproj", "*.sln"},
            "Rust": {"cargo.toml"},
            "Go": {"go.mod"},
        }
        ecosystems = set()
        if ".py" in suffixes:
            ecosystems.add("Python")
        if suffixes & {".js", ".jsx", ".mjs", ".cjs"}:
            ecosystems.add("JavaScript")
        if suffixes & {".ts", ".tsx"}:
            ecosystems.add("TypeScript")
        if ".java" in suffixes:
            ecosystems.add("Java")
        if suffixes & {".cpp", ".cc", ".cxx", ".h", ".hpp"}:
            ecosystems.add("C++")
        if ".cs" in suffixes:
            ecosystems.add("C#")
        if ".rs" in suffixes:
            ecosystems.add("Rust")
        if ".go" in suffixes:
            ecosystems.add("Go")
        missing_manifests = sorted(
            ecosystem for ecosystem in ecosystems
            if not any(
                name in names
                or name.startswith("*.") and any(candidate.endswith(name[1:]) for candidate in names)
                for name in ecosystem_manifests[ecosystem]
            )
        )
        if missing_manifests and not root_listing_uncertain:
            add(
                "CFG001", "info",
                "No recognized dependency or build manifest",
                missing_manifests,
                "If this project needs package-managed dependencies or build metadata, add the appropriate manifest. No dependencies are inferred.",
            )

        ci_paths = {
            path.as_posix().casefold() for path in
            (item.relative for item in files)
        }
        ci_present = any(
            path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml"))
            or path in {
                ".gitlab-ci.yml", ".circleci/config.yml", ".circleci/config.yaml",
                "azure-pipelines.yml", "azure-pipelines.yaml", "jenkinsfile",
                ".travis.yml", "bitbucket-pipelines.yml", ".buildkite/pipeline.yml",
            }
            for path in ci_paths
        )
        if not ci_present and not root_listing_uncertain:
            add(
                "CI001", "info",
                "No recognized CI configuration observed",
                ["No supported CI configuration path in scanned inventory"],
                "If automated validation is appropriate, add CI using verified test and build commands for this repository.",
            )

    if partial:
        add(
            "SCAN001", "high",
            "Incomplete scan",
            [
                p.relative.as_posix()
                for p in findings.inventory.problems
            ] + (["Scan entry limit reached"] if findings.inventory.entry_limit_reached else [])
            + (["Upstream tree truncated"] if findings.inventory.source_truncated else []),
            "Review the coverage limits and resolve any read errors before relying on the report."
        )

    if not files and not test_listing_uncertain:
        add(
            "REPO001", "high",
            "No regular files detected",
            ["Regular file count: 0"],
            "Verify that the correct project folder was provided."
        )

    issues.sort(
        key=lambda issue: (
            SEVERITY_ORDER[issue["severity"]],
            PRIORITY.get(issue["code"], 9),
            issue["code"],
            issue["evidence"],
        )
    )

    counts = {
        level: 0 for level in SEVERITY_ORDER
    }

    for issue in issues:
        counts[issue["severity"]] += 1

    unique = {}
    for issue in issues:
        unique.setdefault(issue["code"], issue)
    deductions = [
        {"code": issue["code"], "reason": issue["title"], "points": POINTS[issue["severity"]]}
        for issue in unique.values() if POINTS[issue["severity"]] and issue["code"] != "SCAN001"
    ]
    return {
        "score": {"value": max(0, 100 - sum(item["points"] for item in deductions)), "maximum": 100, "deductions": deductions},
        "reviewer_questions": [{"code": code, "question": QUESTIONS[code]} for code in unique],
        "total_findings": len(issues),
        "severity_counts": counts,
        "findings": issues,
        "test_detection": {
            "detected": bool(test_files),
            "count": len(test_files),
            "paths": test_files,
        },
        "next_action": (
            issues[0]["recommendation"]
            if issues
            else "Continue with manual source review."
        ),
        "limitations": [
            "Findings are based on file metadata and paths.",
            "Secret values are not inspected.",
            "Detected tests are not executed.",
            "A score of 100 measures the covered rules. It does not certify security or production readiness.",
            "Missing-item checks are withheld when skipped entries or partial coverage could hide their evidence.",
        ],
    }

"""Evidence-bound, deterministic file suggestions for repository metadata findings."""

from pathlib import PurePosixPath


MANIFESTS = {
    "package.json": "JavaScript",
    "tsconfig.json": "TypeScript",
    "pyproject.toml": "Python",
    "requirements.txt": "Python",
    "setup.py": "Python",
    "pom.xml": "Java",
    "build.gradle": "Java",
    "build.gradle.kts": "Java",
    "cmakelists.txt": "C++",
    "cargo.toml": "Rust",
    "go.mod": "Go",
}

IGNORE_RULES = {
    "Python": "__pycache__/\n*.py[cod]\n.venv/\nvenv/\n.pytest_cache/\n",
    "JavaScript": "node_modules/\ndist/\n.env\n",
    "TypeScript": "node_modules/\ndist/\n*.tsbuildinfo\n.env\n",
    "Java": "target/\nbuild/\n*.class\n.env\n",
    "C++": "build/\ncmake-build-*/\n*.o\n*.obj\n*.exe\n",
    "Rust": "target/\n.env\n",
    "Go": "bin/\n*.test\n.env\n",
    "C#": "bin/\nobj/\n*.user\n.env\n",
}


def detect_ecosystems(files):
    names = {item.relative.name.casefold() for item in files}
    extensions = {item.relative.suffix.casefold() for item in files}
    detected = {
        ecosystem for manifest, ecosystem in MANIFESTS.items()
        if manifest in names
    }
    if ".csproj" in extensions or ".sln" in extensions:
        detected.add("C#")
    if ".cs" in extensions:
        detected.add("C#")
    if extensions & {".py"}:
        detected.add("Python")
    if extensions & {".js", ".jsx", ".mjs", ".cjs"}:
        detected.add("JavaScript")
    if extensions & {".ts", ".tsx"}:
        detected.add("TypeScript")
    if extensions & {".java"}:
        detected.add("Java")
    if extensions & {".cpp", ".cc", ".cxx", ".h", ".hpp"}:
        detected.add("C++")
    if extensions & {".rs"}:
        detected.add("Rust")
    if extensions & {".go"}:
        detected.add("Go")
    return sorted(detected)


def _file_text(path, ecosystems, repository):
    project = repository or (" / ".join(ecosystems) if ecosystems else "Unidentified project")
    if path == "README.md":
        return (
            f"# {project}\n\n"
            "> TODO: Replace this outline with the actual project name and purpose.\n\n"
            "## Overview\n\n"
            "TODO: Describe what this project does.\n\n"
            "## Setup\n\n"
            "TODO: Add verified prerequisites and setup steps for this repository.\n\n"
            "## Usage\n\n"
            "TODO: Add a verified usage example.\n\n"
            "## Tests\n\n"
            "TODO: Document the actual test command and test coverage.\n"
        )
    if path == ".gitignore":
        rules = sorted({
            rule
            for ecosystem in ecosystems
            for rule in IGNORE_RULES.get(ecosystem, "").splitlines()
            if rule
        })
        if not rules:
            rules = [".env", "*.log", "dist/", "build/"]
        return "# Review these patterns and keep only those relevant to this repository.\n" + "\n".join(rules) + "\n"
    if path == "LICENSE.template.txt":
        return (
            "LICENSE selection required.\n\n"
            "This is not a license grant. Choose a license appropriate for the project, "
            "review its terms, and replace this template with the complete text from an "
            "authorized source before adding it to the repository.\n"
        )
    if path.endswith("/README.md") and "tests" in path.casefold():
        return (
            "# Test structure\n\n"
            "TODO: Add tests using the test framework already selected by this project.\n"
            "Document the verified command for running them. RepoLens has not executed tests.\n"
        )
    return None


def suggestions(results, intelligence):
    inventory = results.inventory
    files = inventory.files
    file_paths = {item.relative.as_posix() for item in files}
    ecosystems = detect_ecosystems(files)
    findings = {item["code"]: item for item in intelligence["findings"]}
    deductions = {item["code"]: item["points"] for item in intelligence["score"]["deductions"]}
    incomplete = bool(
        inventory.problems
        or inventory.entry_limit_reached
        or inventory.source_truncated
    )
    root_uncertain = incomplete or any(
        len(path.parts) == 1
        for path in inventory.skipped_links + inventory.skipped_special
    )
    output = []

    def add(code, issue, path, why, complexity, verification, content=None, confirmation=False):
        if not issue:
            return
        evidence = issue.get("evidence", [])
        output.append({
            "id": code + "-" + str(len(output) + 1),
            "finding_code": code,
            "issue": issue["title"],
            "evidence": evidence,
            "why_it_matters": why,
            "recommendation": issue["recommendation"],
            "suggested_path": path,
            "content": content,
            "complexity": complexity,
            "potential_score_improvement": deductions.get(code, 0),
            "manual_verification": verification,
            "requires_confirmation": confirmation,
        })

    root = results.root_checks
    if "DOC001" in findings and not root.readme and not root_uncertain:
        path = "README.md"
        add(
            "DOC001", findings["DOC001"], path,
            "A root README was not present in the scanned inventory. Reviewers may lack a reliable starting point.",
            "Low", "Replace TODOs with accurate project-specific setup, usage, and test instructions.",
            _file_text(path, ecosystems, inventory.root.name),
        )

    if "DOC003" in findings and not root.gitignore and not root_uncertain:
        path = ".gitignore"
        add(
            "DOC003", findings["DOC003"], path,
            "The scanned root has no .gitignore. Relevant generated and local files may be included unintentionally.",
            "Low", "Review each pattern against repository policy; ignore rules do not remove files already tracked.",
            _file_text(path, ecosystems, inventory.root.name),
        )

    if "DOC002" in findings and not root.license and not root_uncertain:
        add(
            "DOC002", findings["DOC002"], "LICENSE.template.txt",
            "No recognized root license filename was observed. This does not determine which license is appropriate.",
            "Requires project-owner decision",
            "Select and review a license with the project owner. The downloaded template is not a valid license.",
            _file_text("LICENSE.template.txt", ecosystems, inventory.root.name), confirmation=True,
        )

    if "QA001" in findings:
        recognized = [
            item for item in files
            if item.relative.suffix.casefold() in {
                ".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go",
                ".java", ".kt", ".rb", ".rs", ".php", ".cs", ".swift",
                ".cpp", ".cc", ".cxx", ".h", ".hpp",
            }
            and (
                item.relative.stem.casefold().startswith(("test_", "test."))
                or item.relative.stem.casefold().endswith(("_test", ".test", ".spec", "_spec"))
                or item.relative.stem.endswith(("Test", "Tests", "Spec", "Specs"))
                or any(part.casefold() == "__tests__" for part in item.relative.parts[:-1])
            )
        ]
        if not recognized and not incomplete and not inventory.skipped_links and not inventory.skipped_special:
            path = "src/test/README.md" if "Java" in ecosystems else "tests/README.md"
            add(
                "QA001", findings["QA001"], path,
                "No test files matching RepoLens path conventions were observed. Tests may exist under a different naming convention.",
                "Low", "Use the test framework already present or chosen by the maintainers, then run its documented test command.",
                _file_text(path, ecosystems, inventory.root.name),
            )

    if "CFG001" in findings and not root_uncertain:
        manifest_paths = {
            "Python": "pyproject.toml",
            "JavaScript": "package.json",
            "TypeScript": "package.json",
            "Java": "pom.xml",
            "C++": "CMakeLists.txt",
            "C#": "Project.csproj",
            "Rust": "Cargo.toml",
            "Go": "go.mod",
        }
        for ecosystem in findings["CFG001"]["evidence"]:
            path = manifest_paths.get(ecosystem)
            if path and path.casefold() not in {item.casefold() for item in file_paths}:
                issue = {
                    **findings["CFG001"],
                    "title": f"No recognized {ecosystem} dependency or build manifest",
                    "evidence": [ecosystem],
                    "recommendation": (
                        f"If this {ecosystem} project needs package-managed dependencies or build metadata, "
                        f"review adding {path}. No dependencies are inferred."
                    ),
                }
                add(
                    "CFG001", issue, path,
                    "Repository file extensions indicate this ecosystem, but no recognized manifest was observed in the complete inventory.",
                    "Review required",
                    "Confirm the project needs a manifest and choose its package/build conventions; RepoLens did not inspect source contents or infer dependencies.",
                )

    if "CI001" in findings and not root_uncertain:
        add(
            "CI001", findings["CI001"], ".github/workflows/ci.yml",
            "The complete inventory contains no recognized CI configuration path. This does not imply a particular CI provider or test command.",
            "Review required",
            "Choose a CI provider and add only verified test/build commands. RepoLens did not execute project code.",
        )

    if "SEC001" in findings:
        actual = set(results.env_checks.both + results.env_checks.committed_only)
        paths = [path for path in findings["SEC001"]["evidence"] if path in {item.as_posix() for item in actual}]
        if paths:
            issue = {**findings["SEC001"], "evidence": paths}
            add(
                "SEC001", issue, None,
                "Environment-like filenames are present in Git HEAD. Filename evidence does not establish that secret values exist.",
                "Manual review required", "Inspect securely, never paste secret values into reports, remove confirmed sensitive material, and rotate exposed credentials.",
            )

    if "SEC002" in findings:
        actual = {item.as_posix() for item in results.env_checks.on_disk_only}
        paths = [path for path in findings["SEC002"]["evidence"] if path in actual]
        if paths:
            issue = {**findings["SEC002"], "evidence": paths}
            add(
                "SEC002", issue, ".gitignore",
                "These environment-like paths are local-only in the available Git comparison. Their contents were not read.",
                "Low", "Confirm the paths contain no committed secrets and verify ignore rules do not hide required templates.",
                None,
            )

    if "SEC003" in findings:
        actual = {item.as_posix() for item in results.env_checks.unverified}
        paths = [path for path in findings["SEC003"]["evidence"] if path in actual]
        if paths:
            issue = {**findings["SEC003"], "evidence": paths}
            add(
                "SEC003", issue, None,
                "The scan observed environment-like filenames but could not verify Git HEAD membership. No secret leak is asserted.",
                "Manual review required", "Check Git status using a trusted local checkout. Do not share file contents.",
            )

    if "SIZE001" in findings:
        oversized = {
            item.relative.as_posix(): item.length
            for item in results.size_checks.over_limit
        }
        for path, size in oversized.items():
            issue = {**findings["SIZE001"], "evidence": [f"{path} ({size} bytes)"]}
            add(
                "SIZE001", issue, None,
                "The inventory measured this file above RepoLens's 1 MiB review threshold; its contents were not analyzed.",
                "Review required", "Confirm the file is needed in version control; choose an appropriate storage or build strategy.",
            )

    if "FILE001" in findings:
        empty = {item.relative.as_posix() for item in results.size_checks.empty}
        for path in sorted(empty):
            issue = {**findings["FILE001"], "evidence": [path]}
            add(
                "FILE001", issue, None,
                "This path was inventoried as a zero-byte regular file. It may be an intentional placeholder.",
                "Low", "Ask maintainers whether the empty file is intentional. RepoLens will not recommend deleting it automatically.",
            )

    return output

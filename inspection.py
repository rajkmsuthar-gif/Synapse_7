import json
import queue
import threading
import time
from contextvars import ContextVar, copy_context
from pathlib import PurePosixPath

from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, ValidationError

from checks import review
from git_files import Revision
from inventory import Inventory, Item, IGNORED_FOLDERS
from report_json import build_report

publish = ContextVar("publish_inspection_event", default=lambda event: None)
slots = threading.BoundedSemaphore(4)


class FileMetadata(BaseModel):
    path: str = Field(min_length=1, max_length=512)
    size: int = Field(ge=0, le=2**53 - 1)


class Folder(BaseModel):
    name: str = Field(min_length=1, max_length=100, pattern=r"^[^/\\\x00-\x1f]+$")
    files: list[FileMetadata] = Field(max_length=5000)


def folder_findings(folder):
    if not folder.files:
        raise HTTPException(422, "The selected folder contains no readable regular files")
    inventory = Inventory(PurePosixPath(folder.name))
    directories, ignored, files = set(), set(), set()
    for file in folder.files:
        parts = file.path.split("/")
        if any(p in {"", ".", ".."} or "\\" in p or ":" in p or not p.isprintable() for p in parts) or len(parts) > 40:
            raise HTTPException(422, "Invalid relative file path")
        path = PurePosixPath(*parts)
        if path in files:
            raise HTTPException(422, "Duplicate file path")
        files.add(path)
        for index, part in enumerate(parts[:-1]):
            directory = PurePosixPath(*parts[:index + 1])
            if part.casefold() in IGNORED_FOLDERS:
                ignored.add(directory)
                break
            directories.add(directory)
        else:
            if parts != [".git"]:
                inventory.entries.append(Item(path, file.size, False))
        if len(files) + len(directories) > 5000:
            raise HTTPException(422, "Folder exceeds the 5,000-entry scope")
    if directories & files:
        raise HTTPException(422, "Conflicting file and folder paths")
    inventory.entries.extend(Item(d, 0, True) for d in sorted(directories))
    inventory.ignored_folders = sorted(ignored)
    return review(inventory, revision=Revision((), "Browser-selected file metadata. Git HEAD and empty directories are unavailable."))


def inspected_report(findings, *, list_limit):
    publish.get()({"stage": "Core checks", "detail": "Evaluating documentation, file sizes, and environment paths"})
    report = build_report(findings, list_limit=list_limit)
    paths = [item.relative.as_posix() for item in findings.inventory.files]
    partial = report["coverage"]["status"] == "partial"
    skipped = findings.inventory.skipped_links + findings.inventory.skipped_special
    checks = []

    def add(stage, name, status, evidence):
        checks.append(dict(stage=stage, name=name, status=status, evidence=evidence))

    readme_ev = report["documentation"]["readme"]
    root_uncertain = partial or any(len(p.parts) == 1 for p in skipped)
    add("Core", "README", "passed" if readme_ev else "unknown" if root_uncertain else "failed",
        readme_ev or "No matching root README observed")
    for key, label in (("license", "License"), ("gitignore", "Ignore rules")):
        evidence = report["documentation"][key]
        add("Core", label, "passed" if evidence else "unknown" if root_uncertain else "warning",
            evidence or "No matching root filename observed")
    for key, label in (("oversized_count", "Oversized files"), ("empty_count", "Empty files")):
        count = report["statistics"][key]
        add("Core", label, "warning" if count else "unknown" if partial else "passed", f"{count} observed")
    env = report["environment"]
    env_paths = findings.env_checks
    committed_env_count = len(env_paths.both) + len(env_paths.committed_only)
    local_env_count = len(env_paths.on_disk_only)
    unverified_env_count = len(env_paths.unverified)
    total_env_count = committed_env_count + local_env_count + unverified_env_count
    if committed_env_count:
        env_status = "failed"
        env_evidence = f"{committed_env_count} committed environment path(s) in Git HEAD"
    elif local_env_count:
        env_status = "warning"
        env_evidence = f"{local_env_count} local-only environment path(s)"
    elif unverified_env_count:
        env_status = "unknown"
        env_evidence = f"{unverified_env_count} environment path(s) with unknown Git status"
    elif partial:
        env_status = "unknown"
        env_evidence = "Partial scan coverage"
    else:
        env_status = "passed"
        env_evidence = f"{total_env_count} paths observed"
    add("Core", "Environment filenames", env_status, env_evidence)
    add("Core", "Git HEAD paths", "passed" if env["git_head_available"] else "unknown", env["git_note"] or "Committed-tree metadata available")
    cov_status = "failed" if (not paths and not partial) else "warning" if partial else "passed"
    add("Core", "Coverage", cov_status, f"{len(paths)} regular files within scan scope")
    publish.get()({"stage": "Advanced checks", "detail": "Checking development workflow filenames", "checks": list(checks)})
    tests = report["intelligence"]["test_detection"]
    add("Advanced", "Test candidates", "passed" if tests["detected"] else "unknown" if partial or skipped else "warning", f"{tests['count']} matching paths")
    manifests = {
        "package.json": "Node.js",
        "pyproject.toml": "Python",
        "requirements.txt": "Python",
        "setup.py": "Python",
        "Cargo.toml": "Rust",
        "go.mod": "Go",
        "CMakeLists.txt": "C/C++",
        "pom.xml": "Java",
        "build.gradle": "Java",
        "*.csproj": "C#",
        "*.sln": "C#",
    }
    names = {PurePosixPath(path).name for path in paths}
    ecosystems = sorted({
        value for name, value in manifests.items()
        if (name.startswith("*") and any(PurePosixPath(path).name.casefold().endswith(name[1:].casefold()) for path in paths))
        or name in names
    })
    suffixes = {PurePosixPath(path).suffix.casefold() for path in paths}
    if suffixes & {".py"}:
        ecosystems.append("Python")
    if suffixes & {".cpp", ".cc", ".cxx", ".hpp", ".h"}:
        ecosystems.append("C/C++")
    if ".cs" in suffixes:
        ecosystems.append("C#")
    if suffixes & {".js", ".jsx", ".ts", ".tsx"}:
        ecosystems.append("Node.js")
    ecosystems = sorted(set(ecosystems))
    add("Advanced", "Ecosystem", "passed" if ecosystems else "unknown", ", ".join(ecosystems) or "No recognized manifest")
    dependency_matches = sorted(
        name for name in names
        if name in {"package.json", "pyproject.toml", "requirements.txt", "setup.py", "Cargo.toml", "go.mod", "CMakeLists.txt", "pom.xml", "build.gradle"}
        or name.casefold().endswith((".csproj", ".sln"))
    )
    lockfile_matches = sorted(names & {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "uv.lock", "Cargo.lock", "poetry.lock", "go.sum"})
    ci_matches = [
        path for path in paths
        if (path.casefold().startswith(".github/workflows/") and path.casefold().endswith((".yml", ".yaml")))
        or path.casefold() in {
            ".gitlab-ci.yml", ".circleci/config.yml", ".circleci/config.yaml",
            "azure-pipelines.yml", "azure-pipelines.yaml", "jenkinsfile",
            ".travis.yml", "bitbucket-pipelines.yml", ".buildkite/pipeline.yml",
        }
    ]
    doc_matches = [p for p in paths if p.startswith("docs/") or p.casefold().startswith("contributing")]

    ecosystem_set = set(ecosystems)
    applicable_dependency = bool(ecosystem_set)
    applicable_lockfiles = bool(ecosystem_set & {"Node.js", "Python", "Rust", "Go", "C/C++"})

    for label, matches, applicable in (
        ("Dependency manifests", dependency_matches, applicable_dependency),
        ("Lockfiles", lockfile_matches, applicable_lockfiles),
        ("CI workflows", ci_matches, True),
        ("Optional documentation", doc_matches, True),
    ):
        if not applicable:
            add("Advanced", label, "not applicable", "No ecosystem-specific evidence to evaluate")
        elif matches:
            add("Advanced", label, "passed", ", ".join(matches[:3]))
        elif label in {"Dependency manifests", "CI workflows"} and not partial and not skipped:
            add("Advanced", label, "warning", "No matching paths observed in the complete inventory")
        else:
            add("Advanced", label, "unknown", "No matching paths observed")
    artifacts = [p for p in paths if any(part in {"dist", "build", "target"} for part in PurePosixPath(p).parts[:-1])]
    add("Advanced", "Build artifacts", "warning" if artifacts else "unknown" if partial else "passed", ", ".join(artifacts[:3]) or "No matching build paths observed")
    add("Advanced", "Repository organization", "passed", f"{report['statistics']['total_directories']} directories represented")
    report["inspection"] = checks
    publish.get()({"stage": "Intelligence", "detail": f"{report['intelligence']['total_findings']} findings ranked; deductions and reviewer questions generated", "checks": checks})
    return report


def streaming(task):
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "All scan slots are busy")
    events = queue.Queue()
    cancelled = threading.Event()
    started = time.monotonic()
    def send(event):
        if cancelled.is_set():
            raise InterruptedError()
        events.put({**event, "elapsed": round(time.monotonic() - started, 3)})
    def run():
        publish.set(send)
        try:
            send({"stage": "Intake", "detail": "Collecting repository metadata"})
            result = task()
            send({"stage": "Report", "detail": "Scan saved" if result["id"] else "Scan complete; history unavailable", "result": result})
        except InterruptedError:
            pass
        except (ValueError, ValidationError, HTTPException) as exc:
            events.put({"error": exc.detail if isinstance(exc, HTTPException) else "Invalid repository metadata"})
        except Exception:
            events.put({"error": "Repository scan failed"})
        finally:
            slots.release()
            events.put(None)

    context = copy_context()
    threading.Thread(target=context.run, args=(run,), daemon=True).start()
    async def stream():
        import asyncio
        try:
            while True:
                try:
                    event = events.get_nowait()
                except queue.Empty:
                    await asyncio.sleep(0.04)
                    continue
                if event is None:
                    break
                yield "data: " + json.dumps(event, ensure_ascii=True) + "\n\n"
        finally:
            cancelled.set()
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


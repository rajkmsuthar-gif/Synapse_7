import logging
import os
import sqlite3
from uuid import UUID
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import ValidationError
from fastapi.middleware.cors import CORSMiddleware

from api_models import Comparison, Health, HistoryPage, Samples, ScanRequest, ScanResponse
from checks import review
from inventory import collect
from github_scan import GitHubError, GitHubRequest, scan_public_repository
from inspection import Folder, folder_findings, inspected_report as build_report, streaming, publish
import scan_history
import accounts
from fastapi.responses import JSONResponse
from zip_scan import ArchiveError, MAX_ARCHIVE, scan_archive

SAMPLES_DIR = Path(__file__).resolve().parent / "samples"
MAX_ENTRIES = 5000
LIST_LIMIT = 30

app = FastAPI(title="RepoLens API", description="Evidence-based repository health analysis", version="2.1.0")
accounts.install(app)
ORIGINS = {value.strip() for value in os.getenv("REPOPULSE_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")}


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method in {"POST", "DELETE", "PUT", "PATCH"}:
        origin = request.headers.get("origin")
        if request.headers.get("x-repolens") != "1" or (origin and origin not in ORIGINS):
            return JSONResponse({"detail": "Request origin or CSRF header is invalid"}, status_code=403)
    if request.url.path.startswith(("/api/history", "/api/scan/", "/api/live/", "/api/dashboard")):
        profile = await run_in_threadpool(accounts.identify, request)
        if not profile:
            return JSONResponse({"detail": "Sign in or continue as a guest"}, status_code=401)
        token = accounts.owner.set(profile["id"])
        try:
            response = await call_next(request)
        finally:
            accounts.owner.reset(token)
    else:
        response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv("REPOPULSE_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-RepoLens"],
)


ALLOWED_HOSTS = {"localhost", "127.0.0.1"}
ALLOWED_HOSTS.update(
    value.strip()
    for value in os.getenv("REPOPULSE_ALLOWED_HOSTS", "").split(",")
    if value.strip()
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(ALLOWED_HOSTS))


@app.get("/")
def home():
    return {"name": "RepoLens", "version": app.version, "status": "online", "message": "Repository Health Analysis API"}


@app.get("/api/health", response_model=Health)
def health():
    return {"status": "healthy", "engine": "rule-based", "external_ai": False}


def sample_folders():
    try:
        root = SAMPLES_DIR.resolve(strict=True)
    except FileNotFoundError:
        return {}
    if SAMPLES_DIR.is_symlink() or root != SAMPLES_DIR:
        return {}
    return {
        folder.name: folder
        for folder in root.iterdir()
        if folder.is_dir() and not folder.is_symlink() and folder.resolve() == folder
    }


@app.get("/api/samples", response_model=Samples)
def samples():
    try:
        return {"samples": sorted(sample_folders())}
    except OSError as exc:
        raise HTTPException(503, "Sample catalog is unavailable") from exc


@app.post("/api/scan/sample", response_model=ScanResponse)
def scan_sample(request: ScanRequest):
    try:
        target = sample_folders().get(request.sample)
        if target is None:
            raise HTTPException(404, "Sample repository not found")
        inventory = collect(target, max_entries=MAX_ENTRIES)
        report = build_report(review(inventory, inspect_git=False), list_limit=LIST_LIMIT)
        return completed("sample", report)
    except OSError as exc:
        raise HTTPException(500, "Repository could not be scanned") from exc



@app.post("/api/scan/github", response_model=ScanResponse)
def scan_github(request: GitHubRequest):
    try:
        findings, repository_id, branch = scan_public_repository(request, max_entries=MAX_ENTRIES)
        report = build_report(findings, list_limit=LIST_LIMIT)
        report["repository"] = f"{request.owner}/{request.repo}"
        report.update(github_repository_id=repository_id, github_branch=branch)
        return completed("github", report)
    except GitHubError as exc:
        raise HTTPException(exc.status, str(exc)) from exc

logger = logging.getLogger(__name__)


def completed(source, report):
    publish.get()({"stage": "Saving", "detail": "Writing completed report to personal history"})
    try:
        identifier = scan_history.save_scan(source, report)
    except (sqlite3.Error, OSError):
        logger.exception("Could not persist RepoLens scan history")
        identifier = None
    return {"success": True, "source": source, "report": report, "id": identifier}


def stored_call(operation, *args):
    try:
        return operation(*args)
    except (sqlite3.Error, OSError, ValidationError) as exc:
        raise HTTPException(503, "Local scan history is unavailable") from exc


def scan_required(identifier):
    result = stored_call(scan_history.get_scan, identifier.hex)
    if result is None:
        raise HTTPException(404, "Saved scan not found")
    return result


@app.get("/api/history", response_model=HistoryPage)
def list_history(limit: int = Query(default=20, ge=1, le=50), offset: int = Query(default=0, ge=0, le=1_000_000)):
    return stored_call(scan_history.scans, limit, offset)


@app.get("/api/history/compare", response_model=Comparison)
def compare_history(before: UUID, after: UUID, identity_confirmed: bool = False):
    left = scan_required(before)
    right = scan_required(after)
    try:
        return scan_history.compare_scans(left, right, identity_confirmed)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/history/{identifier}", response_model=ScanResponse)
def read_history(identifier: UUID):
    return {"success": True, **scan_required(identifier)}


@app.delete("/api/history/{identifier}", status_code=204)
def remove_history(identifier: UUID):
    if not stored_call(scan_history.delete_scan, identifier.hex):
        raise HTTPException(404, "Saved scan not found")
    return Response(status_code=204)


def analyze_zip(data, filename):
    try:
        findings = scan_archive(data, filename, max_entries=MAX_ENTRIES)
        report = build_report(findings, list_limit=LIST_LIMIT)
        return completed("zip", report)
    except ArchiveError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.post("/api/scan/zip", response_model=ScanResponse)
async def upload_zip(request: Request, filename: str = Query(min_length=5, max_length=104)):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/zip":
        raise HTTPException(415, "Send a ZIP archive as application/zip")
    length = request.headers.get("content-length")
    if length is not None:
        if not length.isascii() or not length.isdecimal() or len(length) > 12:
            raise HTTPException(400, "Invalid ZIP upload length")
        if int(length) > MAX_ARCHIVE:
            raise HTTPException(413, "ZIP exceeds the 12 MiB upload limit")
    data = bytearray()
    try:
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_ARCHIVE:
                raise HTTPException(413, "ZIP exceeds the 12 MiB upload limit")
            data.extend(chunk)
    except ClientDisconnect as exc:
        raise HTTPException(400, "ZIP upload was interrupted") from exc
    return await run_in_threadpool(analyze_zip, data, filename)

@app.post("/api/live/{source}")
async def scan_live(source: str, request: Request, filename: str = Query(default="project.zip", max_length=104)):
    limit = MAX_ARCHIVE if source == "zip" else 4_000_000
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, "Scan input exceeds size limit")
        body.extend(chunk)
    try:
        if source == "zip":
            if request.headers.get("content-type") != "application/zip":
                raise HTTPException(415, "Send application/zip")
            return streaming(lambda: analyze_zip(body, filename))
        if source == "github":
            repo = GitHubRequest.model_validate_json(body)
            return streaming(lambda: scan_github(repo))
        if source == "sample":
            sample = ScanRequest.model_validate_json(body)
            return streaming(lambda: scan_sample(sample))
        if source == "folder":
            folder = Folder.model_validate_json(body)
            findings = folder_findings(folder)
            return streaming(lambda: completed("folder", build_report(findings, list_limit=LIST_LIMIT)))
    except ValidationError:
        raise HTTPException(422, "Invalid scan input") from None
    raise HTTPException(404, "Unknown scan source")


@app.get("/api/dashboard")
def dashboard():
    with scan_history.connection() as db:
        rows = db.execute("""SELECT id,source,repository,scanned_at,
            json_extract(report,'$.intelligence.score.value') AS score,
            json_extract(report,'$.intelligence.total_findings') AS findings,
            json_extract(report,'$.intelligence.next_action') AS next_action,
            json_extract(report,'$.scoring_version') AS version
            FROM scans JOIN scan_owners ON id=scan_id WHERE owner=?
            ORDER BY scanned_at DESC,id DESC""", (accounts.owner.get(),))
        projects = {}
        recent = []
        total = 0
        for row in rows:
            item = dict(row)
            total += 1
            if len(recent) < 8:
                recent.append(item)
            key = (item["source"], item["repository"])
            if key not in projects:
                projects[key] = {**item, "count": 0, "previous_score": None, "history": []}
            project = projects[key]
            if project["count"] == 1 and project["version"] == item["version"]:
                project["previous_score"] = item["score"]
            if len(project["history"]) < 12:
                project["history"].append({
                    "id": item["id"],
                    "scanned_at": item["scanned_at"],
                    "score": item["score"],
                    "findings": item["findings"],
                })
            project["count"] += 1
        for project in projects.values():
            project["history"].reverse()
    return {"total": total, "projects": list(projects.values()), "recent": recent}

"""Public GitHub metadata and tree inspection."""

import json
from pathlib import PurePosixPath
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field

from checks import review
from git_files import Revision, env_name
from inventory import IGNORED_FOLDERS, Inventory, Item, ScanProblem, path_order

API_HOST = "https://api.github.com"
MAX_RESPONSE_BYTES = 8_000_000


class GitHubRequest(BaseModel):
    owner: str = Field(min_length=1, max_length=39, pattern=r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*$")
    repo: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.-]+$")


class GitHubError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def get_data(client, path, *, params=None, allow_empty=False):
    with client.stream("GET", path, params=params) as response:
        status = response.status_code
        if status == 409 and allow_empty:
            return {"tree": [], "truncated": False, "empty": True}
        if status == 429 or status == 403:
            raise GitHubError(503, "GitHub denied the request or its rate limit was reached")
        if status == 404:
            raise GitHubError(404, "Public GitHub repository or default branch not found")
        if status != 200:
            raise GitHubError(502, "GitHub returned an unexpected response")
        content = bytearray()
        for chunk in response.iter_bytes():
            if len(content) + len(chunk) > MAX_RESPONSE_BYTES:
                raise GitHubError(502, "GitHub metadata exceeded the response limit")
            content.extend(chunk)
    result = json.loads(content)
    if not isinstance(result, dict):
        raise GitHubError(502, "GitHub returned invalid metadata")
    return result


def github_inventory(repo, data, max_entries):
    entries = data.get("tree")
    if not isinstance(entries, list) or type(data.get("truncated")) is not bool:
        raise GitHubError(502, "GitHub returned invalid tree metadata")
    inventory = Inventory(
        PurePosixPath(repo),
        folders_read=0 if data.get("empty") else 1,
        entry_limit_reached=len(entries) > max_entries,
        source_truncated=data["truncated"],
    )
    committed = []
    for entry in entries[:max_entries]:
        if not isinstance(entry, dict):
            raise GitHubError(502, "GitHub returned an invalid tree entry")
        raw_path = entry.get("path")
        if not isinstance(raw_path, str) or not raw_path or any(part in {"", ".", ".."} for part in raw_path.split("/")):
            raise GitHubError(502, "GitHub returned an invalid tree path")
        if len(raw_path) > 512:
            inventory.problems.append(ScanProblem(PurePosixPath("."), "read GitHub tree", "path exceeds the report limit"))
            continue
        path = PurePosixPath(raw_path)
        kind = entry.get("type")
        mode = entry.get("mode")
        directory = kind == "tree"
        if any(part.casefold() in IGNORED_FOLDERS for part in path.parts[:-1]):
            continue
        if directory and path.name.casefold() in IGNORED_FOLDERS:
            inventory.ignored_folders.append(path)
        elif mode == "120000":
            inventory.skipped_links.append(path)
        elif directory:
            inventory.entries.append(Item(path, 0, True))
        elif kind == "blob" and type(entry.get("size")) is int and entry["size"] >= 0:
            inventory.entries.append(Item(path, entry["size"], False))
            if env_name(path):
                committed.append(path)
        else:
            inventory.skipped_special.append(path)

    inventory.entries.sort(key=lambda item: path_order(item.relative))
    for paths in (inventory.ignored_folders, inventory.skipped_links, inventory.skipped_special):
        paths.sort(key=path_order)
    return inventory, Revision(tuple(committed))


def scan_public_repository(request, *, max_entries):
    if request.repo in {".", ".."}:
        raise GitHubError(422, "Invalid GitHub repository name")
    path = f"/repos/{request.owner}/{request.repo}"
    try:
        with httpx.Client(
            base_url=API_HOST,
            timeout=httpx.Timeout(8.0, connect=4.0),
            follow_redirects=False,
            trust_env=False,
            headers={
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "RepoPulse",
            },
        ) as client:
            metadata = get_data(client, path)
            if metadata.get("private") is not False:
                raise GitHubError(404, "Public GitHub repository not found")
            branch = metadata.get("default_branch")
            if not isinstance(branch, str) or not branch or branch in {".", ".."} or len(branch) > 512:
                raise GitHubError(502, "GitHub returned invalid branch metadata")
            tree = get_data(client, f"{path}/git/trees/{quote(branch, safe='')}", params={"recursive": "1"}, allow_empty=True)
    except httpx.TimeoutException as exc:
        raise GitHubError(504, "GitHub did not respond in time") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise GitHubError(502, "Could not read GitHub metadata") from exc
    inventory, revision = github_inventory(request.repo, tree, max_entries)
    identity = metadata.get("id")
    repository_id = identity if type(identity) is int and identity > 0 else None
    return review(inventory, revision=revision, working_tree=False), repository_id, branch

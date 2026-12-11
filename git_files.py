import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


@dataclass(frozen=True)
class Revision:
    env_paths: tuple[Path, ...]
    note: str | None = None

    @property
    def available(self):
        return self.note is None


def env_name(path):
    name = path.name.casefold()

    if name == ".env":
        return True

    if not name.startswith(".env."):
        return False

    return not is_env_template(path)


def is_env_template(path):
    name = path.name.casefold()

    return name.startswith(".env.") and name.endswith(
        (".example", ".sample", ".template", ".dist")
    )


def filenames(raw):
    for chunk in raw.split(b"\0"):
        if chunk:
            parts = PurePosixPath(os.fsdecode(chunk)).parts
            yield Path(*parts)


def git_program():
    search_paths = []
    for directory in os.get_exec_path():
        path = Path(directory)
        if path.is_absolute():
            search_paths.append(directory)

    program = shutil.which("git", path=os.pathsep.join(search_paths))
    if program is None:
        return None
    path = Path(program)
    return path if path.is_absolute() else None


def git_environment():
    # Avoid reading HEAD from a different checkout when called from a hook.
    environment = {
        key: value for key, value in os.environ.items()
        if not key.upper().startswith("GIT_")
    }
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    environment["GIT_TERMINAL_PROMPT"] = "0"
    return environment


def committed_env(root):
    if not (root / ".git").exists():
        return Revision((), "No Git checkout here. Showing files on disk.")

    program = git_program()
    if program is None:
        return Revision((), "Git was unavailable. Showing files on disk.")

    try:
        result = subprocess.run(
            [
                os.fspath(program),
                "--no-pager",
                "-C",
                os.fspath(root),
                "ls-tree",
                "-r",
                "--name-only",
                "-z",
                "HEAD",
            ],
            check=False,
            capture_output=True,
            timeout=3,
            stdin=subprocess.DEVNULL,
            env=git_environment(),
        )
    except subprocess.TimeoutExpired:
        return Revision((), "Git took too long. Showing files on disk.")
    except OSError:
        return Revision((), "Could not start Git. Showing files on disk.")

    if result.returncode:
        return Revision((), "Could not read HEAD. Showing files on disk.")

    paths = tuple(path for path in filenames(result.stdout) if env_name(path))
    return Revision(paths)

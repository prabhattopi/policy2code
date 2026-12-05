import os
import shutil
import subprocess
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator
from urllib.parse import urlparse


class RepoAccessError(RuntimeError):
    """Raised when a target repository URL or local path cannot be safely accessed."""


_ALLOWED_GIT_HOSTS = {"github.com", "gitlab.com", "bitbucket.org"}
_SKIP_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".next",
    "dist",
    "build",
    "out",
    ".pytest_cache",
    "coverage",
}


def validate_repo_url(repo_url: str) -> str:
    """Allow only HTTPS public git repository URLs from trusted hosts."""
    cleaned = repo_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https" or parsed.netloc.lower() not in _ALLOWED_GIT_HOSTS:
        raise RepoAccessError(
            f"Unsupported repo URL '{repo_url}'. Use a public https://github.com/... (or gitlab/bitbucket) URL."
        )
    if not parsed.path or parsed.path.strip("/") == "":
        raise RepoAccessError(f"Repository path missing in URL '{repo_url}'.")
    return cleaned


def _dir_size_mb(path: Path) -> float:
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for fname in files:
            try:
                total += (Path(root) / fname).stat().st_size
            except OSError:
                continue
    return total / (1024 * 1024)


@asynccontextmanager
async def open_target_repo(
    repo_url: str | None = None,
    local_path: str | None = None,
    max_size_mb: int = 50,
) -> AsyncIterator[tuple[Path, str]]:
    """Provide a safe filesystem Path for either a local directory or shallow-cloned GitHub repo."""
    if local_path and local_path.strip():
        resolved = Path(local_path.strip()).resolve()
        if not resolved.exists() or not resolved.is_dir():
            raise RepoAccessError(f"Local path does not exist or is not a directory: '{local_path}'")
        yield resolved, str(resolved)
        return

    if not repo_url or not repo_url.strip():
        raise RepoAccessError("Provide either 'repo_url' or 'local_path'.")

    safe_url = validate_repo_url(repo_url)
    tmp_dir = Path(tempfile.mkdtemp(prefix="p2c_repo_"))
    try:
        proc = subprocess.run(
            ["git", "clone", "--depth=1", "--single-branch", safe_url, str(tmp_dir)],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if proc.returncode != 0:
            stderr = proc.stderr.strip() or "git clone failed"
            raise RepoAccessError(f"Failed to clone repository '{safe_url}': {stderr}")

        size_mb = _dir_size_mb(tmp_dir)
        if size_mb > max_size_mb:
            raise RepoAccessError(
                f"Cloned repository exceeds {max_size_mb} MB limit ({size_mb:.1f} MB)."
            )
        yield tmp_dir, safe_url
    except subprocess.TimeoutExpired as exc:
        raise RepoAccessError(f"Timed out cloning repository '{safe_url}'.") from exc
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

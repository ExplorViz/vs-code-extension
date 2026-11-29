import asyncio
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GitCommandResult:
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


async def _exec_git(args: list[str], cwd: Path) -> GitCommandResult:
    proc = await asyncio.create_subprocess_exec(
        "git",
        *args,
        cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout_bytes, stderr_bytes = await proc.communicate()
    return GitCommandResult(
        returncode=proc.returncode,
        stdout=stdout_bytes.decode("utf-8", errors="replace").strip(),
        stderr=stderr_bytes.decode("utf-8", errors="replace").strip(),
    )


async def _run_git_command(args: list[str], cwd: Path) -> str:
    res = await _exec_git(args, cwd)
    if not res.ok:
        detail = res.stderr or res.stdout
        raise RuntimeError(f"git {' '.join(args)} failed in {cwd}: {detail}")
    return res.stdout


async def _git_succeeds(args: list[str], cwd: Path) -> bool:
    res = await _exec_git(args, cwd)
    return res.ok


def _resolve_existing_dir(
    repo_path: str | Path,
    *,
    allow_empty: bool = False,
    empty_message: str = "No directory path specified.",
) -> Path | None:
    raw = str(repo_path or "").strip()
    if not raw:
        if allow_empty:
            return None
        raise ValueError(empty_message)

    repo_dir = Path(raw).expanduser().resolve()
    if not repo_dir.exists() or not repo_dir.is_dir():
        raise FileNotFoundError(
            f"Selected path is not an existing diectory: {repo_dir}"
        )
    return repo_dir


async def resolve_bundle_branch(repo_dir: Path, configured_branch: str) -> str | None:
    trimmed = (configured_branch or "").strip()
    if trimmed and trimmed != "use current branch":
        return trimmed

    current = await get_current_branch_name(repo_dir)
    if current:
        return current

    res = await _exec_git(["rev-parse", "--abbrev-ref", "HEAD"], repo_dir)
    if res.ok and res.stdout and res.stdout != "HEAD":
        return res.stdout

    return None


async def init_git_repository(repo_path: str | Path) -> Path:
    repo_dir = _resolve_existing_dir(repo_path)
    assert repo_dir is not None

    await _run_git_command(["init"], repo_dir)
    return repo_dir


async def ensure_initial_commit(repo_path: str | Path) -> None:
    repo_dir = _resolve_existing_dir(repo_path)
    assert repo_dir is not None

    if await _git_succeeds(["rev-parse", "--verify", "--quiet", "HEAD"], repo_dir):
        return

    await _run_git_command(["add", "-A"], repo_dir)
    await _run_git_command(
        [
            "-c",
            "user.name=ExplorViz",
            "-c",
            "user.email=explorviz@localhost",
            "commit",
            "--allow-empty",
            "-m",
            "Initial commit for ExplorViz analysis",
        ],
        repo_dir,
    )


async def get_current_branch_name(repo_path: str | Path) -> str | None:
    repo_dir = _resolve_existing_dir(repo_path)
    assert repo_dir is not None

    branch = await _run_git_command(["branch", "--show-current"], repo_dir)
    return branch or None


async def create_git_bundle(
    repo_path: str, branch: str | None, bundle_path: Path
) -> None:
    repo_dir = await validate_git_repository(repo_path=repo_path, branch=branch)
    assert branch is not None

    await _run_git_command(["bundle", "create", str(bundle_path), branch], repo_dir)


async def _get_remote_url_for_name(repo_dir: Path, remote_name: str) -> str | None:
    res = await _exec_git(["remote", "get-url", remote_name], repo_dir)
    return res.stdout if res.ok and res.stdout else None


async def get_git_remote_url(repo_path: str) -> str | None:
    repo_dir = _resolve_existing_dir(repo_path, allow_empty=True)
    if repo_dir is None:
        return None

    origin_url = await _get_remote_url_for_name(repo_dir, "origin")
    if origin_url:
        return origin_url

    remote_res = await _exec_git(["remote"], repo_dir)
    if not remote_res.ok:
        return None

    for remote_name in remote_res.stdout.splitlines():
        name = remote_name.strip()
        if not name:
            continue
        url = await _get_remote_url_for_name(repo_dir, name)
        if url:
            return url

    return None


async def validate_git_repository(repo_path: str, branch: str | None) -> Path:
    repo_dir = _resolve_existing_dir(
        repo_path,
        empty_message="No repository path specified. Select a valid Git repository.",
    )
    assert repo_dir is not None

    worktree_res = await _exec_git(["rev-parse", "--is-inside-work-tree"], repo_dir)
    is_inside = worktree_res.stdout.lower() == "true"
    if not worktree_res.ok or not is_inside:
        detail = f" ({worktree_res.stderr})" if worktree_res.stderr else ""
        raise ValueError(
            f"Directory '{repo_dir}' is not a valid Git repository.{detail}"
        )

    if not branch or branch == "use current branch":
        raise ValueError(
            "A concrete Git branch must be resolved before creating a bundle."
        )

    has_branch = await _git_succeeds(
        ["rev-parse", "--verify", "--quiet", branch], repo_dir
    )
    if not has_branch:
        raise ValueError(
            f"Branch or ref '{branch}' does not exist or has not commits in '{repo_dir}'."
        )

    return repo_dir

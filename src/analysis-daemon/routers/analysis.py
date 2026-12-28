import asyncio
import json
import os
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException
from models.analysis_config import (
    FullAnalysisRequest,
    LightweightAnalysisRequest,
    LightweightFsEventsRequest,
)
from services.code_analyzer_client import (
    poll_analysis_until_done,
    send_bundle_to_code_analyzer,
)
from services.git_service import (
    create_git_bundle,
    ensure_initial_commit,
    init_git_repository,
    resolve_bundle_branch,
)
from services.landscape_builder_service import (
    DEFAULT_IGNORED_DIRS,
    LandscapeBuilderService,
)
from services.parsing import parser_service

from routers.socket import (
    broadcast_lightweight_update,
    connection_manager,
    debug_print_landscape,
    get_active_lightweight_workspace,
    get_lightweight_landscape,
    lightweight_lock,
    set_lightweight_landscape,
    stop_lightweight_session,
)

router = APIRouter()


# TODO: move to some config file later
POLL_INTERVAL_SECONDS = float(os.getenv("EXPLORVIZ_STATUS_POLL_INTERVAL", "1.0"))
FULL_REBUILD_THRESHOLD = 50


async def _prepare_bundle_target(
    config: FullAnalysisRequest, tmp_dir: Path
) -> tuple[str, str | None]:
    repo_cfg = config.repository
    raw_path = (repo_cfg.repoPath or "").strip()
    if not raw_path:
        raise ValueError("Repository/workspace path (repoPath) is empty.")

    target_dir = Path(raw_path).expanduser().resolve()
    if not target_dir.exists() or not target_dir.is_dir():
        raise FileNotFoundError(f"Directory does not exists: {target_dir}")

    is_git_repo = bool(getattr(repo_cfg, "isGitRepo", False))
    initialize_git_repo = bool(getattr(repo_cfg, "initializeGitRepo", False))
    configured_branch = (repo_cfg.branch or "").strip()

    if is_git_repo:
        branch = await resolve_bundle_branch(target_dir, configured_branch)
        return str(target_dir), branch

    if initialize_git_repo:
        await init_git_repository(target_dir)
        print(f"[Analysis Daemon] Initialized {target_dir} as Git repository.")
        await ensure_initial_commit(target_dir)
        branch = await resolve_bundle_branch(target_dir, configured_branch)
        return str(target_dir), branch

    staged_dir = tmp_dir / "staged-workspace"
    await asyncio.to_thread(
        shutil.copytree,
        target_dir,
        staged_dir,
        symlinks=True,
        ignore=shutil.ignore_patterns(*DEFAULT_IGNORED_DIRS),
    )

    if not initialize_git_repo:
        await init_git_repository(staged_dir)

    await ensure_initial_commit(staged_dir)

    branch = await resolve_bundle_branch(staged_dir, configured_branch)
    return str(staged_dir), branch


async def run_full_analysis(config: FullAnalysisRequest):
    tmp_dir = Path(tempfile.mkdtemp(prefix="explorviz-bundle-"))
    bundle_path = tmp_dir / f"{config.analysisConfiguration.landscapeToken}.bundle"
    status = "failed"
    error_message: str | None = None
    landscape_token = (
        config.analysisConfiguration.landscapeToken or ""
    ).strip() or "mytokenvalue"

    try:
        print("[Analysis Daemon] Starting full analysis on for landscape.")

        bundle_repo_path, bundle_branch = await _prepare_bundle_target(config, tmp_dir)

        await create_git_bundle(
            repo_path=bundle_repo_path,
            branch=bundle_branch,
            bundle_path=bundle_path,
        )

        async with httpx.AsyncClient(
            timeout=httpx.Timeout(300.0, connect=10.0),
            trust_env=False,
        ) as client:
            await send_bundle_to_code_analyzer(
                client=client,
                config=config,
                bundle_path=bundle_path,
                bundle_branch=bundle_branch,
            )
            print(
                "[Analysis Daemon] Dispatched analysis job to Code Analyzer. Waiting for completion callback."
            )
            status = await poll_analysis_until_done(
                client=client,
                landscape_token=landscape_token,
                poll_interval_seconds=POLL_INTERVAL_SECONDS,
            )

        print(f"[Analysis Daemon] Full analysis job finished with status={status}.")
    except asyncio.CancelledError:
        status = "cancelled"
        print("[Analysis Daemon] Full analysis job cancelled.")
        raise
    except Exception as exc:
        status = "failed"
        error_message = str(exc) or repr(exc)
        print(
            f"[Analysis Daemon] Full analysis job failed ({type(exc).__name__}): {exc!r} | cause={exc.__cause__!r}",
            file=sys.stderr,
        )
        traceback.print_exc(file=sys.stderr)
    finally:
        if bundle_path.exists():
            bundle_path.unlink(missing_ok=True)
        if tmp_dir.exists:
            await asyncio.to_thread(shutil.rmtree, tmp_dir, True)

    event_payload = {
        "event": "analysis_finished",
        "status": status,
        "landscapeToken": landscape_token,
    }
    if error_message:
        event_payload["error"] = error_message

    await connection_manager.broadcast(json.dumps(event_payload))


def _needs_full_rebuild(
    service: LandscapeBuilderService,
    workspace_root: Path,
    landscape,
    created: list[str],
    deleted: list[str],
    modified: list[str],
) -> bool:
    if len(created) + len(deleted) + len(modified) > FULL_REBUILD_THRESHOLD:
        return True

    for raw_rel in modified:
        if service.normalize_rel_path(raw_rel) == ".gitignore":
            return True

    for raw_rel in deleted:
        rel_posix = service.normalize_rel_path(raw_rel)
        if not rel_posix:
            continue

        if (
            rel_posix == ".gitignore"
            or service.district_id(rel_posix) in landscape.districts
        ):
            return True

    for raw_rel in created:
        rel_posix = service.normalize_rel_path(raw_rel)
        if not rel_posix:
            continue

        if rel_posix == ".gitignore":
            return True

        candidate = workspace_root.joinpath(*rel_posix.split("/"))
        if candidate.is_dir():
            return True

    return False


@router.post("/start-full-analysis")
async def start_full_analysis(
    config: FullAnalysisRequest,
    background_tasks: BackgroundTasks,
):
    background_tasks.add_task(run_full_analysis, config)
    return {"status": "accepted"}


@router.post("/start-lightweight-analysis")
async def start_lightweight_analysis(request: LightweightAnalysisRequest):
    try:
        service = LandscapeBuilderService()
        workspace_root = service.resolve_path(request.workspaceUri)
        async with lightweight_lock:
            active_root = get_active_lightweight_workspace()
            if active_root is not None and active_root != workspace_root:
                parser_service.clear()

            landscape = await asyncio.to_thread(
                service.build_from_workspace,
                workspace_root,
            )
            set_lightweight_landscape(landscape, workspace_root=workspace_root)
        return {"status": "ready"}
    except Exception as exc:
        print(
            f"[Analysis Daemon] Lightweight analysis failed ({type(exc).__name__}): {exc!r}",
            file=sys.stderr,
        )
        traceback.print_exc(file=sys.stderr)
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/lightweight-fs-events")
async def lightweight_fs_events(request: LightweightFsEventsRequest):
    service = LandscapeBuilderService()
    workspace_root = service.resolve_path(request.workspaceUri)

    async with lightweight_lock:
        current = get_lightweight_landscape()
        active_root = get_active_lightweight_workspace()
        print(
            f"[LW DEBUG] fs-events: created={request.created} deleted={request.deleted} "
            f"match={workspace_root == active_root} has_landscape={current is not None}"
        )
        if current is None or active_root is None or workspace_root != active_root:
            print("[LW DEBUG]   -> ignored")
            return {"status": "ignored"}

        if _needs_full_rebuild(
            service,
            workspace_root,
            current,
            request.created,
            request.deleted,
            request.modified,
        ):
            print("[LW DEBUG]   -> FULL REBUILD")
            updated = await asyncio.to_thread(
                service.build_from_workspace,
                workspace_root,
            )
            changed = True
        else:
            print("[LW DEBUG]   -> FAST PATCH")
            updated, changed = await asyncio.to_thread(
                service.apply_file_changes,
                current,
                workspace_root,
                request.created,
                request.deleted,
                request.modified,
            )

        print(f"[LW DEBUG]   -> changed={changed}")
        if not changed:
            return {"status": "unchanged"}

        set_lightweight_landscape(updated)
        debug_print_landscape("after fs-events", updated)
        await broadcast_lightweight_update(updated)
        return {"status": "updated"}


@router.post("/stop-lightweight-analysis")
async def stop_lightweight_analysis():
    async with lightweight_lock:
        await stop_lightweight_session()
    return {"status": "stopped"}

import asyncio
import json
import sys
import threading
from pathlib import Path

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from models.landscape.models import FlatLandscape
from services.parsing import parser_service

router = APIRouter()


class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        print(
            f"[Analysis Daemon] Client connected. Total active: {len(self.active_connections)}"
        )

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
            print(
                f"[Analysis Daemon] Client disconnected. Total active: {len(self.active_connections)}"
            )

    async def send_personal_message(self, message: str, websocket: WebSocket):
        await websocket.send_text(message)

    async def broadcast(self, message: str):
        for connection in list(self.active_connections):
            try:
                await connection.send_text(message)
            except Exception as e:
                print(
                    f"[Analysis Daemon] Error broadcasting to client: {e}",
                    file=sys.stderr,
                )
                self.disconnect(connection)


connection_manager = ConnectionManager()


@router.websocket("/ws/analysis")
async def analysis_websocket(websocket: WebSocket):
    await connection_manager.connect(websocket)

    try:
        while True:
            data = await websocket.receive_text()
            print(f"[Analysis Daemon] Received via WebSocket: {data}")

            await connection_manager.send_personal_message(
                '{"jsonrpc": "2.0", "result": "Acknowledge", "id": 1}', websocket
            )

    except WebSocketDisconnect:
        connection_manager.disconnect(websocket)


lightweight_connection_manager = ConnectionManager()
lightweight_lock = asyncio.Lock()
_latest_lightweight_landscape: FlatLandscape | None = None
_active_lightweight_workspace: Path | None = None

DISCONNECT_GRACE_SECONDS = 3.0
_disconnect_grace_task: asyncio.Task[None] | None = None

_lightweight_session_generation = 0
_metrics_enrichment_task: asyncio.Task[None] | None = None
_metrics_cancel_event: threading.Event | None = None


def _cancel_disconnect_grace_task() -> None:
    global _disconnect_grace_task
    if _disconnect_grace_task is not None and not _disconnect_grace_task.done():
        _disconnect_grace_task.cancel()
    _disconnect_grace_task = None


def cancel_metrics_enrichment() -> None:
    global _metrics_enrichment_task, _metrics_cancel_event
    if _metrics_cancel_event is not None:
        _metrics_cancel_event.set()
    if _metrics_enrichment_task is not None and not _metrics_enrichment_task.done():
        _metrics_enrichment_task.cancel()
    _metrics_enrichment_task = None
    _metrics_cancel_event = None


def register_metrics_enrichment_task(
    task: asyncio.Task[None],
    cancel_event: threading.Event,
) -> None:
    global _metrics_enrichment_task, _metrics_cancel_event
    cancel_metrics_enrichment()
    _metrics_enrichment_task = task
    _metrics_cancel_event = cancel_event


def clear_metrics_enrichment_task_if_current(task: asyncio.Task[None]) -> None:
    global _metrics_enrichment_task, _metrics_cancel_event
    if _metrics_enrichment_task is task:
        _metrics_enrichment_task = None
        _metrics_cancel_event = None


def get_lightweight_session_generation() -> int:
    return _lightweight_session_generation


async def _end_session_after_grace() -> None:
    global \
        _latest_lightweight_landscape, \
        _active_lightweight_workspace, \
        _disconnect_grace_task, \
        _lightweight_session_generation
    try:
        await asyncio.sleep(DISCONNECT_GRACE_SECONDS)

        async with lightweight_lock:
            if lightweight_connection_manager.active_connections:
                return
            if _latest_lightweight_landscape is None:
                return

            cancel_metrics_enrichment()
            _lightweight_session_generation += 1
            _latest_lightweight_landscape = None
            _active_lightweight_workspace = None
            parser_service.clear()

            await connection_manager.broadcast(
                json.dumps({"event": "lightweight_session_ended"})
            )
    except asyncio.CancelledError:
        return
    finally:
        if _disconnect_grace_task is asyncio.current_task():
            _disconnect_grace_task = None


def set_lightweight_landscape(
    landscape: FlatLandscape,
    workspace_root: Path | None = None,
    *,
    new_generation: bool = False,
) -> int:
    global \
        _latest_lightweight_landscape, \
        _active_lightweight_workspace, \
        _lightweight_session_generation
    _cancel_disconnect_grace_task()
    if new_generation:
        cancel_metrics_enrichment()
        _lightweight_session_generation += 1
    _latest_lightweight_landscape = landscape
    if workspace_root is not None:
        _active_lightweight_workspace = workspace_root
    return _lightweight_session_generation


def get_lightweight_landscape() -> FlatLandscape | None:
    return _latest_lightweight_landscape


def get_active_lightweight_workspace() -> Path | None:
    return _active_lightweight_workspace


async def broadcast_lightweight_update(landscape: FlatLandscape) -> None:
    if not lightweight_connection_manager.active_connections:
        return

    payload = json.dumps(
        {
            "jsonrpc": "2.0",
            "method": "landscape/updated",
            "params": {
                "flatLandscapeData": landscape.model_dump(
                    by_alias=True, exclude_none=True
                ),
            },
        }
    )
    await lightweight_connection_manager.broadcast(payload)


async def stop_lightweight_session() -> None:
    global \
        _latest_lightweight_landscape, \
        _active_lightweight_workspace, \
        _lightweight_session_generation
    _cancel_disconnect_grace_task()
    cancel_metrics_enrichment()
    _lightweight_session_generation += 1
    _latest_lightweight_landscape = None
    _active_lightweight_workspace = None
    parser_service.clear()

    notification = json.dumps(
        {
            "jsonrpc": "2.0",
            "method": "landscape/sessionEnded",
        }
    )
    for ws in list(lightweight_connection_manager.active_connections):
        try:
            await ws.send_text(notification)
            await ws.close(code=4000, reason="Session ended by VS Code")
        except Exception:
            pass
        lightweight_connection_manager.disconnect(ws)


@router.websocket("/ws/lightweight")
async def lightweight_websocket(websocket: WebSocket):
    global _disconnect_grace_task
    await lightweight_connection_manager.connect(websocket)
    _cancel_disconnect_grace_task()

    try:
        while True:
            raw_data = await websocket.receive_text()
            try:
                msg = json.loads(raw_data)
            except json.JSONDecodeError:
                await lightweight_connection_manager.send_personal_message(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32700, "message": "Parse error"},
                        }
                    ),
                    websocket,
                )
                continue

            msg_id = msg.get("id")
            method = msg.get("method")

            if method == "landscape/getInitialFlat":
                async with lightweight_lock:
                    debug_print_landscape(
                        "getInitialFlat (on refresh)", _latest_lightweight_landscape
                    )
                    if _latest_lightweight_landscape is None:
                        response = {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "error": {
                                "code": -32000,
                                "message": "No lightweight landscape has been built yet.",
                            },
                        }
                    else:
                        response = {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": _latest_lightweight_landscape.model_dump(
                                by_alias=True, exclude_none=True
                            ),
                        }
                await lightweight_connection_manager.send_personal_message(
                    json.dumps(response), websocket
                )
            elif method == "landscape/getFileDetailedData":
                params = msg.get("params") or {}
                building_id = params.get("buildingId")
                if not isinstance(building_id, str) or not building_id:
                    await websocket.send_text(
                        json.dumps(
                            {
                                "jsonrpc": "2.0",
                                "id": msg_id,
                                "error": {
                                    "code": -32602,
                                    "message": "Missing or invalid buildingId",
                                },
                            }
                        )
                    )
                    continue

                async with lightweight_lock:
                    landscape = _latest_lightweight_landscape
                    workspace_root = _active_lightweight_workspace
                    building = (
                        landscape.buildings.get(building_id) if landscape else None
                    )

                if workspace_root is None or building is None:
                    await websocket.send_text(
                        json.dumps(
                            {
                                "jsonrpc": "2.0",
                                "id": msg_id,
                                "error": {
                                    "code": -32004,
                                    "message": f"Building not found: {building_id}",
                                },
                            }
                        )
                    )
                    continue

                root_resolved = workspace_root.resolve()
                file_path = workspace_root.joinpath(*building.fqn.split("/")).resolve()
                if not file_path.is_relative_to(root_resolved):
                    await websocket.send_text(
                        json.dumps(
                            {
                                "jsonrpc": "2.0",
                                "id": msg_id,
                                "error": {
                                    "code": -32602,
                                    "message": "Invalid building path",
                                },
                            }
                        )
                    )
                    continue

                detailed = await asyncio.to_thread(
                    parser_service.get_file_detailed_data,
                    file_path,
                    building.language,
                )
                await websocket.send_text(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": detailed.model_dump(
                                by_alias=True, exclude_none=True
                            ),
                        }
                    )
                )
            else:
                await lightweight_connection_manager.send_personal_message(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "error": {
                                "code": -32601,
                                "message": f"Method not found: {method}",
                            },
                        }
                    ),
                    websocket,
                )

    except WebSocketDisconnect:
        was_active = websocket in lightweight_connection_manager.active_connections
        lightweight_connection_manager.disconnect(websocket)
        if (
            was_active
            and _latest_lightweight_landscape is not None
            and not lightweight_connection_manager.active_connections
        ):
            _cancel_disconnect_grace_task()
            _disconnect_grace_task = asyncio.create_task(_end_session_after_grace())


def debug_print_landscape(label: str, landscape: FlatLandscape | None) -> None:
    if landscape is None:
        print(f"[LW DEBUG] {label}: landscape is None")
        return

    building_ids = sorted(landscape.buildings.keys())
    district_ids = sorted(landscape.districts.keys())
    print(
        f"[LW DEBUG] {label}: {len(building_ids)} buildings, {len(district_ids)} districts"
    )
    print(f"[LW DEBUG]   buildings: {building_ids}")
    print(f"[LW DEBUG]   districts: {district_ids}")

    city = next(iter(landscape.cities.values()), None)
    if city is not None:
        dangling_root = [
            bid for bid in city.building_ids if bid not in landscape.buildings
        ]
        dangling_all = [
            bid
            for bid in city.all_contained_building_ids
            if bid not in landscape.buildings
        ]
        if dangling_root or dangling_all:
            print(f"[LW DEBUG]   DANGLING city.building_ids: {dangling_root}")
            print(
                f"[LW DEBUG]   DANGLING city.all_contained_building_ids: {dangling_all}"
            )

    # Uncomment if your workspace is small and you want the full serialized JSON:
    print(landscape.model_dump_json(by_alias=True, exclude_none=True, indent=2))

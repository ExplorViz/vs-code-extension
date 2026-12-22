import json
import sys

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from models.landscape.models import FlatLandscape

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
_latest_lightweight_landscape: FlatLandscape | None = None


def set_lightweight_landscape(landscape: FlatLandscape) -> None:
    global _latest_lightweight_landscape
    _latest_lightweight_landscape = landscape


async def stop_lightweight_session() -> None:
    global _latest_lightweight_landscape
    _latest_lightweight_landscape = None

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
    await lightweight_connection_manager.connect(websocket)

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
        lightweight_connection_manager.disconnect(websocket)
        if not lightweight_connection_manager.active_connections:
            await connection_manager.broadcast(
                json.dumps({"event": "lightweight_session_ended"})
            )

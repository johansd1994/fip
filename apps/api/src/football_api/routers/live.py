import asyncio
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Path, WebSocket
from fastapi import Query as Params

from football_api import schemas
from football_api.dependencies import (
    get_allowed_origins,
    get_clock,
    get_live_hub,
    get_live_queries,
    get_live_zone,
    get_quota_policy,
)
from football_api.errors import (
    COMMON_RESPONSES,
    CURSOR_RESPONSES,
    NOT_FOUND_RESPONSES,
)
from football_api.examples import LIVE, LIVE_HISTORY, example
from football_api.live_hub import Listener, LiveHub
from src.application.queries.common import MAX_ID, Clock
from src.application.queries.live import GetLiveBoard, GetLiveHistory, LiveQueries
from src.domain.quota import QuotaPolicy

# The channel has nothing to receive: anything longer is not a listener.
MAX_INCOMING = 1024

router = APIRouter(tags=["En vivo"], responses=COMMON_RESPONSES)


@router.get(
    "/live",
    operation_id="getLiveBoard",
    summary="Partidos del día y su seguimiento en vivo",
    description="Partidos de las siete competiciones del día en America/Bogota, "
    "más los del día anterior sin terminar, con el último estado guardado por el "
    "worker, la predicción en vivo o su motivo y la predicción previa. Es "
    "actualización cada varios minutos, no tiempo real. No consulta al proveedor "
    "ni calcula modelos. Los cambios se anuncian en `WS /api/v1/ws/live`.",
    response_model=schemas.LiveBoard,
    responses=example(LIVE),
)
def get_live(
    query: Annotated[schemas.Query, Params()],
    queries: LiveQueries = Depends(get_live_queries),
    policy: QuotaPolicy = Depends(get_quota_policy),
    clock: Clock = Depends(get_clock),
    zone: ZoneInfo = Depends(get_live_zone),
):
    return GetLiveBoard(queries, policy, clock, zone).execute()


@router.get(
    "/fixtures/{fixture_id}/live",
    operation_id="getFixtureLiveHistory",
    summary="Estados en vivo de un partido",
    description="Cada estado guardado, en el orden en que se guardó, con sus "
    "correcciones y su predicción o motivo. Los eventos no se incluyen: las "
    "respuestas en vivo sólo se guardan sin procesar.",
    response_model=schemas.LiveHistory,
    responses=NOT_FOUND_RESPONSES | CURSOR_RESPONSES | example(LIVE_HISTORY),
)
def get_live_history(
    fixture_id: Annotated[int, Path(ge=1, le=MAX_ID)],
    query: Annotated[schemas.PageQuery, Params()],
    queries: LiveQueries = Depends(get_live_queries),
    clock: Clock = Depends(get_clock),
):
    return GetLiveHistory(queries, clock).execute(fixture_id, query.cursor, query.limit)


def _sequence(given: str | None) -> int | None:
    """Anything that is not a sequence number means there is none."""
    if given is None or not given.isascii() or not given.isdigit() or len(given) > 19:
        return None
    return int(given)


async def _send(socket: WebSocket, listener: Listener) -> None:
    while (message := await listener.messages.get()) is not None:
        await socket.send_json(message)
    await socket.close(1001)


async def _ignore(socket: WebSocket) -> None:
    """Reading is how a departure is noticed; what arrives is dropped."""
    while True:
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            return
        if len(message.get("text") or message.get("bytes") or "") > MAX_INCOMING:
            await socket.close(1009)
            return


@router.websocket("/ws/live")
async def live_channel(
    socket: WebSocket,
    hub: LiveHub = Depends(get_live_hub),
    allowed: frozenset[str] = Depends(get_allowed_origins),
):
    """`?last_sequence=` is the one of `GET /live`. The Host is already checked."""
    # Before accepting: a browser always names the page that connects.
    if socket.headers.get("origin") not in allowed:
        await socket.close(1008)
        return
    listener = hub.join(_sequence(socket.query_params.get("last_sequence")))
    if listener is None:
        await socket.accept()
        await socket.close(1013)  # try again later
        return
    try:
        await socket.accept()
        tasks = [
            asyncio.create_task(_send(socket, listener)),
            asyncio.create_task(_ignore(socket)),
        ]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            # Not gather: it can turn a cancellation of this request into its own.
            await asyncio.wait(tasks)
            for task in tasks:
                if not task.cancelled():
                    # A peer that is gone makes either fail: nothing to report.
                    task.exception()
    finally:
        hub.leave(listener)

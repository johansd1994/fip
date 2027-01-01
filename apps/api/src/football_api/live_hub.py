"""One change channel for every listener, read once for all of them.

The database is polled only while somebody is connected, in a thread so that a
slow or lost database never blocks the event loop.
"""

import asyncio
import logging
from collections.abc import Callable, Sequence
from contextlib import suppress

from src.application.queries.live import Change, catch_up

logger = logging.getLogger("football_api")

POLL_SECONDS = 2.0
HEARTBEAT_SECONDS = 15.0
MAX_CLIENTS = 20
# A listener that stops reading is not buffered for: it is told to read again.
_QUEUE_LIMIT = 500

Read = Callable[[int], tuple[int, Sequence[Change]]]


class Listener:
    def __init__(self, cursor: int | None) -> None:
        self.cursor = cursor
        self.messages: asyncio.Queue[dict | None] = asyncio.Queue()

    def put(self, message: dict | None) -> None:
        """None closes the channel."""
        if message is not None and self.messages.qsize() >= _QUEUE_LIMIT:
            while not self.messages.empty():
                self.messages.get_nowait()
            message = {"type": "reset", "last_sequence": self.cursor}
        self.messages.put_nowait(message)


class LiveHub:
    def __init__(
        self,
        read: Read,
        *,
        poll_seconds: float = POLL_SECONDS,
        heartbeat_seconds: float = HEARTBEAT_SECONDS,
        max_clients: int = MAX_CLIENTS,
    ) -> None:
        self._read = read
        self._poll = poll_seconds
        self._beat = heartbeat_seconds
        self.max_clients = max_clients
        self._listeners: set[Listener] = set()
        self._task: asyncio.Task | None = None
        self._wake = asyncio.Event()

    def idle(self) -> bool:
        return not self._listeners and self._task is None

    def join(self, cursor: int | None) -> Listener | None:
        """None when there is no room for another."""
        if len(self._listeners) >= self.max_clients:
            return None
        listener = Listener(cursor)
        self._listeners.add(listener)
        if self._task is None:
            self._wake = asyncio.Event()
            self._task = asyncio.create_task(self._run())
        self._wake.set()
        return listener

    def leave(self, listener: Listener) -> None:
        self._listeners.discard(listener)
        if not self._listeners and self._task is not None:
            self._task.cancel()
            self._task = None

    async def close(self) -> None:
        for listener in list(self._listeners):
            listener.put(None)
            self.leave(listener)

    async def _run(self) -> None:
        clock = asyncio.get_running_loop().time
        beat_at = clock() + self._beat
        available = True
        while True:
            self._wake.clear()
            try:
                await self._tick()
                available = True
            except Exception as error:  # the channel outlives a database cut
                if available:
                    logger.warning("live_channel error=%s", type(error).__name__)
                available = False
            if clock() >= beat_at:
                beat_at = clock() + self._beat
                for listener in self._listeners:
                    listener.put(
                        {
                            "type": "heartbeat",
                            "last_sequence": listener.cursor,
                            "database_available": available,
                        }
                    )
            with suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), self._poll)

    async def _tick(self) -> None:
        # Who joins during the read is served next turn: it could already know
        # of changes newer than this read.
        listeners = list(self._listeners)
        known = [one.cursor for one in listeners if one.cursor is not None]
        # One read from the furthest behind serves all; the adapter bounds it.
        head, changes = await asyncio.to_thread(self._read, min(known, default=0))
        for listener in listeners:
            found, listener.cursor = catch_up(listener.cursor, head, changes)
            if found is None:
                listener.put({"type": "reset", "last_sequence": head})
                continue
            for change in found:
                listener.put(
                    {
                        "type": "changed",
                        "sequence": change.sequence,
                        "fixture_id": change.fixture_id,
                        "change_type": change.change_type,
                    }
                )

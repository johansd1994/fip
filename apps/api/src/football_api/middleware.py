"""Request id, access log, host allow list, body limit and last line of defence."""

import logging
import re
import time
import traceback
from collections.abc import Sequence
from pathlib import Path
from uuid import uuid4

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from football_api.errors import error_response
from src.config.settings import ROOT

logger = logging.getLogger("football_api")

_REQUEST_ID = re.compile(r"[A-Za-z0-9-]{8,64}")


def configure_logging() -> None:
    """uvicorn leaves application loggers without a handler."""
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        )
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)


class RequestContext:
    """Gives every request an id and logs one line. The query string is left out."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        given = Headers(scope=scope).get("x-request-id", "")
        request_id = given if _REQUEST_ID.fullmatch(given) else uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status = 500

        async def send_with_id(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                MutableHeaders(scope=message)["x-request-id"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        finally:
            logger.info(
                "request_id=%s method=%s path=%r status=%s ms=%.1f",
                request_id,
                scope["method"],
                scope["path"][:200],
                status,
                (time.perf_counter() - started) * 1000,
            )


class HostGuard:
    """A page on another domain that resolves to this machine sends its own Host."""

    def __init__(self, app: ASGIApp, allowed: Sequence[str]) -> None:
        self.app = app
        self.allowed = frozenset(name.lower() for name in allowed)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            host = Headers(scope=scope).get("host", "")
            name, separator, port = host.rpartition(":")
            if not (separator and port.isdigit()):
                name = host
            if name.lower() not in self.allowed:
                if scope["type"] == "websocket":  # refused before accepting
                    await send({"type": "websocket.close", "code": 1008})
                    return
                response = error_response(scope["state"]["request_id"], "invalid_host")
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


class BodyLimit:
    """Bodies are read here, up to a limit, however the client sends them."""

    def __init__(self, app: ASGIApp, limit: int) -> None:
        self.app = app
        self.limit = limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        body, more = bytearray(), True
        while more:
            message = await receive()
            if message["type"] != "http.request":
                return  # the client left
            body += message.get("body", b"")
            if len(body) > self.limit:
                request_id = scope["state"]["request_id"]
                response = error_response(request_id, "payload_too_large")
                await response(scope, receive, send)
                return
            more = message.get("more_body", False)
        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


def _library(path: Path) -> str:
    """Without the folders above it, which would name the machine's user."""
    parts = path.parts
    if "site-packages" in parts:
        return "/".join(parts[parts.index("site-packages") + 1 :])
    return "/".join(parts[-2:])


def _our_frames(error: Exception) -> str:
    """Innermost first. Library frames would hide which of our lines failed.

    When only this middleware is ours, the innermost library line is all there is.
    """
    frames = traceback.extract_tb(error.__traceback__)
    found, only_here = [], True
    for frame in reversed(frames):
        path = Path(frame.filename)
        if path.is_relative_to(ROOT) and ".venv" not in path.parts:
            found.append(f"{path.relative_to(ROOT).as_posix()}:{frame.lineno}")
            only_here = only_here and frame.filename == __file__
    if frames and only_here:
        last = frames[-1]
        found.insert(0, f"{_library(Path(last.filename))}:{last.lineno}")
    return " < ".join(found)


class CatchAll:
    """Turns an unexpected exception into the error format.

    It logs the class and the location in our code, never the message: database
    errors quote SQL, parameters and connection URLs.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def track(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, receive, track)
        except Exception as error:
            request_id = scope["state"]["request_id"]
            logger.error(
                "request_id=%s error=%s at=%s",
                request_id,
                type(error).__name__,
                _our_frames(error),
            )
            if started:
                raise RuntimeError("Response already started") from None
            await error_response(request_id, "internal_error")(scope, receive, send)

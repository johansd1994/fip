"""One error format for every failure. Nothing from an exception reaches the client."""

import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from src.application.errors import (
    DataUnavailable,
    IdempotencyConflict,
    InvalidCursor,
    ResourceNotFound,
)

logger = logging.getLogger("football_api")

MESSAGES = {
    "invalid_host": (400, "El encabezado Host no está permitido."),
    "jobs_disabled": (403, "Los trabajos están desactivados (JOBS_ENABLED=false)."),
    "origin_not_allowed": (403, "El encabezado Origin falta o no está permitido."),
    "idempotency_conflict": (409, "La clave ya se usó para otro tipo de trabajo."),
    "payload_too_large": (413, "El cuerpo de la solicitud es demasiado grande."),
    "not_found": (404, "El recurso solicitado no existe."),
    "method_not_allowed": (405, "Método no permitido para esta ruta."),
    "validation_error": (422, "La solicitud tiene parámetros no válidos."),
    "invalid_cursor": (422, "El cursor no es válido o no corresponde a los filtros."),
    "internal_error": (500, "Ocurrió un error interno."),
    "database_unavailable": (503, "La base de datos no está disponible."),
    "http_error": (400, "No se pudo atender la solicitud."),
}


class Refused(Exception):
    """This layer turns the request down, with one of the codes above."""

    def __init__(self, code: str) -> None:
        self.code = code


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str
    details: dict


class ErrorEnvelope(BaseModel):
    error: ErrorBody


def _documented(*codes: str) -> dict:
    found: dict = {}
    for code in codes:
        status, message = MESSAGES[code]
        example = {
            "error": {
                "code": code,
                "message": message,
                "request_id": "ejemplo-sintetico",
                "details": {},
            }
        }
        entry = found.setdefault(
            status,
            {
                "model": ErrorEnvelope,
                "description": message,
                "content": {"application/json": {"examples": {}}},
            },
        )
        entry["content"]["application/json"]["examples"][code] = {"value": example}
    return found


COMMON_RESPONSES = _documented(
    "invalid_host", "validation_error", "internal_error", "database_unavailable"
)
CURSOR_RESPONSES = _documented("validation_error", "invalid_cursor")
NOT_FOUND_RESPONSES = _documented("not_found")
JOB_RESPONSES = _documented(
    "jobs_disabled",
    "origin_not_allowed",
    "idempotency_conflict",
    "payload_too_large",
)


def error_response(
    request_id: str,
    code: str,
    *,
    status: int | None = None,
    details: dict | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    default_status, message = MESSAGES[code]
    body = ErrorBody(
        code=code, message=message, request_id=request_id, details=details or {}
    )
    return JSONResponse(
        {"error": body.model_dump()}, status or default_status, headers=headers
    )


def _respond(request: Request, code: str) -> JSONResponse:
    return error_response(request.state.request_id, code)


def _http_error(request: Request, error: HTTPException) -> JSONResponse:
    code = {404: "not_found", 405: "method_not_allowed"}.get(
        error.status_code, "http_error"
    )
    return error_response(
        request.state.request_id,
        code,
        status=error.status_code,
        headers=error.headers,
    )


def _invalid_request(request: Request, error: RequestValidationError) -> JSONResponse:
    # Field and rule only: the rejected value is never sent back.
    fields = [
        {
            "field": ".".join(str(part)[:50] for part in found["loc"]),
            "type": found["type"],
        }
        for found in error.errors()[:10]
    ]
    return error_response(
        request.state.request_id, "validation_error", details={"fields": fields}
    )


def _unavailable(request: Request, error: DataUnavailable) -> JSONResponse:
    # The driver's class and SQLSTATE tell a cancelled statement (57014) from a
    # server that was never reached. Never the message.
    driver = getattr(error.__cause__, "orig", None)
    logger.warning(
        "request_id=%s database_unavailable cause=%s driver=%s sqlstate=%s",
        request.state.request_id,
        type(error.__cause__).__name__,
        type(driver).__name__,
        getattr(driver, "sqlstate", None),
    )
    return _respond(request, "database_unavailable")


def _not_found(request: Request, _: ResourceNotFound) -> JSONResponse:
    return _respond(request, "not_found")


def _invalid_cursor(request: Request, _: InvalidCursor) -> JSONResponse:
    return _respond(request, "invalid_cursor")


def _refused(request: Request, error: Refused) -> JSONResponse:
    return _respond(request, error.code)


def _conflict(request: Request, _: IdempotencyConflict) -> JSONResponse:
    return _respond(request, "idempotency_conflict")


def register_error_handlers(app: FastAPI) -> None:
    for raised, handler in (
        (HTTPException, _http_error),
        (RequestValidationError, _invalid_request),
        (DataUnavailable, _unavailable),
        (ResourceNotFound, _not_found),
        (InvalidCursor, _invalid_cursor),
        (Refused, _refused),
        (IdempotencyConflict, _conflict),
    ):
        app.exception_handler(raised)(handler)

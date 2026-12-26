"""Job routes with a fake queue. All data is synthetic."""

import logging

import pytest

from football_api import dependencies
from football_api.main import app
from src.application.errors import DataUnavailable
from src.config.settings import Settings
from tests.unit.test_api import client, error_of, fake  # noqa: F401  (fixtures)

PATH = "/api/v1/jobs"
ORIGIN = {"origin": "http://localhost:5173"}
BODY = {"type": "refresh_metrics", "idempotency_key": "synthetic-key-1"}


@pytest.fixture
def jobs(fake):  # noqa: F811
    app.dependency_overrides[dependencies.get_jobs_enabled] = lambda: True
    return fake


def post(client, body=BODY, headers=ORIGIN, **kwargs):  # noqa: F811
    if body is None:
        return client.post(PATH, headers=headers, **kwargs)
    return client.post(PATH, json=body, headers=headers)


def test_jobs_are_off_by_default(monkeypatch):
    monkeypatch.delenv("JOBS_ENABLED", raising=False)
    assert Settings(_env_file=None).jobs_enabled is False


def test_posting_while_off_is_refused_but_reading_is_not(client, fake):  # noqa: F811
    app.dependency_overrides[dependencies.get_jobs_enabled] = lambda: False
    error_of(post(client), 403, "jobs_disabled")
    assert fake.calls == []
    assert client.get(f"{PATH}/{fake.job_id}").status_code == 200


def test_a_job_is_accepted_and_can_be_read(client, jobs):  # noqa: F811
    response = post(client)
    assert response.status_code == 202
    assert response.json() == {"job_id": jobs.job_id, "state": "queued"}
    assert response.headers["access-control-allow-origin"] == ORIGIN["origin"]

    body = client.get(f"{PATH}/{jobs.job_id}").json()
    assert body == {
        "job_id": jobs.job_id,
        "type": "refresh_metrics",
        "state": "queued",
        "attempts": 0,
        "max_attempts": 3,
        "created_at": "2026-01-10T12:00:00Z",
        "updated_at": "2026-01-10T12:00:00Z",
        "started_at": None,
        "finished_at": None,
        "error_code": None,
    }


def test_the_same_key_gives_the_same_job_and_another_type_conflicts(
    client, jobs  # noqa: F811
):
    first = post(client).json()
    assert post(client).json() == first
    other = BODY | {"type": "build_features"}
    error_of(post(client, other), 409, "idempotency_conflict")


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        # Swagger at /docs is served by the API itself: same origin as Host.
        "http://127.0.0.1",
    ],
)
def test_allowed_origins(client, jobs, origin):  # noqa: F811
    assert post(client, headers={"origin": origin}).status_code == 202


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"origin": "null"},
        {"origin": "http://attacker.example"},
        {"origin": "http://localhost:5173.attacker.example"},
        {"origin": "http://127.0.0.1:9999"},
        {"origin": "https://127.0.0.1"},
        # A matching pair on a foreign name is stopped by the Host guard first.
        {"referer": "http://localhost:5173/"},
    ],
)
def test_a_missing_or_foreign_origin_is_refused(client, jobs, headers):  # noqa: F811
    error_of(post(client, headers=headers), 403, "origin_not_allowed")
    assert jobs.calls == []


def test_a_rebinding_page_is_stopped_by_the_host(client, jobs):  # noqa: F811
    headers = {"host": "attacker.example", "origin": "http://attacker.example"}
    error_of(post(client, headers=headers), 400, "invalid_host")
    assert jobs.calls == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"type": "refresh_metrics"},
        {"idempotency_key": "synthetic-key-1"},
        BODY | {"type": "ingest_seasons"},
        BODY | {"type": "rm -rf /"},
        BODY | {"params": {}},
        BODY | {"path": "/etc/passwd"},
        BODY | {"url": "http://attacker.example"},
        BODY | {"command": "synthetic"},
        BODY | {"idempotency_key": "short"},
        BODY | {"idempotency_key": "a" * 101},
        BODY | {"idempotency_key": "con espacios"},
        BODY | {"idempotency_key": "../../../etc"},
        BODY | {"idempotency_key": "synthetic-key\n"},
        BODY | {"idempotency_key": 12345678},
        [BODY],
    ],
)
def test_only_the_two_types_and_a_plain_key(client, jobs, body):  # noqa: F811
    error_of(post(client, body), 422, "validation_error")
    assert jobs.calls == []


@pytest.mark.parametrize("key", ["a" * 8, "a" * 100, "A.b_c:d-12345"])
def test_key_limits(client, jobs, key):  # noqa: F811
    assert post(client, BODY | {"idempotency_key": key}).status_code == 202


def test_a_text_body_is_not_read_as_json(client, jobs):  # noqa: F811
    headers = ORIGIN | {"content-type": "text/plain"}
    response = post(client, None, headers, content='{"type": "refresh_metrics"}')
    error_of(response, 422, "validation_error")
    assert jobs.calls == []


def test_a_large_body_is_refused_however_it_is_sent(client, jobs):  # noqa: F811
    large = BODY | {"params": "x" * 2000}
    error_of(post(client, large), 413, "payload_too_large")
    chunks = (b"x" * 600 for _ in range(3))  # no Content-Length
    response = post(client, None, content=chunks)
    error_of(response, 413, "payload_too_large")
    assert response.headers["access-control-allow-origin"] == ORIGIN["origin"]
    assert jobs.calls == []


def test_a_body_sent_in_pieces_is_put_back_together(client, jobs):  # noqa: F811
    pieces = (b'{"type": "refresh_metrics",', b' "idempotency_key": "synthetic-1"}')
    headers = ORIGIN | {"content-type": "application/json"}
    response = post(client, None, headers, content=iter(pieces))
    assert response.status_code == 202


@pytest.mark.parametrize("job_id", ["abc", "1", "..%2Fx"])
def test_job_id_must_be_a_uuid(client, jobs, job_id):  # noqa: F811
    response = client.get(f"{PATH}/{job_id}")
    if "%2F" in job_id:  # a second segment: no such route
        error_of(response, 404, "not_found")
    else:
        error_of(response, 422, "validation_error")
    assert jobs.calls == []


def test_an_unknown_job(client, jobs):  # noqa: F811
    unknown = "00000000-0000-0000-0000-0000000000ff"
    error_of(client.get(f"{PATH}/{unknown}"), 404, "not_found")


def test_post_without_database_and_nothing_logged(client, jobs, caplog):  # noqa: F811
    jobs.error = DataUnavailable("synthetic-secret")
    with caplog.at_level(logging.INFO):
        response = post(client)
    error_of(response, 503, "database_unavailable")
    assert "synthetic-secret" not in caplog.text + response.text
    assert BODY["idempotency_key"] not in caplog.text


def test_preflight_allows_post_from_the_frontend_only(client, fake):  # noqa: F811
    for origin, status in (("http://localhost:5173", 200), ("http://evil.test", 400)):
        response = client.options(
            PATH,
            headers={
                "origin": origin,
                "access-control-request-method": "POST",
                "access-control-request-headers": "content-type",
            },
        )
        assert response.status_code == status


def test_enqueueing_has_its_own_engine_and_both_are_closed(monkeypatch):
    class Engine:
        def __init__(self, kind):
            self.kind, self.disposed = kind, 0

        def dispose(self):
            self.disposed += 1

    for name, kind in (("create_read_engine", "read"), ("create_job_engine", "write")):
        monkeypatch.setattr(dependencies, name, lambda url, kind=kind: Engine(kind))
    monkeypatch.setattr(dependencies, "_engine", None)
    monkeypatch.setattr(dependencies, "_job_engine", None)
    read, write = dependencies.get_engine(), dependencies.get_job_engine()
    assert (read.kind, write.kind) == ("read", "write")
    assert dependencies.get_job_engine() is write
    assert dependencies.get_job_reader(read)._engine is read
    assert dependencies.get_job_queue(write)._engine is write
    dependencies.close_engine()
    assert (read.disposed, write.disposed) == (1, 1)

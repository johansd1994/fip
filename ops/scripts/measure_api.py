"""Time every GET route of a running API: alone, then with concurrent requests.

uv run python ops/scripts/measure_api.py --base http://127.0.0.1:8010 \
    --fixture 1 --detail-fixture 2 --team 3 --player 4 --job <uuid>

It only reads. Ids that are not given are taken from the first page of the API,
except the job, whose route is then left out.
"""

import argparse
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

WARMUP = 3
_local = threading.local()


def _client(base: str) -> httpx.Client:
    if not hasattr(_local, "client"):
        _local.client = httpx.Client(base_url=base, timeout=30, trust_env=False)
    return _local.client


def _timed(base: str, path: str) -> float:
    client = _client(base)  # building one must not count as answering
    started = time.perf_counter()
    client.get(path).raise_for_status()
    return (time.perf_counter() - started) * 1000


def _percentiles(times: list[float]) -> tuple[float, float]:
    cuts = statistics.quantiles(times, n=20, method="inclusive")
    return statistics.median(times), cuts[18]


def _first(base: str, path: str) -> str:
    return _client(base).get(path).raise_for_status().json()["items"][0]["id"]


def cases(args: argparse.Namespace) -> list[str]:
    base = args.base
    fixture = args.fixture or _first(base, "/api/v1/fixtures?season=2024&limit=1")
    detail = args.detail_fixture or fixture
    team = args.team or _first(base, "/api/v1/teams?limit=1")
    model = _first(base, "/api/v1/models?limit=1")
    found = [
        "health",
        "ready",
        "leagues",
        "fixtures",
        "fixtures?limit=100",
        "fixtures?league_id=1&season=2023&status=FT",
        f"fixtures/{fixture}",
        f"fixtures/{fixture}?as_of=2027-01-01T00:00:00Z",
        f"fixtures/{fixture}/predictions",
        f"fixtures/{detail}/injuries",
        f"fixtures/{detail}/events",
        f"fixtures/{detail}/statistics",
        "teams",
        "teams?search=united",
        f"teams/{team}/metrics",
        "models",
        f"models/{model}/metrics",
        "data/runs",
        "data/coverage?limit=100",
        "data/quota",
    ]
    if args.player:
        found.append(f"players/{args.player}/metrics")
    if args.job:
        found.append(f"jobs/{args.job}")
    return [f"/api/v1/{path}" for path in found]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    for name in ("fixture", "detail-fixture", "team", "player", "job"):
        parser.add_argument(f"--{name}")
    parser.add_argument("--requests", type=int, default=30)
    parser.add_argument("--concurrency", type=int, default=5)
    args = parser.parse_args()

    print("| Ruta | p50 ms | p95 ms | p50 (concurrente) | p95 (concurrente) |")
    print("|---|---|---|---|---|")
    with ThreadPoolExecutor(args.concurrency) as pool:
        for path in cases(args):
            for _ in range(WARMUP):
                _timed(args.base, path)
            alone = [_timed(args.base, path) for _ in range(args.requests)]
            together = list(
                pool.map(lambda p: _timed(args.base, p), [path] * args.requests)
            )
            cells = (*_percentiles(alone), *_percentiles(together))
            print(f"| `{path[7:]}` | " + " | ".join(f"{v:.0f}" for v in cells) + " |")


if __name__ == "__main__":
    main()

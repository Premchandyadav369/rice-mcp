#!/usr/bin/env python3
"""Small load test for the farm-twin REST API on SQLite.

    uv run python scripts/load_test.py --farms 2000 --concurrency 10,50,200 --duration 20

What it does
1. Starts the real web app (uvicorn, one process, like `rice-web`) on a fresh data directory,
   with upstream HTTP mocked (Open-Meteo forecast and SoilGrids answer from canned payloads in
   the server process; no API keys, so mandi prices are the reference set and the OpenWeather
   spray check is skipped). Weather is therefore "mocked, then cached" as in a warm deployment.
2. Registers N farms over HTTP (spread over the gazetteer villages) and keeps their tokens.
3. For each concurrency level, for a fixed time, sends a mix of
   `GET /api/farms/{id}/status` (80%) and `POST /api/farms/{id}/events` (20%) to random farms,
   each with that farm's token.
4. Prints requests/second, p50/p95/p99 latency and error rate per level, checks that every
   accepted event write is in the database, and names the first level that "breaks"
   (error rate > 1% or p95 > 2 s).

It measures this machine: client and server share its CPUs. Needs the dev dependencies (respx).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

FORECAST_PAYLOAD = {
    "latitude": 16.788,
    "longitude": 80.846,
    "timezone": "Asia/Kolkata",
    "current": {
        "time": "2026-04-10T10:00",
        "temperature_2m": 33.0,
        "relative_humidity_2m": 52.0,
        "precipitation": 0.0,
        "wind_speed_10m": 8.0,
        "weather_code": 0,
    },
    "daily": {
        "time": ["2026-04-10", "2026-04-11", "2026-04-12", "2026-04-13", "2026-04-14"],
        "temperature_2m_max": [35.0] * 5,
        "temperature_2m_min": [23.0] * 5,
        "precipitation_sum": [0.0] * 5,
        "et0_fao_evapotranspiration": [6.0] * 5,
        "wind_speed_10m_max": [12.0] * 5,
        "weather_code": [0] * 5,
    },
    "hourly": {"soil_moisture_0_to_1cm": [0.21]},
}


def _layer(name: str, d_factor: int, mean: int) -> dict:
    return {"name": name, "unit_measure": {"d_factor": d_factor}, "depths": [{"label": "0-5cm", "values": {"mean": mean}}]}


SOILGRIDS_PAYLOAD = {
    "properties": {
        "layers": [
            _layer("phh2o", 10, 67),
            _layer("soc", 10, 120),
            _layer("nitrogen", 100, 110),
            _layer("clay", 10, 280),
            _layer("sand", 10, 420),
            _layer("silt", 10, 300),
        ]
    }
}


# ---------------------------------------------------------------------------
# Server mode (child process)
# ---------------------------------------------------------------------------


def serve(port: int) -> None:
    """Run the web app with upstream APIs mocked. Environment is set by the parent."""
    import respx
    import uvicorn

    from agridatakit.connectors.open_meteo import FORECAST_URL
    from agridatakit.connectors.soilgrids import SOILGRIDS_URL
    from rice_mcp.web import create_web_app

    router = respx.mock(assert_all_called=False, assert_all_mocked=True)
    router.get(FORECAST_URL).mock(return_value=httpx.Response(200, json=FORECAST_PAYLOAD))
    router.get(SOILGRIDS_URL).mock(return_value=httpx.Response(200, json=SOILGRIDS_PAYLOAD))
    router.route(host="127.0.0.1").pass_through()
    with router:
        uvicorn.run(create_web_app(), host="127.0.0.1", port=port, log_level="warning", proxy_headers=False)


# ---------------------------------------------------------------------------
# Client mode
# ---------------------------------------------------------------------------


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(pct / 100 * (len(ordered) - 1))))
    return ordered[index]


def summarise(name: str, samples: list[tuple[str, float, int]], wall_seconds: float) -> dict:
    """samples: (operation, latency_seconds, status_code; 0 = transport error)."""
    latencies = [lat * 1000 for _op, lat, _code in samples]
    errors = [code for _op, _lat, code in samples if not 200 <= code < 300]
    by_code: dict[str, int] = {}
    for code in errors:
        by_code[str(code)] = by_code.get(str(code), 0) + 1
    out = {
        "phase": name,
        "requests": len(samples),
        "wall_seconds": round(wall_seconds, 2),
        "requests_per_second": round(len(samples) / wall_seconds, 1) if wall_seconds else 0.0,
        "p50_ms": round(percentile(latencies, 50), 1),
        "p95_ms": round(percentile(latencies, 95), 1),
        "p99_ms": round(percentile(latencies, 99), 1),
        "max_ms": round(max(latencies), 1) if latencies else float("nan"),
        "mean_ms": round(statistics.fmean(latencies), 1) if latencies else float("nan"),
        "errors": len(errors),
        "error_rate_pct": round(100 * len(errors) / len(samples), 2) if samples else 0.0,
        "errors_by_status": by_code,
    }
    for op in sorted({op for op, _lat, _code in samples}):
        op_lat = [lat * 1000 for o, lat, _code in samples if o == op]
        out[f"{op}_count"] = len(op_lat)
        out[f"{op}_p95_ms"] = round(percentile(op_lat, 95), 1)
    return out


def cpu_seconds(pid: int | None = None) -> float:
    """CPU time used so far by a process (this one if pid is None). Linux /proc; else NaN."""
    if pid is None:
        return time.process_time()
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, IndexError):
        return float("nan")


async def timed(client: httpx.AsyncClient, op: str, method: str, url: str, **kwargs) -> tuple[str, float, int, httpx.Response | None]:
    t0 = time.perf_counter()
    try:
        resp = await client.request(method, url, **kwargs)
        return op, time.perf_counter() - t0, resp.status_code, resp
    except httpx.HTTPError:
        return op, time.perf_counter() - t0, 0, None


async def register_farms(client: httpx.AsyncClient, count: int, villages: list[str], concurrency: int) -> tuple[list[tuple[str, str]], dict]:
    farms: list[tuple[str, str]] = []
    samples: list[tuple[str, float, int]] = []
    queue: asyncio.Queue[int] = asyncio.Queue()
    for i in range(count):
        queue.put_nowait(i)
    crops = ["mango", "paddy", "chilli", "groundnut", "cotton", "tomato", "banana"]

    async def worker() -> None:
        while True:
            try:
                i = queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            body = {
                "farmer_name": f"Load Farmer {i}",
                "village": villages[i % len(villages)],
                "crop": crops[i % len(crops)],
                "area_acres": 1.0 + (i % 8) * 0.5,
            }
            op, lat, code, resp = await timed(client, "register", "POST", "/api/farms", json=body)
            samples.append((op, lat, code))
            if resp is not None and code == 200:
                data = resp.json()
                farms.append((data["data"]["farm_id"], data["access_token"]))

    t0 = time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(concurrency)))
    return farms, summarise(f"register x{count} (concurrency {concurrency})", samples, time.perf_counter() - t0)


async def mixed_load(client: httpx.AsyncClient, farms: list[tuple[str, str]], concurrency: int, duration: float, write_share: float, seed: int = 0) -> dict:
    """Run the mixed workload from this process. Returns raw measurements."""
    samples: list[tuple[str, float, int]] = []
    server_times: list[float] = []
    writes_ok = 0
    cpu0 = cpu_seconds()
    deadline = time.perf_counter() + duration
    rng = random.Random(concurrency * 1000 + seed)

    async def worker() -> None:
        nonlocal writes_ok
        while time.perf_counter() < deadline:
            farm_id, token = rng.choice(farms)
            headers = {"Authorization": f"Bearer {token}"}
            if rng.random() < write_share:
                op, lat, code, resp = await timed(
                    client, "event_write", "POST", f"/api/farms/{farm_id}/events", headers=headers,
                    json={"event_type": "irrigation", "quantity": 5, "unit": "mm", "notes": "load test"},
                )
                if code == 200:
                    writes_ok += 1
            else:
                op, lat, code, resp = await timed(client, "status_read", "GET", f"/api/farms/{farm_id}/status", headers=headers)
            samples.append((op, lat, code))
            if resp is not None and "x-process-time-ms" in resp.headers:
                server_times.append(float(resp.headers["x-process-time-ms"]))

    t0 = time.perf_counter()
    await asyncio.gather(*(worker() for _ in range(concurrency)))
    return {
        "samples": samples,
        "server_times": server_times,
        "writes_ok": writes_ok,
        "wall": time.perf_counter() - t0,
        "client_cpu": cpu_seconds() - cpu0,
    }


async def worker_main(args: argparse.Namespace) -> None:
    """Child load generator (`--worker`): run the workload, print raw measurements as JSON."""
    farms = [tuple(f) for f in json.loads(Path(args.farms_file).read_text())]
    limits = httpx.Limits(max_connections=args.worker_concurrency + 10, max_keepalive_connections=args.worker_concurrency + 10)
    async with httpx.AsyncClient(base_url=args.base_url, timeout=args.timeout, limits=limits) as client:
        result = await mixed_load(client, farms, args.worker_concurrency, args.duration, args.write_share, seed=args.seed)
    print(json.dumps(result))


async def run_level(args: argparse.Namespace, client: httpx.AsyncClient, base_url: str, farms: list[tuple[str, str]], level: int, farms_file: Path, server_pid: int) -> tuple[dict, int]:
    """One concurrency level, from `--client-procs` load-generator processes."""
    procs = max(1, min(args.client_procs, level))
    cpu0_server = cpu_seconds(server_pid)
    t0 = time.perf_counter()
    if procs == 1:
        results = [await mixed_load(client, farms, level, args.duration, args.write_share)]
    else:
        shares = [level // procs + (1 if i < level % procs else 0) for i in range(procs)]
        children = [
            await asyncio.create_subprocess_exec(
                sys.executable, __file__, "--worker", "--farms-file", str(farms_file), "--base-url", base_url,
                "--worker-concurrency", str(share), "--duration", str(args.duration),
                "--write-share", str(args.write_share), "--timeout", str(args.timeout), "--seed", str(i),
                stdout=asyncio.subprocess.PIPE,
            )
            for i, share in enumerate(shares)
        ]
        outputs = await asyncio.gather(*(child.communicate() for child in children))
        results = [json.loads(out) for out, _err in outputs]
    wall = time.perf_counter() - t0
    load_wall = max(r["wall"] for r in results)
    samples = [tuple(x) for r in results for x in r["samples"]]
    server_times = [x for r in results for x in r["server_times"]]
    name = f"mixed {int((1 - args.write_share) * 100)}% status / {int(args.write_share * 100)}% event, concurrency {level}"
    summary = summarise(name, samples, load_wall)
    # Who is the bottleneck? One Python process can use at most ~100% of one CPU.
    summary["client_processes"] = procs
    summary["server_cpu_pct_of_one_core"] = round(100 * (cpu_seconds(server_pid) - cpu0_server) / wall, 0)
    summary["client_cpu_pct_of_one_core"] = round(100 * sum(r["client_cpu"] for r in results) / load_wall, 0)
    summary["server_side_p95_ms"] = round(percentile(server_times, 95), 1)  # X-Process-Time-Ms header
    return summary, sum(r["writes_ok"] for r in results)


async def wait_until_up(base_url: str, proc: subprocess.Popen, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    async with httpx.AsyncClient(base_url=base_url, timeout=2.0) as client:
        while time.time() < deadline:
            if proc.poll() is not None:
                raise RuntimeError(f"server exited early with code {proc.returncode}")
            try:
                if (await client.get("/health")).status_code == 200:
                    return
            except httpx.HTTPError:
                await asyncio.sleep(0.2)
    raise RuntimeError("server did not become healthy in time")


async def run_client(args: argparse.Namespace, base_url: str, proc: subprocess.Popen, data_dir: Path) -> dict:
    from agridatakit.datasets.ap_locations import INDIA_AGRI_LOCATIONS

    villages = [loc.name for loc in INDIA_AGRI_LOCATIONS][: args.villages]
    await wait_until_up(base_url, proc)
    limits = httpx.Limits(max_connections=max(args.levels) + 50, max_keepalive_connections=max(args.levels) + 50)
    report: dict = {
        "machine": {"cpu_count": os.cpu_count(), "note": "client and server share these CPUs"},
        "how_to_read": (
            "If server_cpu_pct_of_one_core is near 100 the server is the limit. If it is well below 100 "
            "while latency is high, the load generator (client CPU) is the limit and the row does not "
            "show the server's capacity. server_side_p95_ms is the time inside the app per request."
        ),
        "setup": {
            "farms_requested": args.farms,
            "villages": len(villages),
            "server": "uvicorn, 1 process, SQLite WAL, upstream weather/soil mocked then cached",
            "write_share": args.write_share,
            "duration_seconds_per_level": args.duration,
        },
        "phases": [],
    }
    async with httpx.AsyncClient(base_url=base_url, timeout=args.timeout, limits=limits) as client:
        farms, reg = await register_farms(client, args.farms, villages, args.register_concurrency)
        report["phases"].append(reg)
        report["setup"]["farms_registered"] = len(farms)
        if not farms:
            raise RuntimeError("no farm could be registered")

        # one status call per village so the weather/soil cache is warm, as in steady state
        seen: set[str] = set()
        for i, (farm_id, token) in enumerate(farms[: len(villages)]):
            if villages[i % len(villages)] not in seen:
                seen.add(villages[i % len(villages)])
                await client.get(f"/api/farms/{farm_id}/status", headers={"Authorization": f"Bearer {token}"})

        farms_file = data_dir / "load_test_farms.json"
        farms_file.write_text(json.dumps(farms))
        total_writes_ok = 0
        first_break = None
        for level in args.levels:
            summary, writes_ok = await run_level(args, client, base_url, farms, level, farms_file, proc.pid)
            total_writes_ok += writes_ok
            report["phases"].append(summary)
            if first_break is None and (summary["error_rate_pct"] > 1.0 or summary["p95_ms"] > 2000):
                reason = "error rate > 1%" if summary["error_rate_pct"] > 1.0 else "p95 latency > 2 s"
                first_break = {"concurrency": level, "reason": reason, "errors_by_status": summary["errors_by_status"]}
        report["first_break"] = first_break or "none within the tested levels"

    db = sqlite3.connect(data_dir / "rice_farms.db")
    farms_in_db = db.execute("SELECT COUNT(*) FROM farms").fetchone()[0]
    events_in_db = db.execute("SELECT COUNT(*) FROM farm_events").fetchone()[0]
    db.close()
    report["integrity"] = {
        "farms_in_db": farms_in_db,
        "event_writes_acknowledged": total_writes_ok,
        "events_in_db": events_in_db,
        "lost_writes": total_writes_ok - events_in_db,
        "farm_db_bytes": (data_dir / "rice_farms.db").stat().st_size,
    }
    return report


def print_report(report: dict) -> None:
    print(f"\nMachine: {report['machine']['cpu_count']} CPUs ({report['machine']['note']}); server: {report['setup']['server']}")
    print(f"Farms registered: {report['setup']['farms_registered']} across {report['setup']['villages']} villages\n")
    header = f"{'phase':<58}{'req':>7}{'req/s':>8}{'p50 ms':>9}{'p95 ms':>9}{'p99 ms':>9}{'err %':>7}"
    print(header)
    print("-" * len(header))
    for phase in report["phases"]:
        print(
            f"{phase['phase']:<58}{phase['requests']:>7}{phase['requests_per_second']:>8}"
            f"{phase['p50_ms']:>9}{phase['p95_ms']:>9}{phase['p99_ms']:>9}{phase['error_rate_pct']:>7}"
        )
        if phase["errors_by_status"]:
            print(f"    errors by status (0 = timeout/connection error): {phase['errors_by_status']}")
        extras = [f"{k}={v}" for k, v in phase.items() if (k.endswith("_p95_ms") and k != "p95_ms") or k.endswith("_one_core") or k == "client_processes"]
        if extras:
            print("    " + "  ".join(extras))
    print(f"\nFirst thing that breaks: {report['first_break']}")
    print(f"Integrity: {report['integrity']}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--farms", type=int, default=2000)
    parser.add_argument("--villages", type=int, default=25, help="number of gazetteer villages the farms are spread over")
    parser.add_argument("--concurrency", default="10,50,200", help="comma-separated concurrency levels")
    parser.add_argument("--duration", type=float, default=20.0, help="seconds per concurrency level")
    parser.add_argument("--write-share", type=float, default=0.2)
    parser.add_argument("--register-concurrency", type=int, default=20)
    parser.add_argument("--timeout", type=float, default=30.0, help="client timeout per request (seconds)")
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--output", default=None, help="write the JSON report here")
    parser.add_argument("--client-procs", type=int, default=1, help="load-generator processes per level (one Python client process tops out near 100-250 req/s)")
    parser.add_argument("--serve", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--farms-file", help=argparse.SUPPRESS)
    parser.add_argument("--base-url", help=argparse.SUPPRESS)
    parser.add_argument("--worker-concurrency", type=int, default=1, help=argparse.SUPPRESS)
    parser.add_argument("--seed", type=int, default=0, help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.serve:
        serve(args.port)
        return
    if args.worker:
        asyncio.run(worker_main(args))
        return

    args.levels = [int(x) for x in args.concurrency.split(",") if x.strip()]
    data_dir = Path(tempfile.mkdtemp(prefix="rice-load-"))
    env = {
        **os.environ,
        "RICE_ENV_FILE": "",  # no keys: nothing can reach a real upstream
        "RICE_DATA_DIR": str(data_dir),
        "RICE_RATE_LIMIT_PER_MIN": "100000000",  # the test comes from one address
        "RICE_API_AUTH_TOKEN": "",
    }
    for key in ("DATA_GOV_IN_API_KEY", "OPENWEATHER_API_KEY", "GROQ_API_KEY"):
        env.pop(key, None)
    proc = subprocess.Popen([sys.executable, __file__, "--serve", "--port", str(args.port)], env=env)
    try:
        report = asyncio.run(run_client(args, f"http://127.0.0.1:{args.port}", proc, data_dir))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    print_report(report)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(json.dumps(report, indent=2))
        print(f"\nJSON report: {args.output}")


if __name__ == "__main__":
    main()

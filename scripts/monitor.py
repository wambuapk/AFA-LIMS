"""Private synthetic uptime checks and aggregate operational analytics. No remote telemetry."""

import argparse
import json
import math
import sys
import time
from collections import Counter, deque
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
from pathlib import Path

TARGETS = {
    "stage": (9030, "/health/ready/", b"ready\n"),
    "preview": (3000, "/", b"Laboratory overview"),
    "local": (9020, "/health/ready/", b"ready\n"),
}
ROOT = Path(__file__).resolve().parents[1] / ".local"


def probe(target):
    port, path, marker = TARGETS[target]
    before = time.monotonic()
    status = 0
    conn = HTTPConnection("127.0.0.1", port, timeout=6)
    try:
        conn.request("GET", path)
        response = conn.getresponse()
        status = response.status
        ok = status == 200 and marker in response.read(1024 * 1024)
    except (OSError, ValueError, HTTPException):
        ok = False
    finally:
        conn.close()
    elapsed = round(1000 * (time.monotonic() - before))
    return {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "target": target,
        "status": status,
        "ms": elapsed,
        "state": "down" if not ok else "slow" if elapsed > 1500 else "up",
    }


def summary(log):
    codes = Counter()
    timings = []
    routes = Counter()
    with log.open() as file:
        for line in deque(file, maxlen=10000):
            fields = line.split()
            if len(fields) != 7 or fields[2] != "http" or fields[3] == "ready":
                continue
            _, _, _, route, status, ms, _ = fields
            if not (status.isdigit() and ms.isdigit() and route.isidentifier()):
                continue
            timings.append(int(ms))
            codes[status] += 1
            routes[route] += 1
    timings.sort()
    return {
        "requests": len(timings),
        "p95_ms": timings[math.ceil(len(timings) * 0.95) - 1] if timings else None,
        "status": dict(codes),
        "routes": dict(routes),
    }


def monitor(targets, interval):
    out = ROOT / "monitor"
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    previous = {}
    for target in targets:
        file = out / (target + ".jsonl")
        if file.is_file():
            try:
                previous[target] = json.loads(file.read_text().splitlines()[-1])[
                    "state"
                ]
            except (ValueError, IndexError, KeyError):
                pass
    failed = False
    while True:
        failed = False
        for target in targets:
            observation = probe(target)
            state = observation["state"]
            failed |= state != "up"
            changed = state != previous.get(target, "up")
            previous[target] = state
            data = json.dumps(observation) + "\n"
            if not interval or changed:
                print(data.strip(), flush=True)
            for log in [target] + (["alerts"] if changed else []):
                file = out / (log + ".jsonl")
                if file.exists() and file.stat().st_size > 1_000_000:
                    file.replace(file.with_suffix(".old"))
                with file.open("a") as stream:
                    stream.write(data)
            if changed:
                print(
                    "ALERT" if state != "up" else "RECOVERED",
                    target,
                    state,
                    file=sys.stderr,
                    flush=True,
                )
        if not interval:
            return int(failed)
        time.sleep(interval)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("targets", nargs="*", metavar="TARGET")
    p.add_argument("--interval", type=int, default=0)
    p.add_argument("--summary", type=Path)
    args = p.parse_args()
    if args.summary:
        print(json.dumps(summary(args.summary), indent=2))
    elif (
        not args.targets
        or any(t not in TARGETS for t in args.targets)
        or (args.interval and args.interval < 10)
    ):
        p.error("Use preview, stage or local. Minimum repeat interval is 10 seconds.")
    else:
        sys.exit(monitor(args.targets, args.interval))

"""Timing of an authenticated, in-process ASGI submission including DB writes, on an isolated test schema."""

import argparse
import json
import math
import os
import platform
from secrets import token_urlsafe
from statistics import median
from threading import Event, Thread
import time
from uuid import uuid4
import psutil


def sampled_peak(stop, peaks):
    parent = psutil.Process()
    while not stop.is_set():
        try:
            memory = parent.memory_info().rss
            for child in parent.children(recursive=True):
                try:
                    memory += child.memory_info().rss
                except psutil.Error:
                    pass
            peaks.append(memory / 1024**2)
        except psutil.Error:
            pass
        stop.wait(0.005)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--samples", type=int, default=15)
    args = p.parse_args()
    if not 5 <= args.samples <= 35:
        p.error("Use 5–35 samples per module.")
    os.environ.update(
        SCAMSHIELD_ENV="test",
        SCAMSHIELD_DB_NAME="scamshield_test",
        SCAMSHIELD_HOSTS="localhost,127.0.0.1",
        SCAMSHIELD_ORIGINS="http://localhost:5173",
    )
    from app.db import engine
    from app.main import app
    from tests.database import isolated_schema
    from tests.test_images import fixture_image
    from tests.test_qr import qr_image
    from fastapi.testclient import TestClient
    from tests.conftest import mutation, ORIGIN, API

    samples = {
        "url": "https://example.org/sample",
        "message": "Please send your OTP immediately.",
        "email": "From: Team <info@example.org>\r\nSubject: Office hours\r\n\r\nOur office opens at nine tomorrow.",
        "job": "Pay an interview fee for a guaranteed job.",
        "upi": "upi://pay?pa=sample@upi&cu=INR",
        "screenshot": fixture_image("Send your OTP immediately"),
        "qr": qr_image("upi://pay?pa=sample@upi"),
    }
    results = {}
    baseline = psutil.Process().memory_info().rss / 1024**2
    with isolated_schema():
        for module, content in samples.items():
            with TestClient(app, base_url=ORIGIN) as client:
                account = mutation(
                    client,
                    "POST",
                    "/auth/register",
                    {
                        "display_name": "Timing fixture",
                        "email": uuid4().hex + "@example.org",
                        "password": token_urlsafe(24),
                    },
                )
                assert account.status_code == 201
                token = client.get(API + "/auth/csrf").json()["token"]
                headers = {"Origin": ORIGIN, "X-CSRF-Token": token}
                latencies = []
                peaks = []
                stop = Event()
                sampler = Thread(target=sampled_peak, args=(stop, peaks))
                sampler.start()
                try:
                    for i in range(args.samples + 1):
                        start = time.perf_counter()
                        if isinstance(content, bytes):
                            r = client.post(
                                API + "/scans/" + module + "/file",
                                headers={
                                    **headers,
                                    "X-Submission-ID": str(uuid4()),
                                    "Content-Type": "image/png",
                                },
                                content=content,
                            )
                        else:
                            r = client.post(
                                API + "/scans",
                                headers=headers,
                                json={
                                    "module": module,
                                    "content": content,
                                    "request_key": str(uuid4()),
                                },
                            )
                        latency = 1000 * (time.perf_counter() - start)
                        assert r.status_code == 200 and r.json()["risk"] is not None, (
                            module,
                            r.status_code,
                        )
                        if i:
                            latencies.append(latency)
                finally:
                    stop.set()
                    sampler.join()
                results[module] = {
                    "median_ms": round(median(latencies), 1),
                    "p95_ms": round(
                        sorted(latencies)[math.ceil(0.95 * len(latencies)) - 1], 1
                    ),
                    "peak_tree_rss_mib": round(max(peaks), 1),
                }
        engine.dispose()
    print(
        json.dumps(
            {
                "samples_per_module": args.samples,
                "warmups_per_module": 1,
                "python": platform.python_version(),
                "platform": platform.system() + " " + platform.machine(),
                "logical_cpus_visible": os.cpu_count(),
                "baseline_process_mib": round(baseline, 1),
                "results": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

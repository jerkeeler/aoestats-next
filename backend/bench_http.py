"""Time the built SvelteKit server against the synthetic database."""

import statistics
import time

import httpx

with httpx.Client(base_url="http://127.0.0.1:5276", timeout=60) as client:
    for patch in ["7", "all"]:
        times = []
        for i in range(8):
            start = time.perf_counter()
            response = client.get(f"/api/stats?patch={patch}&cuts=937,1211,1567,1843")
            response.raise_for_status()
            data = response.json()
            assert data["matches"] == sum(r["games"] for r in data["rows"]["maps"])
            times.append(round(1000 * (time.perf_counter() - start), 1))
        print(
            patch,
            data["matches"],
            times[0],
            statistics.median(times[1:]),
            times,
            flush=True,
        )

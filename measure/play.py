"""Play one seeded quarter of the supplied simulator against a service and score it.

Nothing of the supplied material is copied: it is imported from where it lives (read only).
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time

TEST_DIR = os.environ.get(
    "EXPOSURE_TEST_DIR", "/mnt/c/bw/starfield-buildathon-2026/challenges/exposure/test")
HARNESS_ROOT = os.environ.get("EXPOSURE_HARNESS_ROOT", "/mnt/c/bw/starfield-buildathon-2026")
sys.dont_write_bytecode = True
for path in (TEST_DIR, HARNESS_ROOT):
    if path not in sys.path:
        sys.path.insert(0, path)

import importlib      # noqa: E402

STAGE = int(os.environ.get("EXPOSURE_STAGE", "1"))
sim = importlib.import_module(f"world_{STAGE}")   # supplied simulator, generator and audit
import held                # noqa: E402  (supplied scoring function: quarter_score)

PROFILES = ("default", "largest")


def make(seed: int, profile: str) -> dict:
    """The supplied generator at its default size, or at the largest size spec §2 allows."""
    if STAGE >= 3:
        if profile in sim.PROFILES:
            return sim.make_quarter(seed, profile=profile)
        if profile == "default":
            return sim.make_quarter(seed)
        kind = profile.split(":")[-1]
        return sim.make_quarter(seed, **sim.largest(kind), profile=kind)
    if profile == "default":
        return sim.make_quarter(seed)
    if profile == "largest":
        return sim.make_quarter(seed, **sim.largest(profile))
    raise ValueError(profile)


class TimedHttp(sim.Http):
    """The supplied client, also keeping every response time."""

    def __init__(self, base_url: str):
        super().__init__(base_url)
        self.times: list[tuple[float, str]] = []
        self.plans: list = []

    def _timed(self, method, path, **kwargs):
        started = time.monotonic()
        try:
            return super()._timed(method, path, **kwargs)
        finally:
            kind = path.split("/")[1] if path.count("/") else path
            self.times.append((time.monotonic() - started, f"{method} /{kind}"))

    def post(self, path, token, body, key):
        status, answer = super().post(path, token, body, key)
        if path == "/plans":
            self.plans.append([status, answer])
        return status, answer


def digest(plans: list) -> str:
    return hashlib.sha256(json.dumps(plans, sort_keys=True).encode()).hexdigest()[:16]


def percentiles(times: list[float]) -> dict:
    if not times:
        return {}
    ordered = sorted(times)
    pick = lambda q: ordered[min(len(ordered) - 1, int(q * len(ordered)))]
    return {"n": len(ordered), "p50": round(pick(0.50), 4), "p95": round(pick(0.95), 4),
            "p99": round(pick(0.99), 4), "max": round(ordered[-1], 4)}


def play(service, quarter: dict) -> dict:
    """One full quarter: loss, audit verdict, timings. Never raises."""
    entry = {"loss": None, "audit": "not run", "broke": None}
    try:
        world = sim.World(quarter, service, STAGE)
        world.play()
        entry["loss"] = world.result.loss
        sim.audit(world)
        entry["audit"] = "pass"
    except Exception as error:  # pylint: disable=broad-exception-caught
        entry["broke"] = f"{type(error).__name__}: {error}"[:300]
        if entry["loss"] is not None:
            entry["audit"] = "FAIL"
    times = getattr(service, "times", [])
    entry["calls"] = service.calls
    entry["slowest"] = round(service.slowest, 4)
    entry["latency"] = percentiles([t for t, _ in times])
    by = {}
    for t, kind in times:
        by.setdefault(kind, []).append(t)
    entry["latency_by"] = {k: percentiles(v) for k, v in sorted(by.items())
                           if k in ("POST /plans", "GET /exposures", "GET /summary")}
    entry["plans"] = digest(getattr(service, "plans", []))
    return entry


def score(loss, start_loss):
    return 0.0 if loss is None else held.quarter_score(loss, start_loss)

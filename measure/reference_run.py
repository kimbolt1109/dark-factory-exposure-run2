"""Play seeds in-process against the measurement's own reference build (spec §14 policy).
Usage: reference_run.py <profile> <seed> [<seed> ...]  -> one JSON line per seed.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import play                      # noqa: E402
from refsvc import RefService    # noqa: E402


def run(profile: str, seed: int) -> dict:
    service = RefService()
    service.times = []
    service.plans = None
    result = play.play(service, play.make(seed, profile))
    result["plans"] = play.digest(service.plans_made)
    return {"profile": profile, "seed": seed, "reference_loss": result["loss"],
            "reference_audit": result["audit"], "broke": result["broke"],
            "reference_plans": result["plans"]}


if __name__ == "__main__":
    for s in sys.argv[2:]:
        print(json.dumps(run(sys.argv[1], int(s))), flush=True)

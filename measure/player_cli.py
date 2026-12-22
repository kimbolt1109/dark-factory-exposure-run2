"""Play one seeded quarter twice against a base URL (the second play shows determinism).
Usage: player_cli.py <base_url> <profile> <seed>   -> one JSON object on stdout.
"""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import play  # noqa: E402


def main(url: str, profile: str, seed: int) -> dict:
    runs = []
    for _ in range(int(os.environ.get("EXPOSURE_PLAYS", "2"))):
        service = play.TimedHttp(url)
        runs.append(play.play(service, play.make(seed, profile)))
        service.close()
    first, second = runs[0], runs[-1]
    return {"profile": profile, "seed": seed, "first": first,
            "repeat": {k: second[k] for k in ("loss", "audit", "plans", "broke")},
            "same_result": None if len(runs) == 1 else (first["loss"] == second["loss"] and first["plans"] == second["plans"])}


if __name__ == "__main__":
    print(json.dumps(main(sys.argv[1], sys.argv[2], int(sys.argv[3]))))

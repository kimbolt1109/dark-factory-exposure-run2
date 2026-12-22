"""Play seeded quarters of the supplied simulator against a service run as a local process
(no docker): the service folder's own `python -m app`, on its own port and data folder.

  inproc.py <folder holding app/> <strategy|-> <profile> <seed> [<seed>...]

One JSON object per seed on stdout: loss, audit verdict, response times, plan digest. Only the
process this script started is ever stopped. Used while the stage is built and verified, before
any container measurement; EXPOSURE_STAGE selects the simulator.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import play  # noqa: E402


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main(folder: str, strategy: str, profile: str, seeds: list[int]) -> None:
    for seed in seeds:
        port = free_port()
        data = tempfile.mkdtemp(prefix="exposure-inproc-")
        env = {**os.environ, "PORT": str(port), "DATA_DIR": data, "PYTHONDONTWRITEBYTECODE": "1"}
        if strategy != "-":
            env["PLANNER_STRATEGY"] = strategy
        proc = subprocess.Popen([sys.executable, "-B", "-m", "app"], cwd=folder, env=env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            url = f"http://127.0.0.1:{port}"
            import httpx  # noqa: PLC0415
            for _ in range(100):
                try:
                    if httpx.get(url + "/health", timeout=1).status_code == 200:
                        break
                except Exception:  # pylint: disable=broad-exception-caught
                    time.sleep(0.1)
            service = play.TimedHttp(url)
            result = play.play(service, play.make(seed, profile))
            service.close()
            print(json.dumps({"profile": profile, "seed": seed, "strategy": strategy, **result}),
                  flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], [int(s) for s in sys.argv[4:]])

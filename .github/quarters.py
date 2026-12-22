"""Play quarters of the event's simulator against this repository's stage folders. Added by the human after the run.

  quarters.py play STAGE INDEX OUT.json   one quarter: the shipped planner and the starting policy, same seed
  quarters.py table DIR                   the table of all quarters found in DIR

Each side runs in its own container with 2 CPUs and 3 GiB. INDEX 0 to 7 covers every profile of a stage. The seeds
come from the round name below, which was fixed before the first play. Our planner gets one try. The starting policy
is only the yardstick: when our build of it breaks (a known fault, FACTORY.md section 11), it is started again, up to
six times, and the table says how often. Needs the event kit in ./kick and httpx.
"""
import hashlib
import importlib
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

ROUND = "after-the-run"
ENTRY = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = ["kick/challenges/exposure/test", "kick"]
SIDES = {"start": ["-e", "PLANNER_STRATEGY=reference"], "ours": []}


def ready(url):
    for _ in range(300):
        try:
            with urllib.request.urlopen(url + "/health", timeout=1) as reply:
                if reply.status == 200:
                    return
        except OSError:
            time.sleep(0.1)
    raise SystemExit("the service never became healthy")


def play_side(sim, stage, profile, seed, side):
    name, url = f"stage-{stage}-{side}", "http://127.0.0.1:18080"
    subprocess.run(["docker", "run", "-d", "--name", name, "--cpus", "2", "--memory", "3g", "-p", "127.0.0.1:18080:8080",
                    *SIDES[side], f"stage-{stage}"], check=True, stdout=subprocess.DEVNULL)
    try:
        ready(url)
        service = sim.Http(url)
        world = sim.World(sim.make_quarter(seed, **profile), service, stage)
        row = {}
        try:
            world.play()
            row["loss"] = world.result.loss
            sim.audit(world)
        except Exception as error:  # a broken rule, a late answer or a misreport: the quarter scores 0
            row["broke"] = f"{type(error).__name__}: {error}"[:300]
            subprocess.run(["docker", "logs", "--tail", "30", name], check=False)
        return {**row, "slowest": round(service.slowest, 3), "requests": service.calls}
    finally:
        subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL, check=False)


def play(stage, index, out):
    import held
    sim = importlib.import_module(f"world_{stage}")
    profiles = list(sim.PROFILES) if stage >= 3 else [None]
    profile, nth = profiles[index % len(profiles)], index // len(profiles)
    seed = int(hashlib.sha256(f"{ROUND}:{stage}:{profile}:{nth}".encode()).hexdigest()[:8], 16) % 10**9
    subprocess.run(["docker", "build", "-q", "-t", f"stage-{stage}", str(ENTRY / f"stage-{stage}")], check=True)
    options = {"profile": profile} if profile else {}
    for tries in range(1, 7):
        start = play_side(sim, stage, options, seed, "start")
        if "broke" not in start:
            break
    ours = play_side(sim, stage, options, seed, "ours")
    sides = {"start": {**start, "tries": tries}, "ours": ours}
    score = held.quarter_score(ours["loss"], start["loss"]) if "broke" not in ours and "broke" not in start else 0.0
    row = {"stage": stage, "profile": profile or "default", "seed": seed, "score": score, **sides}
    pathlib.Path(out).write_text(json.dumps(row), encoding="utf-8")
    print(json.dumps(row, indent=1))


def table(folder):
    rows = sorted((json.loads(p.read_text(encoding="utf-8")) for p in pathlib.Path(folder).rglob("*.json")), key=lambda r: (r["stage"], r["profile"], r["seed"]))
    print("| Stage | Quarters | Mean score | Lowest | Highest | Broken quarters | Slowest answer |\n|---|---|---|---|---|---|---|")
    for stage in sorted({r["stage"] for r in rows}):
        mine = [r for r in rows if r["stage"] == stage]
        scores = [r["score"] for r in mine]
        print(f"| {stage} | {len(mine)} | {sum(scores) / len(scores):.1f} | {min(scores):.1f} | {max(scores):.1f} "
              f"| {sum('broke' in r['ours'] for r in mine)} | {max(r['ours']['slowest'] for r in mine):.2f} s |")
    print("\n| Stage | Profile | Seed | Starting policy, loss | Its tries | Ours, loss | Score | Slowest answer | Rule broken |\n|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        loss = {side: f"{r[side]['loss']:,}" if "loss" in r[side] else "none" for side in SIDES}
        broke = " / ".join(f"{side}: {r[side]['broke']}" for side in SIDES if "broke" in r[side]).replace("|", "/")
        print(f"| {r['stage']} | {r['profile']} | {r['seed']} | {loss['start']} | {r['start']['tries']} | {loss['ours']} | {r['score']:.1f} | {r['ours']['slowest']:.2f} s | {broke or 'none'} |")


if __name__ == "__main__":
    if sys.argv[1] == "play":
        play(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4])
    else:
        table(sys.argv[2])

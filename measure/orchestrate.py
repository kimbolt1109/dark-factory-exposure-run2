"""Measurement round: reference build in-process, each target image in a limited container.

  orchestrate.py --round R1 --seeds 3 --profiles default,largest \
      --target base=<image> --target cand=<image> --env cand:STRATEGY=name --baseline base

Containers: 2 CPUs, 3 GiB, internal network (no outbound), PORT=8080. At most --parallel quarters
at once (never more than 4). Seeds come from the round name, so a new round name is a fresh
seed set; a round name is never run twice (measure/results/seed_ledger.json).
Run inside WSL: /root/venv/bin/python measure/orchestrate.py ...
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
NETWORK = "exposure-metrics-net"
RUNNER_IMAGE = "df-harness-runner"
LATENCY_BAR = 0.5          # half of the 1 s per-request limit (spec §2)
CAP = 4
STAGE = os.environ.get("EXPOSURE_STAGE", "1")      # 1 or 2: which supplied simulator to play


def sh(args, timeout=120):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)


def seeds_for(round_name: str, profile: str, count: int) -> list[int]:
    return [int(hashlib.sha256(f"{round_name}:{profile}:{i}".encode()).hexdigest()[:8], 16)
            % 10**9 for i in range(count)]


def reserve_round(round_name: str, out: str) -> None:
    path = os.path.join(HERE, "results", "seed_ledger.json")
    used = json.load(open(path)) if os.path.exists(path) else []
    if round_name in used:
        sys.exit(f"round {round_name!r} already used: pick a new round name for fresh seeds")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(used + [round_name], open(path, "w"), indent=1)
    os.makedirs(out, exist_ok=True)


def reference_job(profile: str, seed: int) -> dict:
    if STAGE in ("3", "4"):
        return {"profile": profile, "seed": seed, "reference_loss": None}  # filled from base run
    if STAGE == "2":
        out = sh([PY, "-B", os.path.join(HERE, "model_run2.py"), "reference", profile, str(seed)],
                 3600)
        got = json.loads(out.stdout.strip().splitlines()[-1])
        return {"profile": profile, "seed": seed, "reference_loss": got["loss"],
                "reference_audit": got["audit"], "broke": got["broke"],
                "reference_plans": got["plans"]}
    out = sh([PY, "-B", os.path.join(HERE, "reference_run.py"), profile, str(seed)], 1800)
    return json.loads(out.stdout.strip().splitlines()[-1])


def container_job(label, image, env, profile, seed, player) -> dict:
    name = f"exposure-metrics-{uuid.uuid4().hex[:10]}"
    record = {"label": label, "profile": profile, "seed": seed}
    cmd = ["docker", "run", "-d", "--name", name, "--cpus", "2", "--memory", "3g",
           "--network", NETWORK, "-e", "PORT=8080"]
    for item in env:
        cmd += ["-e", item]
    started = sh(cmd + [image])
    if started.returncode != 0:
        return {**record, "blocked": f"docker run failed: {started.stderr.strip()[:200]}"}
    try:
        ip = sh(["docker", "inspect", "-f",
                 "{{(index .NetworkSettings.Networks \"" + NETWORK + "\").IPAddress}}",
                 name]).stdout.strip()
        url = f"http://{ip}:8080"
        deadline = time.monotonic() + 60
        code = (f"import httpx,sys;sys.exit(0 if httpx.get('{url}/health',timeout=2)"
                ".status_code==200 else 1)")
        while time.monotonic() < deadline:
            if player == "host":
                probe = sh([PY, "-B", "-c", code])
            else:
                probe = sh(["docker", "run", "--rm", "--network", NETWORK, RUNNER_IMAGE,
                            "python", "-c", code], 60)
            if probe.returncode == 0:
                break
            time.sleep(0.5)
        else:
            return {**record, "blocked": "no healthy response in 60 s (" + player + " player)"}
        if player == "host":
            run = sh([PY, "-B", os.path.join(HERE, "player_cli.py"), url, profile, str(seed)], 3600)
        else:
            run = sh(["docker", "run", "--rm", "--network", NETWORK, "-v", f"{HERE}:/m:ro",
                      "-v", "/mnt/c/bw/starfield-buildathon-2026:/h:ro",
                      "-e", "EXPOSURE_TEST_DIR=/h/challenges/exposure/test",
                      "-e", "EXPOSURE_HARNESS_ROOT=/h", "-e", "PYTHONDONTWRITEBYTECODE=1",
                      "-e", f"EXPOSURE_STAGE={STAGE}", "-e", f"EXPOSURE_PLAYS={os.environ.get('EXPOSURE_PLAYS', '2')}",
                      RUNNER_IMAGE, "python", "-B", "/m/player_cli.py", url, profile, str(seed)],
                     3600)
        try:
            return {**record, **json.loads(run.stdout.strip().splitlines()[-1])}
        except (ValueError, IndexError):
            return {**record, "blocked": f"player failed: {(run.stderr or run.stdout)[-300:]}"}
    finally:
        sh(["docker", "rm", "-f", name], 60)


def fmt(n):
    return "-" if n is None else f"{n:,}"


def table(args, refs, runs, labels, out) -> str:
    base = args.baseline
    seed_name = args.seed_round or args.round
    lines = [f"# MEASURE round {args.round}", "",
             "Loss: lower is better. Score: supplied `quarter_score` against the starting "
             "policy's loss on the same seed (the measurement's own reference build). "
             "'change' = target loss minus baseline loss, same seed.", ""]
    problems = []
    for profile in args.profiles:
        lines += [f"## Profile {profile}", ""]
        head = "| seed | start loss (ref build) | " + " | ".join(
            f"{l} loss | {l} score | {l} audit/det" for l in labels) + " | change vs " + base + " |"
        lines += [head, "|" + "---|" * (head.count("|") - 1)]
        rows = []
        for seed in seeds_for(seed_name, profile, count_for(args, profile)):
            ref = refs[(profile, seed)]
            cells, changes, got = [], {}, {}
            for label in labels:
                r = runs.get((label, profile, seed), {})
                got[label] = r
                if "blocked" in r or "first" not in r:
                    cells.append("blocked | 0.0 | blocked")
                    problems.append(f"{label} {profile} {seed}: {r.get('blocked', 'no result')}")
                    continue
                f = r["first"]
                ok = f["audit"] == "pass" and r["same_result"] is not False
                cells.append(f"{fmt(f['loss'])} | {play_score(f['loss'], ref)} | "
                             f"{f['audit']}/{'once' if r['same_result'] is None else 'same' if r['same_result'] else 'DIFFERENT'}")
                if f["audit"] != "pass":
                    problems.append(f"{label} {profile} {seed}: audit {f['audit']} {f['broke']}")
                if r["same_result"] is False:
                    problems.append(f"{label} {profile} {seed}: two plays of one seed differ")
                changes[label] = f["loss"]
            diff = None
            if base in changes:
                parts = []
                for label in labels:
                    if label != base and label in changes:
                        d = changes[label] - changes[base]
                        parts.append(f"{label}:{d:+,}")
                        if d > 0:
                            problems.append(f"{label} {profile} {seed}: worse than {base} by {d:,}")
                diff = ", ".join(parts) or "0"
                sort_key = min((changes[l] - changes[base] for l in labels
                                if l != base and l in changes), default=0)
            else:
                sort_key = 0
            rows.append((sort_key, f"| {seed} | {fmt(ref['reference_loss'])} | "
                         + " | ".join(cells) + f" | {diff} |"))
        lines += [r for _, r in sorted(rows)] + [""]
    lines += ["## Response times (all requests, seconds; first play)", "",
              "| target | profile | n | p50 | p95 | p99 | max | plan p99 | plan max | exposures max |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for label in labels:
        for profile in args.profiles:
            sel = [runs[(label, profile, s)]["first"] for s in seeds_for(seed_name, profile, count_for(args, profile))
                   if (label, profile, s) in runs and "first" in runs[(label, profile, s)]]
            if not sel:
                continue
            worst = lambda key: max(x["latency"].get(key, 0) for x in sel)
            plan = lambda key: max((x["latency_by"].get("POST /plans", {}).get(key, 0) for x in sel), default=0)
            exp = max((x["latency_by"].get("GET /exposures", {}).get("max", 0) for x in sel), default=0)
            lines.append(f"| {label} | {profile} | {sum(x['latency'].get('n', 0) for x in sel)} | "
                         f"{worst('p50')} | {worst('p95')} | {worst('p99')} | {worst('max')} | "
                         f"{plan('p99')} | {plan('max')} | {exp} |")
            if worst("max") > LATENCY_BAR:
                problems.append(f"{label} {profile}: a response took {worst('max')} s "
                                f"(bar {LATENCY_BAR} s; a risk if baseline shows it too)")
    lines += ["", "## Problems", ""] + ([f"- {p}" for p in problems] or ["- none"])
    text = "\n".join(lines) + "\n"
    open(os.path.join(out, "table.md"), "w").write(text)
    return text


def count_for(args, profile):
    return args.counts.get(profile, args.seeds)


def play_score(loss, ref):
    sys.path.insert(0, HERE)
    import play  # noqa: PLC0415
    return play.score(loss, ref["reference_loss"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", required=True)
    ap.add_argument("--seeds", type=int, default=3, help="seeds per profile")
    ap.add_argument("--profiles", default="default,largest")
    ap.add_argument("--target", action="append", required=True, help="label=image")
    ap.add_argument("--env", action="append", default=[], help="label:KEY=VALUE")
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--parallel", type=int, default=2)
    ap.add_argument("--player", choices=("host", "container"), default="host")
    ap.add_argument("--counts", default="", help="profile=count,... overrides --seeds")
    ap.add_argument("--ref-from", help="take the starting-policy losses from this earlier round")
    ap.add_argument("--seed-round", help="take the seeds of this earlier round name")
    ap.add_argument("--reuse", help="results folder of an earlier round whose reference build "
                    "losses and baseline target runs are reused (label of that target = --baseline)")
    args = ap.parse_args()
    args.profiles = args.profiles.split(",")
    args.counts = {k: int(v) for k, v in (c.split("=") for c in args.counts.split(",") if c)}
    args.parallel = max(1, min(CAP, args.parallel))
    targets = dict(t.split("=", 1) for t in args.target)
    labels = list(targets)
    out = os.path.join(HERE, "results", args.round)
    seed_name = args.seed_round or args.round
    reserve_round(args.round, out)
    if sh(["docker", "network", "inspect", NETWORK]).returncode != 0:
        sh(["docker", "network", "create", "--internal", NETWORK])
    jobs = [(p, s) for p in args.profiles for s in seeds_for(seed_name, p, count_for(args, p))]
    refs, runs = {}, {}
    if args.ref_from:
        for line in open(os.path.join(HERE, "results", args.ref_from, "runs.jsonl")):
            row = json.loads(line)
            if "reference" in row:
                refs[(row["reference"]["profile"], row["reference"]["seed"])] = row["reference"]
    if args.reuse:
        for line in open(os.path.join(HERE, "results", args.reuse, "runs.jsonl")):
            row = json.loads(line)
            if "reference" in row:
                refs[(row["reference"]["profile"], row["reference"]["seed"])] = row["reference"]
            elif row.get("label") == args.baseline:
                runs[(row["label"], row["profile"], row["seed"])] = row
    with cf.ThreadPoolExecutor(args.parallel) as pool:
        ref_futs = [(j, pool.submit(reference_job, *j)) for j in jobs if j not in refs]
        work = {}
        for p, s in jobs:       # base and candidate of one seed are queued next to each other
            for label, image in targets.items():
                if args.reuse and label == args.baseline:
                    continue
                env = [e.split(":", 1)[1] for e in args.env if e.split(":", 1)[0] == label]
                work[(label, p, s)] = pool.submit(container_job, label, image, env, p, s, args.player)
        for job, fut in ref_futs:
            refs[job] = fut.result()
        for key, fut in work.items():
            runs[key] = fut.result()
    if STAGE in ("3", "4"):    # the starting policy's loss is the baseline target's own run, same seed
        for (p, s), ref in refs.items():
            b = runs.get((args.baseline, p, s), {})
            if ref.get("reference_loss") is not None:
                continue
            if "first" in b:
                ref["reference_loss"] = b["first"]["loss"]
                ref["reference_audit"] = b["first"]["audit"]
            else:
                ref["reference_loss"] = 0
    with open(os.path.join(out, "runs.jsonl"), "w") as f:
        for ref in refs.values():
            f.write(json.dumps({"reference": ref}) + "\n")
        for run in runs.values():
            f.write(json.dumps(run) + "\n")
    print(table(args, refs, runs, labels, out))


if __name__ == "__main__":
    main()

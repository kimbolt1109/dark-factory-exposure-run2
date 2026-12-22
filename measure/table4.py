"""Table of a stage-4 model-phase round: reference against net, per seed (inproc.py outputs).

  table4.py <out.md> <reference.jsonl>[,<rerun.jsonl>] <net.jsonl>[,<more.jsonl>]
"""
import json
import sys


def load(files):
    d = {}
    for f in files.split(","):
        for line in open(f):
            line = line.strip()
            if line.startswith("{"):
                r = json.loads(line)
                if r["loss"] is not None:
                    d[(r["profile"], r["seed"])] = r
    return d


def score(loss, start):
    return round(100 * max(0.0, min(1.0, (start - loss) / start)), 1)


out, ref_files, net_files = sys.argv[1:4]
ref, net = load(ref_files.split(";")[0]), load(net_files)
rerun = load(ref_files.split(";")[1]) if ";" in ref_files else {}
lines = ["# Stage 4 round 1, model phase: reference against net", "",
         "In-process plays (no docker) of the supplied world_4 against the stage-4 service folder's "
         "own process; one play per seed; 8 seeds (2 per profile), seeds from sha256 of "
         "`s4m:<profile>:<i>`. Score: supplied `quarter_score` against the reference loss of the "
         "same seed. Max response is the slowest answer of the play; plays shared the host with "
         "other work (see the message).", "",
         "| profile | seed | reference loss | rerun on 7e3a946 | net loss | change | score | audit | max resp ref / net (s) |",
         "|---|---|---|---|---|---|---|---|---|"]
total, better = 0.0, 0
for key in sorted(ref):
    r, n = ref[key], net.get(key)
    again = rerun.get(key)
    if not n:
        lines.append(f"| {key[0]} | {key[1]} | {r['loss']:,} | - | missing | | | | |")
        continue
    s = score(n["loss"], r["loss"])
    total += s
    better += n["loss"] < r["loss"]
    lines.append(f"| {key[0]} | {key[1]} | {r['loss']:,} | "
                 f"{('same' if again['loss'] == r['loss'] else format(again['loss'], ',')) if again else 'not run'} | "
                 f"{n['loss']:,} | {n['loss'] - r['loss']:+,} | {s} | {n['audit']} | "
                 f"{r['latency'].get('max')} / {n['latency'].get('max')} |")
lines += ["", f"Net lower than the reference on {better} of {len(ref)} seeds; mean score "
          f"{round(total / len(ref), 1)}."]
open(out, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))

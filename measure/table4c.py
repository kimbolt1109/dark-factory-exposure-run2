"""Candidate against net, per seed, stage-4 model phase (inproc.py outputs).

  table4c.py <out.md> <title> <reference.jsonl> <net.jsonl> <candidate.jsonl> <name>
"""
import json
import sys


def load(f):
    d = {}
    for line in open(f):
        if line.startswith("{"):
            r = json.loads(line)
            if r["loss"] is not None:
                d[(r["profile"], r["seed"])] = r
    return d


def score(loss, start):
    return round(100 * max(0.0, min(1.0, (start - loss) / start)), 1)


out, title, rf, nf, cf, name = sys.argv[1:7]
ref, net, cand = load(rf), load(nf), load(cf)
L = [f"# {title}", "",
     "| profile | seed | reference loss | net loss | %s loss | change vs net | net score | %s score | audit | max resp net / %s (s) |" % (name, name, name),
     "|---|---|---|---|---|---|---|---|---|---|"]
rows = []
for k in sorted(ref):
    c = cand.get(k)
    if c:
        rows.append((c["loss"] - net[k]["loss"], k, c))
    else:
        L.append(f"| {k[0]} | {k[1]} | {ref[k]['loss']:,} | {net[k]['loss']:,} | missing | | | | | |")
ns = cs = 0.0
better = 0
for d, k, c in sorted(rows, key=lambda x: x[0]):
    r, n = ref[k]["loss"], net[k]["loss"]
    sn, sc = score(n, r), score(c["loss"], r)
    ns += sn; cs += sc; better += d < 0
    L.append(f"| {k[0]} | {k[1]} | {r:,} | {n:,} | {c['loss']:,} | {d:+,} | {sn} | {sc} | {c['audit']} | {net[k]['latency']['max']} / {c['latency']['max']} |")
m = len(rows)
L += ["", f"{name} lower than net on {better} of {m} seeds, worse on {sum(1 for d,_,_ in rows if d > 0)}; mean score net {round(ns/m,1)}, {name} {round(cs/m,1)}."]
open(out, "w").write("\n".join(L) + "\n")
print("\n".join(L))

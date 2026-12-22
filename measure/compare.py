"""Compare model-phase plays (inproc.py output, one JSON per line) with a base round's losses.

  compare.py <results/round/runs.jsonl base label> <plays.jsonl> [<plays.jsonl>...]

Prints per seed: base loss, loss, change, and the mean estimated score of base and of each file.
"""
import json
import sys

import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def load_base(path, label):
    base, ref = {}, {}
    for line in open(path):
        row = json.loads(line)
        if "reference" in row:
            ref[(row["reference"]["profile"], row["reference"]["seed"])] = row["reference"]["reference_loss"]
        elif row.get("label") == label and "first" in row:
            base[(row["profile"], row["seed"])] = row["first"]["loss"]
    return base, ref


def main():
    base, ref = load_base(sys.argv[1], sys.argv[2])
    files = sys.argv[3:]
    plays = []
    for f in files:
        got = {}
        for line in open(f):
            line = line.strip()
            if line.startswith("{"):
                r = json.loads(line)
                got[(r["profile"], r["seed"])] = r
        plays.append(got)
    def score(loss, start):
        return round(100 * max(0.0, min(1.0, (start - loss) / start)), 1)
    print("profile seed base | " + " | ".join(f"{os.path.basename(f)} change score audit" for f in files))
    sums = [0.0] * (len(files) + 1)
    worse = [0] * len(files)
    n = 0
    for key in sorted(base):
        start = ref.get(key, base[key])
        cells = []
        sums[0] += score(base[key], start)
        n += 1
        for i, got in enumerate(plays):
            r = got.get(key)
            if not r or r["loss"] is None:
                cells.append("missing")
                continue
            d = r["loss"] - base[key]
            worse[i] += d > 0
            sums[i + 1] += score(r["loss"], start)
            cells.append(f"{d:+,} {score(r['loss'], start)} {r['audit']}")
        print(key[0], key[1], f"{base[key]:,}", "|", " | ".join(cells))
    print("mean score base", round(sums[0] / n, 2), "| " + " | ".join(
        f"{os.path.basename(f)} {round(sums[i + 1] / n, 2)} worse on {worse[i]}" for i, f in enumerate(files)))


main()

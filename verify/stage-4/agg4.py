"""min/median/max over the three repeats of rep4.sh/rep3.sh logs: python agg4.py LOG [section]"""
import re, sys, statistics
log = open(sys.argv[1], encoding='utf-8', errors='replace').read()
reps = re.split(r'##### repeat \d+ load: ', log)[1:]
res = {}
for ri, rep in enumerate(reps):
    load = rep.split('\n', 1)[0]
    sec = None
    for line in rep.splitlines():
        m = re.match(r'== (\S+) (\S+)', line)
        if m:
            sec = m.group(2)
            continue
        m = re.match(r'\s{2}(.+?)\s+n=(\d+)\s+max=([\d.]+)s', line)
        if m and sec:
            res.setdefault((sec, m.group(1)), {})[ri] = float(m.group(3))
print('loads at the start of each repeat:', [r.split('\n', 1)[0] for r in reps])
for (sec, k), v in sorted(res.items()):
    xs = [v[i] for i in sorted(v)]
    if max(xs) > 0.25:
        print('%-11s %-62s max per repeat %s  min %.3f median %.3f' % (sec, k[:62], xs, min(xs), statistics.median(xs)))

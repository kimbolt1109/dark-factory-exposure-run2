"""Self-test of the verifier's stage-3 model against the supplied normative world (world_3.World.broken / closing / tops).
Reads only the supplied test material; no service involved.  python selftest3.py [TESTDIR] [N]"""
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TESTDIR = sys.argv[1] if len(sys.argv) > 1 else r'C:\bw\starfield-buildathon-2026\challenges\exposure\test'
N = int(sys.argv[2]) if len(sys.argv) > 2 else 3000
sys.path.insert(0, TESTDIR)
import world_3  # noqa: E402
sys.path.insert(0, HERE)
import lib3  # noqa: E402
from lib3 import Model3, req, POOLS, pick_ranges, canon  # noqa: E402

NAMES = ['aa', 'ab', 'ac', 'ad']


def one(seed):
    rng = random.Random(seed)
    eco = rng.choice(['wren', 'heron', 'crane', 'plain'])
    w = {'deployments': [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 1, 'windows': list(range(7))}]}
    m = Model3(w)
    ww = object.__new__(world_3.World)
    ww.reported = {'d1': None}
    ww.wants = {}
    ww.known = {}
    ww.releases = {}
    ww.yanked = {}
    for n in NAMES:
        seen = set()
        for v in rng.sample(POOLS[eco], rng.randint(2, min(6, len(POOLS[eco])))):
            c = canon(eco, v)
            if c in seen:
                continue
            seen.add(c)
            rq = []
            others = [x for x in NAMES if x != n]
            if rng.random() < 0.7:
                for d in rng.sample(others, rng.randint(1, 2)):
                    rg = pick_ranges(rng, eco)[0]
                    if rng.random() < 0.15:
                        rg = {'introduced': None, 'fixed': None}
                    rq.append(req(d, rg['introduced'], rg['fixed']))
            m.release(eco, n, v, 0, rq)
            key = '%s/%s' % (eco, n)
            ww.releases.setdefault(key, set()).add(v)
            ww.wants.setdefault(key, []).append((v, [('%s/%s' % (eco, r['package']), r['range']) for r in rq]))
    for n in NAMES:
        if rng.random() < 0.15:
            t = rng.choice(list(m.rel[(eco, n)].values()))
            m.yank(eco, n, t, 0)
            ww.yanked.setdefault('%s/%s' % (eco, n), []).append(t)
    run = {}
    for n in NAMES:
        if rng.random() < 0.8:
            run[(eco, n)] = rng.choice(list(m.rel[(eco, n)].values()))
    m.scan('d1', [(e, p, v) for (e, p), v in run.items()], 0)
    ww.reported['d1'] = {'%s/%s' % k: v for k, v in run.items()}
    bad = []
    # tops
    mine = m.via_map('d1')
    theirs = world_3.tops(ww.reported['d1'], ww.needs)
    if {'%s/%s' % k: v for k, v in mine.items()} != theirs:
        bad.append('via differs: %s vs %s' % (mine, theirs))
    # broken / conflict on random upgrade sets
    for _ in range(4):
        ups = []
        for (e, p), cur in run.items():
            if rng.random() < 0.5:
                newer = [t for t in m.targets(e, p) if lib3.cmp(e, cur, t) < 0]
                if newer:
                    ups.append({'deployment_id': 'd1', 'ecosystem': e, 'package': p, 'version': rng.choice(newer)})
        a = m.broken('d1', ups) is not None
        b = ww.broken('d1', ups) is not None
        if a != b:
            bad.append('broken differs on %s: mine %s theirs %s' % (ups, m.broken('d1', ups), ww.broken('d1', ups)))
        # closing
        for (e, p), cur in run.items():
            targets = [t for t in m.targets(e, p) if lib3.cmp(e, cur, t) < 0]
            if not targets:
                continue
            slots = rng.choice([1, 2, 3, 4, 10])
            done = {('d1', (e2, p2)) for e2, p2 in [(u['ecosystem'], u['package']) for u in ups]}
            ups2 = [u for u in ups if (u['ecosystem'], u['package']) != (e, p)]
            done2 = {('d1', (u['ecosystem'], u['package'])) for u in ups2}
            sol = m.all_closings(ups2, slots, done2, 'd1', targets, (e, p))
            their = ww.closing(ups2, slots, {('d1', '%s/%s' % (u['ecosystem'], u['package'])) for u in ups2}, 'd1', targets, '%s/%s' % (e, p))
            # world's `done` is a set of (deployment, key) pairs
            if bool(sol) != bool(their):
                bad.append('closing existence differs: %s %s slots %d ups %s mine %s theirs %s' % (e, p, slots, ups2, sol[:1], their))
            elif sol:
                # the world returns the first found; mine must contain that set (order of `targets` may differ for it)
                key = lambda s: sorted((u['ecosystem'], u['package'], u['version']) for u in s)
                if key(their) not in [key(s) for s in sol]:
                    bad.append('closing: their solution %s is not among mine %s' % (their, sol))
    return bad


def main():
    nbad = 0
    for seed in range(N):
        b = one(seed)
        if b:
            nbad += 1
            if nbad <= 5:
                print('seed', seed, b[:2])
    print('selftest3: %d cases, %d with differences' % (N, nbad))
    sys.exit(1 if nbad else 0)


main()

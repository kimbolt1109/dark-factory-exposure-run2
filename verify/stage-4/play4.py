"""Play seeded quarters of the supplied world_4 simulator against a service (play + audit of rules 3/4 and reads of the past)
and report: failures (WorldError text), slowest answer per kind, plan times.  Host Python (needs httpx); read-only use of the supplied material.
python play4.py --base http://127.0.0.1:PORT --profile default|standard|shared|staggered|largest[:profile] --seed N [--days all|default] [--out f.json] [--plans f.json]
Plans can be written out (--plans) to compare two services on the same quarter (same inputs -> same plans expected when no bound is hit).
"""
import argparse
import json
import os
import sys
import time

TEST_DIR = os.environ.get('EXPOSURE_TEST_DIR', r'C:\bw\starfield-buildathon-2026\challenges\exposure\test')
sys.dont_write_bytecode = True
sys.path.insert(0, TEST_DIR)
import world_4 as sim  # noqa: E402


class Timed(sim.Http):
    def __init__(self, base):
        super().__init__(base)
        self.times = []
        self.plans = []

    def _timed(self, method, path, **kw):
        t = time.monotonic()
        try:
            return super()._timed(method, path, **kw)
        finally:
            self.times.append((time.monotonic() - t, '%s %s' % (method, '/' + path.split('/')[1] if path.count('/') else path)))

    def post(self, path, token, body, key):
        st, ans = super().post(path, token, body, key)
        if path == '/plans':
            self.plans.append([st, ans])
        return st, ans


def make(seed, profile):
    if profile == 'default':
        return sim.make_quarter(seed)
    if profile in sim.PROFILES:
        return sim.make_quarter(seed, profile=profile)
    kind = profile.split(':')[-1] if ':' in profile else 'standard'
    return sim.make_quarter(seed, **sim.largest(kind), profile=kind)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--profile', default='default')
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--days', default='default')
    ap.add_argument('--out')
    ap.add_argument('--plans')
    a = ap.parse_args()
    t0 = time.time()
    quarter = make(a.seed, a.profile)
    svc = Timed(a.base)
    world = sim.World(quarter, svc, 4)
    err = None
    try:
        world.play()
        sim.audit(world, 'all' if a.days == 'all' else None)
    except sim.WorldError as e:
        err = 'WorldError: %s' % str(e)[:600]
    except Exception as e:  # noqa
        err = '%s: %s' % (type(e).__name__, str(e)[:400])
    kinds = {}
    for t, k in svc.times:
        s = kinds.setdefault(k, [0, 0.0, 0.0])
        s[0] += 1
        s[1] = max(s[1], t)
        s[2] += t
    res = {'profile': a.profile, 'seed': a.seed, 'error': err, 'seconds': round(time.time() - t0, 1), 'days': len(quarter['days']),
           'deployments': len(quarter['reset']['deployments']),
           'loss': getattr(world.result, 'loss', None),
           'kinds': {k: {'n': v[0], 'max': round(v[1], 3), 'mean': round(v[2] / v[0], 3)} for k, v in sorted(kinds.items())},
           'plan_times': [round(t, 3) for t, k in svc.times if k == 'POST /plans'],
           'plans_n': len(svc.plans), 'upgrades': sum(len(p[1].get('plan', {}).get('upgrades', [])) for p in svc.plans if isinstance(p[1], dict))}
    if a.plans:
        json.dump(svc.plans, open(a.plans, 'w'))
    print(json.dumps(res))
    if a.out:
        json.dump(res, open(a.out, 'w'), indent=1)
    sys.exit(1 if err else 0)


if __name__ == '__main__':
    main()

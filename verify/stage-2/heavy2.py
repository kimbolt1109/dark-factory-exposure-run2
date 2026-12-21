"""Stage-2 volume: 20 teams, 300 deployments, 100 packages (25 per ecosystem, four ecosystems), 3000 releases,
600 advisories of 10 ranges, 30 packages per deployment, versions up to 64 characters (as the ecosystem allows).
profile 'adversarial': advisories sit on the 30 packages every deployment runs (about 180,000 open exposures),
  plans of 1000 slots, yanks and freezes at volume.   profile 'typical': advisories spread over all 100 packages.
Bar: every answer < 0.5 s; reset/import < 5 s; GET /dashboard < 0.5 s.
"""
import argparse
import functools
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib2  # noqa: E402
import lib  # noqa: E402
import vers  # noqa: E402
from lib import F, SC, O, ERR, call, reset, world, plan, summary, exps, depget, scrub  # noqa: E402
from lib2 import Model2, rel2, adv2, scan2, yank, freeze, all_exposures2, inrange2  # noqa: E402

vers.parse = functools.lru_cache(maxsize=None)(vers.parse)

STATS = {}
FAIL = []
WARN = []
ECO = ['plain', 'wren', 'heron', 'crane']


def note(kind, r):
    s = STATS.setdefault(kind, {'n': 0, 'max': 0.0, 'tot': 0.0})
    s['n'] += 1
    s['tot'] += r.t
    s['max'] = max(s['max'], r.t)
    if r.t > 0.5:
        s['slow'] = s.get('slow', 0) + 1


def letters(i):
    return chr(97 + i // 26) + chr(97 + i % 26)


def V(eco, i):
    if eco == 'plain':
        return '1.%d.0' % i
    if eco == 'wren':
        b = '1.%d.0-' % i
        return b + 'a' * (64 - len(b))
    if eco == 'heron':
        return '%d.100000000.100000000.100000000.100000000' % (i + 1)
    s = str(i + 1)
    return s + 'a' * (64 - len(s))


def split_ranges(eco, lo, hi, k):
    n = hi - lo
    k = max(1, min(k, n))
    cuts = [lo + (n * i) // k for i in range(k + 1)]
    return [{'introduced': V(eco, cuts[i]), 'fixed': V(eco, cuts[i + 1])} for i in range(k)]


def ranges_for(eco, j):
    if j % 2 == 0:
        return split_ranges(eco, 0, 29, 10)
    h = 1 + j % 27
    a = split_ranges(eco, 0, h, 5)
    b = split_ranges(eco, h + 1, 29, 5) if h + 1 < 29 else []
    return a + b


class FastModel(Model2):
    def __init__(self, w):
        super().__init__(w)
        self.memo = {}

    def release(self, *a):
        self.memo = {}
        Model2.release(self, *a)

    def yank(self, *a):
        self.memo = {}
        Model2.yank(self, *a)

    def closing_versions(self, eco, pkg, cur_text, a):
        k = (eco, pkg, cur_text, a['id'])
        if k not in self.memo:
            self.memo[k] = Model2.closing_versions(self, eco, pkg, cur_text, a)
        return self.memo[k]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--profile', default='adversarial')
    ap.add_argument('--out', required=True)
    ap.add_argument('--candidate', action='store_true')
    a = ap.parse_args()
    lib.svc = lib.Svc(a.base)
    t_start = time.time()
    adversarial = a.profile == 'adversarial'
    teams = [{'team_id': 'team%02d' % i, 'token': 'tk' + letters(i)} for i in range(20)]
    deps = [{'deployment_id': 'dep%03d' % i, 'team_id': 'team%02d' % (i % 20), 'criticality': 1 + i % 5, 'windows': list(range(7))} for i in range(300)]
    w = world(teams=teams, deployments=deps)
    pkgs = [(ECO[i % 4], 'pkg%02d' % i) for i in range(100)]      # 25 per ecosystem
    hot = pkgs[:30]

    def runs(i):
        return hot if adversarial else [pkgs[(i * 7 + j) % 100] for j in range(30)]

    m = FastModel(w)
    complete = False
    try:
        r = call('POST', '/_test/reset', w)
        note('reset', r)
        if r.s != 204:
            FAIL.append('reset at max volume: %r' % r)
            raise SystemExit
        for eco, p in pkgs:
            for v in range(30):
                r = rel2(None if eco == 'plain' and v % 2 else eco, p, V(eco, v), 0)
                note('release', r)
                if r.s != 201:
                    FAIL.append('release %s %s %s -> %r' % (eco, p, V(eco, v)[:20], r))
                    raise SystemExit
                m.release(eco, p, V(eco, v), 0)
        advs = []
        for j in range(600):
            eco, pkg = hot[j % 30] if adversarial else pkgs[j % 100]
            advs.append(('ADV%03d' % j, eco, pkg, ranges_for(eco, j), (j * 37) % 101, (j * 91) % 1001))
        for aid, eco, pkg, rg, sev, lik in advs[:595]:
            r = adv2(aid, eco, pkg, rg, sev=sev, lik=lik, day=1)
            note('advisory(no exposure)', r)
            if r.s != 201:
                FAIL.append('advisory %s -> %r' % (aid, r))
                raise SystemExit
            m.advisory(aid, eco, pkg, rg, sev, lik, 1)
        for i, d in enumerate(deps):
            ents = sorted((e, p, V(e, 0)) for e, p in runs(i))
            r = scan2(d['deployment_id'], ents, 2)
            note('scan 30 packages (opens up to 600 exposures)', r)
            if r.s != 200:
                FAIL.append('scan %s -> %r' % (d['deployment_id'], r))
                raise SystemExit
            m.scan(d['deployment_id'], ents, 2)
        for aid, eco, pkg, rg, sev, lik in advs[595:]:
            r = adv2(aid, eco, pkg, rg, sev=sev, lik=lik, day=3)
            note('advisory publication (opens exposures on many deployments)', r)
            if r.s != 201:
                FAIL.append('advisory %s -> %r' % (aid, r))
                raise SystemExit
            m.advisory(aid, eco, pkg, rg, sev, lik, 3)
        for aid in ('ADV000', 'ADV597'):
            r = lib.expl(aid, 3)
            note('exploited (many open exposures)', r)
            m.exploit(aid, 3)
        # yanks and freezes at volume
        for k, (eco, p) in enumerate(pkgs[:60]):
            v = V(eco, 29 - (k % 3))
            r = yank(eco, p, v, 3)
            note('yank', r)
            if r.s != 200:
                FAIL.append('yank -> %r' % r)
            else:
                m.yank(eco, p, v, 3)
        for i in range(0, 300, 3):
            r = freeze('dep%03d' % i, 5 + i % 4, 8 + i % 4 + i % 5, 3, tok=O if i % 2 else 'tk' + letters(i % 20))
            note('freeze', r)
            if r.s != 201:
                FAIL.append('freeze -> %r' % r)
            else:
                m.freeze('dep%03d' % i, 5 + i % 4, 8 + i % 4 + i % 5, 3)
        r = lib.chg('dep007', 3, criticality=5)
        m.change('dep007', 3, 5, None)
        STATS['_open_exposures'] = m.summary()['open_exposures']

        def read_checks(tag):
            for _ in range(3):
                r = summary()
                note('summary', r)
            if r.j != m.summary():
                FAIL.append('%s: summary %r expected %s' % (tag, r, m.summary()))
            r = exps(O)
            note('exposures default page', r)
            full = m.exposure_view()
            r = exps(O, limit=500)
            note('exposures limit 500 first page', r)
            if r.s == 200 and r.j['exposures'] != full[:500]:
                FAIL.append('%s: first page differs from model' % tag)
            if full:
                mid = full[len(full) // 2]
                r = exps(O, limit=500, after='%s/%s' % (mid['deployment_id'], mid['advisory_id']))
                note('exposures limit 500 deep page', r)
                idx = len(full) // 2 + 1
                if r.s == 200 and r.j['exposures'] != full[idx:idx + 500]:
                    FAIL.append('%s: deep page differs from model' % tag)
            for e_ in ECO:
                r = exps(O, limit=500, ecosystem=e_)
                note('exposures ecosystem filter', r)
                ex = [x for x in full if x['ecosystem'] == e_]
                if r.s == 200 and r.j['exposures'] != ex[:500]:
                    FAIL.append('%s: ecosystem=%s first page differs' % (tag, e_))
            r = exps(O, limit=500, deployment_id='dep150')
            note('exposures one deployment', r)
            r = exps('tk' + letters(3), limit=500)
            note('exposures team token', r)
            r = depget('dep150')
            note('GET deployment (30 packages)', r)
            if r.s == 200 and r.j != {'deployment': m.dep_view('dep150')}:
                FAIL.append('%s: deployment record differs from model' % tag)
            r = call('GET', '/dashboard')
            note('GET /dashboard', r)
            if r.s != 200:
                FAIL.append('GET /dashboard -> %r' % r)
        read_checks('after load')
        lat = []

        def reader(i):
            r = exps(O, limit=500) if i % 2 else summary()
            lat.append(r.t)
            if r.s != 200:
                FAIL.append('concurrent read %r' % r)
        th = [threading.Thread(target=reader, args=(i,)) for i in range(50)]
        for t in th:
            t.start()
        for t in th:
            t.join()
        STATS['50 concurrent heavy reads'] = {'n': len(lat), 'max': max(lat) if lat else 0, 'tot': sum(lat)}
        if lat and max(lat) > 0.5:
            FAIL.append('50 concurrent heavy reads: slowest %.3fs (> 0.5 s bar)' % max(lat))
        for k, day in enumerate(range(8, 14)):     # day%7 in 1..6 and 0
            r = plan(day, 1000)
            note('plan 1000 slots', r)
            if r.s != 201:
                FAIL.append('plan day %d -> %r' % (day, r))
                continue
            ups = r.j['plan']['upgrades']
            ref = ups if a.candidate or k >= 3 else m.plan(day, 1000)
            for b_ in m.check_plan(day, 1000, ups) if k < 3 else []:
                FAIL.append('plan day %d: %s' % (day, b_))
            if k < 3 and ups != ref:
                FAIL.append('plan day %d differs from the stage-2 reference policy: got %d expected %d; first diff %s' % (
                    day, len(ups), len(ref), next(((i, x, y) for i, (x, y) in enumerate(zip(ups, ref)) if x != y), None)))
            by = {}
            for u in ups:
                by.setdefault(u['deployment_id'], {})[(u['ecosystem'], u['package'])] = u['version']
            for dep in sorted(by):
                cur = dict(m.deps[dep]['pkgs'])
                cur.update(by[dep])
                ents = sorted((e, p, v) for (e, p), v in cur.items())
                rs = scan2(dep, ents, day)
                note('scan carrying out a plan', rs)
                if rs.s != 200:
                    FAIL.append('apply scan %r' % rs)
                    break
                m.scan(dep, ents, day)
            read_checks('after plan day %d' % day)
        ex = call('GET', '/_test/export')
        note('export', ex)
        STATS['_export_bytes'] = len(ex.text)
        if ex.s != 200:
            FAIL.append('export %r' % ex)
        else:
            before = (summary().j, exps(O, limit=500).j)
            r = call('POST', '/_test/reset', w)
            note('reset (max volume)', r)
            r = call('POST', '/_test/import', raw=ex.text)
            note('import (max volume)', r)
            if r.s != 204:
                FAIL.append('import %r' % r)
            else:
                after = (summary().j, exps(O, limit=500).j)
                if before != after:
                    FAIL.append('state after import differs from state at export')
                r = plan(14, 1000)
                note('plan after import', r)
                if r.s == 201:
                    for b_ in m.check_plan(14, 1000, r.j['plan']['upgrades']):
                        FAIL.append('plan after import: %s' % b_)
                    ref = r.j['plan']['upgrades'] if a.candidate else m.plan(14, 1000)
                    if r.j['plan']['upgrades'] != ref:
                        FAIL.append('plan after import differs from reference')
                else:
                    FAIL.append('plan after import %r' % r)
        complete = True
    except SystemExit:
        pass
    except Exception:
        import traceback
        FAIL.append('heavy crashed: ' + traceback.format_exc()[-600:])
    for e in ERR:
        if e not in FAIL and len(FAIL) < 40:
            FAIL.append(e)
    for k, s in sorted(STATS.items()):
        if k.startswith('_'):
            continue
        slow = s.get('slow', 0)
        mean = s['tot'] / s['n'] if s.get('n') else 0
        WARN.append('%-62s n=%-5d max=%.3fs mean=%.3fs%s' % (k, s['n'], s['max'], mean, ' SLOW>0.5s x%d' % slow if slow else ''))
        limit = 5.0 if k.startswith(('reset', 'import')) else 0.5
        if s['max'] > limit:
            FAIL.append('%s: slowest %.3fs exceeds %.1fs bar' % (k, s['max'], limit))
    WARN.append('profile %s: %s open exposures, export %s bytes, total %.0fs' % (a.profile, STATS.get('_open_exposures'), STATS.get('_export_bytes'), time.time() - t_start))
    seen = []
    for f in FAIL:
        f = scrub(f)[:600]
        if f not in seen:
            seen.append(f)
    res = {'complete': complete, 'failures': seen[:30], 'warnings': WARN, 'profile': a.profile}
    json.dump(res, open(a.out, 'w'), indent=1)
    print('HEAVY2 %s complete=%s failures=%d' % (a.profile, complete, len(seen)))
    for l in WARN:
        print('  ' + l)
    for f in seen[:30]:
        print('  FAIL ' + f)
    sys.exit(1 if seen or not complete else 0)


if __name__ == '__main__':
    main()

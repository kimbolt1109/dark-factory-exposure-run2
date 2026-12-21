"""Row 12 / 11: the data volume of the specification, built to make each answer take as long as it can.

20 teams, 300 deployments, 100 packages, 3000 releases, 600 advisories, 30 packages per deployment.
profile 'adversarial': the 600 advisories sit on the 30 packages every deployment runs
  (180,000 open exposures, every window includes every day, plans of 1000 slots, 10-range advisories).
profile 'typical': advisories spread over all 100 packages (about 54,000 open exposures).
Bar: every answer under 0.5 s (half of the 1 s limit); reset/import under 5 s (half of 10 s).
Usage: python -I heavy.py --base URL --profile adversarial --out result.json
"""
import argparse
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib  # noqa: E402
from lib import (F, SC, O, ERR, call, rel, adv, expl, scan, chg, plan, exps, depget, summary, reset, world,  # noqa: E402
                 Model, inrange, mk_ranges_split, vt)

STATS = {}
FAIL = []
WARN = []


def note(kind, r):
    s = STATS.setdefault(kind, {'n': 0, 'max': 0.0, 'tot': 0.0})
    s['n'] += 1
    s['tot'] += r.t
    s['max'] = max(s['max'], r.t)
    if r.t > 0.5:
        s.setdefault('slow', 0)
        s['slow'] += 1


def letters(i):
    return chr(97 + i // 26) + chr(97 + i % 26)


class FastModel(Model):
    def __init__(self, w):
        super().__init__(w)
        self.memo = {}

    def closing_version(self, pkg, cur, a):
        k = (pkg, cur, a['id'])
        if k not in self.memo:
            self.memo[k] = Model.closing_version(self, pkg, cur, a)
        return self.memo[k]


def ranges_for(j):
    if j % 2 == 0:
        return mk_ranges_split(0, 29, 10)
    h = 1 + j % 27
    a = mk_ranges_split(0, h, 5)
    b = mk_ranges_split(h + 1, 29, 5) if h + 1 < 29 else []
    return a + b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--profile', default='adversarial')
    ap.add_argument('--out', required=True)
    ap.add_argument('--candidate', action='store_true')
    ap.add_argument('--strip-plain', dest='strip_plain', action='store_true')
    a = ap.parse_args()
    lib.svc = lib.Svc(a.base)
    lib.STRIP_PLAIN = a.strip_plain
    t_start = time.time()
    adversarial = a.profile == 'adversarial'
    teams = [{'team_id': 'team%02d' % i, 'token': 'tk' + letters(i)} for i in range(20)]
    deps = [{'deployment_id': 'dep%03d' % i, 'team_id': 'team%02d' % (i % 20), 'criticality': 1 + i % 5,
             'windows': list(range(7))} for i in range(300)]
    w = world(teams=teams, deployments=deps)
    pkgs = ['pkg%02d' % i for i in range(100)]
    hot = pkgs[:30]

    def runs(i):
        if adversarial:
            return hot
        return [pkgs[(i * 7 + j) % 100] for j in range(30)]

    m = FastModel(w)
    complete = False
    try:
        r = lib.call('POST', '/_test/reset', w)
        note('reset', r)
        if r.s != 204:
            FAIL.append('reset at max volume: %r' % r)
            raise SystemExit
        # releases: 100 packages x 30 versions, day 0
        for p in pkgs:
            for v in range(30):
                r = rel(p, '1.%d.0' % v, 0)
                note('release', r)
                if r.s != 201:
                    FAIL.append('release %r' % r)
                    raise SystemExit
                m.release(p, '1.%d.0' % v, 0)
        # advisories: 600, the last 5 held back
        advs = []
        for j in range(600):
            pkg = hot[j % 30] if adversarial else pkgs[j % 100]
            advs.append(('ADV%03d' % j, pkg, ranges_for(j), (j * 37) % 101, (j * 91) % 1001))
        for aid, pkg, rg, sev, lik in advs[:595]:
            r = adv(aid, pkg, rg, sev=sev, lik=lik, day=1)
            note('advisory(no exposure)', r)
            if r.s != 201:
                FAIL.append('advisory %s -> %r' % (aid, r))
                raise SystemExit
            m.advisory(aid, pkg, rg, sev, lik, 1)
        # scans: every deployment runs 30 packages at 1.0.0
        for i, d in enumerate(deps):
            pairs = [(p, '1.0.0') for p in sorted(runs(i))]
            r = scan(d['deployment_id'], pairs, 2)
            note('scan 30 packages (opens up to 600 exposures)', r)
            if r.s != 200:
                FAIL.append('scan %s -> %r' % (d['deployment_id'], r))
                raise SystemExit
            m.scan(d['deployment_id'], pairs, 2)
        # held-back advisories: published while many deployments run the package
        for aid, pkg, rg, sev, lik in advs[595:]:
            r = adv(aid, pkg, rg, sev=sev, lik=lik, day=3)
            note('advisory publication (opens exposures on many deployments)', r)
            if r.s != 201:
                FAIL.append('advisory %s -> %r' % (aid, r))
                raise SystemExit
            m.advisory(aid, pkg, rg, sev, lik, 3)
        r = expl('ADV000', 3)
        note('exploited (many open exposures)', r)
        m.exploit('ADV000', 3)
        r = expl('ADV597', 3)
        note('exploited (many open exposures)', r)
        m.exploit('ADV597', 3)
        r = chg('dep007', 3, criticality=5)
        note('change', r)
        m.change('dep007', 3, 5, None)
        exp_s = m.summary()
        n_open = exp_s['open_exposures']
        STATS['_open_exposures'] = n_open

        def read_checks(tag):
            for _ in range(3):
                r = summary()
                note('summary', r)
            ms = m.summary()
            if r.j != ms:
                FAIL.append('%s: summary %r expected %s' % (tag, r, ms))
            r = exps(O)
            note('exposures default page', r)
            r = exps(O, limit=500)
            note('exposures limit 500 first page', r)
            full = m.exposure_view()
            if r.s == 200 and r.j['exposures'] != full[:500]:
                FAIL.append('%s: first page differs from model' % tag)
            if full:
                mid = full[len(full) // 2]
                key = '%s/%s' % (mid['deployment_id'], mid['advisory_id'])
                r = exps(O, limit=500, after=key)
                note('exposures limit 500 deep page (after the middle)', r)
                if r.s == 200:
                    idx = len(full) // 2 + 1
                    if r.j['exposures'] != full[idx:idx + 500]:
                        FAIL.append('%s: deep page differs from model' % tag)
                last = full[-1]
                r = exps(O, limit=500, after='%s/%s' % (full[-501]['deployment_id'], full[-501]['advisory_id']))
                note('exposures last page', r)
                if r.s == 200 and (r.j['exposures'] != full[-500:] or r.j['has_more']):
                    FAIL.append('%s: last page differs from model' % tag)
            r = exps(O, limit=500, deployment_id='dep150')
            note('exposures one deployment', r)
            r = exps('tk' + letters(3), limit=500)
            note('exposures team token', r)
            r = depget('dep150')
            note('GET deployment (30 packages)', r)
            if r.s == 200 and r.j != {'deployment': m.dep_view('dep150')}:
                FAIL.append('%s: deployment record differs from model' % tag)
        read_checks('after load')

        # 50 in flight: heavy reads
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

        # plans of 1000 slots on consecutive days, carried out by scans
        running = {d['deployment_id']: dict(m.deps[d['deployment_id']]['pkgs']) for d in deps}
        for k, day in enumerate(range(4, 10)):
            r = plan(day, 1000)
            note('plan 1000 slots (day %d)' % day if k < 2 else 'plan 1000 slots (later days)', r)
            if r.s != 201:
                FAIL.append('plan day %d -> %r' % (day, r))
                continue
            ups = r.j['plan']['upgrades']
            ref = m.plan(day, 1000)
            if a.candidate:
                if k < 3:
                    for b_ in m.check_plan(day, 1000, ups):
                        FAIL.append('plan day %d: %s' % (day, b_))
                ref = ups
            if k < 3 and ups != ref:
                FAIL.append('plan day %d differs from the reference policy (model): got %d upgrades, expected %d; first diff %s' % (
                    day, len(ups), len(ref), next(((i, x, y) for i, (x, y) in enumerate(zip(ups, ref)) if x != y), None)))
            if len(ups) < 1000 and len(ups) != len(ref):
                FAIL.append('plan day %d: fewer than slots but not equal to reference count' % day)
            by = {}
            for u in ups:
                by.setdefault(u['deployment_id'], {})[u['package']] = u['version']
            for dep in sorted(by):
                pairs = dict(m.deps[dep]['pkgs'])
                pairs.update(by[dep])
                pr = sorted(pairs.items())
                rs = scan(dep, pr, day)
                note('scan carrying out a plan', rs)
                if rs.s != 200:
                    FAIL.append('apply scan %r' % rs)
                    break
                m.scan(dep, pr, day)
            read_checks('after plan day %d' % day)

        # export / import / reset timing, round trip equality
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
                r = plan(10, 1000)
                note('plan after import', r)
                ref = m.plan(10, 1000)
                if a.candidate and r.s == 201:
                    ref = r.j['plan']['upgrades']
                    for b_ in m.check_plan(10, 1000, ref):
                        FAIL.append('plan after import: %s' % b_)
                if r.s != 201 or r.j['plan']['upgrades'] != ref:
                    FAIL.append('plan after import differs from reference: %r' % r)
        complete = True
    except SystemExit:
        pass
    except Exception as e:  # noqa
        import traceback
        FAIL.append('heavy crashed: ' + traceback.format_exc()[-600:])
    for e in ERR:
        if e not in FAIL and len(FAIL) < 40:
            FAIL.append(e)
    # report
    for k, s in sorted(STATS.items()):
        if k.startswith('_'):
            continue
        slow = s.get('slow', 0)
        mean = s['tot'] / s['n'] if s.get('n') else 0
        line = '%-62s n=%-5d max=%.3fs mean=%.3fs%s' % (k, s['n'], s['max'], mean, ' SLOW>0.5s x%d' % slow if slow else '')
        WARN.append(line)
        limit = 5.0 if k.startswith(('reset', 'import')) else 0.5
        if s['max'] > limit:
            FAIL.append('%s: slowest %.3fs exceeds %.1fs bar' % (k, s['max'], limit))
    WARN.append('profile %s: %s open exposures, export %s bytes, total %.0fs' % (a.profile, STATS.get('_open_exposures'), STATS.get('_export_bytes'), time.time() - t_start))
    seen = []
    out_fail = []
    for f in FAIL:
        if f not in seen:
            seen.append(f)
            out_fail.append(lib.scrub(f)[:600])
    res = {'complete': complete, 'failures': out_fail[:30], 'warnings': WARN, 'profile': a.profile}
    with open(a.out, 'w') as f:
        json.dump(res, f, indent=1)
    print('HEAVY %s complete=%s failures=%d' % (a.profile, complete, len(out_fail)))
    for l in WARN:
        print('  ' + l)
    for f in out_fail[:30]:
        print('  FAIL ' + f)
    sys.exit(1 if out_fail or not complete else 0)


if __name__ == '__main__':
    main()

"""Stage-3 volume: 20 teams, 300 deployments, 100 packages (25 per ecosystem, four ecosystems), 3000 releases each requiring up to
10 packages of its ecosystem, 600 advisories of 10 ranges, 30 packages per deployment (requirement graphs with cycles), versions up to
64 characters, history over 14 days (scans, plans carried out, yanks, freezes, a criticality change).
profile 'adversarial': advisories sit on the 30 packages every deployment runs (about 180,000 open exposures), plans of 1000 slots.
profile 'typical': advisories spread over all 100 packages.
Reads of the past (as_of exposures, summary, deployments) are compared with the model at several days and timed.
Bar: every answer < 0.5 s; reset/import < 5 s.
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
sys.path.insert(0, os.path.join(HERE, '..', 'stage-3'))
import lib3  # noqa: E402
import lib  # noqa: E402
import vers  # noqa: E402
from lib import F, SC, O, ERR, call, reset, world, plan, scrub  # noqa: E402
from lib3 import Model3, rel3, req, adv2, scan2, yank, freeze, all_exposures3, exps3, summ3, dep3, inrange2, canon, cmp  # noqa: E402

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


def requires_for(pi, v, pkgs_by_eco, eco, name):
    """10 requirements on other packages of the ecosystem, ranges over version indexes."""
    others = [p for p in pkgs_by_eco[eco] if p != name]
    out = []
    for k in range(10):
        dep = others[(pi * 3 + v * 7 + k * 5) % len(others)]
        if any(r['package'] == dep for r in out):
            continue
        a = (v * 3 + k * 5 + pi) % 28
        b = a + 1 + (v + k) % 6
        lo = V(eco, a) if (v + k) % 3 else None
        hi = V(eco, min(b, 29)) if (v + k) % 4 else None
        if lo is not None and hi is not None and a >= min(b, 29):
            hi = None
        out.append(req(dep, lo, hi))
    return out


class FastModel(Model3):
    def __init__(self, w):
        super().__init__(w)
        self.memo = {}
        self.viacache = {}

    def exposure_view(self, team=None, eco=None):
        rows = Model3.exposure_view(self, team, eco)
        for r in rows:
            r['accepted_until'] = None   # the stage-3 part of the volume has no acceptances
        return rows

    def release(self, *a, **k):
        self.memo = {}
        Model3.release(self, *a, **k)

    def yank(self, *a):
        self.memo = {}
        Model3.yank(self, *a)

    def closing_versions(self, eco, pkg, cur_text, a):
        k = (eco, pkg, cur_text, a['id'])
        if k not in self.memo:
            self.memo[k] = Model3.closing_versions(self, eco, pkg, cur_text, a)
        return self.memo[k]

    def check_plan_light(self, day, slots, ups):
        """Rules 1-3 only (rule 4's exhaustive search is checked at small scale)."""
        bad = []
        if self.slots_used(ups) > slots:
            bad.append('plan takes %d slots, more than %d' % (self.slots_used(ups), slots))
        seen = set()
        for u in ups:
            dep, eco, pkg, ver = u['deployment_id'], u['ecosystem'], u['package'], u['version']
            if (dep, eco, pkg) in seen:
                bad.append('two upgrades for %s/%s' % (dep, pkg))
            seen.add((dep, eco, pkg))
            d = self.deps[dep]
            if day % 7 not in d['windows'] or self.frozen(dep, day):
                bad.append('%s not eligible on day %d' % (dep, day))
            cur = d['pkgs'].get((eco, pkg))
            if cur is None or not self.released(eco, pkg, ver) or (eco, pkg, canon(eco, ver)) in self.yanked or not cmp(eco, ver, cur) > 0:
                bad.append('upgrade %s %s %s not a released, unyanked, newer version' % (dep, pkg, ver))
        c = self.conflict(ups)
        if c:
            bad.append('rule 3 requirements: ' + c)
        return bad[:5]

    def apply_scans(self, ups, day):
        by = {}
        for u in ups:
            by.setdefault(u['deployment_id'], {})[(u['ecosystem'], u['package'])] = u['version']
        return by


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
    pkgs = [(ECO[i % 4], 'pkg%02d' % i) for i in range(100)]
    pkgs_by_eco = {e: [p for ee, p in pkgs if ee == e] for e in ECO}
    hot = pkgs[:30]

    def runs(i):
        return hot if adversarial else [pkgs[(i * 7 + j) % 100] for j in range(30)]

    m = FastModel(w)
    complete = False
    snaps = {}

    def capture(day):
        """What the service must answer for as_of=day, from the model now (end of `day`)."""
        full = m.exposure_view()
        mid = len(full) // 2
        snap = {'summary': m.summary(), 'n': len(full), 'first': full[:500], 'mid': full[mid:mid + 500] if full else [],
                'mid_after': ('%s/%s' % (full[mid - 1]['deployment_id'], full[mid - 1]['advisory_id'])) if mid > 0 else None,
                'heron': [e for e in full if e['ecosystem'] == 'heron'][:500], 'dep150': [e for e in full if e['deployment_id'] == 'dep150'][:500],
                'team3': [e for e in full if e['deployment_id'] in {d['deployment_id'] for d in deps if d['team_id'] == 'team03'}][:500],
                'deps': {d: m.dep_view(d) for d in ('dep150', 'dep007', 'dep299')}}
        snaps[day] = snap

    def read_past(day, tag):
        sn = snaps[day]
        r = summ3(O, as_of=day)
        note('as_of summary', r)
        if r.j != sn['summary']:
            FAIL.append('%s: summary as_of=%d %r expected %s' % (tag, day, r, json.dumps(sn['summary'])))
        r = exps3(O, as_of=day)
        note('as_of exposures default page', r)
        r = exps3(O, limit=500, as_of=day)
        note('as_of exposures limit 500 first page', r)
        if r.s != 200 or r.j['exposures'] != sn['first']:
            FAIL.append('%s: as_of=%d first page differs from the model (%s)' % (tag, day, str(r)[:80]))
        if sn['mid_after']:
            r = exps3(O, limit=500, after=sn['mid_after'], as_of=day)
            note('as_of exposures limit 500 deep page', r)
            if r.s != 200 or r.j['exposures'] != sn['mid']:
                FAIL.append('%s: as_of=%d deep page differs from the model' % (tag, day))
        r = exps3(O, limit=500, ecosystem='heron', as_of=day)
        note('as_of exposures ecosystem filter', r)
        if r.s != 200 or r.j['exposures'] != sn['heron']:
            FAIL.append('%s: as_of=%d ecosystem=heron differs' % (tag, day))
        r = exps3(O, limit=500, deployment_id='dep150', as_of=day)
        note('as_of exposures one deployment', r)
        if r.s != 200 or r.j['exposures'] != sn['dep150']:
            FAIL.append('%s: as_of=%d deployment dep150 differs' % (tag, day))
        r = exps3('tk' + letters(3), limit=500, as_of=day)
        note('as_of exposures team token', r)
        if r.s != 200 or r.j['exposures'] != sn['team3']:
            FAIL.append('%s: as_of=%d team page differs' % (tag, day))
        for dd, view in sn['deps'].items():
            r = dep3(dd, O, as_of=day)
            note('as_of GET deployment (30 packages)', r)
            if r.j != {'deployment': view}:
                FAIL.append('%s: as_of=%d deployment %s differs: %s' % (tag, day, dd, str(r)[:150]))

    try:
        r = call('POST', '/_test/reset', w)
        note('reset', r)
        if r.s != 204:
            FAIL.append('reset at max volume: %r' % r)
            raise SystemExit
        for eco, p in pkgs:
            pi = int(p[3:])
            for v in range(30):
                rq = requires_for(pi, v, pkgs_by_eco, eco, p)
                r = rel3(None if eco == 'plain' and v % 2 else eco, p, V(eco, v), 0, rq)
                note('release (10 requirements)', r)
                if r.s != 201:
                    FAIL.append('release %s %s %s -> %r' % (eco, p, V(eco, v)[:20], r))
                    raise SystemExit
                if v == 0 and r.j['release'].get('requires') != rq:
                    FAIL.append('release echo of requires differs at volume')
                m.release(eco, p, V(eco, v), 0, rq)
        advs = []
        NADV = int(os.environ.get('HEAVY4_NADV', '600'))
        for j in range(NADV):
            eco, pkg = hot[j % 30] if adversarial else pkgs[j % 100]
            advs.append(('ADV%03d' % j, eco, pkg, ranges_for(eco, j), (j * 37) % 101, (j * 91) % 1001))
        for aid, eco, pkg, rg, sev, lik in advs[:NADV - 5]:
            r = adv2(aid, eco, pkg, rg, sev=sev, lik=lik, day=1)
            note('advisory(no exposure)', r)
            if r.s != 201:
                FAIL.append('advisory %s -> %r' % (aid, r))
                raise SystemExit
            m.advisory(aid, eco, pkg, rg, sev, lik, 1)
        capture(1)
        for i, d in enumerate(deps):
            ents = sorted((e, p, V(e, i % 3)) for e, p in runs(i))
            r = scan2(d['deployment_id'], ents, 2)
            note('scan 30 packages (opens up to 600 exposures)', r)
            if r.s != 200:
                FAIL.append('scan %s -> %r' % (d['deployment_id'], r))
                raise SystemExit
            m.scan(d['deployment_id'], ents, 2)
        capture(2)
        for aid, eco, pkg, rg, sev, lik in advs[NADV - 5:]:
            r = adv2(aid, eco, pkg, rg, sev=sev, lik=lik, day=3)
            note('advisory publication (opens exposures on many deployments)', r)
            if r.s != 201:
                FAIL.append('advisory %s -> %r' % (aid, r))
                raise SystemExit
            m.advisory(aid, eco, pkg, rg, sev, lik, 3)
        for aid in ('ADV000', 'ADV%03d' % (NADV - 3)):
            r = lib.expl(aid, 3)
            note('exploited (many open exposures)', r)
            m.exploit(aid, 3)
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
        capture(3)
        STATS['_open_exposures'] = m.summary()['open_exposures']

        def read_checks(tag):
            for _ in range(3):
                r = summ3(O)
                note('summary', r)
            if r.j != m.summary():
                FAIL.append('%s: summary %r expected %s' % (tag, r, m.summary()))
            r = exps3(O)
            note('exposures default page', r)
            full = m.exposure_view()
            r = exps3(O, limit=500)
            note('exposures limit 500 first page', r)
            if r.s == 200 and r.j['exposures'] != full[:500]:
                FAIL.append('%s: first page differs from model' % tag)
            if full:
                mid = full[len(full) // 2]
                r = exps3(O, limit=500, after='%s/%s' % (mid['deployment_id'], mid['advisory_id']))
                note('exposures limit 500 deep page', r)
                idx = len(full) // 2 + 1
                if r.s == 200 and r.j['exposures'] != full[idx:idx + 500]:
                    FAIL.append('%s: deep page differs from model' % tag)
            for e_ in ECO:
                r = exps3(O, limit=500, ecosystem=e_)
                note('exposures ecosystem filter', r)
                ex = [x for x in full if x['ecosystem'] == e_]
                if r.s == 200 and r.j['exposures'] != ex[:500]:
                    FAIL.append('%s: ecosystem=%s first page differs' % (tag, e_))
            r = exps3(O, limit=500, deployment_id='dep150')
            note('exposures one deployment', r)
            r = exps3('tk' + letters(3), limit=500)
            note('exposures team token', r)
            r = dep3('dep150', O)
            note('GET deployment (30 packages)', r)
            if r.s == 200 and r.j != {'deployment': m.dep_view('dep150')}:
                FAIL.append('%s: deployment record differs from model' % tag)
            r = call('GET', '/dashboard')
            note('GET /dashboard', r)
            if r.s != 200:
                FAIL.append('GET /dashboard -> %r' % r)
        read_checks('after load')
        for d in (1, 2, 3):
            read_past(d, 'after load')
        lat = []

        def reader(i):
            if i % 3 == 0:
                r = exps3(O, limit=500, as_of=1 + i % 3)
            elif i % 3 == 1:
                r = exps3(O, limit=500)
            else:
                r = summ3(O, as_of=2)
            lat.append(r.t)
            if r.s != 200:
                FAIL.append('concurrent read %r' % r)
        th = [threading.Thread(target=reader, args=(i,)) for i in range(50)]
        for t in th:
            t.start()
        for t in th:
            t.join()
        STATS['50 concurrent heavy reads (present and as_of)'] = {'n': len(lat), 'max': max(lat) if lat else 0, 'tot': sum(lat)}
        if lat and max(lat) > 0.5:
            FAIL.append('50 concurrent heavy reads: slowest %.3fs (> 0.5 s bar)' % max(lat))
        for k, day in enumerate(range(8, 14)):
            r = plan(day, 1000)
            note('plan 1000 slots (requirements)', r)
            if r.s != 201:
                FAIL.append('plan day %d -> %r' % (day, r))
                continue
            ups = r.j['plan']['upgrades']
            for b_ in m.check_plan_light(day, 1000, ups):
                FAIL.append('plan day %d: %s' % (day, b_))
            by = m.apply_scans(ups, day)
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
            m.day = day
            if day in (9, 13):
                capture(day)
            read_checks('after plan day %d' % day)
        for d in sorted(k_ for k_ in snaps if not isinstance(k_, tuple)):
            read_past(d, 'after plans')
        # ================= stage 4 at volume: amendments, late scans, acceptances, flags with since, known reads =================
        sys.path.insert(0, HERE)
        from lib4 import amend as amend4, flag as flag4, accept as accept4, summ4, exps4, dep4
        TEAM = lambda i: 'tk' + letters(i % 20)
        base_day = 14
        # 4a: 120 amendments over days 14..19 (ranges with 10 pieces, severities), timed; posted at the start of their day so that the log is in day order
        def amendments_of(day):
            for k in range((day - base_day) * 20, (day - base_day) * 20 + 20):
                aid, eco, pkg, rg, sev, lik = advs[(k * 5) % NADV]
                if k % 2:
                    r = amend4(aid, day, ranges=ranges_for(eco, k + 1), severity=(sev + 31) % 101)
                else:
                    r = amend4(aid, day, severity=(sev + 17 * k) % 101)
                note('amendment (up to 10 ranges, ~300 exposures affected)', r)
                if r.s != 200:
                    FAIL.append('amendment %s day %d -> %r' % (aid, day, r))
                    raise SystemExit
        # 4b: every deployment is scanned on days 14..28 (30 packages, versions rotate), each scan opens/closes many exposures
        late_dates = {}
        for day in range(base_day, 29):
            if day < base_day + 6:
                amendments_of(day)
            for i in range(day % 5, 300, 5):
                d = deps[i]
                ents = sorted((e, p, V(e, (i + day) % 4)) for e, p in runs(i))
                r = scan2(d['deployment_id'], ents, day)
                note('scan 30 packages (opens/closes exposures, history grows)', r)
                if r.s != 200:
                    FAIL.append('scan %s day %d -> %r' % (d['deployment_id'], day, r))
                    raise SystemExit
                m.scan(d['deployment_id'], ents, day)
                late_dates.setdefault(d['deployment_id'], []).append(day)
            if day == 15:
                # 4c: 150 acceptances (25 deployments x 6 exposures), timed; team tokens for half
                for i in range(100, 125):
                    dep = deps[i]['deployment_id']
                    rows = exps4(O, deployment_id=dep, limit=50).j.get('exposures', [])
                    for e in rows[:6]:
                        r = accept4(dep, e['advisory_id'], 40 + i % 10, day, tok=O if i % 2 else TEAM(i))
                        note('acceptance', r)
                        if r.s != 201:
                            FAIL.append('acceptance %s %s -> %r' % (dep, e['advisory_id'], r))
            if day == 16:
                for k in range(20):
                    aid = advs[(k * 11 + 1) % NADV][0]
                    r = flag4(aid, day, since=base_day - 1 if k % 2 else None)
                    note('exploited with since', r)
                    if r.s not in (200, 409):
                        FAIL.append('flag %s -> %r' % (aid, r))
            if day in (16, 20, 24, 28):
                snaps[('s4', day)] = {'summary': summ4(O, as_of=day).j, 'first': exps4(O, limit=500, as_of=day).j['exposures'],
                                      'dep150': exps4(O, deployment_id='dep150', limit=500, as_of=day).j['exposures'], 'dep110': exps4(O, deployment_id='dep110', limit=500, as_of=day).j['exposures'],
                                      'dep150view': dep4('dep150', O, as_of=day).j}
        # 4d: the highest day becomes 29 (a release), then late scans: 75 deployments, dated 15..latest scan day - 1 (<= 14 lower), 30 packages each
        r = rel3('wren', 'padpkg', '1.0.0', 29, [])
        note('release', r)
        m.release('wren', 'padpkg', '1.0.0', 29, [])
        for k, i in enumerate(range(0, 300, 4)):
            d = deps[i]
            latest = max(late_dates[d['deployment_id']])
            when = 15 + (k % max(1, latest - 15))
            ents = sorted((e, p, V(e, (i * 3 + k) % 5)) for e, p in runs(i))
            r = scan2(d['deployment_id'], ents, when)
            note('late scan (30 packages, up to 14 days lower; rebuilds that deployment)', r)
            if r.s != 200:
                FAIL.append('late scan %s day %d -> %r' % (d['deployment_id'], when, r))
                raise SystemExit
        STATS['_open_exposures'] = summ4(O).j['open_exposures']
        # 4e: reads: known against the snapshots taken at the end of those days (nothing later is known)
        for day in (16, 20, 24, 28):
            sn = snaps[('s4', day)]
            r = summ4(O, as_of=day, known=day)
            note('known summary', r)
            if r.j != sn['summary']:
                FAIL.append('summary as_of=%d known=%d %r differs from the one read on that day %s' % (day, day, r, json.dumps(sn['summary'])))
            r = exps4(O, limit=500, as_of=day, known=day)
            note('known exposures first page', r)
            if r.s != 200 or r.j['exposures'] != sn['first']:
                FAIL.append('as_of=%d known=%d first page differs from the page read on that day' % (day, day))
            for dep in ('dep150', 'dep110'):
                r = exps4(O, deployment_id=dep, limit=500, as_of=day, known=day)
                note('known exposures one deployment', r)
                key = 'dep150' if dep == 'dep150' else 'dep110'
                if r.s != 200 or r.j['exposures'] != sn[key]:
                    FAIL.append('as_of=%d known=%d %s differs from the read on that day' % (day, day, dep))
            r = exps4(O, limit=500, as_of=day, known=29)
            note('as_of with known = highest day (first page)', r)
            r = exps4(O, limit=500, as_of=day)
            note('as_of exposures (after late scans)', r)
            if r.s != 200 or r.j['exposures'] == []:
                FAIL.append('as_of=%d exposures after the late scans: %r' % (day, r))
            a2 = exps4(O, limit=500, as_of=day, known=29)
            if a2.s == 200 and r.s == 200 and a2.j != r.j:
                FAIL.append('as_of=%d known=29 (highest day) differs from as_of=%d without known' % (day, day))
            r = summ4(O, as_of=day, known=29)
            note('known summary (highest day)', r)
            r = dep4('dep150', O, as_of=day)
            note('as_of GET deployment (after late scans)', r)
        # first page deep pages with known
        full = exps4(O, limit=500, as_of=24, known=24)
        if full.j and full.j['exposures']:
            mid = full.j['exposures'][-1]
            r = exps4(O, limit=500, as_of=24, known=24, after='%s/%s' % (mid['deployment_id'], mid['advisory_id']))
            note('known exposures deep page', r)
        lat = []

        def reader4(i):
            if i % 5 == 0:
                r = exps4(O, limit=500, as_of=20, known=24)
            elif i % 5 == 1:
                r = exps4(O, limit=500)
            elif i % 5 == 2:
                r = summ4(O, as_of=16, known=28)
            elif i % 5 == 3:
                r = exps4(O, limit=500, as_of=24)
            else:
                r = dep4('dep150', O, as_of=20)
            lat.append(r.t)
            if r.s != 200:
                FAIL.append('concurrent stage-4 read %r' % r)
        th = [threading.Thread(target=reader4, args=(i,)) for i in range(50)]
        for t in th:
            t.start()
        for t in th:
            t.join()
        STATS['50 concurrent heavy stage-4 reads (known, as_of, present)'] = {'n': len(lat), 'max': max(lat) if lat else 0, 'tot': sum(lat)}
        if lat and max(lat) > 0.5:
            FAIL.append('50 concurrent heavy stage-4 reads: slowest %.3fs (> 0.5 s bar)' % max(lat))
        # 4f: plans with acceptances and a long log (1000 slots), carried out by scans on the plan's day
        for day in range(30, 33):
            r = plan(day, 1000)
            note('plan 1000 slots (amendments, acceptances, late scans in the log)', r)
            if r.s != 201:
                FAIL.append('plan day %d -> %r' % (day, r))
                continue
            ups = r.j['plan']['upgrades']
            for b_ in m.check_plan_light(day, 1000, ups):
                FAIL.append('plan day %d: %s' % (day, b_))
            by = m.apply_scans(ups, day)
            for dep in sorted(by):
                cur = dict(m.deps[dep]['pkgs'])
                cur.update(by[dep])
                ents = sorted((e, p, v) for (e, p), v in cur.items())
                rs = scan2(dep, ents, day)
                note('scan carrying out a plan (stage 4)', rs)
                if rs.s != 200:
                    FAIL.append('apply scan %r' % rs)
                    break
                m.scan(dep, ents, day)
            m.day = day
        r = summ4(O)
        note('summary (end of stage-4 phase)', r)
        STATS['_stage4_last_day'] = 32
        ex = call('GET', '/_test/export')
        note('export', ex)
        STATS['_export_bytes'] = len(ex.text)
        if ex.s != 200:
            FAIL.append('export %r' % ex)
        else:
            before = (summ3(O).j, exps3(O, limit=500).j)
            r = call('POST', '/_test/reset', w)
            note('reset (max volume)', r)
            r = call('POST', '/_test/import', raw=ex.text)
            note('import (max volume)', r)
            if r.s != 204:
                FAIL.append('import %r' % r)
            else:
                after = (summ3(O).j, exps3(O, limit=500).j)
                if before != after:
                    FAIL.append('state after import differs from state at export')
                for d in sorted(k_ for k_ in snaps if not isinstance(k_, tuple) and k_ < base_day - 1):   # flags with since = 13 change what day 13 and later show
                    read_past(d, 'after import')
                for day in (16, 20, 24, 28):
                    sn = snaps[('s4', day)]
                    r = exps4(O, limit=500, as_of=day, known=day)
                    note('known exposures first page (after import)', r)
                    if r.s != 200 or r.j['exposures'] != sn['first']:
                        FAIL.append('after import: as_of=%d known=%d first page differs from the page read on that day' % (day, day))
                    r = summ4(O, as_of=day, known=day)
                    if r.j != sn['summary']:
                        FAIL.append('after import: summary as_of=%d known=%d differs' % (day, day))
                r = plan(33, 1000)
                note('plan after import', r)
                if r.s == 201:
                    for b_ in m.check_plan_light(33, 1000, r.j['plan']['upgrades']):
                        FAIL.append('plan after import: %s' % b_)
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
    print('HEAVY4 %s complete=%s failures=%d' % (a.profile, complete, len(seen)))
    for l in WARN:
        print('  ' + l)
    for f in seen[:30]:
        print('  FAIL ' + f)
    sys.exit(1 if seen or not complete else 0)


if __name__ == '__main__':
    main()

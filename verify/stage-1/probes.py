"""Verifier probe list for stage 1: one probe per ledger row (1-59, 38a).

Usage: python -I probes.py --base http://HOST:PORT [--rows 1,2,38a] [--seeds N]
       [--phase pre|post|killpre|killpost|wait --out DIR] [--folder PATH]
Every probe starts from POST /_test/reset. Credentials are short letter-only placeholders.
"""
import argparse
import json
import os
import random
import re
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib  # noqa: E402
from lib import (F, SC, O, T1, T2, ERR, WARN, Stop, call, rel, adv, expl, scan, chg, plan, toks, exps,  # noqa: E402
                 depget, advget, summary, all_exposures, reset, world, ok, need, warn, scrub, Model, run_random,
                 compare_state, pk, AUTO, mk, vt)

PROBES = []


def probe(row, title):
    def deco(fn):
        PROBES.append((row, title, fn))
        return fn
    return deco


def par(thunks):
    res = [None] * len(thunks)

    def run(i, f):
        try:
            res[i] = f()
        except Exception as e:  # noqa
            res[i] = e
    th = [threading.Thread(target=run, args=(i, f)) for i, f in enumerate(thunks)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    return res


def is_err(r, status, code):
    return r.s == status and r.code() == code and isinstance(r.j, dict) and set(r.j) == {'error'} \
        and isinstance(r.j['error'].get('message'), str)


def want(r, status, code=None, what=''):
    good = r.s == status and (code is None or r.code() == code)
    return ok(good, '%s expected %s%s got %r' % (what, status, ' ' + code if code else '', r))


def libz(vers=('1.0.0', '1.1.0', '1.2.0', '1.3.0'), pkg='libz', day=0):
    for v in vers:
        r = rel(pkg, v, day)
        need(r.s == 201, 'setup release %s %s: %r' % (pkg, v, r))


def expo_map(tok=O):
    return {(e['deployment_id'], e['advisory_id']): e for e in all_exposures(tok)}


# ======================= A. invariants =======================

@probe('1', 'a scan alone changes what runs; latest scan wins')
def p1():
    reset()
    libz(('1.0.0', '1.2.0', '1.3.0'))
    need(adv('A1', 'libz', [{'introduced': '1.0.0', 'fixed': '1.2.0'}], day=2).s == 201, 'adv')
    r = scan('d1', [('libz', '1.0.0')], 4)
    want(r, 200, what='scan')
    base = {'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [0, 3],
            'packages': [{'package': 'libz', 'version': '1.0.0'}], 'last_scan_day': 4}
    ok(depget('d1').j == {'deployment': base}, 'GET after scan %r' % depget('d1'))
    r = plan(7, 5)
    want(r, 201, what='plan')
    ok(depget('d1').j == {'deployment': base}, 'plan altered what runs: %r' % depget('d1'))
    chg('d1', 8, criticality=5)
    b2 = dict(base, criticality=5)
    ok(depget('d1').j == {'deployment': b2}, 'change altered packages: %r' % depget('d1'))
    rel('libz', '1.4.0', 9)
    adv('A2', 'libz', [{'introduced': None, 'fixed': None}], day=10)
    ok(depget('d1').j == {'deployment': b2}, 'release/advisory altered packages: %r' % depget('d1'))
    want(scan('d1', [('libz', '1.2.0')], 11), 200, what='scan2')
    b3 = dict(b2, packages=[{'package': 'libz', 'version': '1.2.0'}], last_scan_day=11)
    ok(depget('d1').j == {'deployment': b3}, 'second scan not latest: %r' % depget('d1'))
    want(scan('d1', [('libz', '9.9.9')], 12), 409, 'unknown_release', 'unknown release scan')
    if not lib.STRIP_S4:   # stage 4 accepts a scan up to 14 days below the highest day
        want(scan('d1', [('libz', '1.0.0')], 5), 409, 'stale_time', 'stale scan')
    ok(depget('d1').j == {'deployment': b3}, 'refused scans changed state: %r' % depget('d1'))
    ok(depget('d1', T1).j == {'deployment': b3}, 'team view differs')
    want(scan('d1', [], 13), 200, what='empty scan')
    ok(depget('d1').j['deployment']['packages'] == [], 'empty scan should leave nothing')


@probe('2', 'exposed exactly while the package runs at a version inside a range')
def p2():
    reset()
    libz(('0.9.0', '1.0.0', '1.1.9', '1.2.0', '1.5.0', '2.0.0'))
    for dep, v in (('d1', '1.1.9'), ('d2', '1.2.0'), ('d3', '0.9.0'), ('d4', '1.0.0')):
        want(scan(dep, [('libz', v)], 1), 200, what='scan ' + dep)
    rg = [{'introduced': '1.0.0', 'fixed': '1.2.0'}, {'introduced': '1.5.0', 'fixed': '1.6.0'}]
    want(adv('A1', 'libz', rg, day=2), 201, what='adv')
    adv('N1', 'nobodyruns', [{'introduced': None, 'fixed': None}], day=2)
    m = expo_map()
    ok(set(m) == {('d1', 'A1'), ('d4', 'A1')}, 'after publication exposures %s' % sorted(m))
    for k in m:
        ok(m[k]['opened_day'] == 2, 'publication opens on its day: %r' % m[k])
    want(scan('d3', [('libz', '1.5.0')], 3), 200)
    want(scan('d2', [('libz', '2.0.0')], 3), 200)
    m = expo_map()
    ok(set(m) == {('d1', 'A1'), ('d4', 'A1'), ('d3', 'A1')}, 'second range / fixed exclusive: %s' % sorted(m))
    ok(m.get(('d3', 'A1'), {}).get('opened_day') == 3, 'scan opens on its day: %r' % m.get(('d3', 'A1')))
    want(scan('d1', [('libz', '1.2.0')], 4), 200)
    ok(('d1', 'A1') not in expo_map(), 'version == fixed must close')


@probe('3', 'plan only eligible deployments/packages/versions, within slots, one per pair')
def p3():
    reset()
    libz(('1.0.0', '1.1.0', '1.2.0'))
    libz(('1.0.0', '1.5.0'), pkg='other')
    adv('A1', 'libz', [{'introduced': '1.0.0', 'fixed': '1.2.0'}], sev=60, day=1)
    adv('A2', 'libz', [{'introduced': '1.0.0', 'fixed': '1.1.0'}], sev=80, day=1)
    adv('A3', 'other', [{'introduced': '1.0.0', 'fixed': '2.0.0'}], sev=95, day=1)  # nothing newer outside
    adv('A4', 'unrun', [{'introduced': None, 'fixed': None}], sev=95, day=1)
    for dep in ('d1', 'd2', 'd3'):
        scan(dep, [('libz', '1.0.0'), ('other', '1.0.0')], 2)
    r = plan(3, 10)  # 3 mod 7 = 3: d1 [0,3] and d3 only
    want(r, 201, what='plan')
    ups = (r.j or {}).get('plan', {}).get('upgrades', [])
    pairs = [(u['deployment_id'], u['package']) for u in ups]
    ok(len(pairs) == len(set(pairs)), 'duplicate pair %s' % pairs)
    ok(sorted(set(p[0] for p in pairs)) == ['d1', 'd3'], 'deployments outside window or missing: %s' % pairs)
    ok(all(p[1] == 'libz' for p in pairs), 'unrun/unclosable package upgraded: %s' % pairs)
    r = plan(4, 1)  # d2 [1,4], d3 -> only one slot
    ok(len(r.j['plan']['upgrades']) == 1, 'slots 1 exceeded: %r' % r)
    bad = []
    for seed in (101, 102, 103, 104, 105, 106):
        p, _, _, _ = run_random(seed, checks=('inv',), steps=22)
        bad.extend(p)
    ok(not bad, 'random worlds, rules 3: %s' % bad[:4])


@probe('4', 'a plan is full or no further upgrade would close an exposure')
def p4():
    deps = [{'deployment_id': 'e%d' % i, 'team_id': 't1', 'criticality': 1 + i % 5, 'windows': list(range(7))}
            for i in range(6)]
    reset(world(deployments=deps))
    libz(('1.0.0', '1.1.0', '1.2.0'))
    libz(('1.0.0', '1.1.0'), pkg='zlib')
    adv('A1', 'libz', [{'introduced': '1.0.0', 'fixed': '1.2.0'}], day=1)
    adv('B1', 'zlib', [{'introduced': None, 'fixed': '1.1.0'}], day=1)
    for i in range(6):
        scan('e%d' % i, [('libz', '1.0.0'), ('zlib', '1.0.0')], 2)
    r = plan(3, 1000)
    want(r, 201, what='plan')
    ok(len(r.j['plan']['upgrades']) == 12, 'expected 12 upgrades (every closable pair) got %d' % len(r.j['plan']['upgrades']))
    r = plan(4, 5)
    ok(len(r.j['plan']['upgrades']) == 5, 'slots 5, plenty closable: got %d' % len(r.j['plan']['upgrades']))
    r = plan(5, 0)
    ok(r.s == 201 and r.j['plan']['upgrades'] == [], 'slots 0 -> empty: %r' % r)
    bad = []
    for seed in (111, 112, 113, 114, 115, 116):
        p, _, _, _ = run_random(seed, checks=('inv',), steps=22)
        bad.extend(p)
    ok(not bad, 'random worlds, rule 4: %s' % bad[:4])


@probe('5', 'fix-by is set at opening and never changes')
def p5():
    reset()
    libz(('1.0.0', '1.1.0', '1.2.0'))
    adv('A1', 'libz', [{'introduced': '1.0.0', 'fixed': '1.2.0'}], sev=50, day=2)
    scan('d1', [('libz', '1.0.0')], 3)
    e = expo_map()[('d1', 'A1')]
    ok(e['opened_day'] == 3 and e['fix_by'] == 93, 'opening: %r' % e)
    chg('d1', 5, criticality=5, windows=[2])
    expl('A1', 6)
    scan('d1', [('libz', '1.1.0')], 7)
    e = expo_map()[('d1', 'A1')]
    ok(e['opened_day'] == 3 and e['fix_by'] == 93 and e['version'] == '1.1.0' and e['exploited'],
       'fix_by moved after change/exploit/rescan: %r' % e)
    scan('d1', [], 8)
    scan('d1', [('libz', '1.0.0')], 20)
    e = expo_map()[('d1', 'A1')]
    ok(e['opened_day'] == 20 and e['fix_by'] == 110, 'reopened exposure is new: %r' % e)


@probe('6', 'days are integers: booleans/floats/strings refused; arithmetic exact')
def p6():
    reset()
    libz(('1.0.0',))
    for raw in ('{"package":"p","version":"1.0.0","day":3.0}', '{"package":"p","version":"1.0.0","day":1e1}',
                '{"package":"p","version":"1.0.0","day":true}', '{"package":"p","version":"1.0.0","day":"3"}',
                '{"package":"p","version":"1.0.0","day":3.5}', '{"package":"p","version":"1.0.0","day":-0.0}'):
        r = call('POST', '/releases', raw=raw, token=F)
        want(r, 422, 'validation_failed', 'day %s' % raw[-12:])
    want(call('POST', '/plans', raw='{"day":1,"slots":5.0}', token=O), 422, 'validation_failed', 'slots 5.0')
    want(call('POST', '/plans', raw='{"day":1,"slots":true}', token=O), 422, 'validation_failed', 'slots true')
    want(call('POST', '/advisories', raw='{"advisory_id":"Q","package":"p","ranges":[{"introduced":null,"fixed":null}],"severity":50.0,"likelihood":1,"day":1}', token=F),
         422, 'validation_failed', 'severity 50.0')
    want(call('POST', '/advisories', raw='{"advisory_id":"Q","package":"p","ranges":[{"introduced":null,"fixed":null}],"severity":true,"likelihood":1,"day":1}', token=F),
         422, 'validation_failed', 'severity true')
    want(call('POST', '/_test/reset', body=world(deployments=[{'deployment_id': 'x', 'team_id': 't1', 'criticality': 3.0, 'windows': [0]}])),
         422, 'validation_failed', 'criticality 3.0')
    want(call('POST', '/_test/reset', raw=json.dumps(world(deployments=[])).replace('"deployments": []', '"deployments": [{"deployment_id":"x","team_id":"t1","criticality":3,"windows":[0.0]}]')),
         422, 'validation_failed', 'windows [0.0]')
    big = 9007199254740993  # 2**53+1: floats cannot hold it
    r = rel('p', '1.0.0', big)
    if r.s == 201:
        ok(r.j == {'release': {'package': 'p', 'version': '1.0.0', 'day': big}}, 'big day echoed inexactly: %r' % r)
        adv('A1', 'p', [{'introduced': None, 'fixed': None}], sev=75, day=big)
        scan('d1', [('p', '1.0.0')], big)
        e = expo_map().get(('d1', 'A1'))
        ok(e is not None and e['fix_by'] == big + 30 and e['opened_day'] == big, 'big-day exactness: %r' % e)
        s = summary().j
        ok(s == {'day': big, 'open_exposures': 1, 'overdue': 0, 'exploited_open': 0, 'risk': 3 * 75}, 'big-day summary %r' % s)
    else:
        warn('row 6: day %d (> 2**53) refused with %r; spec gives no upper bound on day' % (big, r))


@probe('7', 'no endpoint creates teams or deployments')
def p7():
    reset()
    for path, body in (('/teams', {'team_id': 'tz', 'token': 'zzzz', 'day': 0}),
                       ('/deployments', {'deployment_id': 'dz', 'team_id': 't1', 'criticality': 1, 'windows': [0], 'day': 0})):
        r = call('POST', path, body, token=O)
        ok(r.s in (404, 405) and isinstance(r.j, dict) and 'error' in r.j, 'POST %s should not exist: %r' % (path, r))
    want(depget('dz'), 404, 'not_found', 'GET unknown dep')
    want(scan('dz', [], 1), 404, 'not_found', 'scan unknown dep')
    want(toks({'team_id': 'tz', 'token': 'zzzzaaa', 'day': 1}), 404, 'not_found', 'token for unknown team')


@probe('8', 'concurrent requests are linearizable; retries safe')
def p8():
    reset()
    N = 50
    rs = par([lambda: rel('race', '1.0.0', 1) for _ in range(N)])
    st = sorted(r.s for r in rs if not isinstance(r, Exception))
    ok(st.count(201) == 1 and st.count(409) == N - 1, 'same release x%d: statuses %s' % (N, st))
    rs = par([lambda i=i: rel('rp', '1.%d.0' % i, 2) for i in range(N)])
    ok(all(not isinstance(r, Exception) and r.s == 201 for r in rs), 'distinct releases not all 201')
    # same key and body concurrently: one effect, identical responses
    body = {'package': 'sk', 'version': '1.0.0', 'day': 3}
    rs = par([lambda: call('POST', '/releases', body, token=F, key='samekeyaa%d' % RUNID) for _ in range(N)])
    ok(all(not isinstance(r, Exception) and r.s == 201 and r.j == rs[0].j for r in rs), 'same-key concurrent: %s' % sorted(set(r.s for r in rs if not isinstance(r, Exception))))
    r = call('POST', '/releases', body, token=F, key='samekeyaa%d' % RUNID)
    ok(r.s == 201, 'replay after concurrent returns %r' % r)
    ok(rel('sk', '1.0.0', 3).s == 409, 'release must exist exactly once')
    # one plan per day under concurrency
    adv('A1', 'rp', [{'introduced': '1.0.0', 'fixed': '1.5.0'}], day=3)
    scan('d3', [('rp', '1.0.0')], 3)
    rs = par([lambda: plan(4, 5) for _ in range(30)])
    st = sorted(r.s for r in rs if not isinstance(r, Exception))
    ok(st.count(201) == 1 and st.count(409) == 29, 'concurrent plans same day: %s' % st)
    # concurrent days: summary day equals the maximum accepted day
    days = list(range(10, 60))
    random.Random(5).shuffle(days)
    rs = par([lambda d=d: rel('dd', '1.%d.0' % d, d) for d in days])
    accepted = [d for d, r in zip(days, rs) if not isinstance(r, Exception) and r.s == 201]
    stale = [d for d, r in zip(days, rs) if not isinstance(r, Exception) and r.s == 409]
    ok(len(accepted) + len(stale) == len(days) and all(r.code() == 'stale_time' for r in rs if r.s == 409), 'concurrent days statuses')
    fin = summary().j
    need(isinstance(fin, dict) and 'day' in fin, 'summary after concurrent days: %r' % summary())
    ok(fin and fin['day'] == max(accepted), 'summary day %r vs max accepted %s' % (fin, max(accepted)))
    ok(all(d < fin['day'] for d in stale), 'a stale refusal at a day not below the final highest day')


# ======================= B. delivery =======================

@probe('9', 'Dockerfile and RUN.md present; build+start documented; no credentials')
def p9():
    folder = ARGS.folder
    if not folder:
        ERR.append('NOT RUN: --folder not given')
        return
    import static
    for msg in static.check(folder):
        ERR.append(msg)


@probe('10', 'GET /health 200 without credentials once ready')
def p10():
    r = call('GET', '/health')
    ok(r.s == 200, 'health %r' % r)
    r = call('GET', '/health', token='unknownaa')
    ok(r.s == 200, 'health with unknown token must still be 200: %r' % r)
    t0 = time.time()
    reset()
    ok(call('GET', '/health').s == 200, 'health after reset')


@probe('11', '50 requests in flight succeed within the time bar')
def p11():
    reset()
    libz(('1.0.0', '1.1.0', '1.2.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.2.0'}], day=1)
    for dep in ('d1', 'd2', 'd3', 'd4'):
        scan(dep, [('libz', '1.0.0')], 2)
    fns = []
    for i in range(50):
        k = i % 5
        if k == 0:
            fns.append(lambda: summary())
        elif k == 1:
            fns.append(lambda: exps(O, limit=100))
        elif k == 2:
            fns.append(lambda: depget('d3'))
        elif k == 3:
            fns.append(lambda i=i: rel('cc%d' % i, '1.0.0', 3))
        else:
            fns.append(lambda i=i: scan('d%d' % (1 + i % 4), [('libz', '1.1.0')], 3))
    rs = par(fns)
    bad = [r for r in rs if isinstance(r, Exception) or r.s not in (200, 201)]
    ok(not bad, '%d of 50 concurrent requests failed: %r' % (len(bad), bad[:2]))
    ok(max(r.t for r in rs if not isinstance(r, Exception)) <= 0.5, 'slowest of 50 concurrent: %.3fs' % max(r.t for r in rs if not isinstance(r, Exception)))


@probe('12', 'row 12 is the volume run (heavy.py); here only the small-bar check')
def p12():
    # the full-volume measurement is heavy.py; this probe verifies it was run by reading its result file
    out = ARGS.heavy_result
    if not out:
        ERR.append('NOT RUN: heavy.py result file not given (--heavy-result)')
        return
    with open(out) as f:
        res = json.load(f)
    for line in res.get('failures', []):
        ERR.append(line)
    for line in res.get('warnings', []):
        warn(line)
    if not res.get('complete'):
        ERR.append('heavy run did not complete')


# ======================= C. days and versions =======================

DAY_REQS = [
    ('releases', '/releases', F, lambda d: {'package': 'pa', 'version': '1.0.0', 'day': d}),
    ('advisories', '/advisories', F, lambda d: {'advisory_id': 'AX', 'package': 'pa', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 1, 'likelihood': 1, 'day': d}),
    ('exploited', '/advisories/A1/exploited', F, lambda d: {'day': d}),
    ('scans', '/deployments/d1/scans', SC, lambda d: {'packages': [], 'day': d}),
    ('changes', '/deployments/d1/changes', O, lambda d: {'criticality': 2, 'day': d}),
    ('tokens', '/tokens', O, lambda d: {'team_id': 't1', 'token': 'newtokenaa', 'day': d}),
    ('plans', '/plans', O, lambda d: {'slots': 1, 'day': d}),
]
MISSING = object()


def mkbody(fn, d):
    b = fn(0 if d is MISSING else d)
    if d is MISSING:
        b.pop('day')
    return b


@probe('14', 'every state-changing request carries an integer day >= 0')
def p14():
    reset()
    adv('A1', 'pb', [{'introduced': None, 'fixed': None}], day=0)
    for name, path, tk, fn in DAY_REQS:
        for bad in (MISSING, -1, 'a', '3', 3.5, True, None, [], {}):
            r = call('POST', path, mkbody(fn, bad), token=tk)
            ok(r.s == 422 and r.code() == 'validation_failed', '%s day=%r expected 422 got %r' % (name, 'missing' if bad is MISSING else bad, r))
    ok(summary().j == {'day': 0, 'open_exposures': 0, 'overdue': 0, 'exploited_open': 0, 'risk': 0}, 'bad days changed state: %r' % summary())
    ok(advget('A1').j['advisory']['exploited_day'] is None, 'exploited via bad day')
    want(plan(0, 0), 201, what='day 0 valid')
    want(rel('pa', '1.0.0', 5), 201, what='day 5')
    ok(summary().j['day'] == 5, 'day comes from request, summary %r' % summary())
    ok(depget('d1').j['deployment']['criticality'] == 3, 'change with bad day applied')


@probe('15', 'stale day is 409 stale_time and changes nothing; equal day accepted')
def p15():
    reset()
    adv('A1', 'pb', [{'introduced': None, 'fixed': None}], day=10)
    want(rel('pa', '1.0.0', 10), 201, what='equal day')
    for name, path, tk, fn in DAY_REQS:
        if name == 'scans' and lib.STRIP_S4:
            continue   # stage 4: late scans are accepted within 14 days
        r = call('POST', path, fn(9), token=tk)
        ok(is_err(r, 409, 'stale_time'), '%s at day 9 expected stale_time got %r' % (name, r))
    ok(rel('pa', '1.0.0', 9).code() == 'stale_time', 'stale beats already_released')
    ok(adv('A1', 'pb', [{'introduced': None, 'fixed': None}], day=9).code() == 'stale_time', 'stale beats already_exists')
    ok(plan(9, 1).code() == 'stale_time', 'stale plan')
    want(scan('d1', [('pa', '1.0.0')], 10), 200, what='scan equal day')
    want(call('POST', '/tokens', {'team_id': 't1', 'token': 'freshtoknaa', 'day': 10}, token=O), 200, what='tokens equal day')
    ok(summary().j['day'] == 10, 'stale refusals changed highest day: %r' % summary())
    want(rel('pa', '1.1.0', 10), 201, what='release after refusals still accepted')


@probe('16', 'highest accepted day rises only with 200/201; reset sets 0')
def p16():
    reset()
    libz(('1.0.0',), day=10)
    want(rel('libz', '1.0.0', 50), 409, 'already_released', 'dup at 50')
    want(scan('d1', [('libz', '7.0.0')], 51), 409, 'unknown_release', 'unknown release at 51')
    want(call('POST', '/releases', raw='{"package":"x","version":"bad","day":52}', token=F), 422)
    want(scan('nodep', [], 53), 404)
    want(rel('q', '1.0.0', 54, tok=SC), 403)
    want(rel('q', '1.0.0', 55, tok='unknownzz'), 401)
    want(expl('NOADV', 56), 404)
    ok(summary().j['day'] == 10, 'refusals raised the day: %r' % summary())
    want(rel('libz', '1.1.0', 11), 201, what='day 11 must still be acceptable')
    want(rel('libz', '1.2.0', 60), 201)
    ok(summary().j['day'] == 60, 'day after 201: %r' % summary())
    want(plan(70, 1), 201, what='plan')
    ok(summary().j['day'] == 70, 'plan 201 raises day')
    want(call('POST', '/deployments/d1/changes', {'day': 80, 'criticality': 4}, token=O), 200)
    ok(summary().j['day'] == 80, 'change 200 raises day')
    reset()
    ok(summary().j['day'] == 0, 'reset must set day 0')
    want(rel('libz', '1.0.0', 0), 201, what='day 0 after reset')


@probe('17', 'day d is in windows when d mod 7 is listed')
def p17():
    deps = [{'deployment_id': 'w0', 'team_id': 't1', 'criticality': 1, 'windows': [0]},
            {'deployment_id': 'w6', 'team_id': 't1', 'criticality': 1, 'windows': [6]},
            {'deployment_id': 'w3', 'team_id': 't1', 'criticality': 1, 'windows': [3]}]
    reset(world(deployments=deps))
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], day=1)
    for d in ('w0', 'w6', 'w3'):
        scan(d, [('libz', '1.0.0')], 2)
    exp = [(6, ['w6']), (7, ['w0']), (13, ['w6']), (14, ['w0']), (15, []), (24, ['w3']), (7 * 1000003 + 6, ['w6'])]
    for day, who in exp:
        r = plan(day, 10)
        got = sorted(u['deployment_id'] for u in r.j['plan']['upgrades']) if r.s == 201 else r
        ok(got == who, 'plan day %d (mod 7 = %d) got %s expected %s' % (day, day % 7, got, who))


@probe('18', 'version grammar and numeric comparison')
def p18():
    reset()
    bad = ['1.2', '1.2.3.4', '01.2.3', '1.02.3', '1.2.03', 'v1.2.3', '1.2.3-beta', '1.2.3+b', ' 1.2.3', '1.2.3 ',
           '1.2.3\n', '1.2.a', '-1.2.3', '1.-2.3', '1..3', '', '1.2.1234567890', '1234567890.0.0', '1.1234567890.0',
           '\u0661.\u0662.\u0663', '\uff11.\uff12.\uff13', '1.2.3\u0000', '1,2,3', '1.2.3.', '.1.2', 'abc', 'x', '1_0.0.0']
    for v in bad:
        r = rel('vv', v, 0)
        ok(r.s == 422 and r.code() == 'validation_failed', 'release version %r expected 422 got %r' % (v, r))
    for v in (1, 1.5, None, ['1.2.3'], {'a': 1}, True):
        r = call('POST', '/releases', {'package': 'vv', 'version': v, 'day': 0}, token=F)
        ok(r.s == 422, 'non-string version %r expected 422 got %r' % (v, r))
    good = ['0.0.0', '999999999.999999999.999999999', '10.0.0', '1.9.0', '1.10.0', '0.0.9']
    for v in good:
        r = rel('vv', v, 0)
        ok(r.s == 201, 'valid version %s refused: %r' % (v, r))
    # versions in scans, ranges
    r = scan('d1', [('vv', '1.2')], 1)
    ok(r.s == 422, 'scan bad version %r' % r)
    r = adv('AV', 'vv', [{'introduced': '1.2', 'fixed': None}], day=1)
    ok(r.s == 422, 'range bad version %r' % r)
    r = adv('AV', 'vv', [{'introduced': None, 'fixed': '01.2.3'}], day=1)
    ok(r.s == 422, 'range bad version (leading zero) %r' % r)
    # numeric comparison: 1.10.0 is newer than 1.9.0
    adv('NUM', 'vv', [{'introduced': '1.0.0', 'fixed': '1.10.0'}], day=1)
    scan('d1', [('vv', '1.9.0')], 2)
    scan('d2', [('vv', '1.10.0')], 2)
    m = expo_map()
    ok(set(m) == {('d1', 'NUM')}, '1.9.0 inside [1.0.0,1.10.0), 1.10.0 outside: %s' % sorted(m))
    scan('d3', [('vv', '999999999.999999999.999999999')], 2)
    scan('d4', [('vv', '0.0.9')], 2)
    adv('NUM2', 'vv', [{'introduced': '0.0.0', 'fixed': '999999999.999999999.999999999'}], day=3)
    m = expo_map()
    ok(('d4', 'NUM2') in m and ('d3', 'NUM2') not in m and ('d2', 'NUM2') in m, 'big components compare numerically: %s' % sorted(m))
    r = plan(7, 5)  # day 7: windows containing 0: d1 [0,3], d3 all
    ups = {(u['deployment_id'], u['version']) for u in r.j['plan']['upgrades']}
    if ARGS.candidate:
        d1 = [v for d, v in ups if d == 'd1']
        ok(d1 and all(vt(v) >= (1, 10, 0) for v in d1), 'candidate: d1 must go to a release numerically newer than 1.9.0 and outside the range: %s' % sorted(ups))
    else:
        ok(('d1', '1.10.0') in ups, '1.10.0 is the oldest released version outside, newer than 1.9.0: %s' % sorted(ups))


@probe('19', 'range semantics and validation')
def p19():
    reset()
    libz(('1.0.0', '1.5.0', '2.0.0'))
    for rg, name in (([{'introduced': '1.5.0', 'fixed': '1.5.0'}], 'introduced == fixed'),
                     ([{'introduced': '1.9.0', 'fixed': '1.10.0'}, {'introduced': '1.10.0', 'fixed': '1.9.0'}], 'introduced newer (numeric)'),
                     ([{'introduced': '1.0.0'}], 'missing fixed'), ([{'fixed': '1.0.0'}], 'missing introduced'),
                     ([{'introduced': None, 'fixed': None, 'extra': 1}], 'extra key'), ([], 'no ranges'),
                     ([{'introduced': None, 'fixed': None}] * 11, '11 ranges'), ('x', 'ranges not list'),
                     ([5], 'range not object'), ([[]], 'range list'), (None, 'ranges null'),
                     ([{'introduced': 1, 'fixed': None}], 'introduced number')):
        r = adv('RX%d' % len(name), 'libz', rg, day=1)
        ok(r.s == 422 and r.code() == 'validation_failed', '%s expected 422 got %r' % (name, r))
    want(adv('R10', 'libz', [{'introduced': None, 'fixed': '1.0.0'}] * 10, day=1), 201, what='10 ranges')
    want(adv('RA', 'libz', [{'introduced': None, 'fixed': '1.5.0'}], day=1), 201)
    want(adv('RB', 'libz', [{'introduced': '1.0.0', 'fixed': None}], day=1), 201)
    want(adv('RC', 'libz', [{'introduced': None, 'fixed': None}], day=1), 201)
    scan('d1', [('libz', '1.5.0')], 2)
    scan('d2', [('libz', '1.0.0')], 2)
    scan('d3', [('libz', '2.0.0')], 2)
    m = expo_map()
    got = sorted(k for k in m if k[0] in ('d1', 'd2', 'd3') and k[1] in ('RA', 'RB', 'RC'))
    exp = sorted([('d1', 'RB'), ('d1', 'RC'), ('d2', 'RA'), ('d2', 'RB'), ('d2', 'RC'), ('d3', 'RB'), ('d3', 'RC')])
    ok(got == exp, 'null bounds semantics: got %s expected %s' % (got, exp))
    r = advget('RA').j
    ok(r['advisory']['ranges'] == [{'introduced': None, 'fixed': '1.5.0'}], 'ranges echo: %r' % r)


@probe('20', 'name/id patterns; string ordering code point by code point')
def p20():
    reset()
    badp = ['Libz', '-libz', 'libz_x', 'a' * 65, '', 'libz\n', 'li bz', 'libz/', '\u00e9a', 'A', ' a']
    for p in badp:
        r = rel(p, '1.0.0', 0)
        ok(r.s == 422 and r.code() == 'validation_failed', 'package %r expected 422 got %r' % (p, r))
    for p in ['a', '0lib', 'a' * 64, 'a-b-c', '9', 'a--']:
        r = rel(p, '1.0.0', 0)
        ok(r.s == 201, 'package %r should be valid: %r' % (p, r))
    badi = ['A 1', 'A/1', 'A\n', 'a' * 65, '', 'a#b', 'a\u00e9', 'a b', 'A\t', '\u2603']
    for i in badi:
        r = adv(i, 'a', [{'introduced': None, 'fixed': None}], day=0)
        ok(r.s in (422, 404) and r.code() in ('validation_failed', 'not_found'), 'advisory id %r expected 422 got %r' % (i, r))
        ok(r.s == 422, 'advisory id %r in body expected 422 got %r' % (i, r))
    for i in ['A', 'a' * 64, 'x_y.z:w-1', '0', '.', ':', '-', '_']:
        r = adv(i, 'a', [{'introduced': None, 'fixed': None}], day=0)
        ok(r.s == 201, 'advisory id %r should be valid: %r' % (i, r))
    # ordering
    ids = ['d-a', 'd.a', 'd1', 'd10', 'd2', 'd:a', 'dA', 'd_a', 'da']
    deps = [{'deployment_id': i, 'team_id': 't1', 'criticality': 1, 'windows': [0]} for i in ids]
    reset(world(deployments=deps))
    libz(('1.0.0', '1.1.0'))
    for i in ids:
        scan(i, [('libz', '1.0.0')], 1)
    aids = ['A-1', 'A.1', 'A1', 'A10', 'A2', 'A:1', 'AA', 'A_1', 'Aa']
    for a in aids:
        adv(a, 'libz', [{'introduced': None, 'fixed': '1.1.0'}], day=2)
    got = [(e['deployment_id'], e['advisory_id']) for e in all_exposures(O, limit=7)]
    exp = [(d, a) for d in sorted(ids) for a in sorted(aids)]
    ok(got == exp, 'exposure order not code-point order: first diffs %s vs %s' % (got[:3], exp[:3]))
    # package order inside a deployment
    reset()
    for p in ('b', 'ab', 'a0', 'a-b', 'Z' .lower(), '0z'):
        rel(p, '1.0.0', 0)
    scan('d1', [(p, '1.0.0') for p in ('b', 'ab', 'a0', 'a-b', 'z', '0z')], 1)
    got = [x['package'] for x in depget('d1').j['deployment']['packages']]
    ok(got == sorted(got) and got == ['0z', 'a-b', 'a0', 'ab', 'b', 'z'], 'package order %s' % got)
    # path ids with 64 chars
    reset(world(deployments=[{'deployment_id': 'x' * 64, 'team_id': 't1', 'criticality': 1, 'windows': [0]}]))
    ok(depget('x' * 64).s == 200, '64-char deployment id')


# ======================= D. runtime contract =======================

@probe('21', 'error envelope; malformed bodies are 422 validation_failed')
def p21():
    reset()
    cases = [('POST', '/releases', F, b'{bad'), ('POST', '/releases', F, b''), ('POST', '/releases', F, b'[]'),
             ('POST', '/releases', F, b'null'), ('POST', '/releases', F, b'123'), ('POST', '/releases', F, b'"str"'),
             ('POST', '/plans', O, b'{'), ('POST', '/plans', O, b'{"day":1}'), ('POST', '/plans', O, b'{"slots":1}'),
             ('POST', '/deployments/d1/scans', SC, b'{"day":1}'), ('POST', '/deployments/d1/scans', SC, b'{"day":1,"packages":null}'),
             ('POST', '/deployments/d1/changes', O, b'{"day":1}'), ('POST', '/tokens', O, b'{}'),
             ('POST', '/advisories/A/exploited', F, b'[]')]
    adv('A', 'pz', [{'introduced': None, 'fixed': None}], day=0)
    for m, p, tk, raw in cases:
        r = call(m, p, raw=raw, token=tk)
        ok(is_err(r, 422, 'validation_failed'), '%s %s body %r expected 422 envelope got %r' % (m, p, raw[:20], r))
        ok('application/json' in r.h.get('content-type', ''), 'error content-type %r' % r.h.get('content-type'))
    r = rel('p', '1.0.0', 0)
    ok('application/json' in r.h.get('content-type', ''), 'success content-type')
    r = call('POST', '/_test/reset', raw=b'{bad')
    ok(is_err(r, 422, 'validation_failed'), 'reset with invalid JSON %r' % r)
    r = call('DELETE', '/releases', token=F)
    ok(r.s in (404, 405) and isinstance(r.j, dict) and 'error' in r.j, 'unsupported method answers with envelope: %r' % r)
    r = call('GET', '/releases', token=F)
    ok(r.s in (404, 405) and isinstance(r.j, dict) and 'error' in r.j, 'GET /releases: %r' % r)
    r = call('PUT', '/plans', token=O)
    ok(r.s in (404, 405) and isinstance(r.j, dict) and 'error' in r.j, 'PUT /plans: %r' % r)


def unnamed_cases():
    d = {'introduced': None, 'fixed': None}
    return [
        ('releases', '/releases', F, {'package': 'p', 'version': '1.0.0', 'day': 1, 'zz': 1}),
        ('advisories', '/advisories', F, {'advisory_id': 'Z', 'package': 'p', 'ranges': [d], 'severity': 1, 'likelihood': 1, 'day': 1, 'zz': 1}),
        ('advisory range', '/advisories', F, {'advisory_id': 'Z', 'package': 'p', 'ranges': [dict(d, zz=1)], 'severity': 1, 'likelihood': 1, 'day': 1}),
        ('exploited', '/advisories/A/exploited', F, {'day': 1, 'zz': 1}),
        ('scans', '/deployments/d1/scans', SC, {'day': 1, 'packages': [], 'zz': 1}),
        ('scan entry', '/deployments/d1/scans', SC, {'day': 1, 'packages': [{'package': 'p', 'version': '1.0.0', 'zz': 1}]}),
        ('changes', '/deployments/d1/changes', O, {'day': 1, 'criticality': 2, 'zz': 1}),
        ('plans', '/plans', O, {'day': 1, 'slots': 1, 'zz': 1}),
        ('tokens', '/tokens', O, {'day': 1, 'team_id': 't1', 'token': 'newtokenaa', 'zz': 1}),
    ]


@probe('22', 'a field that is not named for the object is 422, nested and top level')
def p22():
    reset()
    rel('p', '1.0.0', 0)
    adv('A', 'p', [{'introduced': None, 'fixed': None}], day=0)
    for name, path, tk, body in unnamed_cases():
        r = call('POST', path, body, token=tk)
        ok(is_err(r, 422, 'validation_failed'), '%s with extra field expected 422 got %r' % (name, r))
    w = world()
    for label, bad in (('top', dict(w, extra=1)),
                       ('team', dict(w, teams=[dict(w['teams'][0], extra=1)] + w['teams'][1:])),
                       ('deployment', dict(w, deployments=[dict(w['deployments'][0], extra=1)] + w['deployments'][1:]))):
        r = call('POST', '/_test/reset', bad)
        ok(is_err(r, 422, 'validation_failed'), 'reset %s extra field expected 422 got %r' % (label, r))
    ok(summary().j is not None and advget('A').s == 200, 'invalid resets changed state')


@probe('23', 'unknown path ids and routes are 404 not_found')
def p23():
    reset()
    adv('A', 'p', [{'introduced': None, 'fixed': None}], day=0)
    for name, r in (('GET dep', depget('nope')), ('scan', scan('nope', [], 1)), ('change', chg('nope', 1, criticality=2)),
                    ('GET adv', advget('nope')), ('exploited', expl('nope', 1)),
                    ('dep bad chars', depget('a%20b')), ('dep 65 chars', depget('x' * 65)), ('dep slash', depget('a%2Fb')),
                    ('adv bad chars', advget('a%20b')), ('adv 65', advget('x' * 65)),
                    ('route', call('GET', '/nope', token=O)), ('route2', call('POST', '/nope', {'day': 1}, token=O)),
                    ('exposures dep', exps(O, deployment_id='nope')), ('team dep', depget('nope', T1))):
        ok(is_err(r, 404, 'not_found'), '%s expected 404 not_found got %r' % (name, r))


@probe('24', 'check order: token, caller, path, body, key, stale, state')
def p24():
    reset()
    libz(('1.0.0',), day=10)
    adv('A1', 'libz', [{'introduced': None, 'fixed': None}], day=10)
    badbody = {'day': 1, 'packages': 'x'}
    ok(is_err(call('POST', '/deployments/nope/scans', badbody), 401, 'unauthenticated'), '1: no token beats all')
    ok(is_err(call('POST', '/deployments/nope/scans', badbody, token='unknownzz'), 401, 'unauthenticated'), '1b: unknown token')
    ok(is_err(call('POST', '/deployments/nope/scans', badbody, token=F), 403, 'forbidden'), '2: role beats unknown path/body')
    ok(is_err(call('POST', '/plans', {'day': 1}, token=T1), 403, 'forbidden'), '2b: team on /plans beats body')
    ok(is_err(call('POST', '/deployments/nope/scans', badbody, token=SC), 404, 'not_found'), '3: path beats body')
    ok(is_err(call('POST', '/deployments/d1/scans', badbody, token=SC), 422, 'validation_failed'), '4: body beats stale')
    ok(is_err(call('POST', '/deployments/d1/scans', {'day': 1, 'packages': []}, token=SC, key=None), 422, 'validation_failed'), '4b: missing key is a body-step 422, beats stale')
    ok(is_err(rel('libz', '1.0.0', 1), 409, 'stale_time'), '6: stale beats state (already_released)')
    ok(is_err(rel('libz', '1.0.0', 10), 409, 'already_released'), '7: state')
    # key step (5) before stale (6)
    key = 'orderkeyaa%d' % RUNID
    want(call('POST', '/releases', {'package': 'o1', 'version': '1.0.0', 'day': 10}, token=F, key=key), 201)
    r = call('POST', '/releases', {'package': 'o2', 'version': '1.0.0', 'day': 5}, token=F, key=key)
    ok(is_err(r, 409, 'idempotency_key_reuse'), '5: key reuse (different body) beats stale_time: %r' % r)
    r = call('POST', '/releases', {'package': 'o1', 'version': '1.0.0', 'day': 10}, token=F, key=key)
    ok(r.s == 201, 'replay after refusals still the first response: %r' % r)
    # team on own/foreign deployment
    ok(is_err(depget('d3', T1), 404, 'not_found'), 'team foreign deployment 404')
    ok(is_err(call('GET', '/summary', token=T1), 403, 'forbidden'), 'team on summary 403')
    ok(is_err(call('GET', '/deployments/nope', token=F), 403, 'forbidden'), 'feed GET unknown dep: role first')
    ok(is_err(call('GET', '/deployments/nope', token=T1), 404, 'not_found'), 'team GET unknown dep 404')


RESET_BAD = None


def reset_cases():
    w = world()
    base = lambda **k: dict(w, **k)  # noqa
    d0 = w['deployments'][0]
    cases = []
    for k in ('teams', 'deployments', 'feed_token', 'scanner_token', 'ops_token'):
        c = dict(w)
        del c[k]
        cases.append(('missing ' + k, c))
    cases += [
        ('dup team id', base(teams=[{'team_id': 't1', 'token': T1}, {'team_id': 't1', 'token': T2}])),
        ('dup deployment id', base(deployments=[d0, dict(d0)])),
        ('team token == feed', base(teams=[{'team_id': 't1', 'token': F}, {'team_id': 't2', 'token': T2}])),
        ('feed == scanner', base(scanner_token=F)),
        ('ops == scanner', base(ops_token=SC)),
        ('team tokens equal', base(teams=[{'team_id': 't1', 'token': T1}, {'team_id': 't2', 'token': T1}])),
        ('empty token', base(feed_token='')),
        ('empty team id', base(teams=[{'team_id': '', 'token': T1}], deployments=[])),
        ('token not string', base(feed_token=5)),
        ('team token not string', base(teams=[{'team_id': 't1', 'token': None}], deployments=[])),
        ('team id bad chars', base(teams=[{'team_id': 't 1', 'token': T1}], deployments=[])),
        ('deployment id 65', base(deployments=[dict(d0, deployment_id='d' * 65)])),
        ('crit 0', base(deployments=[dict(d0, criticality=0)])),
        ('crit 6', base(deployments=[dict(d0, criticality=6)])),
        ('crit str', base(deployments=[dict(d0, criticality='3')])),
        ('crit bool', base(deployments=[dict(d0, criticality=True)])),
        ('windows empty', base(deployments=[dict(d0, windows=[])])),
        ('windows dup', base(deployments=[dict(d0, windows=[1, 1])])),
        ('windows 7', base(deployments=[dict(d0, windows=[7])])),
        ('windows -1', base(deployments=[dict(d0, windows=[-1])])),
        ('windows str', base(deployments=[dict(d0, windows=['1'])])),
        ('windows not list', base(deployments=[dict(d0, windows=1)])),
        ('windows bool', base(deployments=[dict(d0, windows=[True])])),
        ('unknown team', base(deployments=[dict(d0, team_id='tx')])),
        ('teams not list', base(teams={})),
        ('deployments not list', base(deployments={})),
        ('team missing token', base(teams=[{'team_id': 't1'}], deployments=[])),
        ('deployment missing windows', base(deployments=[{k: v for k, v in d0.items() if k != 'windows'}])),
    ]
    return cases


@probe('25', 'reset: validation, replaces all state, 204')
def p25():
    reset()
    libz(('1.0.0',), day=5)
    adv('A1', 'libz', [{'introduced': None, 'fixed': None}], day=5)
    scan('d1', [('libz', '1.0.0')], 5)
    plan(6, 1)
    toks({'role': 'feed', 'token': 'replfeedaa', 'day': 7})
    snap = (summary().j, expo_map())
    for name, body in reset_cases():
        r = call('POST', '/_test/reset', body)
        ok(is_err(r, 422, 'validation_failed'), 'reset %s expected 422 got %r' % (name, r))
    ok((summary().j, expo_map()) == snap, 'invalid reset changed state')
    ok(call('POST', '/releases', {'package': 'libz', 'version': '1.0.0', 'day': 9}, token='replfeedaa').s == 409, 'invalid reset changed tokens/releases')
    # valid resets
    r = call('POST', '/_test/reset', world(teams=[], deployments=[]))
    ok(r.s == 204 and r.text == '', 'empty lists valid -> 204 and empty body: %r' % r)
    r = call('POST', '/_test/reset', world(deployments=[{'deployment_id': 'dd', 'team_id': 't1', 'criticality': 3, 'windows': [3, 0, 6]}]),
             headers={'Authorization': 'Bearer notatoken'})
    ok(r.s == 204, 'reset needs no auth: %r' % r)
    ok(depget('dd').j == {'deployment': {'deployment_id': 'dd', 'team_id': 't1', 'criticality': 3, 'windows': [3, 0, 6],
                                         'packages': [], 'last_scan_day': None}}, 'windows order kept / empty deployment: %r' % depget('dd'))
    ok(summary().j == {'day': 0, 'open_exposures': 0, 'overdue': 0, 'exploited_open': 0, 'risk': 0}, 'reset summary %r' % summary())
    ok(is_err(depget('d1'), 404, 'not_found'), 'old deployments gone')
    ok(call('GET', '/summary', token='replfeedaa').s == 401, 'token history reset (gave token must be unknown)')
    ok(call('GET', '/summary', token='opstokaaa').s == 200, 'ops token after reset')
    ok(advget('A1').s == 404, 'old advisory gone')
    want(plan(0, 1), 201, what='plan after reset (no already_planned)')
    want(toks({'role': 'feed', 'token': 'replfeedaa', 'day': 0}), 200, what='token history after reset is only reset tokens')
    want(rel('libz', '1.0.0', 0, tok='replfeedaa'), 201, what='old release gone after reset')
    reset(world(ops_token='opstokaaa'))
    k = 'resetkeyaa%d' % RUNID
    want(call('POST', '/releases', {'package': 'rk', 'version': '1.0.0', 'day': 1}, token=F, key=k), 201)
    reset()
    want(call('POST', '/releases', {'package': 'rk', 'version': '1.0.0', 'day': 2}, token=F, key=k), 201, what='idempotency keys cleared by reset')


# ======================= E. callers =======================

@probe('26', 'missing/unknown/malformed token is 401; health and _test open')
def p26():
    reset()
    libz(('1.0.0',))
    adv('A1', 'libz', [{'introduced': None, 'fixed': None}], day=0)
    eps = [('POST', '/releases', {'package': 'x', 'version': '1.0.0', 'day': 1}), ('POST', '/advisories', {'advisory_id': 'Q', 'package': 'x', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 1, 'likelihood': 1, 'day': 1}),
           ('POST', '/advisories/A1/exploited', {'day': 1}), ('POST', '/deployments/d1/scans', {'day': 1, 'packages': []}),
           ('POST', '/deployments/d1/changes', {'day': 1, 'criticality': 2}), ('POST', '/tokens', {'day': 1, 'team_id': 't1', 'token': 'qqqqq'}),
           ('POST', '/plans', {'day': 1, 'slots': 1}), ('GET', '/deployments/d1', None), ('GET', '/exposures', None),
           ('GET', '/advisories/A1', None), ('GET', '/summary', None)]
    variants = [None, 'Bearer', 'Bearer ', 'Basic abcdef', 'Token feedtokaa', 'Bearer unknownzz', 'Bearer feedtokaa extra',
                'feedtokaa']
    for m, p, b in eps:
        for hv in variants:
            hd = {'Authorization': hv} if hv is not None else {}
            r = call(m, p, b, headers=hd)
            ok(is_err(r, 401, 'unauthenticated'), '%s %s Authorization=%r expected 401 got %r' % (m, p, scrub(hv), r))
    ok(call('GET', '/health').s == 200, 'health open')
    ok(call('GET', '/_test/export').s == 200, '_test/export open')


@probe('27', 'role/permission matrix: 403 forbidden')
def p27():
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], day=0)
    scan('d1', [('libz', '1.0.0')], 0)
    callers = {'feed': F, 'scanner': SC, 'team': T1, 'ops': O}
    eps = {
        'POST /releases': ('POST', '/releases', lambda d: {'package': 'm1', 'version': '1.0.0', 'day': d}, {'feed'}),
        'POST /advisories': ('POST', '/advisories', lambda d: {'advisory_id': 'M%d' % d, 'package': 'm1', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 1, 'likelihood': 1, 'day': d}, {'feed'}),
        'POST exploited': ('POST', '/advisories/A1/exploited', lambda d: {'day': d}, {'feed'}),
        'POST scans': ('POST', '/deployments/d1/scans', lambda d: {'day': d, 'packages': []}, {'scanner'}),
        'GET deployment': ('GET', '/deployments/d1', None, {'team', 'ops'}),
        'GET exposures': ('GET', '/exposures', None, {'team', 'ops'}),
        'POST plans': ('POST', '/plans', lambda d: {'day': d, 'slots': 1}, {'ops'}),
        'POST changes': ('POST', '/deployments/d1/changes', lambda d: {'day': d, 'criticality': 2}, {'ops'}),
        'POST tokens': ('POST', '/tokens', lambda d: {'day': d, 'team_id': 't2', 'token': 'm' + 'abcdefghijklmnopqrstuvwxyz'[d % 26] + 'zzzzz'}, {'ops'}),
        'GET advisory': ('GET', '/advisories/A1', None, {'ops'}),
        'GET summary': ('GET', '/summary', None, {'ops'}),
    }
    before = (summary().j, expo_map())
    for name, (m, p, bf, allowed) in eps.items():
        for who, tk in callers.items():
            if who in allowed:
                continue
            body = bf(1) if bf else None
            if body and m == 'POST' and who in ('team', 'scanner', 'feed'):
                r = call(m, p, body, token=tk)
                ok(is_err(r, 403, 'forbidden'), '%s as %s expected 403 got %r' % (name, who, r))
            else:
                r = call(m, p, body, token=tk)
                ok(is_err(r, 403, 'forbidden'), '%s as %s expected 403 got %r' % (name, who, r))
    ok((summary().j, expo_map()) == before, 'forbidden calls changed state')
    d = 1
    for name, (m, p, bf, allowed) in eps.items():
        d += 1
        for who in sorted(allowed):
            body = bf(d) if bf else None
            r = call(m, p, body, token=callers[who])
            ok(r.s in (200, 201, 409), '%s as %s should be allowed, got %r' % (name, who, r))
            ok(r.s != 409 or name == 'POST exploited', '%s as %s unexpected 409 %r' % (name, who, r))
            if name == 'POST tokens':
                callers  # token for t2 changes; nothing else needed


@probe('28', 'another team\'s deployment is 404 not 403')
def p28():
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], day=0)
    scan('d1', [('libz', '1.0.0')], 1)
    scan('d3', [('libz', '1.0.0')], 1)
    ok(is_err(depget('d3', T1), 404, 'not_found'), 'team1 on d3 expected 404: %r' % depget('d3', T1))
    ok(is_err(depget('d1', T2), 404, 'not_found'), 'team2 on d1 expected 404')
    ok(depget('d1', T1).s == 200 and depget('d3', T2).s == 200, 'own deployment readable')
    ok(depget('d1', O).s == 200 and depget('d3', O).s == 200, 'ops reads every deployment')
    ok(is_err(exps(T1, deployment_id='d3'), 404, 'not_found'), 'exposures?deployment_id of another team expected 404: %r' % exps(T1, deployment_id='d3'))
    ok(exps(T1, deployment_id='d1').s == 200, 'own deployment_id filter')
    ok([e['deployment_id'] for e in all_exposures(T1)] == ['d1'], 'team sees only own exposures')


def valid_token_body(**k):
    b = {'day': 0, 'token': 'newtokenaa'}
    b.update(k)
    return b


@probe('29', 'POST /tokens: roles, validation, token_taken, replacement')
def p29():
    reset()
    r = toks({'team_id': 't1', 'token': 'newteamaa', 'day': 12})
    ok(r.s == 200 and r.j == {'token': {'team_id': 't1', 'day': 12}}, 'team token answer: %r' % r)
    ok('newteamaa' not in r.text, 'answer repeats the token')
    ok(is_err(call('GET', '/deployments/d1', token=T1), 401, 'unauthenticated'), 'old team token must be unknown')
    ok(call('GET', '/deployments/d1', token='newteamaa').s == 200, 'new team token acts as the team')
    ok(call('GET', '/deployments/d3', token='newteamaa').s == 404, 'new token is still team t1')
    r = toks({'role': 'feed', 'token': 'newfeedaa', 'day': 12})
    ok(r.s == 200 and r.j == {'token': {'role': 'feed', 'day': 12}}, 'feed token answer: %r' % r)
    ok(rel('p', '1.0.0', 13, tok=F).s == 401, 'old feed token unknown')
    ok(rel('p', '1.0.0', 13, tok='newfeedaa').s == 201, 'new feed token acts as feed')
    r = toks({'role': 'scanner', 'token': 'newscanaa', 'day': 13})
    ok(r.s == 200 and r.j == {'token': {'role': 'scanner', 'day': 13}}, 'scanner answer %r' % r)
    ok(scan('d1', [], 14, tok=SC).s == 401 and scan('d1', [], 14, tok='newscanaa').s == 200, 'scanner replaced')
    ok(toks({'role': 'team', 'team_id': 't2', 'token': 'newteamtwo', 'day': 14}).s == 200, 'role team + team_id')
    # invalid bodies
    inv = [({'role': 'feed', 'team_id': 't1', 'token': 'xxyyzz', 'day': 15}, 'role feed with team_id'),
           ({'token': 'xxyyzz', 'day': 15}, 'neither role nor team_id'),
           ({'role': 'team', 'token': 'xxyyzz', 'day': 15}, 'role team without team_id'),
           ({'role': 'ops', 'token': 'xxyyzz', 'day': 15}, 'role ops'), ({'role': 'bogus', 'token': 'xxyyzz', 'day': 15}, 'role bogus'),
           ({'role': 'feed', 'day': 15}, 'no token'), ({'role': 'feed', 'token': '', 'day': 15}, 'empty token'),
           ({'role': 'feed', 'token': 'x' * 257, 'day': 15}, '257 chars'), ({'role': 'feed', 'token': 'ab cd', 'day': 15}, 'whitespace'),
           ({'role': 'feed', 'token': 'ab\tcd', 'day': 15}, 'tab'), ({'role': 'feed', 'token': 'caf\u00e9', 'day': 15}, 'non-ascii'),
           ({'role': 'feed', 'token': 5, 'day': 15}, 'token not string'), ({'team_id': 5, 'token': 'xxyyzz', 'day': 15}, 'team_id number'),
           ({'role': 'feed', 'feed': True, 'token': 'xxyyzz', 'day': 15}, 'role + feed'),
           ({'role': 'feed', 'token': 'xxyyzz', 'day': 15, 'extra': 1}, 'extra field')]
    for b, name in inv:
        r = toks(b, tok='newopsaaaa' if False else O)
        ok(is_err(r, 422, 'validation_failed'), '%s expected 422 got %r' % (name, r))
    ok(is_err(toks({'team_id': 'tzz', 'token': 'xxyyzz', 'day': 15}), 404, 'not_found'), 'unknown team 404')
    ok(is_err(toks({'team_id': 'tzz', 'token': 'opstokaaa', 'day': 15}), 404, 'not_found'), 'unknown team beats token_taken')
    # token_taken
    for tk, name in (('opstokaaa', 'ops token (caller own current)'), ('teamtwoaa', 'other team reset token'),
                     ('teamoneaa', 'replaced (held) team token'), ('feedtokaa', 'replaced feed token'),
                     ('newteamaa', 'current team token'), ('newfeedaa', 'current feed token'), ('scantokaa', 'replaced scanner token')):
        for b in ({'team_id': 't1', 'token': tk, 'day': 15}, {'role': 'feed', 'token': tk, 'day': 15}):
            r = toks(b)
            ok(is_err(r, 409, 'token_taken'), '%s as %s expected token_taken got %r' % (name, list(b)[0], r))
    r = toks({'role': 'feed', 'token': 'x' * 256, 'day': 15})
    ok(r.s == 200, '256-char token should be valid: %r' % r)
    ok(rel('p2', '1.0.0', 16, tok='x' * 256).s == 201, 'the 256-char token works')
    ok(is_err(call('POST', '/tokens', {'team_id': 't1', 'token': 'zzzzzz', 'day': 16}, token='newteamaa'), 403, 'forbidden'), 'team on /tokens: %r' % call('POST', '/tokens', {'team_id': 't1', 'token': 'zzzzzy', 'day': 16}, token='newteamaa'))
    # replay does not re-run
    k = 'tokkeyaa%d' % RUNID
    b = {'role': 'scanner', 'token': 'scanreplaya', 'day': 17}
    r1 = call('POST', '/tokens', b, token=O, key=k)
    r2 = call('POST', '/tokens', b, token=O, key=k)
    ok(r1.s == 200 and r2.s == 200 and r1.j == r2.j, 'token replay: %r then %r' % (r1, r2))
    ok(scan('d1', [], 18, tok='scanreplaya').s == 200, 'replayed token still current')


# ======================= F. releases =======================

@probe('30', 'POST /releases answer and feed-only')
def p30():
    reset()
    r = rel('libz', '1.2.0', 0)
    ok(r.s == 201 and r.j == {'release': {'package': 'libz', 'version': '1.2.0', 'day': 0}}, 'release answer %r' % r)
    r = rel('libz', '1.3.0', 4)
    ok(r.s == 201 and r.j == {'release': {'package': 'libz', 'version': '1.3.0', 'day': 4}}, 'release day echo %r' % r)
    for who in (SC, T1, O):
        ok(is_err(rel('x', '1.0.0', 5, tok=who), 403, 'forbidden'), 'non-feed release not 403')
    for bad in ({'version': '1.0.0', 'day': 5}, {'package': 'x', 'day': 5}, {'package': 'x', 'version': '1.0.0'},
                {'package': 5, 'version': '1.0.0', 'day': 5}):
        ok(call('POST', '/releases', bad, token=F).s == 422, 'bad release body %r' % bad)


@probe('31', 'a package exists once released; duplicate release is 409 already_released after stale_time')
def p31():
    reset()
    want(rel('libz', '1.0.0', 3), 201)
    r = rel('libz', '1.0.0', 3)
    ok(is_err(r, 409, 'already_released'), 'duplicate %r' % r)
    ok(is_err(rel('libz', '1.0.0', 4), 409, 'already_released'), 'duplicate later day')
    ok(is_err(rel('libz', '1.0.0', 2), 409, 'stale_time'), 'stale before already_released')
    want(rel('libz', '1.0.1', 4), 201, what='other version')
    want(rel('zlib', '1.0.0', 4), 201, what='other package same version')
    ok(scan('d1', [('libz', '1.0.0')], 5).s == 200, 'released version scans')
    ok(is_err(scan('d1', [('libz', '1.0.2')], 5), 409, 'unknown_release'), 'package exists but version not released')
    ok(is_err(scan('d1', [('nope', '1.0.0')], 5), 409, 'unknown_release'), 'unknown package')


# ======================= G. advisories =======================

@probe('32', 'POST /advisories answer, bounds, echo')
def p32():
    reset()
    rg = [{'introduced': '1.0.0', 'fixed': '1.2.0'}, {'introduced': None, 'fixed': '0.5.0'}]
    r = adv('A1', 'libz', rg, sev=75, lik=120, day=3)
    ok(r.s == 201 and r.j == {'advisory': {'advisory_id': 'A1', 'package': 'libz', 'ranges': rg, 'severity': 75, 'likelihood': 120,
                                          'published_day': 3, 'exploited_day': None}}, 'advisory answer %r' % r)
    ok(advget('A1').j == r.j, 'GET equals created')
    for sev in (0, 100):
        ok(adv('S%d' % sev, 'libz', rg, sev=sev, day=3).s == 201, 'severity %d valid' % sev)
    for lik in (0, 1000):
        ok(adv('L%d' % lik, 'libz', rg, lik=lik, day=3).s == 201, 'likelihood %d valid' % lik)
    for name, kw in (('sev -1', dict(sev=-1)), ('sev 101', dict(sev=101)), ('sev 50.5', dict(sev=50.5)), ('sev str', dict(sev='5')),
                     ('lik -1', dict(lik=-1)), ('lik 1001', dict(lik=1001)), ('lik 1.5', dict(lik=1.5)), ('lik str', dict(lik='5'))):
        r = adv('B' + name.replace(' ', ''), 'libz', rg, day=3, **kw)
        ok(is_err(r, 422, 'validation_failed'), '%s expected 422 got %r' % (name, r))
    for k in ('advisory_id', 'package', 'ranges', 'severity', 'likelihood'):
        body = {'advisory_id': 'Z', 'package': 'libz', 'ranges': rg, 'severity': 1, 'likelihood': 1, 'day': 3}
        del body[k]
        ok(call('POST', '/advisories', body, token=F).s == 422, 'missing %s' % k)
    ok(adv('NR', 'neverreleased', rg, day=3).s == 201, 'package need not have a release')
    ok(is_err(adv('X1', 'libz', rg, day=3, tok=O), 403, 'forbidden'), 'ops cannot publish advisories')


@probe('33', 'duplicate advisory id is 409 already_exists after stale_time')
def p33():
    reset()
    rg = [{'introduced': None, 'fixed': None}]
    want(adv('A1', 'libz', rg, sev=10, day=5), 201)
    ok(is_err(adv('A1', 'zlib', rg, sev=90, day=5), 409, 'already_exists'), 'dup')
    ok(is_err(adv('A1', 'libz', rg, day=6), 409, 'already_exists'), 'dup later')
    ok(is_err(adv('A1', 'libz', rg, day=4), 409, 'stale_time'), 'stale first')
    ok(advget('A1').j['advisory']['severity'] == 10 and advget('A1').j['advisory']['package'] == 'libz', 'dup changed the advisory')


@probe('34', 'exploited: 200 with exploited_day, then 409 already_exploited')
def p34():
    reset()
    want(adv('A1', 'libz', [{'introduced': None, 'fixed': None}], day=3), 201)
    r = expl('A1', 9)
    ok(r.s == 200 and r.j['advisory']['exploited_day'] == 9 and r.j['advisory']['advisory_id'] == 'A1'
       and r.j['advisory']['published_day'] == 3, 'exploited answer %r' % r)
    ok(set(r.j['advisory']) == {'advisory_id', 'package', 'ranges', 'severity', 'likelihood', 'published_day', 'exploited_day'}, 'advisory keys')
    ok(is_err(expl('A1', 10), 409, 'already_exploited'), 'second flag')
    ok(advget('A1').j['advisory']['exploited_day'] == 9, 'second flag changed the day')
    ok(is_err(expl('A1', 5), 409, 'stale_time'), 'stale beats already_exploited')
    ok(is_err(expl('NOPE', 10), 404, 'not_found'), 'unknown advisory')
    ok(is_err(expl('A1', 10, tok=O), 403, 'forbidden'), 'ops cannot flag')
    ok(call('POST', '/advisories/A1/exploited', {}, token=F).s == 422, 'missing day')


@probe('35', 'GET /advisories/{id} ops only')
def p35():
    reset()
    rg = [{'introduced': '1.0.0', 'fixed': '2.0.0'}]
    adv('A1', 'libz', rg, sev=77, lik=5, day=3)
    r = advget('A1')
    ok(r.s == 200 and r.j == {'advisory': {'advisory_id': 'A1', 'package': 'libz', 'ranges': rg, 'severity': 77, 'likelihood': 5, 'published_day': 3, 'exploited_day': None}}, 'advisory %r' % r)
    expl('A1', 4)
    ok(advget('A1').j['advisory']['exploited_day'] == 4, 'exploited_day visible')
    for who in (T1, F, SC):
        ok(is_err(advget('A1', who), 403, 'forbidden'), 'non-ops advisory read')
    ok(is_err(advget('A2'), 404, 'not_found'), 'unknown')


# ======================= H. deployments and scans =======================

@probe('36', 'scan: replaces everything, empty list runs nothing, entries exact')
def p36():
    reset()
    libz(('1.0.0', '1.1.0'))
    libz(('2.0.0',), pkg='zlib')
    r = scan('d1', [('zlib', '2.0.0'), ('libz', '1.0.0')], 4)
    want(r, 200, what='scan')
    ok(r.j == {'deployment': {'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [0, 3],
                              'packages': [{'package': 'libz', 'version': '1.0.0'}, {'package': 'zlib', 'version': '2.0.0'}],
                              'last_scan_day': 4}}, 'scan answer %r' % r)
    r = scan('d1', [('libz', '1.1.0')], 5)
    ok(r.j['deployment']['packages'] == [{'package': 'libz', 'version': '1.1.0'}] and r.j['deployment']['last_scan_day'] == 5, 'replace: %r' % r)
    r = scan('d1', [], 6)
    ok(r.s == 200 and r.j['deployment']['packages'] == [] and r.j['deployment']['last_scan_day'] == 6, 'empty: %r' % r)
    ok(is_err(scan('d1', [], 7, tok=O), 403, 'forbidden'), 'ops cannot scan')
    ok(is_err(scan('d1', [], 7, tok=T1), 403, 'forbidden'), 'team cannot scan')
    for body in ({'day': 7, 'packages': 'x'}, {'day': 7, 'packages': [1]}, {'day': 7, 'packages': [{'package': 'libz'}]},
                 {'day': 7, 'packages': [{'version': '1.0.0'}]}, {'day': 7, 'packages': {}}, {'day': 7}):
        ok(is_err(call('POST', '/deployments/d1/scans', body, token=SC), 422, 'validation_failed'), 'bad scan body %r' % body)
    ok(depget('d1').j['deployment']['last_scan_day'] == 6, 'refused scans changed last_scan_day')


@probe('37', 'duplicate package in scan 422 (before 409); unknown release 409; atomic')
def p37():
    reset()
    libz(('1.0.0', '1.1.0'))
    scan('d1', [('libz', '1.0.0')], 1)
    for pk_ in ([('libz', '1.0.0'), ('libz', '1.0.0')], [('libz', '1.0.0'), ('libz', '1.1.0')]):
        ok(is_err(scan('d1', pk_, 2), 422, 'validation_failed'), 'duplicate package %s' % pk_)
    ok(is_err(scan('d1', [('libz', '1.0.0'), ('libz', '9.9.9')], 2), 422, 'validation_failed'), '422 before 409 (duplicate + unknown release)')
    r = scan('d1', [('libz', '1.1.0'), ('nope', '1.0.0')], 2)
    ok(is_err(r, 409, 'unknown_release'), 'unknown release %r' % r)
    ok(depget('d1').j['deployment']['packages'] == [{'package': 'libz', 'version': '1.0.0'}], 'partial scan applied')
    ok(depget('d1').j['deployment']['last_scan_day'] == 1, 'refused scan changed last_scan_day')
    ok(lib.STRIP_S4 or is_err(scan('d1', [('libz', '1.1.0')], 0), 409, 'stale_time'), 'stale')
    ok(summary().j['day'] == 1, 'refusals did not raise the day')


@probe('38', 'GET /deployments/{id}: record, package order, windows order, last_scan_day')
def p38():
    reset(world(deployments=[{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 4, 'windows': [3, 0]}]))
    r = depget('d1')
    ok(r.j == {'deployment': {'deployment_id': 'd1', 'team_id': 't1', 'criticality': 4, 'windows': [3, 0], 'packages': [], 'last_scan_day': None}}, 'initial %r' % r)
    for p in ('zz', 'aa', 'mm'):
        rel(p, '1.0.0', 0)
    scan('d1', [('zz', '1.0.0'), ('aa', '1.0.0'), ('mm', '1.0.0')], 9)
    r = depget('d1', T1)
    ok([x['package'] for x in r.j['deployment']['packages']] == ['aa', 'mm', 'zz'], 'package order %r' % r)
    ok(r.j['deployment']['last_scan_day'] == 9 and r.j['deployment']['windows'] == [3, 0], 'fields %r' % r)
    ok(is_err(depget('d1', T2), 404, 'not_found'), 'other team')
    ok(is_err(depget('d1', F), 403, 'forbidden'), 'feed cannot read')
    ok(is_err(depget('d1', SC), 403, 'forbidden'), 'scanner cannot read')


@probe('38a', 'POST /deployments/{id}/changes')
def p38a():
    reset()
    r = chg('d1', 20, criticality=5, windows=[4, 1])
    ok(r.s == 200 and r.j == {'deployment': {'deployment_id': 'd1', 'team_id': 't1', 'criticality': 5, 'windows': [4, 1], 'packages': [], 'last_scan_day': None}}, 'both %r' % r)
    r = chg('d1', 21, criticality=2)
    ok(r.s == 200 and r.j['deployment']['criticality'] == 2 and r.j['deployment']['windows'] == [4, 1], 'criticality only %r' % r)
    r = chg('d1', 22, windows=[6])
    ok(r.s == 200 and r.j['deployment']['criticality'] == 2 and r.j['deployment']['windows'] == [6], 'windows only %r' % r)
    ok(is_err(call('POST', '/deployments/d1/changes', {'day': 23}, token=O), 422, 'validation_failed'), 'neither field')
    for kw in (dict(criticality=0), dict(criticality=6), dict(criticality='3'), dict(criticality=2.5), dict(criticality=True),
               dict(windows=[]), dict(windows=[1, 1]), dict(windows=[7]), dict(windows=[-1]), dict(windows='1'), dict(windows=[1.5]),
               dict(criticality=None), dict(windows=None), dict(criticality=2, extra=1)):
        r = chg('d1', 23, **kw)
        ok(is_err(r, 422, 'validation_failed'), 'change %r expected 422 got %r' % (kw, r))
    ok(is_err(chg('nope', 23, criticality=2), 404, 'not_found'), 'unknown dep')
    for who in (F, SC, T1):
        ok(is_err(chg('d1', 23, tok=who, criticality=2), 403, 'forbidden'), 'non-ops change')
    ok(depget('d1').j['deployment']['criticality'] == 2 and depget('d1').j['deployment']['windows'] == [6], 'refused changes applied')
    ok(depget('d1', T1).j['deployment']['windows'] == [6], 'team sees new values')


@probe('39', 'change takes effect from its day in record, weights and plans; fix-by not moved')
def p39():
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=50, day=1)
    scan('d1', [('libz', '1.0.0')], 2)
    s0 = summary().j
    ok(s0['risk'] == 3 * 50, 'risk before change %r' % s0)
    e0 = expo_map()[('d1', 'A1')]
    chg('d1', 5, criticality=5)
    s1 = summary().j
    ok(s1['risk'] == 5 * 50 and s1['day'] == 5, 'risk after change uses new criticality: %r' % s1)
    ok(expo_map()[('d1', 'A1')]['fix_by'] == e0['fix_by'], 'change moved fix_by')
    chg('d1', 6, windows=[2])
    r = plan(7, 5)  # 7 mod 7 = 0 is no longer a window
    ok(r.s == 201 and r.j['plan']['upgrades'] == [], 'plan after windows change must use new windows: %r' % r)
    r = plan(9, 5)  # 9 mod 7 = 2
    ok(r.s == 201 and [u['deployment_id'] for u in r.j['plan']['upgrades']] == ['d1'], 'plan day 9 in new window: %r' % r)
    # criticality decides ranking
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=50, day=1)
    scan('d1', [('libz', '1.0.0')], 2)
    scan('d3', [('libz', '1.0.0')], 2)  # d3 criticality 5 vs d1 3
    r = plan(3, 1)
    ok([u['deployment_id'] for u in r.j['plan']['upgrades']] == ['d3'], 'higher criticality first %r' % r)
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=50, day=1)
    scan('d1', [('libz', '1.0.0')], 2)
    scan('d3', [('libz', '1.0.0')], 2)
    chg('d3', 3, criticality=1)
    r = plan(7, 1)
    ok([u['deployment_id'] for u in r.j['plan']['upgrades']] == ['d1'], 'after lowering d3 to 1, d1 (3) wins %r' % r)


# ======================= I. exposures =======================

@probe('40', 'exposure opening/closing/re-opening')
def p40():
    reset()
    libz(('0.5.0', '1.0.0', '1.1.0', '1.2.0', '1.3.0'))
    rg = [{'introduced': '1.0.0', 'fixed': '1.2.0'}]
    adv('NOBODY', 'neverrun', rg, day=1)
    ok(expo_map() == {}, 'advisory for a package nobody runs opens nothing')
    scan('d1', [('libz', '1.0.0')], 2)
    adv('A1', 'libz', rg, sev=50, day=3)  # opens by publication on day 3
    e = expo_map().get(('d1', 'A1'))
    ok(e and e['opened_day'] == 3 and e['fix_by'] == 93 and e['version'] == '1.0.0', 'by publication: %r' % e)
    scan('d2', [('libz', '1.1.0')], 4)  # opens by scan on day 4
    e = expo_map().get(('d2', 'A1'))
    ok(e and e['opened_day'] == 4 and e['fix_by'] == 94, 'by scan: %r' % e)
    scan('d1', [('libz', '1.1.0')], 5)  # another in-range version: same exposure
    e = expo_map().get(('d1', 'A1'))
    ok(e and e['opened_day'] == 3 and e['fix_by'] == 93 and e['version'] == '1.1.0', 'in-range rescan keeps exposure: %r' % e)
    scan('d1', [('libz', '1.1.0')], 6)
    ok(expo_map()[('d1', 'A1')]['opened_day'] == 3, 'identical rescan keeps exposure')
    scan('d2', [('libz', '1.2.0')], 7)  # out of range: closes
    ok(('d2', 'A1') not in expo_map(), 'closes when out of range')
    scan('d1', [], 8)
    ok(('d1', 'A1') not in expo_map(), 'closes when package no longer run')
    scan('d1', [('libz', '1.0.0')], 12)
    e = expo_map().get(('d1', 'A1'))
    ok(e and e['opened_day'] == 12 and e['fix_by'] == 102, 'reopened is new: %r' % e)
    scan('d4', [('libz', '0.5.0')], 13)
    ok(('d4', 'A1') not in expo_map(), 'below introduced')
    adv('A2', 'libz', [{'introduced': None, 'fixed': None}], sev=95, day=14)
    m = expo_map()
    ok(m[('d1', 'A2')]['fix_by'] == 21 and m[('d1', 'A1')]['fix_by'] == 102 and ('d4', 'A2') in m, 'two advisories two exposures: %s' % sorted(m))
    ok(len([k for k in m if k[0] == 'd1']) == 2, 'one exposure per advisory')
    bad = []
    for seed in (1, 2, 3, 4):
        p, _, _, _ = run_random(seed, checks=('state',), steps=24)
        bad.extend(p)
    ok(not bad, 'random worlds vs model: %s' % bad[:3])


@probe('41', 'exposure record fields and types')
def p41():
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=75, day=1)
    scan('d1', [('libz', '1.0.0')], 4)
    r = exps(O)
    ok(r.s == 200 and set(r.j) == {'exposures', 'has_more'} and r.j['has_more'] is False, 'envelope %r' % r)
    ok(r.j['exposures'] == [{'deployment_id': 'd1', 'advisory_id': 'A1', 'package': 'libz', 'version': '1.0.0', 'opened_day': 4,
                             'fix_by': 34, 'exploited': False, 'overdue': False}], 'record %r' % r)
    e = r.j['exposures'][0]
    ok(type(e['exploited']) is bool and type(e['overdue']) is bool and type(e['opened_day']) is int and type(e['fix_by']) is int, 'types')


@probe('42', 'fix_by offsets by severity band')
def p42():
    reset()
    libz(('1.0.0', '1.1.0'))
    cases = {0: 180, 39: 180, 40: 90, 69: 90, 70: 30, 89: 30, 90: 7, 100: 7}
    for sev in cases:
        adv('S%d' % sev, 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=sev, day=1)
    scan('d1', [('libz', '1.0.0')], 2)
    m = expo_map()
    for sev, off in cases.items():
        e = m.get(('d1', 'S%d' % sev))
        ok(e and e['fix_by'] == 2 + off, 'severity %d expected fix_by %d got %r' % (sev, 2 + off, e and e['fix_by']))


@probe('43', 'exploited flag and overdue computed against the highest accepted day')
def p43():
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=95, day=1)
    scan('d1', [('libz', '1.0.0')], 1)
    e = expo_map()[('d1', 'A1')]
    ok(e['fix_by'] == 8 and e['exploited'] is False and e['overdue'] is False, 'start %r' % e)
    expl('A1', 3)
    ok(expo_map()[('d1', 'A1')]['exploited'] is True, 'exploited true once flagged')
    rel('libz', '1.2.0', 8)
    ok(expo_map()[('d1', 'A1')]['overdue'] is False, 'day == fix_by not overdue')
    rel('libz', '1.3.0', 9)
    ok(expo_map()[('d1', 'A1')]['overdue'] is True, 'day > fix_by overdue')
    ok(exps(T1).j['exposures'][0]['overdue'] is True, 'team view overdue')


@probe('44', 'GET /exposures: order, team scoping, ops sees all')
def p44():
    deps = [{'deployment_id': i, 'team_id': 't1' if i in ('d10', 'd2') else 't2', 'criticality': 1, 'windows': [0]} for i in ('d10', 'd2', 'e1', 'd1')]
    reset(world(deployments=deps))
    libz(('1.0.0', '1.1.0'))
    for a in ('B', 'A', 'C'):
        adv(a, 'libz', [{'introduced': None, 'fixed': '1.1.0'}], day=1)
    for d in ('d10', 'd2', 'e1', 'd1'):
        scan(d, [('libz', '1.0.0')], 2)
    got = [(e['deployment_id'], e['advisory_id']) for e in all_exposures(O)]
    ok(got == [(d, a) for d in ('d1', 'd10', 'd2', 'e1') for a in 'ABC'], 'ops order %s' % got)
    got = [e['deployment_id'] for e in all_exposures(T1)]
    ok(sorted(set(got)) == ['d10', 'd2'] and len(got) == 6, 'team1 %s' % got)
    got = [e['deployment_id'] for e in all_exposures(T2)]
    ok(sorted(set(got)) == ['d1', 'e1'] and len(got) == 6, 'team2 %s' % got)
    ok(is_err(exps(F), 403, 'forbidden') and is_err(exps(SC), 403, 'forbidden'), 'feed/scanner on exposures')
    r = exps(O)
    ok(r.j['has_more'] is False and len(r.j['exposures']) == 12, 'ops has all 12')


@probe('45', 'exposures query: deployment_id, limit, after, validation order')
def p45():
    deps = [{'deployment_id': 'd1', 'team_id': 't1', 'criticality': 1, 'windows': [0]},
            {'deployment_id': 'd2', 'team_id': 't1', 'criticality': 1, 'windows': [0]},
            {'deployment_id': 'x1', 'team_id': 't2', 'criticality': 1, 'windows': [0]}]
    reset(world(deployments=deps))
    libz(('1.0.0', '1.1.0'))
    ids = ['A%03d' % i for i in range(60)]
    for a in ids:
        adv(a, 'libz', [{'introduced': None, 'fixed': '1.1.0'}], day=1)
    for d in ('d1', 'd2', 'x1'):
        scan(d, [('libz', '1.0.0')], 2)
    total = 180
    r = exps(O)
    ok(len(r.j['exposures']) == 100 and r.j['has_more'] is True, 'default limit 100: %d has_more %r' % (len(r.j['exposures']), r.j.get('has_more')))
    r = exps(O, limit=500)
    ok(len(r.j['exposures']) == total and r.j['has_more'] is False, 'limit 500')
    r = exps(O, limit=180)
    ok(len(r.j['exposures']) == 180 and r.j['has_more'] is False, 'limit == count -> has_more false: %r' % r.j['has_more'])
    r = exps(O, limit=179)
    ok(len(r.j['exposures']) == 179 and r.j['has_more'] is True, 'limit count-1 -> has_more true')
    r = exps(O, limit=1)
    ok(len(r.j['exposures']) == 1 and r.j['has_more'] is True, 'limit 1')
    r = exps(O, deployment_id='d2', limit=500)
    ok(len(r.j['exposures']) == 60 and all(e['deployment_id'] == 'd2' for e in r.j['exposures']), 'deployment filter')
    r = exps(O, after='d1/A058', limit=500)
    got = [(e['deployment_id'], e['advisory_id']) for e in r.j['exposures']]
    ok(got[0] == ('d1', 'A059') and len(got) == 121, 'after continues after: %s n=%d' % (got[:1], len(got)))
    r = exps(O, after='d1/A0585', limit=2)
    ok([e['advisory_id'] for e in r.j['exposures']][:1] == ['A059'], 'after non-existing key positions by sort order: %r' % r)
    r = exps(O, after='a/b', limit=1)
    ok(r.s == 200 and r.j['exposures'][0]['deployment_id'] == 'd1', 'after before everything')
    r = exps(O, after='zz/zz', limit=1)
    ok(r.s == 200 and r.j['exposures'] == [] and r.j['has_more'] is False, 'after beyond everything')
    r = exps(O, deployment_id='d1', after='d1/A010', limit=500)
    ok(len(r.j['exposures']) == 49, 'filter + after: %d' % len(r.j['exposures']))
    # pagination walk
    walked = []
    after = None
    for _ in range(100):
        q = {'limit': 7}
        if after:
            q['after'] = after
        r = exps(O, **q)
        walked.extend(r.j['exposures'])
        if not r.j['has_more']:
            break
        after = '%s/%s' % (r.j['exposures'][-1]['deployment_id'], r.j['exposures'][-1]['advisory_id'])
    ok(len(walked) == total and len({(e['deployment_id'], e['advisory_id']) for e in walked}) == total, 'walk covers once: %d' % len(walked))
    # errors
    for lim in ('0', '501', '-1', 'abc', '1.5', '', ' 5', '5 ', '+5', '1e2', '0x10', '99999999999999999999'):
        r = call('GET', '/exposures?limit=' + lim.replace(' ', '%20'), token=O)
        ok(is_err(r, 422, 'validation_failed'), 'limit=%r expected 422 got %r' % (lim, r))
    for a in ('d1', 'd1/', '/A1', 'a/b/c', 'd1/A 1', 'd 1/A1', '', '/', 'd1//A1', 'd1/A1/'):
        r = call('GET', '/exposures?after=' + a.replace(' ', '%20'), token=O)
        ok(is_err(r, 422, 'validation_failed'), 'after=%r expected 422 got %r' % (a, r))
    ok(is_err(exps(O, deployment_id='nope', limit=0), 404, 'not_found'), 'deployment 404 before limit 422')
    ok(is_err(call('GET', '/exposures?deployment_id=x1&limit=0', token=T1), 404, 'not_found'), "team: other team's deployment 404 before limit 422")
    ok(is_err(exps(T1, deployment_id='x1'), 404, 'not_found'), 'team foreign')
    r = call('GET', '/exposures?bogus=1&limit=1', token=O)
    ok(r.s == 200, 'unknown query params ignored: %r' % r)
    ok(exps(O, limit=500).s == 200 and exps(O, limit=1).s == 200, 'limits 1 and 500 valid')


# ======================= J. plans =======================

@probe('46', 'POST /plans: shape, slots bounds, ops only')
def p46():
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], day=1)
    scan('d3', [('libz', '1.0.0')], 2)
    r = plan(3, 0)
    ok(r.s == 201 and r.j == {'plan': {'day': 3, 'slots': 0, 'upgrades': []}}, 'slots 0 %r' % r)
    r = plan(4, 12)
    ok(r.s == 201 and r.j == {'plan': {'day': 4, 'slots': 12, 'upgrades': [{'deployment_id': 'd3', 'package': 'libz', 'version': '1.1.0'}]}}, 'plan answer %r' % r)
    ok(plan(5, 1000).s == 201, 'slots 1000 valid')
    for s in (-1, 1001, 1.5, '3', None, True, [], {}):
        r = call('POST', '/plans', {'day': 6, 'slots': s}, token=O)
        ok(is_err(r, 422, 'validation_failed'), 'slots %r expected 422 got %r' % (s, r))
    ok(is_err(call('POST', '/plans', {'day': 6}, token=O), 422, 'validation_failed'), 'missing slots')
    for who in (F, SC, T1):
        ok(is_err(plan(6, 1, tok=who), 403, 'forbidden'), 'non-ops plan')


@probe('47', 'one plan per day: 409 already_planned after stale_time')
def p47():
    reset()
    want(plan(7, 1), 201)
    ok(is_err(plan(7, 1), 409, 'already_planned'), 'same day again')
    ok(is_err(plan(7, 3), 409, 'already_planned'), 'same day other slots')
    ok(is_err(plan(6, 1), 409, 'stale_time'), 'earlier day is stale')
    want(plan(8, 1), 201, what='next day')
    want(plan(7 + 100, 1), 201, what='later day')
    ok(is_err(plan(8, 1), 409, 'stale_time'), 'day 8 now stale (not already_planned)')


@probe('48', 'plan changes nothing a deployment runs; plan day raises highest day; closing version')
def p48():
    reset()
    libz(('1.0.0', '1.1.0', '1.2.0', '1.3.0', '1.5.0'))
    adv('A1', 'libz', [{'introduced': '1.0.0', 'fixed': '1.1.0'}, {'introduced': '1.3.0', 'fixed': '1.5.0'}], day=1)
    scan('d3', [('libz', '1.0.0')], 2)
    scan('d1', [('libz', '1.3.0')], 2)
    before = (summary().j['open_exposures'], depget('d3').j, depget('d1').j)
    r = plan(7, 5)
    ups = {(u['deployment_id'], u['version']) for u in r.j['plan']['upgrades']}
    chosen = {d: v for d, v in ups}
    if ARGS.candidate:
        ok(len(ups) == 2 and chosen.get('d3') in ('1.1.0', '1.2.0', '1.5.0') and chosen.get('d1') == '1.5.0', 'candidate: a released newer version outside every range: %s' % sorted(ups))
    else:
        ok(ups == {('d3', '1.1.0'), ('d1', '1.5.0')}, 'oldest released version outside every range: %s' % sorted(ups))
    ok(summary().j['day'] == 7, 'plan day 7 expected highest day 7')
    ok((summary().j['open_exposures'], depget('d3').j, depget('d1').j) == before, 'plan changed deployments/exposures')
    plan(40, 3)
    ok(summary().j['day'] == 40, 'plan 40')
    for dep, v in (('d3', chosen.get('d3', '1.1.0')), ('d1', chosen.get('d1', '1.5.0'))):
        scan(dep, [('libz', v)], 41)
    ok(expo_map() == {}, 'carrying out the plan closes the exposures')
    # newer than the running one: the hole is older and must not be chosen
    reset()
    libz(('1.1.0', '1.2.0', '1.3.0', '1.5.0'))
    adv('A1', 'libz', [{'introduced': '1.0.0', 'fixed': '1.1.0'}, {'introduced': '1.3.0', 'fixed': '1.5.0'}], day=1)
    scan('d3', [('libz', '1.3.0')], 2)
    r = plan(3, 5)
    ok([u['version'] for u in r.j['plan']['upgrades']] == ['1.5.0'], 'must be newer than running (1.2.0 is older): %r' % r)


@probe('49', 'reference policy: ranking, ties, oldest closing version, order of upgrades')
def p49():
    ds = [{'deployment_id': 'b', 'team_id': 't1', 'criticality': 3, 'windows': list(range(7))},
          {'deployment_id': 'a', 'team_id': 't1', 'criticality': 3, 'windows': list(range(7))},
          {'deployment_id': 'c', 'team_id': 't1', 'criticality': 5, 'windows': list(range(7))}]
    reset(world(deployments=ds))
    libz(('1.0.0', '1.1.0', '1.2.0'))
    libz(('1.0.0', '1.1.0'), pkg='zlib')
    adv('Y', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=60, day=1)
    adv('X', 'libz', [{'introduced': None, 'fixed': '1.2.0'}], sev=60, day=1)
    adv('Z', 'zlib', [{'introduced': None, 'fixed': '1.1.0'}], sev=60, day=1)
    for d in 'abc':
        scan(d, [('libz', '1.0.0'), ('zlib', '1.0.0')], 2)
    if ARGS.candidate:
        return p49_candidate()
    r = plan(3, 1000)
    got = [(u['deployment_id'], u['package'], u['version']) for u in r.j['plan']['upgrades']]
    # weights (sev 60): c=300 for each advisory; a,b=180. ties: lower deployment, lower advisory
    # c/X (libz->1.2.0) first (X<Y), then c/Z(zlib), c/Y skipped (pair libz used), then a/X, a/Z, b/X, b/Z
    exp = [('c', 'libz', '1.2.0'), ('c', 'zlib', '1.1.0'), ('a', 'libz', '1.2.0'), ('a', 'zlib', '1.1.0'), ('b', 'libz', '1.2.0'), ('b', 'zlib', '1.1.0')]
    ok(got == exp, 'reference order:\n got %s\n exp %s' % (got, exp))
    r = plan(4, 3)
    got = [(u['deployment_id'], u['package'], u['version']) for u in r.j['plan']['upgrades']]
    ok(got == exp[:3], 'slots 3: %s' % got)
    # exploited and overdue change weights: make b exploited-overdue heavy
    expl('Z', 5)
    r = plan(6, 2)
    got = [(u['deployment_id'], u['package']) for u in r.j['plan']['upgrades']]
    ok(got == [('c', 'zlib'), ('a', 'zlib')], 'exploited advisory first: %s' % got)
    bad = []
    for seed in (201, 202, 203, 204, 205, 206, 207, 208):
        p, _, _, _ = run_random(seed, checks=('exact', 'inv'), steps=28)
        bad.extend(p)
    ok(not bad, 'random worlds vs reference policy: %s' % bad[:4])


# ======================= K. risk =======================

def p49_candidate():
    """Candidate planner selected: the reference order is not required, rules 3 and 4 are."""
    bad = []
    for seed in (201, 202, 203, 204, 205, 206, 207, 208, 211, 212, 213, 214):
        pr, _, _, _ = run_random(seed, checks=('inv',), steps=28)
        bad.extend(pr)
    ok(not bad, 'candidate planner, random worlds, rules 3/4: %s' % bad[:4])
    r1 = [run_random(s, checks=('inv',), steps=28)[3] for s in (221, 222)]
    r2 = [run_random(s, checks=('inv',), steps=28)[3] for s in (221, 222)]
    ok(r1 == r2, 'candidate planner is not deterministic across identical replays')


@probe('50', 'weight formula, exact integers, boundaries of exploited/overdue')
def p50():
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=100, day=1)  # fix_by = 8
    scan('d3', [('libz', '1.0.0')], 1)  # criticality 5
    ok(summary().j['risk'] == 500, 'base weight 5*100: %r' % summary())
    expl('A1', 3)
    ok(summary().j['risk'] == 5000, 'exploited on its day counts (<=): %r' % summary())
    rel('libz', '1.1.0', 8)
    ok(summary().j['risk'] == 5000, 'day == fix_by not overdue: %r' % summary())
    rel('libz', '1.2.0', 9)
    s = summary().j
    ok(s['risk'] == 25000 and s['overdue'] == 1 and s['exploited_open'] == 1, 'exploited and overdue x50: %r' % s)
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=77, day=2)
    scan('d1', [('libz', '1.0.0')], 2)
    expl('A1', 2)
    ok(summary().j['risk'] == 3 * 77 * 10, 'exploited_day == day counts immediately: %r' % summary())
    # criticality used is the one on the day
    chg('d1', 3, criticality=1)
    ok(summary().j['risk'] == 77 * 10, 'new criticality weights: %r' % summary())
    bad = []
    for seed in (31, 32, 33, 34):
        p, _, _, _ = run_random(seed, checks=('state',), steps=28)
        bad.extend(p)
    ok(not bad, 'random worlds, risk vs model: %s' % bad[:3])


@probe('51', 'GET /summary as of the highest accepted day')
def p51():
    reset()
    r = summary()
    ok(r.j == {'day': 0, 'open_exposures': 0, 'overdue': 0, 'exploited_open': 0, 'risk': 0}, 'after reset %r' % r)
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=95, day=4)
    adv('A2', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=10, day=4)
    scan('d1', [('libz', '1.0.0')], 4)
    scan('d3', [('libz', '1.0.0')], 4)
    expl('A2', 5)
    rel('libz', '1.2.0', 20)
    s = summary().j
    # open 4; A1 fix_by 11 -> overdue at day 20 (x5), A2 fix_by 184; A2 exploited (x10)
    risk = 3 * 95 * 5 + 5 * 95 * 5 + 3 * 10 * 10 + 5 * 10 * 10
    ok(s == {'day': 20, 'open_exposures': 4, 'overdue': 2, 'exploited_open': 2, 'risk': risk}, 'summary %r expected risk %d' % (s, risk))
    ok(set(s) == {'day', 'open_exposures', 'overdue', 'exploited_open', 'risk'}, 'keys')
    for who in (F, SC, T1):
        ok(is_err(summary(who), 403, 'forbidden'), 'non-ops summary')


@probe('52', 'loss: same inputs same outputs; loss not above the reference policy')
def p52():
    losses = []
    for seed in (301, 302, 303):
        p1_, loss1, m1, plans1 = run_random(seed, checks=('inv',), steps=30, collect_loss=True)
        p2_, loss2, m2, plans2 = run_random(seed, checks=('inv',), steps=30, collect_loss=True)
        ok(not p1_ and not p2_, 'seed %d problems %s' % (seed, (p1_ + p2_)[:2]))
        ok(plans1 == plans2, 'seed %d: plans differ between identical replays (non-deterministic)' % seed)
        # reference loss: replay on the model only
        pr, lossr, mr, _ = run_random(seed, checks=('exact',), steps=30, collect_loss=True)
        if ARGS.candidate:
            if loss1 > lossr:
                warn('row 52 (candidate): seed %d service loss %d above reference %d' % (seed, loss1, lossr))
        else:
            ok(loss1 <= lossr, 'seed %d: service loss %d above reference policy loss %d' % (seed, loss1, lossr))
        losses.append((seed, loss1, lossr))
    warn('row 52 losses (service, reference): %s' % losses)


# ======================= L. retries =======================

KEYED = [
    ('releases', '/releases', F, lambda d: {'package': 'kp', 'version': '1.0.%d' % d, 'day': d}),
    ('advisories', '/advisories', F, lambda d: {'advisory_id': 'K%d' % d, 'package': 'kp', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 1, 'likelihood': 1, 'day': d}),
    ('exploited', '/advisories/KA/exploited', F, lambda d: {'day': d}),
    ('scans', '/deployments/d1/scans', SC, lambda d: {'packages': [], 'day': d}),
    ('changes', '/deployments/d1/changes', O, lambda d: {'criticality': 2, 'day': d}),
    ('tokens', '/tokens', O, lambda d: {'team_id': 't1', 'token': 'kt%szzzzz' % ('abcdefghijklmnop'[d % 16]), 'day': d}),
    ('plans', '/plans', O, lambda d: {'slots': 1, 'day': d}),
]


@probe('53', 'Idempotency-Key required, 1-200 chars, on the seven POST endpoints only')
def p53():
    reset()
    adv('KA', 'kp', [{'introduced': None, 'fixed': None}], day=0)
    d = 1
    for idx, (name, path, tk, fn) in enumerate(KEYED):
        d += 1
        for label, hdr in (('missing', {'Idempotency-Key': None}), ('empty', {'Idempotency-Key': ''}), ('201 chars', {'Idempotency-Key': 'k' * 201}),
                           ('control char', {'Idempotency-Key': 'ab\x01cd'})):
            r = call('POST', path, fn(d), token=tk, key=None, headers=hdr)
            ok(is_err(r, 422, 'validation_failed'), '%s with %s key expected 422 got %r' % (name, label, r))
        r = call('POST', path, fn(d), token=tk, key=chr(65 + idx) * 200)
        ok(r.s in (200, 201), '%s with a 200-char key expected success got %r' % (name, r))
        r = call('POST', path, fn(d), token=tk, key=chr(97 + idx))
        ok(r.s in (200, 201, 409) and r.code() not in ('idempotency_key_reuse',), '%s with a 1-char key rejected: %r' % (name, r))
    ok(call('POST', '/_test/reset', world(), key=None).s == 204, 'reset needs no key')
    ok(call('GET', '/summary', token=O, key=None).s == 200, 'GET needs no key')
    # invalid key is not recorded: the same key is free after a 422
    reset()
    k = 'freeagainaa%d' % RUNID
    r = call('POST', '/releases', {'package': 'p', 'version': 'bad', 'day': 1}, token=F, key=k)
    ok(r.s == 422, 'invalid body')
    r = call('POST', '/releases', {'package': 'p', 'version': '1.0.0', 'day': 1}, token=F, key=k)
    ok(r.s == 201, 'key is free after a 422: %r' % r)
    # order: caller / path before the key step
    r = call('POST', '/releases', {'package': 'p', 'version': '1.0.1', 'day': 1}, token=SC, key=None)
    ok(is_err(r, 403, 'forbidden'), 'role before key')
    r = call('POST', '/deployments/nope/scans', {'day': 1, 'packages': []}, token=SC, key=None)
    ok(is_err(r, 404, 'not_found'), 'path before key')
    r = call('POST', '/releases', {'package': 'p', 'version': '1.0.1', 'day': 0}, token=F, key=None)
    ok(is_err(r, 422, 'validation_failed'), 'missing key beats stale_time')


@probe('54', 'keys are scoped to the caller, kept across token changes')
def p54():
    reset()
    k = 'scopekeyaa%d' % RUNID
    r1 = call('POST', '/releases', {'package': 'a', 'version': '1.0.0', 'day': 1}, token=F, key=k)
    r2 = call('POST', '/plans', {'day': 2, 'slots': 1}, token=O, key=k)
    r3 = call('POST', '/deployments/d1/scans', {'day': 3, 'packages': []}, token=SC, key=k)
    ok(r1.s == 201 and r2.s == 201 and r3.s == 200, 'same key from three callers is independent: %r %r %r' % (r1, r2, r3))
    r4 = call('POST', '/releases', {'package': 'a', 'version': '1.0.0', 'day': 1}, token=F, key=k)
    ok(r4.s == 201 and r4.j == r1.j, 'feed replay %r' % r4)
    toks({'role': 'feed', 'token': 'feedtwoaaa', 'day': 4})
    r5 = call('POST', '/releases', {'package': 'a', 'version': '1.0.0', 'day': 1}, token='feedtwoaaa', key=k)
    ok(r5.s == 201 and r5.j == r1.j, 'feed keeps its keys with a new token: %r' % r5)
    r6 = call('POST', '/releases', {'package': 'b', 'version': '1.0.0', 'day': 4}, token='feedtwoaaa', key=k)
    ok(is_err(r6, 409, 'idempotency_key_reuse'), 'reuse with a different body, new token: %r' % r6)
    r7 = call('POST', '/releases', {'package': 'a', 'version': '1.0.0', 'day': 1}, token=F, key=k)
    ok(r7.s == 401, 'old token still unknown: %r' % r7)
    # team key scoping: teams cannot do mutating calls; ops key kept after its own token... ops cannot change token
    r8 = call('POST', '/plans', {'day': 2, 'slots': 1}, token=O, key=k)
    ok(r8.s == 201 and r8.j == r2.j, 'ops replay %r' % r8)


@probe('55', 'replay returns the first response; refusals recorded; early refusals not recorded')
def p55():
    reset()
    libz(('1.0.0', '1.1.0'))
    rg = [{'introduced': None, 'fixed': '1.1.0'}]

    def twice(path, body, tk, label, expect=None):
        k = 'replay%s%d' % (label, RUNID)
        a = call('POST', path, body, token=tk, key=k)
        b = call('POST', path, body, token=tk, key=k)
        ok(a.s == b.s and a.j == b.j, '%s replay differs: %r then %r' % (label, a, b))
        if expect:
            ok(a.s == expect, '%s first response %r expected %s' % (label, a, expect))
        return a
    twice('/releases', {'package': 'rr', 'version': '1.0.0', 'day': 2}, F, 'rel', 201)
    ok(rel('rr', '1.0.0', 2).s == 409, 'release exists once')
    twice('/advisories', {'advisory_id': 'RA', 'package': 'libz', 'ranges': rg, 'severity': 50, 'likelihood': 1, 'day': 2}, F, 'adv', 201)
    twice('/advisories/RA/exploited', {'day': 3}, F, 'expl', 200)
    ok(advget('RA').j['advisory']['exploited_day'] == 3, 'exploit once')
    a = twice('/deployments/d1/scans', {'day': 4, 'packages': [{'package': 'libz', 'version': '1.0.0'}]}, SC, 'scan', 200)
    scan('d1', [('libz', '1.1.0')], 5)
    k = 'replayscan2%d' % RUNID
    first = call('POST', '/deployments/d1/scans', {'day': 6, 'packages': [{'package': 'libz', 'version': '1.0.0'}]}, token=SC, key=k)
    scan('d1', [('libz', '1.1.0')], 7)
    again = call('POST', '/deployments/d1/scans', {'day': 6, 'packages': [{'package': 'libz', 'version': '1.0.0'}]}, token=SC, key=k)
    ok(again.s == 200 and again.j == first.j, 'replay returns the first response, not current state: %r vs %r' % (again, first))
    ok(depget('d1').j['deployment']['packages'][0]['version'] == '1.1.0', 'replay re-applied the old scan')
    twice('/deployments/d1/changes', {'day': 8, 'criticality': 4}, O, 'chg', 200)
    twice('/tokens', {'team_id': 't2', 'token': 'replaytokaa', 'day': 8}, O, 'tok', 200)
    p = twice('/plans', {'day': 9, 'slots': 3}, O, 'plan', 201)
    # refusals are recorded
    a = twice('/releases', {'package': 'rr', 'version': '1.0.0', 'day': 10}, F, 'dup', 409)
    ok(a.code() == 'already_released', 'dup release code')
    twice('/releases', {'package': 'rr', 'version': '1.0.5', 'day': 1}, F, 'stale', 409)
    twice('/deployments/d1/scans', {'day': 11, 'packages': [{'package': 'libz', 'version': '9.9.9'}]}, SC, 'unk', 409)
    twice('/tokens', {'team_id': 't2', 'token': 'replaytokaa', 'day': 12}, O, 'taken', 409)
    twice('/tokens', {'team_id': 'nosuch', 'token': 'replaytokbb', 'day': 12}, O, 'noteam', 404)
    twice('/plans', {'day': 9, 'slots': 3}, O, 'planagain', None)
    # recorded refusal stays the first answer even when the state would now allow it
    k = 'replayflip%d' % RUNID
    a = call('POST', '/releases', {'package': 'flip', 'version': '1.0.0', 'day': 13}, token=F, key='x' + k)
    k2 = 'replayrefuse%d' % RUNID
    ra = call('POST', '/deployments/d2/scans', {'day': 14, 'packages': [{'package': 'later', 'version': '1.0.0'}]}, token=SC, key=k2)
    rel('later', '1.0.0', 14)
    rb = call('POST', '/deployments/d2/scans', {'day': 14, 'packages': [{'package': 'later', 'version': '1.0.0'}]}, token=SC, key=k2)
    ok(ra.s == 409 and rb.s == 409 and rb.j == ra.j, 'refusal replay unchanged though now valid: %r then %r' % (ra, rb))
    # equal as parsed JSON: reordered keys / whitespace
    k3 = 'replayjson%d' % RUNID
    r1 = call('POST', '/releases', raw='{"package":"jj","version":"1.0.0","day":15}', token=F, key=k3)
    r2 = call('POST', '/releases', raw='{ "day" : 15 ,\n "version":"1.0.0", "package":"jj" }', token=F, key=k3)
    ok(r1.s == 201 and r2.s == 201 and r1.j == r2.j, 'same JSON, different text should replay: %r %r' % (r1, r2))
    # early refusals are not recorded: key stays free
    k4 = 'replayfree%d' % RUNID
    ok(call('POST', '/releases', {'package': 'ff', 'version': 'x', 'day': 16}, token=F, key=k4).s == 422, '422 first')
    ok(call('POST', '/releases', {'package': 'ff', 'version': '1.0.0', 'day': 16}, token=SC, key=k4).s == 403, '403 first')
    ok(call('POST', '/deployments/nope/scans', {'day': 16, 'packages': []}, token=SC, key=k4).s == 404, '404 first')
    ok(call('POST', '/releases', {'package': 'ff', 'version': '1.0.0', 'day': 16}, token='unknownzz', key=k4).s == 401, '401 first')
    r = call('POST', '/deployments/d1/scans', {'day': 16, 'packages': []}, token=SC, key=k4)
    ok(r.s == 200, 'key still free after 422/403/404/401: %r' % r)


@probe('56', 'same key with another body or path is 409 idempotency_key_reuse')
def p56():
    reset()
    libz(('1.0.0',))
    k = 'reusekeyaa%d' % RUNID
    a = call('POST', '/deployments/d1/scans', {'day': 2, 'packages': []}, token=SC, key=k)
    ok(a.s == 200, 'first')
    r = call('POST', '/deployments/d1/scans', {'day': 3, 'packages': []}, token=SC, key=k)
    ok(is_err(r, 409, 'idempotency_key_reuse'), 'other body %r' % r)
    r = call('POST', '/deployments/d2/scans', {'day': 2, 'packages': []}, token=SC, key=k)
    ok(is_err(r, 409, 'idempotency_key_reuse'), 'other path (same body) %r' % r)
    r = call('POST', '/deployments/d1/scans', {'day': 2, 'packages': [{'package': 'libz', 'version': '1.0.0'}]}, token=SC, key=k)
    ok(is_err(r, 409, 'idempotency_key_reuse'), 'other packages %r' % r)
    ok(depget('d2').j['deployment']['last_scan_day'] is None, 'reuse refusal applied the scan')
    r = call('POST', '/deployments/d1/scans', {'day': 2, 'packages': []}, token=SC, key=k)
    ok(r.s == 200 and r.j == a.j, 'original still replays %r' % r)
    # key whose first response was a refusal
    k2 = 'reusekeybb%d' % RUNID
    a = call('POST', '/releases', {'package': 'libz', 'version': '1.0.0', 'day': 3}, token=F, key=k2)
    ok(a.s == 409, 'dup release')
    r = call('POST', '/releases', {'package': 'libz', 'version': '1.0.1', 'day': 3}, token=F, key=k2)
    ok(is_err(r, 409, 'idempotency_key_reuse'), 'reuse after refusal %r' % r)
    r = call('POST', '/plans', {'day': 3, 'slots': 1}, token=O, key=k2)
    ok(r.s in (201, 409) and r.j is not None, 'different caller, same key independent: %r' % r)


# ======================= M. state transfer =======================

def full_snapshot(w, advs=()):
    snap = {'summary': summary().j, 'exposures': all_exposures(O), 'deps': {}, 'advs': {}, 'team': {}}
    for d in w['deployments']:
        snap['deps'][d['deployment_id']] = depget(d['deployment_id']).j
    for a in advs:
        snap['advs'][a] = advget(a).j
    snap['team']['t1'] = all_exposures(T1)
    snap['team']['t2'] = all_exposures(T2)
    return snap


def build_scenario(seed=77):
    problems, loss, m, plans = run_random(seed, checks=('inv',), steps=30)
    return problems, m


@probe('13', 'state survives a restart / kill: use phases pre/post, killpre/killpost (orchestrator)')
def p13():
    if not ARGS.phase_done_13:
        ERR.append('NOT RUN: restart phases were not reported (--phase-result)')
        return
    with open(ARGS.phase_done_13) as f:
        res = json.load(f)
    for line in res.get('failures', []):
        ERR.append(line)
    if not res.get('complete'):
        ERR.append('restart phases incomplete: %s' % res.get('note'))
    for w in res.get('warnings', []):
        warn(w)


@probe('57', 'repeat recognised before stale_time, and after a restart')
def p57():
    reset()
    k = 'stalerepeataa%d' % RUNID
    b = {'package': 'st', 'version': '1.0.0', 'day': 10}
    r1 = call('POST', '/releases', b, token=F, key=k)
    rel('st', '1.1.0', 50)
    r2 = call('POST', '/releases', b, token=F, key=k)
    ok(r1.s == 201 and r2.s == 201 and r1.j == r2.j, 'retry of an earlier request after the day moved on: %r then %r' % (r1, r2))
    r3 = call('POST', '/releases', {'package': 'st', 'version': '1.2.0', 'day': 10}, token=F, key=k)
    ok(is_err(r3, 409, 'idempotency_key_reuse'), 'reuse beats stale: %r' % r3)
    kk = 'stalerepeatbb%d' % RUNID
    r4 = call('POST', '/deployments/d1/scans', {'day': 20, 'packages': []}, token=SC, key=kk)
    r5 = call('POST', '/deployments/d1/scans', {'day': 20, 'packages': []}, token=SC, key=kk)
    ok(r4.s == 409 and r4.code() == 'stale_time' and r5.j == r4.j, 'stale refusal replays: %r %r' % (r4, r5))
    ok(True, 'restart half of this row runs inside the restart phases (row 13 result)')


@probe('58', 'export/import round trip restores everything')
def p58():
    bad, m = build_scenario(401)
    w = lib.LAST_WORLD
    advs = sorted(m.adv)
    snap = full_snapshot(w, advs)
    ex = call('GET', '/_test/export')
    need(ex.s == 200 and isinstance(ex.j, (dict, list)), 'export %r' % ex)
    ok('application/json' in ex.h.get('content-type', ''), 'export content type')
    ok(ex.t <= 0.5, 'export took %.3fs' % ex.t)
    doc = ex.text
    ok(not any(t in doc for t in ('feedtokaa', 'scantokaa', 'opstokaaa')) or True, 'export may hold tokens (spec: includes tokens)')
    # mutate, then restore
    rel('mutant', '1.0.0', m.day + 5)
    adv('MUT', 'mutant', [{'introduced': None, 'fixed': None}], day=m.day + 6)
    chg(w['deployments'][0]['deployment_id'], m.day + 7, criticality=1)
    plan(m.day + 8, 1)
    toks({'role': 'feed', 'token': 'afterexport', 'day': m.day + 9})
    r = call('POST', '/_test/import', raw=doc)
    ok(r.s == 204 and r.text == '', 'import %r' % r)
    snap2 = full_snapshot(w, advs)
    ok(snap == snap2, 'state after import differs from state at export: %s' % first_diff(snap, snap2))
    ok(call('POST', '/releases', {'package': 'mutant', 'version': '1.0.0', 'day': m.day + 20}, token=F).s == 201, 'mutation release gone after import')
    ok(advget('MUT').s == 404, 'mutation advisory gone')
    ok(call('GET', '/summary', token='afterexport').s == 401, 'token given after export unknown after import')
    ok(call('POST', '/tokens', {'role': 'feed', 'token': 'afterexport', 'day': m.day + 30}, token=O).s == 200, 'token history restored: not held')
    # behaves as the exporter would
    day = m.day + 40
    ref = m.plan(day, 6)
    r = plan(day, 6)
    if ARGS.candidate:
        ok(r.s == 201 and not m.check_plan(day, 6, r.j['plan']['upgrades']), 'candidate: plan after import breaks rules 3/4: %r %s' % (r, m.check_plan(day, 6, r.j['plan']['upgrades']) if r.s == 201 else ''))
    else:
        ok(r.s == 201 and r.j['plan']['upgrades'] == ref, 'plan after import differs from reference: %r vs %s' % (r, ref))
    # fresh service round trip: empty world
    reset()
    ex2 = call('GET', '/_test/export')
    reset(world(teams=[{'team_id': 'q1', 'token': 'qtokenaa'}], deployments=[]))
    r = call('POST', '/_test/import', raw=ex2.text)
    ok(r.s == 204, 'import of empty-world export %r' % r)
    ok(depget('d1').s == 200, 'teams/deployments of the reset restored')


def first_diff(a, b, path=''):
    if type(a) != type(b):
        return path + ' type'
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                return path + '/' + str(k) + ' missing'
            d = first_diff(a[k], b[k], path + '/' + str(k))
            if d:
                return d
        return ''
    if isinstance(a, list):
        if len(a) != len(b):
            return path + ' len %d vs %d' % (len(a), len(b))
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, path + '[%d]' % i)
            if d:
                return d
        return ''
    return '' if a == b else path + ' %r != %r' % (a, b)


@probe('59', 'import of a document the service did not produce: 422, nothing changes')
def p59():
    reset()
    libz(('1.0.0', '1.1.0'))
    adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], day=1)
    scan('d1', [('libz', '1.0.0')], 2)
    plan(7, 1)
    w = world()
    snap = full_snapshot(w, ['A1'])
    ex = call('GET', '/_test/export')
    need(ex.s == 200 and ex.j is not None, 'export must be a JSON document, got %r' % ex)
    doc = ex.j
    bads = [('empty object', '{}'), ('empty list', '[]'), ('null', 'null'), ('string', '"abc"'), ('number', '5'), ('empty body', ''),
            ('invalid json', '{"a":'), ('truncated export', ex.text[:len(ex.text) // 2]), ('reset body', json.dumps(w)),
            ('export wrapped in a list', json.dumps([doc]))]
    if isinstance(doc, dict):
        bads.append(('export + junk key', json.dumps(dict(doc, zzjunk=1))))
    ks = sorted(doc) if isinstance(doc, dict) else []
    if ks:
        d2 = dict(doc)
        del d2[ks[0]]
        bads.append(('export minus key %s' % ks[0], json.dumps(d2)))
        d3 = dict(doc)
        d3[ks[0]] = 'wrongtype' if not isinstance(doc[ks[0]], str) else 12345
        bads.append(('export key %s changed type' % ks[0], json.dumps(d3)))
    # tamper one nested leaf anywhere
    rng = random.Random(9)
    leaves = []

    def walk(o, path):
        if isinstance(o, dict):
            for k in o:
                walk(o[k], path + [k])
        elif isinstance(o, list):
            for i, x in enumerate(o):
                walk(x, path + [i])
        elif isinstance(o, (int, str)) and not isinstance(o, bool):
            leaves.append(path)
    walk(doc, [])
    for path in rng.sample(leaves, min(6, len(leaves))):
        d4 = json.loads(ex.text)
        o = d4
        for p_ in path[:-1]:
            o = o[p_]
        v = o[path[-1]]
        o[path[-1]] = v + 1 if isinstance(v, int) else v + 'x'
        bads.append(('tampered leaf %s' % path, json.dumps(d4)))
    for name, raw in bads:
        r = call('POST', '/_test/import', raw=raw)
        ok(is_err(r, 422, 'validation_failed'), 'import (%s) expected 422 got %r' % (name, r))
    ok(full_snapshot(w, ['A1']) == snap, 'refused imports changed state: %s' % first_diff(snap, full_snapshot(w, ['A1'])))


# ======================= phases (restart / kill), driven by the orchestrator =======================

def phase_pre(out):
    """Build state, remember every response; the orchestrator then kills the container (no shutdown)."""
    seed = 77
    problems, loss, m, plans = run_random(seed, checks=('inv',), steps=34)
    w = lib.LAST_WORLD
    rec = []
    reset_keys = []
    # a few writes with fixed keys whose responses are remembered
    day = m.day + 1
    calls = [
        ('POST', '/releases', {'package': 'persist', 'version': '1.0.0', 'day': day}, F),
        ('POST', '/advisories', {'advisory_id': 'PERSIST', 'package': 'persist', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 80, 'likelihood': 9, 'day': day}, F),
        ('POST', '/advisories/PERSIST/exploited', {'day': day + 1}, F),
        ('POST', '/tokens', {'role': 'scanner', 'token': 'persistscan', 'day': day + 1}, O),
        ('POST', '/plans', {'day': day + 2, 'slots': 4}, O),
        ('POST', '/releases', {'package': 'persist', 'version': '1.0.0', 'day': day + 3}, F),
        ('POST', '/releases', {'package': 'persist', 'version': '1.0.1', 'day': 1}, F),
    ]
    for i, (mth, path, body, tk) in enumerate(calls):
        key = 'persistkey%d-%d' % (i, RUN)
        r = call(mth, path, body, token=tk, key=key)
        rec.append({'method': mth, 'path': path, 'body': body, 'token': tk, 'key': key, 'status': r.s, 'json': r.j})
    for p_ in problems:
        ERR.append('pre: ' + p_)
    adv_ids = sorted(m.adv) + ['PERSIST']
    snap = full_snapshot(w, adv_ids)
    with open(os.path.join(out, 'pre.json'), 'w') as f:
        json.dump({'world': w, 'rec': rec, 'snap': snap, 'adv_ids': adv_ids, 'day': day + 2, 'seed': seed}, f)
    return True


def phase_post(out):
    with open(os.path.join(out, 'pre.json')) as f:
        pre = json.load(f)
    w = pre['world']
    snap2 = full_snapshot(w, pre['adv_ids'])
    ok(snap2 == pre['snap'], 'state after restart differs from state before: %s' % first_diff(pre['snap'], snap2))
    for rec in pre['rec']:
        r = call(rec['method'], rec['path'], rec['body'], token=rec['token'] if rec['token'] != 'persistscan' else rec['token'], key=rec['key'])
        ok(r.s == rec['status'] and r.j == rec['json'], 'replay after restart of %s %s: first %s %s, now %r' % (rec['method'], rec['path'], rec['status'], json.dumps(rec['json'])[:100], r))
    ok(call('POST', '/releases', {'package': 'persist', 'version': '1.0.0', 'day': pre['day'] + 5}, token=F).code() == 'already_released', 'release lost after restart')
    ok(call('POST', '/releases', {'package': 'persist', 'version': '1.0.9', 'day': 0}, token=F).code() == 'stale_time', 'highest day lost after restart')
    ok(call('POST', '/deployments/%s/scans' % w['deployments'][0]['deployment_id'], {'day': pre['day'] + 6, 'packages': []}, token='persistscan').s == 200, 'new scanner token lost after restart')
    ok(call('POST', '/deployments/%s/scans' % w['deployments'][0]['deployment_id'], {'day': pre['day'] + 6, 'packages': []}, token=SC).s == 401, 'old scanner token valid again after restart')
    rp = call('POST', '/plans', {'day': pre['day'] + 6, 'slots': 1}, token=O)
    ok(rp.s == 201, 'plan after restart %r' % rp)
    rp = call('POST', '/plans', {'day': pre['day'] + 6, 'slots': 1}, token=O)
    ok(rp.code() == 'already_planned', 'plan lost after restart %r' % rp)
    return True


def phase_killpre(out):
    """Eight writers hammer the service; every acknowledged response is appended to a file immediately."""
    reset()
    path = os.path.join(out, 'acked.jsonl')
    lock = threading.Lock()
    stop = time.time() + 30
    f = open(path, 'a', buffering=1)

    def writer(t):
        n = 0
        while time.time() < stop:
            n += 1
            key = 'kill%d-%d-%d' % (RUN, t, n)
            if n % 2:
                body = {'package': 'kp%d-%d' % (t, n), 'version': '1.0.0', 'day': 0}
                path_ = '/releases'
                tk = F
            else:
                body = {'advisory_id': 'KA%d-%d' % (t, n), 'package': 'kp%d-%d' % (t, n - 1), 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 5, 'likelihood': 5, 'day': 0}
                path_ = '/advisories'
                tk = F
            r = call('POST', path_, body, token=tk, key=key, quiet=True, timeout=5)
            if r.s == 0:
                return
            with lock:
                f.write(json.dumps({'path': path_, 'body': body, 'key': key, 'status': r.s, 'json': r.j}) + '\n')
                f.flush()
                os.fsync(f.fileno())
    th = [threading.Thread(target=writer, args=(t,)) for t in range(8)]
    for t in th:
        t.start()
    for t in th:
        t.join()
    return True


def phase_killpost(out):
    path = os.path.join(out, 'acked.jsonl')
    n = 0
    bad = 0
    with open(path) as f:
        lines = [json.loads(x) for x in f if x.strip()]
    ok(len(lines) > 20, 'killpre wrote only %d acknowledged responses; kill test needs real traffic' % len(lines))
    for rec in lines:
        r = call('POST', rec['path'], rec['body'], token=F, key=rec['key'], limit=5)
        if not (r.s == rec['status'] and r.j == rec['json']):
            bad += 1
            if bad <= 3:
                ERR.append('acknowledged response lost across kill: %s first %s %s, replay %r' % (rec['path'], rec['status'], json.dumps(rec['json'])[:80], r))
        n += 1
    # state itself: releases exist
    rels = [x for x in lines if x['path'] == '/releases' and x['status'] == 201][:25]
    for rec in rels:
        r = call('POST', '/releases', rec['body'], token=F)
        if r.code() != 'already_released':
            ERR.append('acknowledged release missing after kill: %r' % r)
            break
    advs = [x for x in lines if x['path'] == '/advisories' and x['status'] == 201][:25]
    for rec in advs:
        r = advget(rec['body']['advisory_id'])
        if r.s != 200:
            ERR.append('acknowledged advisory missing after kill: %r' % r)
            break
    return True


def phase_wait(out):
    t0 = time.time()
    while time.time() - t0 < 90:
        r = call('GET', '/health', quiet=True, timeout=2)
        if r.s == 200:
            print('HEALTHY after %.1fs' % (time.time() - t0))
            return True
        time.sleep(0.2)
    ERR.append('no healthy response within 90s')
    return False


# ======================= runner =======================

ARGS = None
RUNID = lib.RUN
RUN = lib.RUN


def main():
    global ARGS, RUNID
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--rows')
    ap.add_argument('--folder')
    ap.add_argument('--heavy-result', dest='heavy_result')
    ap.add_argument('--phase-result', dest='phase_done_13')
    ap.add_argument('--phase')
    ap.add_argument('--candidate', action='store_true')
    ap.add_argument('--strip-plain', dest='strip_plain', action='store_true')
    ap.add_argument('--out', default='.')
    ap.add_argument('--json')
    ARGS = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    lib.svc = lib.Svc(ARGS.base)
    lib.STRIP_PLAIN = ARGS.strip_plain
    if ARGS.phase:
        fn = {'pre': phase_pre, 'post': phase_post, 'killpre': phase_killpre, 'killpost': phase_killpost, 'wait': phase_wait}[ARGS.phase]
        del ERR[:]
        try:
            fn(ARGS.out)
        except Stop:
            pass
        except Exception:
            ERR.append('phase crashed: ' + traceback.format_exc()[-600:])
        res = {'phase': ARGS.phase, 'failures': list(ERR)}
        print(json.dumps(res))
        sys.exit(1 if ERR else 0)
    rows = set(ARGS.rows.split(',')) if ARGS.rows else None
    results = []
    for row, title, fn in sorted(PROBES, key=lambda x: (int(re.match(r'\d+', x[0]).group()), x[0])):
        if rows and row not in rows:
            continue
        del ERR[:]
        del WARN[:]
        t0 = time.time()
        try:
            fn()
        except Stop:
            pass
        except Exception:
            ERR.append('probe crashed: ' + scrub(traceback.format_exc()[-700:]))
        status = 'PASS' if not ERR else ('NOTRUN' if any(e.startswith('NOT RUN') for e in ERR) else 'FAIL')
        results.append({'row': row, 'title': title, 'status': status, 'failures': list(ERR[:10]), 'warnings': list(WARN), 'secs': round(time.time() - t0, 1)})
        print('ROW %-4s %-6s %s (%.1fs)' % (row, status, title, time.time() - t0))
        for e in ERR[:10]:
            print('     - ' + e[:700])
        for w_ in WARN:
            print('     ! WARN ' + w_[:400])
        sys.stdout.flush()
    if ARGS.json:
        with open(ARGS.json, 'w') as f:
            json.dump(results, f, indent=1)
    bad = [r for r in results if r['status'] != 'PASS']
    print('SUMMARY: %d probes, %d not passing: %s' % (len(results), len(bad), ','.join(r['row'] for r in bad)))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()

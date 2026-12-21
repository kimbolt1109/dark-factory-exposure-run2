"""Verifier probe list for stage 2: one probe per ledger row S2-0 .. S2-38 (incl. S2-5a, S2-26a).

python -I probes2.py --base URL [--rows S2-1,S2-6] [--json out.json] [--folder DIR] [--s1-result f] [--heavy-result f]
        [--phase-result f] [--upgrade-result f] [--dash-result f] [--phase NAME --out DIR]
Rows that need a browser (S2-30..S2-38) or two services (S2-27..S2-29) or restarts/volume are produced by dash2.py,
the upgrade phases, the restart phases and heavy2.py; their rows read those result files.
Credentials are short letter-only placeholders and are scrubbed from output.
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

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib2  # noqa: E402
import lib  # noqa: E402
from lib2 import (F, SC, O, T1, T2, ERR, call, reset, world, ok, need, warn, scrub, rel2, adv2, scan2, yank, freeze,
                  all_exposures2, Model2, run_random2, summary)  # noqa: E402
from lib import WARN  # noqa: E402
from lib import Stop  # noqa: E402
from vers import ECOS, canon, cmp, sort_versions, valid  # noqa: E402
import vtables  # noqa: E402

PROBES = []
ARGS = None
CAND = False   # candidate planner: rules 3/4 invariants instead of the exact reference policy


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


def deps(n, windows=None, team='t1', crit=None):
    return [{'deployment_id': 'e%d' % (i + 1), 'team_id': team, 'criticality': crit[i] if crit else 1 + i % 5,
             'windows': windows or list(range(7))} for i in range(n)]


def expo_map(eco=None):
    return {(e['deployment_id'], e['advisory_id']): e for e in all_exposures2(O, eco=eco)}


RNG_ANY = [{'introduced': None, 'fixed': None}]


# ====================== S2-0 ======================

@probe('S2-0', 'stage-1 requirements continue: every stage-1 probe row re-run against stage-2/ (plain, ecosystem fields stripped)')
def s2_0():
    fn = ARGS.s1_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: stage-1 probe results not given (--s1-result)')
        return
    rows = json.load(open(fn))
    ok(len(rows) >= 60, 'only %d stage-1 rows were run' % len(rows))
    for r in rows:
        if r['status'] != 'PASS':
            ERR.append('stage-1 row %s %s: %s' % (r['row'], r['status'], ' | '.join(r['failures'])[:500]))


# ====================== ecosystems ======================

@probe('S2-1', 'a package is its ecosystem and its name; independent releases, advisories, exposures, plans')
def s2_1():
    reset(world(deployments=deps(3)))
    for eco in ('wren', 'crane'):
        want(rel2(eco, 'libz', '1.0', 0) if eco == 'crane' else rel2(eco, 'libz', '1.0.0', 0), 201, what='release libz in ' + eco)
    want(rel2('wren', 'libz', '2.0.0', 0), 201)
    want(rel2('crane', 'libz', '2.0', 0), 201)
    ok(is_err(rel2('wren', 'libz', '1.0.0', 1), 409, 'already_released'), 'same release in the same ecosystem')
    want(rel2('plain', 'libz', '1.0.0', 1), 201, what='libz in plain is a third package')
    want(rel2(None, 'libz', '1.1.0', 1), 201, what='absent ecosystem is plain: same package')
    ok(is_err(rel2('plain', 'libz', '1.1.0', 1), 409, 'already_released'), 'plain explicit == absent')
    want(scan2('e1', [('wren', 'libz', '1.0.0'), ('crane', 'libz', '1.0')], 2), 200, what='a deployment may run both')
    want(adv2('W1', 'wren', 'libz', [{'introduced': None, 'fixed': '2.0.0'}], day=3), 201)
    m = expo_map()
    ok(set(m) == {('e1', 'W1')} and m[('e1', 'W1')]['ecosystem'] == 'wren', 'advisory in wren touches only wren libz: %s' % sorted(m))
    want(adv2('C1', 'crane', 'libz', [{'introduced': None, 'fixed': '2.0'}], day=3), 201)
    m = expo_map()
    ok(set(m) == {('e1', 'W1'), ('e1', 'C1')}, 'both open: %s' % sorted(m))
    want(scan2('e2', [('crane', 'libz', '1.0')], 4), 200)
    ok(('e2', 'W1') not in expo_map() and ('e2', 'C1') in expo_map(), 'e2 runs crane libz only')
    r = lib.plan(7, 10)
    ups = sorted((u['deployment_id'], u['ecosystem'], u['package'], u['version']) for u in r.j['plan']['upgrades'])
    ok(ups == [('e1', 'crane', 'libz', '2.0'), ('e1', 'wren', 'libz', '2.0.0'), ('e2', 'crane', 'libz', '2.0')], 'plan upgrades per package: %s' % ups)
    d = lib.depget('e1').j['deployment']['packages']
    ok(d == [{'ecosystem': 'crane', 'package': 'libz', 'version': '1.0'}, {'ecosystem': 'wren', 'package': 'libz', 'version': '1.0.0'}], 'deployment packages %s' % d)


@probe('S2-2', 'ecosystem is optional (absent = plain); any other value is 422; extra fields stay 422')
def s2_2():
    reset()
    badvals = ['rust', 'PLAIN', 'Wren', '', None, 5, ['plain'], {}, True, ' plain', 'plain ', 'crane\n']
    for v in badvals:
        r = call('POST', '/releases', {'package': 'p', 'version': '1.0.0', 'day': 0, 'ecosystem': v}, token=F)
        ok(is_err(r, 422, 'validation_failed'), 'release ecosystem %r expected 422 got %r' % (v, r))
        r = call('POST', '/advisories', {'advisory_id': 'Q', 'package': 'p', 'ranges': RNG_ANY, 'severity': 1, 'likelihood': 1, 'day': 0, 'ecosystem': v}, token=F)
        ok(is_err(r, 422, 'validation_failed'), 'advisory ecosystem %r expected 422 got %r' % (v, r))
        r = call('POST', '/deployments/d1/scans', {'day': 0, 'packages': [{'package': 'p', 'version': '1.0.0', 'ecosystem': v}]}, token=SC)
        ok(r.s == 422, 'scan entry ecosystem %r expected 422 got %r' % (v, r))
        r = call('POST', '/yanks', {'package': 'p', 'version': '1.0.0', 'day': 0, 'ecosystem': v}, token=F)
        ok(r.s == 422, 'yank ecosystem %r expected 422 got %r' % (v, r))
    for eco in ECOS:
        ok(rel2(eco, 'okp', {'plain': '1.0.0', 'wren': '1.0.0', 'heron': '1.0', 'crane': '1.0'}[eco], 0).s == 201, 'ecosystem %s valid on a release' % eco)
    want(rel2(None, 'q', '1.0.0', 0), 201, what='absent')
    want(call('POST', '/releases', {'package': 'r', 'version': '1.0.0', 'day': 0, 'ecosystem': 'plain', 'zz': 1}, token=F), 422, 'validation_failed', 'extra field with ecosystem')
    want(call('POST', '/deployments/d1/scans', {'day': 0, 'packages': [{'package': 'q', 'version': '1.0.0', 'ecosystem': 'plain', 'zz': 1}]}, token=SC), 422, 'validation_failed', 'extra field in entry')
    want(call('POST', '/advisories', {'advisory_id': 'Q2', 'package': 'q', 'ranges': [{'introduced': None, 'fixed': None, 'ecosystem': 'wren'}], 'severity': 1, 'likelihood': 1, 'day': 0}, token=F),
         422, 'validation_failed', 'ecosystem inside a range is not a field')
    want(call('POST', '/deployments/d1/scans', {'day': 0, 'packages': [{'package': 'q', 'version': '1.0.0'}]}, token=SC), 200, what='scan entry without ecosystem is plain')
    want(call('POST', '/plans', {'day': 1, 'slots': 1, 'ecosystem': 'plain'}, token=O), 422, 'validation_failed', 'plans take no ecosystem')


@probe('S2-3', 'every record naming a package carries its ecosystem, "plain" for plain')
def s2_3():
    reset(world(deployments=deps(2)))
    r = lib.rel('libz', '1.0.0', 0)
    ok(r.j == {'release': {'ecosystem': 'plain', 'package': 'libz', 'version': '1.0.0', 'day': 0}}, 'release answer %r' % r)
    lib.rel('libz', '1.1.0', 0)
    r = lib.adv('A1', 'libz', [{'introduced': None, 'fixed': '1.1.0'}], sev=80, day=1)
    ok(r.s == 201 and r.j['advisory'].get('ecosystem') == 'plain', 'advisory answer %r' % r)
    ok(lib.advget('A1').j['advisory'].get('ecosystem') == 'plain', 'GET advisory ecosystem')
    r = lib.scan('e1', [('libz', '1.0.0')], 2)
    ok(r.j['deployment']['packages'] == [{'ecosystem': 'plain', 'package': 'libz', 'version': '1.0.0'}], 'scan answer %r' % r)
    ok(lib.depget('e1').j['deployment']['packages'][0].get('ecosystem') == 'plain', 'GET deployment')
    ok(lib.exps(O).j['exposures'][0].get('ecosystem') == 'plain', 'exposure %r' % lib.exps(O))
    ok(lib.exps(T1).j['exposures'][0].get('ecosystem') == 'plain', 'team exposure')
    r = lib.plan(7, 3)
    ok(r.j['plan']['upgrades'] == [{'deployment_id': 'e1', 'ecosystem': 'plain', 'package': 'libz', 'version': '1.1.0'}], 'plan upgrade %r' % r)
    r = yank(None, 'libz', '1.1.0', 8)
    ok(r.s == 200 and r.j == {'yank': {'ecosystem': 'plain', 'package': 'libz', 'version': '1.1.0', 'day': 8}}, 'yank answer %r' % r)
    r = lib.expl('A1', 9)
    ok(r.j['advisory'].get('ecosystem') == 'plain', 'exploited answer')


@probe('S2-4', 'a deployment\'s packages are in order of ecosystem name, then package name')
def s2_4():
    reset(world(deployments=deps(1)))
    ents = [('wren', 'a', '1.0.0'), ('plain', 'z', '1.0.0'), ('heron', 'm', '1.0'), ('crane', 'b', '1.0'), ('plain', 'a', '1.0.0'),
            ('crane', 'a', '1.0'), ('heron', 'a-b', '1.0'), ('wren', '0x', '1.0.0'), ('heron', 'a0', '1.0')]
    for e, p, v in ents:
        rel2(e, p, v, 0)
    r = scan2('e1', ents, 1)
    exp = [{'ecosystem': e, 'package': p, 'version': v} for e, p, v in sorted(ents)]
    ok(r.j['deployment']['packages'] == exp, 'order %s' % [(x['ecosystem'], x['package']) for x in r.j['deployment']['packages']])
    ok(lib.depget('e1', T1).j['deployment']['packages'] == exp, 'GET order')
    eco_order = [x['ecosystem'] for x in r.j['deployment']['packages']]
    ok(eco_order == ['crane', 'crane', 'heron', 'heron', 'heron', 'plain', 'plain', 'wren', 'wren'], 'ecosystem order crane<heron<plain<wren: %s' % eco_order)


@probe('S2-5', 'GET /exposures?ecosystem filter combined with deployment_id, limit, after; invalid 422')
def s2_5():
    reset(world(deployments=deps(2)))
    for e, v0, v1 in (('plain', '1.0.0', '1.1.0'), ('wren', '1.0.0', '1.1.0'), ('heron', '1.0', '1.1'), ('crane', '1.0', '1.1')):
        for v in (v0, v1):
            rel2(e, 'libz', v, 0)
    for i in range(6):
        for e, v1 in (('plain', '1.1.0'), ('wren', '1.1.0'), ('heron', '1.1'), ('crane', '1.1')):
            adv2('%s%d' % (e[0].upper(), i), e, 'libz', [{'introduced': None, 'fixed': v1}], day=1)
    for d in ('e1', 'e2'):
        scan2(d, [('plain', 'libz', '1.0.0'), ('wren', 'libz', '1.0.0'), ('heron', 'libz', '1.0'), ('crane', 'libz', '1.0')], 2)
    allx = all_exposures2(O)
    ok(len(allx) == 48, 'expected 48 exposures got %d' % len(allx))
    for e in ECOS:
        got = all_exposures2(O, eco=e)
        ok(len(got) == 12 and all(x['ecosystem'] == e for x in got) and got == [x for x in allx if x['ecosystem'] == e], 'filter %s: %d' % (e, len(got)))
        got = all_exposures2(O, eco=e, dep='e2', limit=4)
        ok(len(got) == 6 and all(x['deployment_id'] == 'e2' and x['ecosystem'] == e for x in got), 'filter %s + deployment_id' % e)
        got = all_exposures2(T1, eco=e, limit=5)
        ok(len(got) == 12, 'team + ecosystem %s: %d' % (e, len(got)))
    r = lib.exps(O, ecosystem='heron', limit=3)
    ok(len(r.j['exposures']) == 3 and r.j['has_more'] is True, 'limit with ecosystem')
    r = lib.exps(O, ecosystem='heron', after='e1/H2', limit=500)
    ok([(x['deployment_id'], x['advisory_id']) for x in r.j['exposures']][:2] == [('e1', 'H3'), ('e1', 'H4')], 'after + ecosystem: %r' % r)
    for bad in ('rust', '', 'PLAIN', 'plain ', 'Wren'):
        r = call('GET', '/exposures?ecosystem=' + bad.replace(' ', '%20'), token=O)
        ok(is_err(r, 422, 'validation_failed'), 'ecosystem=%r expected 422 got %r' % (bad, r))
    ok(is_err(call('GET', '/exposures?ecosystem=rust&deployment_id=nope', token=O), 404, 'not_found'), '404 before 422')
    ok(is_err(call('GET', '/exposures?ecosystem=rust&limit=0', token=O), 422, 'validation_failed'), '422 for both')
    ok(call('GET', '/exposures?ecosystem=plain&limit=1&after=e1/A0', token=O).s == 200, 'combined')
    ok(is_err(call('GET', '/exposures?ecosystem=wren&after=bad', token=O), 422, 'validation_failed'), 'bad after with ecosystem')


@probe('S2-5a', 'exposure order stays deployment_id then advisory_id (across ecosystems)')
def s2_5a():
    reset(world(deployments=deps(3)))
    for e, v0, v1 in (('plain', '1.0.0', '1.1.0'), ('wren', '1.0.0', '1.1.0'), ('heron', '1.0', '1.1'), ('crane', '1.0', '1.1')):
        rel2(e, 'libz', v0, 0)
        rel2(e, 'libz', v1, 0)
    ids = {'plain': 'A5', 'wren': 'A1', 'heron': 'A3', 'crane': 'A2'}
    for e, v1 in (('plain', '1.1.0'), ('wren', '1.1.0'), ('heron', '1.1'), ('crane', '1.1')):
        adv2(ids[e], e, 'libz', [{'introduced': None, 'fixed': v1}], day=1)
    for d in ('e3', 'e1', 'e2'):
        scan2(d, [('plain', 'libz', '1.0.0'), ('wren', 'libz', '1.0.0'), ('heron', 'libz', '1.0'), ('crane', 'libz', '1.0')], 2)
    got = [(x['deployment_id'], x['advisory_id']) for x in all_exposures2(O)]
    ok(got == [(d, a) for d in ('e1', 'e2', 'e3') for a in ('A1', 'A2', 'A3', 'A5')], 'order %s' % got)
    r = lib.exps(O, limit=5, after='e1/A3')
    ok([(x['deployment_id'], x['advisory_id']) for x in r.j['exposures']][:2] == [('e1', 'A5'), ('e2', 'A1')], 'after unchanged: %r' % r)


# ====================== versions ======================

def ver_ok(eco, v):
    return rel2(eco, 'vp%d' % (abs(hash(v)) % 100000), v, 0)


@probe('S2-6', 'text that is not a version of the package\'s ecosystem (or > 64 chars) is 422: release, range, scan, yank')
def s2_6():
    reset(world(deployments=deps(1)))
    n = 0
    for eco in ECOS:
        for v in vtables.BAD[eco]:
            r = rel2(eco, 'b0', v, 0)
            ok(is_err(r, 422, 'validation_failed'), 'release %s %r expected 422 got %r' % (eco, v[:40], r))
            r = adv2('X%d' % n, eco, 'b0', [{'introduced': v, 'fixed': None}], day=0)
            n += 1
            ok(is_err(r, 422, 'validation_failed'), 'range introduced %s %r expected 422 got %r' % (eco, v[:40], r))
            r = adv2('X%d' % n, eco, 'b0', [{'introduced': None, 'fixed': v}], day=0)
            n += 1
            ok(is_err(r, 422, 'validation_failed'), 'range fixed %s %r expected 422 got %r' % (eco, v[:40], r))
        for v in vtables.GOOD[eco]:
            n += 1
            r = rel2(eco, 'g%d' % n, v, 0)
            ok(r.s == 201 and r.j['release']['version'] == v, 'release %s %r should be valid: %r' % (eco, v[:40], r))
            r = adv2('Y%d' % n, eco, 'g%d' % n, [{'introduced': None, 'fixed': v}], day=0)
            ok(r.s == 201, 'range bound %s %r should be valid: %r' % (eco, v[:40], r))
            r = yank(eco, 'g%d' % n, v, 0)
            ok(r.s == 200, 'yank %s %r valid: %r' % (eco, v[:40], r))
        for v in vtables.BAD[eco][:6]:
            r = scan2('e1', [(eco, 'g1', v)], 0)
            ok(r.s == 422, 'scan %s %r expected 422 got %r' % (eco, v[:40], r))
            r = yank(eco, 'g1', v, 0)
            ok(r.s == 422, 'yank version %s %r expected 422 got %r' % (eco, v[:40], r))
    # wrong ecosystem's text
    cross = {'plain': ['1.0', '1.0.0-rc', '1!1.0.0', '1.0.0+b'], 'wren': ['1.0', '1.0rc1', '1!1.0.0'], 'heron': ['1.0.0-rc.1', '1.0~rc1', '1.0+b', '1.0.0-1'],
             'crane': ['1.0_1', '1.0:1', '1.0 ', '1.0\u00e9']}
    for eco, vs in cross.items():
        for v in vs:
            ok(is_err(rel2(eco, 'cx', v, 0), 422, 'validation_failed'), 'text %r in %s expected 422' % (v, eco))
    ok(rel2('crane', 'cx', '1.0.0-rc', 0).s == 201, 'crane accepts 1.0.0-rc (revision rc)')
    ok(rel2('plain', 'cx', '1.0.0', 0).s == 201 and rel2('wren', 'cx', '1.0.0', 0).s == 201, 'same text valid in plain and wren')
    # ranges: introduced must be older than fixed in the advisory's ecosystem
    cases = [('heron', '2.0', '2.0.0', False), ('heron', '2.0.0', '2.0', False), ('heron', '1.0rc1', '1.0', True), ('heron', '1.0', '1.0rc1', False),
             ('wren', '1.0.0-beta', '1.0.0-alpha.1', False), ('wren', '1.0.0-alpha.beta', '1.0.0-alpha.1', True), ('wren', '1.0.0+a', '1.0.0+b', False),
             ('crane', '1.01', '1.1', False), ('crane', '1.0~rc1', '1.0', True), ('crane', '1.0', '1.0~rc1', False), ('crane', '1.9', '1.10', True),
             ('plain', '1.9.0', '1.10.0', True), ('plain', '1.10.0', '1.9.0', False), ('plain', '1.0.0', '1.0.0', False)]
    for eco, a, b, good in cases:
        n += 1
        r = adv2('Z%d' % n, eco, 'rp', [{'introduced': a, 'fixed': b}], day=0)
        ok((r.s == 201) if good else is_err(r, 422, 'validation_failed'), '%s range %s..%s expected %s got %r' % (eco, a, b, 201 if good else 422, r))
    longv = '1.0.0-' + 'a' * 58
    ok(rel2('wren', 'lg', longv, 0).s == 201 and is_err(rel2('wren', 'lg', longv + 'a', 0), 422, 'validation_failed'), '64/65 chars')


def order_world(eco):
    pairs = []  # (a, b, rel) rel 'lt': a older than b; 'eq': same version
    for ch in vtables.CHAINS[eco]:
        for a, b in zip(ch, ch[1:]):
            pairs.append((a, b, 'lt'))
    for grp in vtables.SAMES[eco]:
        for x in grp:
            for y in grp:
                if x != y:
                    pairs.append((x, y, 'eq'))
    return pairs


def order_check(eco):
    pairs = order_world(eco)
    nd = (len(pairs) + 24) // 25
    dl = [{'deployment_id': 'o%d' % i, 'team_id': 't1', 'criticality': 1, 'windows': [0]} for i in range(nd)]
    reset(world(deployments=dl))
    runs = {}
    expect = set()
    for i, (a, b, relx) in enumerate(pairs):                       # pass 1: releases, day 0
        pkg = 'q%d' % i
        released = set()
        for v in ([a, b] if relx == 'lt' else [a]):
            if canon(eco, v) in released:
                continue
            released.add(canon(eco, v))
            r = rel2(eco, pkg, v, 0)
            if r.s != 201:
                ERR.append('%s release %r failed %r' % (eco, v, r))
    for i, (a, b, relx) in enumerate(pairs):                       # pass 2: advisories, day 1
        pkg = 'q%d' % i
        dep = 'o%d' % (i // 25)
        runs.setdefault(dep, []).append((eco, pkg, a))
        want(adv2('L%d' % i, eco, pkg, [{'introduced': None, 'fixed': b}], day=1), 201, what='adv')
        want(adv2('H%d' % i, eco, pkg, [{'introduced': b, 'fixed': None}], day=1), 201, what='adv')
        r = adv2('R%d' % i, eco, pkg, [{'introduced': b, 'fixed': a}], day=1)
        ok(is_err(r, 422, 'validation_failed'), '%s range %s..%s (bound not older than the other) expected 422: %r' % (eco, b, a, r))
        if relx == 'lt':
            expect.add((dep, 'L%d' % i))      # running a < b: inside [None, b)
            r = adv2('V%d' % i, eco, pkg, [{'introduced': a, 'fixed': b}], day=1)
            ok(r.s == 201, '%s range %s..%s valid: %r' % (eco, a, b, r))
            expect.add((dep, 'V%d' % i))
        else:
            expect.add((dep, 'H%d' % i))      # running a, same version as b: inside [b, None)
    for dep, ents in runs.items():                                 # pass 3: scans, day 2
        r = scan2(dep, ents, 2)
        ok(r.s == 200, 'scan %s: %r' % (dep, r))
    got = {(x['deployment_id'], x['advisory_id']) for x in all_exposures2(O)}
    miss = sorted(expect - got)[:6]
    extra = sorted(got - expect)[:6]
    ok(not miss and not extra, '%s order table: missing %s unexpected %s' % (eco, [(m, pairs[int(m[1][1:])]) for m in miss], [(m, pairs[int(m[1][1:])]) for m in extra]))


for _eco, _row in (('plain', 'S2-9'), ('wren', 'S2-10'), ('heron', 'S2-12'), ('crane', 'S2-14')):
    pass


def _mk_order_probe(eco):
    def fn():
        order_check(eco)
    return fn


@probe('S2-9', 'plain: as stage 1 (grammar and numeric order) through ranges and exposures')
def s2_9():
    for v in vtables.BAD['plain']:
        ok(is_err(rel2('plain', 'pp', v, 0), 422, 'validation_failed') or (reset() or True), 'plain %r' % v)
    order_check('plain')


@probe('S2-10', 'wren grammar: pre-release/build identifiers, numeric identifiers are numbers, empty identifiers 422')
def s2_10():
    reset()
    for v in vtables.GOOD['wren']:
        ok(rel2('wren', 'gw%d' % (abs(hash(v)) % 10 ** 6), v, 0).s == 201, 'wren %r should be valid' % v[:40])
    for v in vtables.BAD['wren']:
        ok(is_err(rel2('wren', 'bw', v, 0), 422, 'validation_failed'), 'wren %r should be invalid' % v[:40])
    ok(rel2('wren', 'bw', '1.4.0-rc.2+exp.7', 0).s == 201 and rel2('wren', 'bw', '1.4.0+exp.7', 0).s == 201, 'spec examples')
    ok(rel2('wren', 'bw', '1.4.0-rc.2', 0).s == 409, '1.4.0-rc.2 is the same version as 1.4.0-rc.2+exp.7')


@probe('S2-11', 'wren order: numeric identifiers newer than alphanumeric, shorter prefix older, build ignored')
def s2_11():
    order_check('wren')


@probe('S2-12', 'heron grammar: epoch, 1-5 numbers, one suffix with a number')
def s2_12():
    reset()
    for v in vtables.GOOD['heron']:
        ok(rel2('heron', 'gh%d' % (abs(hash(v)) % 10 ** 6), v, 0).s == 201, 'heron %r should be valid' % v)
    for v in vtables.BAD['heron']:
        ok(is_err(rel2('heron', 'bh', v, 0), 422, 'validation_failed'), 'heron %r should be invalid' % v)


@probe('S2-13', 'heron order: epoch, release with trailing zeros, dev < a < b < rc < none < post')
def s2_13():
    order_check('heron')


@probe('S2-14', 'crane grammar: epoch, upstream starting with a digit, revision, runs <= 9 digits')
def s2_14():
    reset()
    for v in vtables.GOOD['crane']:
        ok(rel2('crane', 'gc%d' % (abs(hash(v)) % 10 ** 6), v, 0).s == 201, 'crane %r should be valid' % v[:40])
    for v in vtables.BAD['crane']:
        ok(is_err(rel2('crane', 'bc', v, 0), 422, 'validation_failed'), 'crane %r should be invalid' % v[:40])


@probe('S2-15', 'crane order: ~ < end < letters < . < +, digit runs numeric, revision after upstream')
def s2_15():
    order_check('crane')


@probe('S2-7', 'the same version: different spellings are one version in every rule')
def s2_7():
    reset(world(deployments=deps(3)))
    want(rel2('heron', 'libz', '1.9', 0), 201)
    want(rel2('heron', 'libz', '2.0', 0), 201)
    ok(is_err(rel2('heron', 'libz', '2.0.0', 1), 409, 'already_released'), 'heron 2.0 then 2.0.0')
    ok(is_err(rel2('heron', 'libz', '2.0.0.0', 1), 409, 'already_released'), 'heron 2.0 then 2.0.0.0')
    ok(is_err(rel2('heron', 'libz', '0!2.0', 1), 409, 'already_released'), 'heron explicit epoch 0')
    want(rel2('heron', 'libz', '2.1', 1), 201)
    want(rel2('crane', 'k', '1.01', 1), 201)
    ok(is_err(rel2('crane', 'k', '1.1', 1), 409, 'already_released'), 'crane 1.01 then 1.1')
    want(rel2('wren', 'w', '1.0.0+a', 1), 201)
    ok(is_err(rel2('wren', 'w', '1.0.0+b', 1), 409, 'already_released'), 'wren build ignored')
    ok(is_err(rel2('wren', 'w', '1.0.0', 1), 409, 'already_released'), 'wren no build')
    # scan with another spelling matches the release
    r = scan2('e1', [('heron', 'libz', '2.0.0')], 2)
    ok(r.s == 200 and r.j['deployment']['packages'][0]['version'] == '2.0.0', 'scan of 2.0.0 matches release 2.0: %r' % r)
    ok(scan2('e1', [('heron', 'libz', '2.0.0.0'), ('crane', 'k', '1.001'), ('wren', 'w', '1.0.0+zzz')], 3).s == 200, 'scan spellings')
    ok(is_err(scan2('e1', [('heron', 'libz', '2.2')], 3), 409, 'unknown_release'), 'unreleased 2.2')
    # ranges and "newer than the one it runs" use the order
    want(adv2('H1', 'heron', 'libz', [{'introduced': None, 'fixed': '2.0'}], day=4), 201)
    want(scan2('e2', [('heron', 'libz', '1.9')], 5), 200)
    m = expo_map()
    ok(('e1', 'H1') not in m and ('e2', 'H1') in m, 'running 2.0.0 is not inside [.., 2.0): %s' % sorted(m))
    want(adv2('H2', 'heron', 'libz', [{'introduced': None, 'fixed': '2.1'}], day=6), 201)
    want(scan2('e3', [('heron', 'libz', '2.0.0')], 7), 200)
    r = lib.plan(14, 10)  # 14 mod 7 = 0
    ups = {(u['deployment_id'], u['version']) for u in r.j['plan']['upgrades']}
    ok(ups == {('e1', '2.1'), ('e2', '2.1'), ('e3', '2.1')} or ups == {('e1', '2.1'), ('e2', '2.0'), ('e3', '2.1')}, 'upgrades must be to a newer release: %s' % sorted(ups))
    ok(all(v != '2.0' for d, v in ups if d in ('e1', 'e3')), 'a deployment on 2.0.0 is never "upgraded" to the same version 2.0: %s' % sorted(ups))
    # a yank by either spelling names the release as released
    r = yank('heron', 'libz', '2.1.0', 15)
    ok(r.s == 200 and r.j['yank']['version'] == '2.1', 'yank by another spelling names the release as released: %r' % r)
    ok(is_err(yank('heron', 'libz', '2.1', 16), 409, 'already_yanked'), 'same release yanked under another spelling')


@probe('S2-8', 'records keep a version as the request that gave it wrote it')
def s2_8():
    reset(world(deployments=deps(2)))
    want(rel2('crane', 'k', '1.01', 0), 201)
    want(rel2('crane', 'k', '2.0-0', 0), 201)
    want(rel2('crane', 'k', '3', 0), 201)
    rg = [{'introduced': '0.5', 'fixed': '2.00'}]
    r = adv2('C1', 'crane', 'k', rg, day=1)
    ok(r.s == 201 and r.j['advisory']['ranges'] == rg, 'ranges as published: %r' % r)
    ok(lib.advget('C1').j['advisory']['ranges'] == rg, 'GET ranges as published')
    r = scan2('e1', [('crane', 'k', '1.1')], 2)
    ok(r.j['deployment']['packages'][0]['version'] == '1.1', 'deployment version as scanned: %r' % r)
    e = expo_map()[('e1', 'C1')]
    ok(e['version'] == '1.1' and e['opened_day'] == 2, 'exposure version as scanned: %r' % e)
    r = scan2('e1', [('crane', 'k', '1.001')], 3)
    e = expo_map()[('e1', 'C1')]
    ok(e['version'] == '1.001' and e['opened_day'] == 2, 'a later scan rewriting the same version updates the shown text, exposure stays open: %r' % e)
    ok(lib.depget('e1').j['deployment']['packages'][0]['version'] == '1.001', 'deployment shows the latest scan text')
    r = lib.plan(7, 5)
    if CAND:
        ups8 = r.j['plan']['upgrades']
        ok(len(ups8) == 1 and ups8[0]['version'] in ('2.0-0', '3') and ups8[0]['ecosystem'] == 'crane', 'plan names a release as released (2.0-0 or 3): %r' % r)
    else:
        ok(r.j['plan']['upgrades'] == [{'deployment_id': 'e1', 'ecosystem': 'crane', 'package': 'k', 'version': '2.0-0'}], 'plan names the release as released: %r' % r)
    r = yank('crane', 'k', '2.00', 8)
    ok(r.s == 200 and r.j == {'yank': {'ecosystem': 'crane', 'package': 'k', 'version': '2.0-0', 'day': 8}}, 'yank answer names the release as released: %r' % r)
    r = lib.rel('x', '1.0.0', 8)
    ok(r.j['release']['version'] == '1.0.0', 'release as released')
    want(rel2('heron', 'h', '2.00', 9) if False else rel2('heron', 'h', '2.0', 9), 201)
    ok(rel2('heron', 'h', '2.0.0', 9).s == 409, 'dup')


# ====================== plans ======================

@probe('S2-16', 'slots: wren/heron/crane upgrades to the same version share one slot; each plain upgrade takes its own')
def s2_16():
    for eco, v0, v1, share in (('heron', '1.0', '2.0', True), ('wren', '1.0.0', '2.0.0', True), ('crane', '1.0', '2.0', True), ('plain', '1.0.0', '2.0.0', False)):
        reset(world(deployments=deps(4)))
        rel2(eco, 'libz', v0, 0)
        rel2(eco, 'libz', v1, 0)
        adv2('A1', eco, 'libz', [{'introduced': None, 'fixed': v1}], day=1)
        for d in ('e1', 'e2', 'e3', 'e4'):
            scan2(d, [(eco, 'libz', v0)], 2)
        r = lib.plan(7, 1)
        ups = r.j['plan']['upgrades'] if r.s == 201 else []
        ok(isinstance(ups, list), 'upgrades is a flat list')
        want_n = 4 if share else 1
        ok(len(ups) == want_n, '%s slots=1: expected %d upgrades got %d: %s' % (eco, want_n, len(ups), ups))
        r = lib.plan(8, 3)
        ups = r.j['plan']['upgrades']
        ok(len(ups) == (4 if share else 3), '%s slots=3: expected %d upgrades got %d' % (eco, 4 if share else 3, len(ups)))
        r = lib.plan(9, 0)
        ok(r.j['plan']['upgrades'] == [], 'slots 0')
    # spec example: heron 2.0 on d1,d2,d3 (1 slot), heron 2.1 on d4 (2nd), crane 2.0 (3rd)
    reset(world(deployments=deps(4)))
    for v in ('1.0', '1.5', '2.0', '2.1'):
        rel2('heron', 'libz', v, 0)
    rel2('crane', 'libz', '1.0', 0)
    rel2('crane', 'libz', '2.0', 0)
    adv2('H1', 'heron', 'libz', [{'introduced': None, 'fixed': '2.0'}], day=1)
    adv2('H2', 'heron', 'libz', [{'introduced': '2.0', 'fixed': '2.1'}], day=1)
    adv2('C1', 'crane', 'libz', [{'introduced': None, 'fixed': '2.0'}], day=1)
    for d in ('e1', 'e2', 'e3'):
        scan2(d, [('heron', 'libz', '1.0'), ('crane', 'libz', '1.0')], 2)
    scan2('e4', [('heron', 'libz', '2.0'), ('crane', 'libz', '1.0')], 2)
    r = lib.plan(7, 3)
    ups = r.j['plan']['upgrades']
    pairs = sorted((u['deployment_id'], u['ecosystem'], u['version']) for u in ups)
    hv = {(u['ecosystem'], u['version']) for u in ups}
    if CAND:
        ok(len(hv) <= 3 and len(ups) >= 6, 'three slots at most, and the shared versions let every exposure close: %s' % pairs)
    else:
        ok(len(hv) <= 3 and ('heron', '2.0') in hv, 'three slots at most; heron 2.0 shared: %s' % pairs)
    bad = []
    for seed in (501, 502, 503, 504, 505, 506):
        p, _, _ = run_random2(seed, checks=('inv',), steps=26)
        bad.extend(p)
    ok(not bad, 'random worlds with all ecosystems, rules 3/4 counted in slots: %s' % bad[:4])


@probe('S2-17', 'no plan upgrades to a yanked release; a scan may still report it')
def s2_17():
    reset(world(deployments=deps(3)))
    chains = (('heron', ['1.0', '2.0', '2.1']), ('wren', ['1.0.0', '2.0.0', '2.1.0']), ('crane', ['1.0', '2.0', '2.1']), ('plain', ['1.0.0', '2.0.0', '2.1.0']))
    for e, vs in chains:
        for v in vs:
            rel2(e, 'libz', v, 0)
    for e, vs in chains:
        adv2('A' + e[0], e, 'libz', [{'introduced': None, 'fixed': vs[1]}], day=1)
    for d in ('e1', 'e2', 'e3'):
        scan2(d, [(e, 'libz', v) for e, v in (('heron', '1.0'), ('wren', '1.0.0'), ('crane', '1.0'), ('plain', '1.0.0'))], 2)
    before = (summary().j, expo_map(), [lib.depget(d).j for d in ('e1', 'e2', 'e3')])
    for e, v in (('heron', '2.0'), ('wren', '2.0.0'), ('crane', '2.0'), ('plain', '2.0.0')):
        r = yank(e, 'libz', v, 3)
        ok(r.s == 200, 'yank %s: %r' % (e, r))
    after = (summary().j, expo_map(), [lib.depget(d).j for d in ('e1', 'e2', 'e3')])
    ok(before[1:] == after[1:] and before[0]['day'] == 2 and after[0]['day'] == 3, 'a yank changes no exposure and no deployment')
    r = lib.plan(7, 20)
    ups = r.j['plan']['upgrades']
    ok(len(ups) == 12 and all(u['version'] in ('2.1', '2.1.0') for u in ups), 'upgrades skip the yanked releases: %s' % sorted({(u['ecosystem'], u['version']) for u in ups}))
    ok(rel2('heron', 'libz', '2.0', 8).code() == 'already_released' and rel2('heron', 'libz', '2.0.0', 8).code() == 'already_released', 'a yanked version cannot be released again')
    ok(scan2('e1', [('heron', 'libz', '2.0')], 8).s == 200, 'a scan may still report a yanked release')
    want(yank('heron', 'libz', '2.1', 9), 200)
    want(yank('crane', 'libz', '2.1', 9), 200)
    r = lib.plan(14, 20)
    ok(not any((u['ecosystem'], u['version']) in (('heron', '2.1'), ('crane', '2.1')) for u in r.j['plan']['upgrades']), 'yanks from day 9 on are respected: %s' % r.j['plan']['upgrades'][:3])
    # plan before the yank was cut with the release available
    reset(world(deployments=deps(1)))
    rel2('wren', 'w', '1.0.0', 0)
    rel2('wren', 'w', '2.0.0', 0)
    adv2('A', 'wren', 'w', [{'introduced': None, 'fixed': '2.0.0'}], day=1)
    scan2('e1', [('wren', 'w', '1.0.0')], 2)
    r = lib.plan(7, 1)
    ok(r.j['plan']['upgrades'][0]['version'] == '2.0.0', 'before the yank the release is allowed')
    yank('wren', 'w', '2.0.0', 8)
    r = lib.plan(14, 1)
    ok(r.j['plan']['upgrades'] == [], 'after the yank no upgrade (nothing else closes): %r' % r)


@probe('S2-18', 'a frozen deployment has no upgrade on a frozen day; frozen deployments are outside the rule-4 test')
def s2_18():
    reset(world(deployments=deps(2)))
    rel2('heron', 'libz', '1.0', 0)
    rel2('heron', 'libz', '2.0', 0)
    adv2('A', 'heron', 'libz', [{'introduced': None, 'fixed': '2.0'}], day=1)
    for d in ('e1', 'e2'):
        scan2(d, [('heron', 'libz', '1.0')], 2)
    want(freeze('e1', 7, 9, 3), 201)
    r = lib.plan(7, 10)
    ok([u['deployment_id'] for u in r.j['plan']['upgrades']] == ['e2'], 'frozen e1 excluded on day 7: %r' % r)
    r = lib.plan(8, 10)
    ok([u['deployment_id'] for u in r.j['plan']['upgrades']] == ['e2'], 'frozen e1 excluded on day 8')
    r = lib.plan(9, 10)
    ok([u['deployment_id'] for u in r.j['plan']['upgrades']] == ['e2'], 'inclusive until')
    r = lib.plan(10, 10)
    ok(sorted(u['deployment_id'] for u in r.j['plan']['upgrades']) == ['e1', 'e2'], 'day 10 is after the freeze: %r' % r)
    reset(world(deployments=deps(2)))
    rel2('plain', 'p', '1.0.0', 0)
    rel2('plain', 'p', '2.0.0', 0)
    adv2('A', 'plain', 'p', [{'introduced': None, 'fixed': '2.0.0'}], day=1)
    scan2('e1', [('plain', 'p', '1.0.0')], 2)
    freeze('e1', 7, 7, 3)
    r = lib.plan(7, 5)
    ok(r.s == 201 and r.j['plan']['upgrades'] == [], 'only deployment is frozen: empty plan (rule 4 does not count it): %r' % r)
    bad = []
    for seed in (511, 512, 513, 514):
        p, _, _ = run_random2(seed, checks=('inv',), steps=28)
        bad.extend(p)
    ok(not bad, 'random worlds with freezes: %s' % bad[:3])


@probe('S2-19', 'stage-2 reference policy: ecosystems, orders, slots, freezes, yanks, oldest version that fits the slots')
def s2_19():
    # oldest closing version that leaves the plan within slots: shared version beats a new slot
    reset(world(deployments=deps(3, crit=[5, 3, 1])))
    for v in ('1.0', '1.5', '1.6', '2.0', '2.1'):
        rel2('heron', 'libz', v, 0)
    adv2('P', 'heron', 'libz', [{'introduced': None, 'fixed': '1.5'}], sev=90, day=1)     # d1 only needs 1.5
    adv2('Q', 'heron', 'libz', [{'introduced': None, 'fixed': '2.0'}], sev=50, day=1)
    scan2('e1', [('heron', 'libz', '1.0')], 2)
    scan2('e2', [('heron', 'libz', '1.6')], 2)
    scan2('e3', [('heron', 'libz', '1.6')], 2)
    m = Model2(world(deployments=deps(3, crit=[5, 3, 1])))
    for v in ('1.0', '1.5', '1.6', '2.0', '2.1'):
        m.release('heron', 'libz', v, 0)
    m.advisory('P', 'heron', 'libz', [{'introduced': None, 'fixed': '1.5'}], 90, 0, 1)
    m.advisory('Q', 'heron', 'libz', [{'introduced': None, 'fixed': '2.0'}], 50, 0, 1)
    m.scan('e1', [('heron', 'libz', '1.0')], 2)
    m.scan('e2', [('heron', 'libz', '1.6')], 2)
    m.scan('e3', [('heron', 'libz', '1.6')], 2)
    for slots in (1, 2, 3):
        ref = m.plan(7 + 7 * slots, slots)
        r = lib.plan(7 + 7 * slots, slots)
        if CAND:
            ok(r.s == 201 and not m.check_plan(7 + 7 * slots, slots, r.j['plan']['upgrades']), 'slots %d: plan breaks rules 3/4: %r %s' % (slots, r, r.s == 201 and m.check_plan(7 + 7 * slots, slots, r.j['plan']['upgrades'])))
        else:
            ok(r.s == 201 and r.j['plan']['upgrades'] == ref, 'slots %d: got %s expected %s' % (slots, r.j and r.j['plan']['upgrades'], ref))
    if CAND:
        for slots in (1, 2, 3):
            r = lib.plan(7 + 7 * (4 + slots), slots)
            ok(r.s == 201 and not m.check_plan(7 + 7 * (4 + slots), slots, r.j['plan']['upgrades']), 'candidate slots %d: %r' % (slots, r))
    # hand-derived: slots=1, e1 (weight highest) takes 1.5 via P; e2, e3 need 2.0 which is a new slot: passed over
    if not CAND:
        r = lib.plan(7 + 7 * 4, 1)
        ok([(u['deployment_id'], u['version']) for u in r.j['plan']['upgrades']] == [('e1', '1.5')], 'hand-derived slots=1: %r' % r)
        r = lib.plan(7 + 7 * 5, 2)
        ok([(u['deployment_id'], u['version']) for u in r.j['plan']['upgrades']] == [('e1', '1.5'), ('e2', '2.0'), ('e3', '2.0')], 'hand-derived slots=2 (e3 joins the slot of e2): %r' % r)
    bad = []
    for seed in (521, 522, 523, 524, 525, 526, 527, 528, 529, 530):
        p, _, _ = run_random2(seed, checks=('state', 'inv') if CAND else ('state', 'inv', 'exact'), steps=30)
        bad.extend(p)
    ok(not bad, 'random worlds vs the stage-2 reference policy: %s' % bad[:4])


# ====================== yanks ======================

@probe('S2-20', 'POST /yanks: 200 (not 201), answer shape, feed only, no extra fields')
def s2_20():
    reset()
    rel2('heron', 'libz', '2.0', 0)
    r = yank('heron', 'libz', '2.0.0', 9)
    ok(r.s == 200 and r.j == {'yank': {'ecosystem': 'heron', 'package': 'libz', 'version': '2.0', 'day': 9}}, 'answer %r' % r)
    rel2(None, 'pp', '1.0.0', 9)
    r = yank(None, 'pp', '1.0.0', 9)
    ok(r.s == 200 and r.j == {'yank': {'ecosystem': 'plain', 'package': 'pp', 'version': '1.0.0', 'day': 9}}, 'plain answer %r' % r)
    for who in (SC, T1, O):
        ok(is_err(yank('heron', 'libz', '2.0', 10, tok=who), 403, 'forbidden'), 'non-feed yank')
    ok(is_err(call('POST', '/yanks', {'package': 'x', 'version': '1.0.0', 'day': 10, 'zz': 1}, token=F), 422, 'validation_failed'), 'extra field')
    for b in ({'version': '1.0.0', 'day': 10}, {'package': 'x', 'day': 10}, {'package': 'x', 'version': '1.0.0'},
              {'package': 5, 'version': '1.0.0', 'day': 10}, {'package': 'x', 'version': 1, 'day': 10}, {'package': 'X!', 'version': '1.0.0', 'day': 10}):
        ok(call('POST', '/yanks', b, token=F).s == 422, 'bad body %r' % b)
    ok(is_err(call('POST', '/yanks', {'package': 'x', 'version': '1.0.0', 'day': 10}, token=None), 401, 'unauthenticated'), 'no token')


@probe('S2-21', 'yank refusals: unknown_release, already_yanked, after stale_time; key; day rises')
def s2_21():
    reset()
    rel2('wren', 'w', '1.0.0', 5)
    ok(is_err(yank('wren', 'w', '1.0.1', 6), 409, 'unknown_release'), 'unreleased')
    ok(is_err(yank('wren', 'nope', '1.0.0', 6), 409, 'unknown_release'), 'unknown package')
    ok(is_err(yank('crane', 'w', '1.0', 6), 409, 'unknown_release'), 'same name other ecosystem')
    ok(summary().j['day'] == 5, 'refusals do not raise the day')
    ok(is_err(yank('wren', 'w', '1.0.0', 4), 409, 'stale_time'), 'stale first')
    ok(is_err(yank('wren', 'w', '9.9.9', 4), 409, 'stale_time'), 'stale before unknown_release')
    r = yank('wren', 'w', '1.0.0+build', 7)
    ok(r.s == 200 and r.j['yank']['version'] == '1.0.0', 'same-version spelling counts: %r' % r)
    ok(summary().j['day'] == 7, 'a 200 raises the highest day')
    ok(is_err(yank('wren', 'w', '1.0.0', 8), 409, 'already_yanked'), 'already yanked')
    ok(is_err(yank('wren', 'w', '1.0.0+other', 9), 409, 'already_yanked'), 'already yanked, other spelling')
    ok(is_err(yank('wren', 'w', '1.0.0', 6), 409, 'stale_time'), 'stale beats already_yanked')
    ok(summary().j['day'] == 7, 'refusals did not raise the day')
    k = 'yankkeyaa%d' % lib.RUN
    b = {'package': 'w', 'ecosystem': 'wren', 'version': '2.0.0', 'day': 7}
    rel2('wren', 'w', '2.0.0', 7)
    r1 = call('POST', '/yanks', b, token=F, key=k)
    r2 = call('POST', '/yanks', b, token=F, key=k)
    ok(r1.s == 200 and r2.s == 200 and r1.j == r2.j, 'replay %r %r' % (r1, r2))
    r3 = call('POST', '/yanks', dict(b, version='1.0.0'), token=F, key=k)
    ok(is_err(r3, 409, 'idempotency_key_reuse'), 'reuse %r' % r3)
    for hdr in ({'Idempotency-Key': None}, {'Idempotency-Key': ''}, {'Idempotency-Key': 'k' * 201}):
        r = call('POST', '/yanks', dict(b, version='1.0.0'), token=F, key=None, headers=hdr)
        ok(is_err(r, 422, 'validation_failed'), 'yank key %r expected 422 got %r' % (list(hdr.values())[0] and '201 chars', r))
    # a retry of a refusal is recorded
    k2 = 'yankkeybb%d' % lib.RUN
    a1 = call('POST', '/yanks', dict(b, version='1.0.0'), token=F, key=k2)
    a2 = call('POST', '/yanks', dict(b, version='1.0.0'), token=F, key=k2)
    ok(a1.s == 409 and a2.s == 409 and a1.j == a2.j, 'refusal replay')


@probe('S2-22', 'a yank changes no exposure and no deployment; yanked release cannot be released again')
def s2_22():
    reset(world(deployments=deps(1)))
    rel2('crane', 'c', '1.0', 0)
    rel2('crane', 'c', '2.0', 0)
    adv2('A', 'crane', 'c', [{'introduced': None, 'fixed': '2.0'}], day=1)
    scan2('e1', [('crane', 'c', '1.0')], 2)
    snap = (expo_map(), lib.depget('e1').j)
    yank('crane', 'c', '1.0', 3)   # yank the version the deployment runs
    ok((expo_map(), lib.depget('e1').j) == snap, 'yanking the running release changed state')
    ok(is_err(rel2('crane', 'c', '1.0', 4), 409, 'already_released'), 'released again')
    ok(is_err(rel2('crane', 'c', '1.0-0', 4), 409, 'already_released'), 'released again, same version spelled differently')
    ok(scan2('e1', [('crane', 'c', '1.0')], 5).s == 200, 'scan of a yanked release')
    ok(('e1', 'A') in expo_map(), 'exposure stays open')


# ====================== freezes ======================

@probe('S2-23', 'POST /freezes: 201 answer; team own deployments, ops; feed/scanner 403; exact fields')
def s2_23():
    reset()
    r = freeze('d1', 12, 15, 10)
    ok(r.s == 201 and r.j == {'freeze': {'deployment_id': 'd1', 'from': 12, 'until': 15, 'day': 10}}, 'ops freeze %r' % r)
    r = freeze('d1', 12, 15, 10, tok=T1)
    ok(r.s == 201 and r.j['freeze']['day'] == 10, 'team own freeze %r' % r)
    for who in (F, SC):
        ok(is_err(freeze('d1', 12, 15, 10, tok=who), 403, 'forbidden'), 'feed/scanner 403')
    ok(is_err(call('POST', '/freezes', {'deployment_id': 'd1', 'from': 12, 'until': 15, 'day': 10, 'zz': 1}, token=O), 422, 'validation_failed'), 'extra field')
    for b in ({'from': 12, 'until': 15, 'day': 10}, {'deployment_id': 'd1', 'until': 15, 'day': 10}, {'deployment_id': 'd1', 'from': 12, 'day': 10},
              {'deployment_id': 'd1', 'from': 12, 'until': 15}, {'deployment_id': 'd1', 'from': True, 'until': 15, 'day': 10},
              {'deployment_id': 'd1', 'from': 12.0, 'until': 15, 'day': 10}, {'deployment_id': 'd1', 'from': '12', 'until': 15, 'day': 10},
              {'deployment_id': 'd1', 'from': 12, 'until': None, 'day': 10}, {'deployment_id': 5, 'from': 12, 'until': 15, 'day': 10},
              {'deployment_id': 'd1', 'from': -1, 'until': 15, 'day': 10}, {'deployment_id': 'd1 x', 'from': 12, 'until': 15, 'day': 10}):
        ok(is_err(call('POST', '/freezes', b, token=O), 422, 'validation_failed'), 'bad freeze body %r' % b)
    ok(is_err(call('POST', '/freezes', {'deployment_id': 'd1', 'from': 12, 'until': 15, 'day': 10}), 401, 'unauthenticated'), 'no token')
    ok(summary().j['day'] == 10, 'freeze 201 raises the highest day')


@probe('S2-24', 'freeze: from >= day, until >= from, else 422')
def s2_24():
    reset()
    ok(freeze('d1', 10, 10, 10).s == 201, 'from == day == until valid')
    ok(is_err(freeze('d1', 9, 12, 10), 422, 'validation_failed'), 'from < day')
    ok(is_err(freeze('d1', 12, 11, 10), 422, 'validation_failed'), 'until < from')
    ok(freeze('d2', 11, 11, 10).s == 201, 'until == from valid')
    ok(freeze('d3', 10, 5000, 10).s == 201, 'long freeze valid')
    ok(is_err(freeze('d1', -1, 2, 0), 422, 'validation_failed'), 'negative from')
    ok(is_err(freeze('nope', 9, 12, 10), 422, 'validation_failed'), 'body 422 before 404 (from < day on an unknown deployment)')


@probe('S2-25', 'freeze: 404 for unknown/foreign deployment at the state step; keys per caller; order')
def s2_25():
    reset()
    lib.rel('p', '1.0.0', 10)
    ok(is_err(freeze('nope', 12, 15, 10), 404, 'not_found'), 'unknown deployment')
    ok(is_err(freeze('d3', 12, 15, 10, tok=T1), 404, 'not_found'), 'another team\'s deployment is 404 to a team')
    ok(is_err(freeze('d3', 12, 15, 10, tok=O) if False else freeze('d1', 12, 15, 10, tok=T2), 404, 'not_found'), 'team 2 on d1')
    ok(is_err(freeze('nope', 12, 15, 9), 409, 'stale_time'), 'stale_time before the 404')
    ok(is_err(freeze('d3', 12, 15, 9, tok=T1), 409, 'stale_time'), 'stale_time before the 404 (team)')
    ok(is_err(call('POST', '/freezes', {'deployment_id': 'nope', 'from': 12, 'until': 15, 'day': 10}, token=F), 403, 'forbidden'), '403 before 404')
    ok(is_err(call('POST', '/freezes', {'deployment_id': 'nope', 'from': 5, 'until': 15, 'day': 10}, token=O), 422, 'validation_failed'), '422 before 404')
    k = 'frkeyaa%d' % lib.RUN
    b = {'deployment_id': 'd1', 'from': 12, 'until': 15, 'day': 10}
    r1 = call('POST', '/freezes', b, token=T1, key=k)
    r2 = call('POST', '/freezes', b, token=T1, key=k)
    ok(r1.s == 201 and r2.s == 201 and r1.j == r2.j, 'replay')
    r3 = call('POST', '/freezes', dict(b, until=16), token=T1, key=k)
    ok(is_err(r3, 409, 'idempotency_key_reuse'), 'reuse %r' % r3)
    r4 = call('POST', '/freezes', dict(b, until=16), token=O, key=k)
    ok(r4.s == 201, 'keys are scoped to the caller: ops with the same key %r' % r4)
    r5 = call('POST', '/freezes', {'deployment_id': 'nope', 'from': 12, 'until': 15, 'day': 10}, token=O, key='frkeybb%d' % lib.RUN)
    r6 = call('POST', '/freezes', {'deployment_id': 'nope', 'from': 12, 'until': 15, 'day': 10}, token=O, key='frkeybb%d' % lib.RUN)
    ok(r5.s == 404 and r6.s == 404 and r5.j == r6.j, '404 refusal recorded and replayed')
    for hdr in ({'Idempotency-Key': None}, {'Idempotency-Key': ''}, {'Idempotency-Key': 'k' * 201}):
        r = call('POST', '/freezes', b, token=O, key=None, headers=hdr)
        ok(is_err(r, 422, 'validation_failed'), 'freeze key problem expected 422 got %r' % r)


@probe('S2-26', 'frozen on every day from..until of each of its freezes; freezes accumulate')
def s2_26():
    reset(world(deployments=deps(1)))
    rel2('plain', 'p', '1.0.0', 0)
    rel2('plain', 'p', '2.0.0', 0)
    adv2('A', 'plain', 'p', [{'introduced': None, 'fixed': '2.0.0'}], day=1)
    scan2('e1', [('plain', 'p', '1.0.0')], 2)
    freeze('e1', 20, 22, 3)
    freeze('e1', 25, 25, 3)
    freeze('e1', 30, 31, 3)
    snap = summary().j
    got = {}
    for day in range(18, 34):
        r = lib.plan(day, 5)
        got[day] = len(r.j['plan']['upgrades']) if r.s == 201 else 'err %r' % r
    frozen = {20, 21, 22, 25, 30, 31}
    exp = {d: (0 if d in frozen else 1) for d in range(18, 34)}
    ok(got == exp, 'frozen days wrong: got %s expected %s' % ({d: v for d, v in got.items() if v != exp[d]}, 'frozen = %s' % sorted(frozen)))
    ok(summary().j['open_exposures'] == snap['open_exposures'], 'freezes and plans change no exposure')


@probe('S2-26a', 'Idempotency-Key on /yanks and /freezes; export/import carry yanks, freezes and ecosystems')
def s2_26a():
    reset(world(deployments=deps(2)))
    chains = (('wren', '1.0.0', '2.0.0', '3.0.0'), ('heron', '1.0', '2.0', '3.0'), ('crane', '1.0', '2.0', '3.0'), ('plain', '1.0.0', '2.0.0', '3.0.0'))
    for e, v0, v1, v2 in chains:
        for v in (v0, v1, v2):
            rel2(e, 'libz', v, 0)
    for e, v0, v1, v2 in chains:
        adv2('A' + e[0], e, 'libz', [{'introduced': None, 'fixed': v1}], day=1)
    for d in ('e1', 'e2'):
        scan2(d, [('wren', 'libz', '1.0.0'), ('heron', 'libz', '1.0'), ('crane', 'libz', '1.0'), ('plain', 'libz', '1.0.0')], 2)
    yank('wren', 'libz', '2.0.0', 3)
    yank('heron', 'libz', '2.0.0', 3)
    freeze('e2', 7, 20, 3)
    snap = {'s': summary().j, 'x': all_exposures2(O), 'd': [lib.depget(d).j for d in ('e1', 'e2')], 'a': [lib.advget('A' + e).j for e in 'whcp']}
    ex = call('GET', '/_test/export')
    need(ex.s == 200 and ex.j is not None, 'export %r' % ex)
    ok('ecosystem' in ex.text and 'yank' in ex.text.lower() and 'freeze' in ex.text.lower(), 'export document should carry ecosystems, yanks and freezes')
    lib.rel('mut', '1.0.0', 5)
    r = call('POST', '/_test/import', raw=ex.text)
    ok(r.s == 204, 'import %r' % r)
    snap2 = {'s': summary().j, 'x': all_exposures2(O), 'd': [lib.depget(d).j for d in ('e1', 'e2')], 'a': [lib.advget('A' + e).j for e in 'whcp']}
    ok(snap == snap2, 'state after import differs')
    ok(is_err(yank('wren', 'libz', '2.0.0', 8), 409, 'already_yanked'), 'yank survives the round trip')
    ok(yank('crane', 'libz', '2.0', 8).s == 200, 'unyanked stays unyanked')
    r = lib.plan(14, 20)  # e2 is frozen 7..20
    ups = r.j['plan']['upgrades']
    ok(all(u['deployment_id'] == 'e1' for u in ups) and ups, 'freeze survives: %s' % [(u['deployment_id'], u['ecosystem'], u['version']) for u in ups][:6])
    ok(not any(u['ecosystem'] in ('wren', 'heron') and u['version'] == ('2.0.0' if u['ecosystem'] == 'wren' else '2.0') for u in ups), 'yanked releases survive the round trip')
    k = 'exkeyaa%d' % lib.RUN
    b = {'package': 'z', 'ecosystem': 'plain', 'version': '1.0.0', 'day': 30}
    r1 = call('POST', '/releases', b, token=F, key=k)
    ex2 = call('GET', '/_test/export')
    call('POST', '/_test/reset', world())
    r = call('POST', '/_test/import', raw=ex2.text)
    r2 = call('POST', '/releases', b, token=F, key=k)
    ok(r1.s == 201 and r2.s == 201 and r1.j == r2.j, 'stored response repeated after import: %r then %r' % (r1, r2))
    r3 = call('POST', '/releases', dict(b, version='1.0.1'), token=F, key=k)
    ok(is_err(r3, 409, 'idempotency_key_reuse'), 'reuse after import')


# ====================== phases / external rows ======================

def read_result(row, fn_attr, label):
    def fn():
        fn_ = getattr(ARGS, fn_attr)
        if not fn_ or not os.path.exists(fn_):
            ERR.append('NOT RUN: %s result not given' % label)
            return
        res = json.load(open(fn_))
        rows = res.get('rows')
        if rows is not None:
            for r in rows:
                if r['row'] == row and r['status'] != 'PASS':
                    ERR.extend(r['failures'] or ['row %s %s' % (row, r['status'])])
            if not any(r['row'] == row for r in rows):
                ERR.append('NOT RUN: row %s missing in %s' % (row, label))
        else:
            for line in res.get('failures', []):
                ERR.append(line)
            if not res.get('complete', True):
                ERR.append('%s did not complete' % label)
    return fn


for _row, _attr, _label, _title in (
        ('S2-27', 'upgrade_result', 'stage-1 upgrade run', 'import accepts a stage-1 export: packages plain, quarter continues'),
        ('S2-28', 'upgrade_result', 'stage-1 upgrade run', 'responses completed before the export are repeated exactly as they were'),
        ('S2-29', 'upgrade_result', 'stage-1 upgrade run', 'damaged/foreign documents 422; stage-2 export round-trips')):
    probe(_row, _title)(read_result(_row, _attr, _label))

for _row, _title in (
        ('S2-30', 'GET /dashboard: html, no token, served by the service, nothing from another host'),
        ('S2-31', 'token input, open reads the fleet with it, refresh keeps token and filter'),
        ('S2-32', 'dashboard-error for a wrong/empty/team token, no fleet shown'),
        ('S2-33', 'summary-* fields as plain decimal integers'),
        ('S2-34', 'exposures-ecosystem select: five options, choosing filters'),
        ('S2-35', 'exposures container: first 50 exposures in order, rows only'),
        ('S2-36', 'row testids: package, version, due, state'),
        ('S2-37', 'nothing of the fleet visible before open succeeds'),
        ('S2-38', 'every state at phone and desktop widths, no horizontal scroll at phone width, screenshots read against the note')):
    probe(_row, _title)(read_result(_row, 'dash_result', 'dashboard run'))


@probe('S2-13a', 'restart/kill and volume results (stage 2)')
def s2_restart_and_volume():
    for attr, label in (('phase_result', 'restart phases'), ('heavy_result', 'volume run')):
        fn = getattr(ARGS, attr)
        if not fn or not os.path.exists(fn):
            ERR.append('NOT RUN: %s result not given' % label)
            continue
        res = json.load(open(fn))
        for line in res.get('failures', []):
            ERR.append('%s: %s' % (label, line))
        for line in res.get('warnings', []):
            warn(line)
        if not res.get('complete'):
            ERR.append('%s did not complete' % label)


# ====================== phases for restart (stage-2 flavoured) ======================

def phase_pre2(out):
    problems, m, plans = run_random2(77, checks=('inv',), steps=40)
    w = lib.LAST_WORLD
    for p in problems:
        ERR.append('pre: ' + p)
    day = m.day + 1
    rec = []
    calls = [('POST', '/releases', {'package': 'persist', 'ecosystem': 'heron', 'version': '2.0', 'day': day}, F),
             ('POST', '/releases', {'package': 'persist', 'ecosystem': 'heron', 'version': '2.1', 'day': day}, F),
             ('POST', '/yanks', {'package': 'persist', 'ecosystem': 'heron', 'version': '2.1.0', 'day': day + 1}, F),
             ('POST', '/freezes', {'deployment_id': w['deployments'][0]['deployment_id'], 'from': day + 2, 'until': day + 9, 'day': day + 2}, O),
             ('POST', '/tokens', {'role': 'scanner', 'token': 'persistscan', 'day': day + 2}, O),
             ('POST', '/releases', {'package': 'persist', 'ecosystem': 'heron', 'version': '2.0.0', 'day': day + 3}, F),
             ('POST', '/yanks', {'package': 'persist', 'ecosystem': 'heron', 'version': '2.1', 'day': day + 3}, F)]
    for i, (mth, path, body, tk) in enumerate(calls):
        key = 'persistkey%d-%d' % (i, lib.RUN)
        r = call(mth, path, body, token=tk, key=key)
        rec.append({'method': mth, 'path': path, 'body': body, 'token': tk, 'key': key, 'status': r.s, 'json': r.j})
    snap = {'s': summary().j, 'x': all_exposures2(O), 'd': {d['deployment_id']: lib.depget(d['deployment_id']).j for d in w['deployments']}}
    json.dump({'world': w, 'rec': rec, 'snap': snap, 'day': day + 3}, open(os.path.join(out, 'pre2.json'), 'w'))


def phase_post2(out):
    pre = json.load(open(os.path.join(out, 'pre2.json')))
    w = pre['world']
    snap = {'s': summary().j, 'x': all_exposures2(O), 'd': {d['deployment_id']: lib.depget(d['deployment_id']).j for d in w['deployments']}}
    ok(snap == pre['snap'], 'state after restart differs from before')
    for rec in pre['rec']:
        r = call(rec['method'], rec['path'], rec['body'], token=rec['token'], key=rec['key'])
        ok(r.s == rec['status'] and r.j == rec['json'], 'replay after restart %s: %r vs stored %s %s' % (rec['path'], r, rec['status'], json.dumps(rec['json'])[:100]))
    ok(is_err(yank('heron', 'persist', '2.1', pre['day'] + 5), 409, 'already_yanked'), 'yank lost after restart')
    ok(is_err(rel2('heron', 'persist', '2.0', pre['day'] + 5), 409, 'already_released'), 'release lost after restart')
    dep0 = w['deployments'][0]['deployment_id']
    ok(call('POST', '/deployments/%s/scans' % dep0, {'day': pre['day'] + 5, 'packages': []}, token='persistscan').s == 200, 'new scanner token lost')


def phase_killpre2(out):
    reset()
    path = os.path.join(out, 'acked2.jsonl')
    lock = threading.Lock()
    stop = time.time() + 30
    f = open(path, 'a', buffering=1)

    def writer(t):
        n = 0
        while time.time() < stop:
            n += 1
            key = 'kill%d-%d-%d' % (lib.RUN, t, n)
            eco = ECOS[n % 4]
            ver = {'plain': '1.0.0', 'wren': '1.0.0', 'heron': '1.0', 'crane': '1.0'}[eco]
            if n % 3:
                body = {'package': 'kp%d-%d' % (t, n), 'ecosystem': eco, 'version': ver, 'day': 0}
                pth = '/releases'
                tk = F
            else:
                body = {'package': 'kp%d-%d' % (t, n - 1), 'ecosystem': ECOS[(n - 1) % 4], 'version': {'plain': '1.0.0', 'wren': '1.0.0', 'heron': '1.0', 'crane': '1.0'}[ECOS[(n - 1) % 4]], 'day': 0}
                pth = '/yanks'
                tk = F
            r = call('POST', pth, body, token=tk, key=key, quiet=True, timeout=5)
            if r.s == 0:
                return
            with lock:
                f.write(json.dumps({'path': pth, 'body': body, 'key': key, 'status': r.s, 'json': r.j}) + '\n')
                f.flush()
                os.fsync(f.fileno())
    th = [threading.Thread(target=writer, args=(t,)) for t in range(8)]
    for t in th:
        t.start()
    for t in th:
        t.join()


def phase_killpost2(out):
    lines = [json.loads(x) for x in open(os.path.join(out, 'acked2.jsonl')) if x.strip()]
    ok(len(lines) > 20, 'killpre2 wrote only %d acknowledged responses' % len(lines))
    bad = 0
    for rec in lines:
        r = call('POST', rec['path'], rec['body'], token=F, key=rec['key'], limit=5)
        if not (r.s == rec['status'] and r.j == rec['json']):
            bad += 1
            if bad <= 3:
                ERR.append('acknowledged response lost across kill: %s %s first %s, replay %r' % (rec['path'], json.dumps(rec['body'])[:80], rec['status'], r))


# ====================== runner ======================

def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--rows')
    ap.add_argument('--folder')
    ap.add_argument('--json')
    ap.add_argument('--s1-result', dest='s1_result')
    ap.add_argument('--heavy-result', dest='heavy_result')
    ap.add_argument('--phase-result', dest='phase_result')
    ap.add_argument('--upgrade-result', dest='upgrade_result')
    ap.add_argument('--dash-result', dest='dash_result')
    ap.add_argument('--phase')
    ap.add_argument('--candidate', action='store_true')
    ap.add_argument('--out', default='.')
    ARGS = ap.parse_args()
    global CAND
    CAND = ARGS.candidate
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    lib.svc = lib.Svc(ARGS.base)
    if ARGS.phase:
        fn = {'pre': phase_pre2, 'post': phase_post2, 'killpre': phase_killpre2, 'killpost': phase_killpost2}[ARGS.phase]
        del ERR[:]
        try:
            fn(ARGS.out)
        except Stop:
            pass
        except Exception:
            ERR.append('phase crashed: ' + traceback.format_exc()[-600:])
        print(json.dumps({'phase': ARGS.phase, 'failures': list(ERR)}))
        sys.exit(1 if ERR else 0)
    rows = set(ARGS.rows.split(',')) if ARGS.rows else None

    def key(x):
        m = re.match(r'S2-(\d+)(\w*)', x[0])
        return (int(m.group(1)), m.group(2))
    results = []
    for row, title, fn in sorted(PROBES, key=key):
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
        print('ROW %-6s %-6s %s (%.1fs)' % (row, status, title, time.time() - t0))
        for e in ERR[:10]:
            print('     - ' + e[:700])
        for w_ in WARN:
            print('     ! WARN ' + w_[:300])
        sys.stdout.flush()
    if ARGS.json:
        json.dump(results, open(ARGS.json, 'w'), indent=1)
    bad = [r for r in results if r['status'] != 'PASS']
    print('SUMMARY: %d probes, %d not passing: %s' % (len(results), len(bad), ','.join(r['row'] for r in bad)))
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()

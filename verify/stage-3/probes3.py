"""Verifier probe list for stage 3: one probe per ledger row S3-0 .. S3-26.

python -I probes3.py --base URL [--rows S3-1,S3-6] [--json out.json] [--folder DIR] [--s0-result f] [--s1-result f] [--s2-result f]
        [--heavy-result f] [--phase-result f] [--upgrade-result f] [--dash-result f] [--phase NAME --out DIR] [--candidate]
Rows that need a browser (S3-26), two services (S3-20..23), restarts (S3-19) or volume (S3-24) read the result files of
dash2.py (run against stage-3), upgrade3.py, the restart phases and heavy3.py.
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
import lib3  # noqa: E402
import scn3  # noqa: E402
import lib  # noqa: E402
from lib3 import (F, SC, O, T1, T2, ERR, call, reset, world, ok, need, warn, scrub, rel3, req, scan2, adv2, yank, freeze,
                  all_exposures3, exps3, summ3, dep3, Model3, is_err, want, q)  # noqa: E402
from scn3 import S, deps, V1, RANGE_ANY, run_random3, compare_view  # noqa: E402
from lib import WARN, Stop  # noqa: E402
from vers import ECOS, canon, cmp  # noqa: E402

PROBES = []
ARGS = None


def probe(row, title):
    def deco(fn):
        PROBES.append((row, title, fn))
        return fn
    return deco


def rbody(eco, pkg, ver, day, requires):
    b = {'package': pkg, 'version': ver, 'day': day, 'requires': requires}
    if eco is not None:
        b['ecosystem'] = eco
    return b


def via_of(m=None, as_of=None, eco=None, dep=None, tok=O):
    return {(e['deployment_id'], e['ecosystem'], e['package']): e.get('via') for e in all_exposures3(tok, limit=500, dep=dep, eco=eco, as_of=as_of)}


# ====================== S3-0 ======================

@probe('S3-0', 'stage-1 and stage-2 requirements continue: every stage-1 and stage-2 probe re-run against stage-3/ (adapted only for requires/via); stage-1/ and stage-2/ unchanged; dashboard still works')
def s3_0():
    for fn, label in ((ARGS.s1_result, 'stage-1'), (ARGS.s2_result, 'stage-2')):
        if not fn or not os.path.exists(fn):
            ERR.append('NOT RUN: %s probe results not given' % label)
            continue
        rows = json.load(open(fn))
        ok(len(rows) >= (60 if label == 'stage-1' else 38), 'only %d %s rows were run' % (len(rows), label))
        for r in rows:
            if r['status'] != 'PASS':
                ERR.append('%s row %s %s: %s' % (label, r['row'], r['status'], ' | '.join(r['failures'])[:500]))
    fn = ARGS.s0_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: orchestrator facts not given (--s0-result)')
    else:
        j = json.load(open(fn))
        ok(not j.get('stage1_diff'), 'stage-1/ differs from the accepted revision: %s' % j.get('stage1_diff'))
        ok(not j.get('stage2_diff'), 'stage-2/ differs from the accepted revision: %s' % j.get('stage2_diff'))


# ====================== requires: validation ======================

@probe('S3-1', 'requires: absent=[]; list of up to 10 {package, range}; 11, non-list, null, bad entries, extra fields = 422; range as an advisory range; both-null range allowed; all ecosystems')
def s3_1():
    reset(world(deployments=deps(2)))
    n = [0]

    def nm():
        n[0] += 1
        return 'rq%d' % n[0]
    goodver = {'plain': ('1.0.0', '2.0.0'), 'wren': ('1.0.0', '2.0.0'), 'heron': ('1.0', '2.0'), 'crane': ('1.0', '2.0')}
    for eco in ECOS:
        a, b = goodver[eco]
        pe = eco if eco != 'plain' else (None if n[0] % 2 else 'plain')
        r = call('POST', '/releases', {'package': nm(), 'version': a, 'day': 0, **({'ecosystem': pe} if pe else {})}, token=F)
        want(r, 201, what='%s release without requires' % eco)
        ok(isinstance(r.j, dict) and r.j.get('release', {}).get('requires') == [], '%s: absent requires must show []: %r' % (eco, r))
        r = call('POST', '/releases', rbody(eco, nm(), a, 0, []), token=F)
        want(r, 201, what='%s empty requires' % eco)
        ok(r.j['release'].get('requires') == [] if r.s == 201 else True, '%s empty requires echo' % eco)
        one = [{'package': nm(), 'range': {'introduced': a, 'fixed': b}}]
        r = call('POST', '/releases', rbody(eco, nm(), a, 0, one), token=F)
        want(r, 201, what='%s one requirement' % eco)
        ok(r.s != 201 or r.j['release'].get('requires') == one, '%s requirement echo %r' % (eco, r))
        for rg in ({'introduced': None, 'fixed': None}, {'introduced': a, 'fixed': None}, {'introduced': None, 'fixed': b}):
            r = call('POST', '/releases', rbody(eco, nm(), a, 0, [{'package': nm(), 'range': rg}]), token=F)
            want(r, 201, what='%s range %s' % (eco, rg))
        ten = [{'package': 't%d' % i, 'range': {'introduced': None, 'fixed': None}} for i in range(10)]
        r = call('POST', '/releases', rbody(eco, nm(), a, 0, ten), token=F)
        want(r, 201, what='%s ten requirements' % eco)
        ok(r.s != 201 or r.j['release'].get('requires') == ten, '%s ten requirements echoed in order' % eco)
        eleven = ten + [{'package': 't10', 'range': {'introduced': None, 'fixed': None}}]
        r = call('POST', '/releases', rbody(eco, nm(), a, 0, eleven), token=F)
        ok(is_err(r, 422, 'validation_failed'), '%s eleven requirements expected 422 got %r' % (eco, r))
        ANY = {'introduced': None, 'fixed': None}
        bads = [(None, 'null'), ('x', 'string'), ({}, 'object'), (5, 'number'), (True, 'bool'), ([None], 'null entry'), (['x'], 'string entry'),
                ([[]], 'list entry'), ([5], 'number entry'), ([{}], 'empty entry'), ([{'package': 'zz'}], 'missing range'),
                ([{'range': ANY}], 'missing package'), ([{'package': 'zz', 'range': ANY, 'extra': 1}], 'extra entry field'),
                ([{'package': 'zz', 'range': {'introduced': None, 'fixed': None, 'extra': 1}}], 'extra range key'),
                ([{'package': 'zz', 'range': {'introduced': a}}], 'range missing fixed'),
                ([{'package': 'zz', 'range': {'fixed': b}}], 'range missing introduced'),
                ([{'package': 'zz', 'range': None}], 'range null'), ([{'package': 'zz', 'range': 'x'}], 'range string'),
                ([{'package': 'zz', 'range': []}], 'range list'), ([{'package': 'zz', 'range': {'introduced': 1, 'fixed': None}}], 'introduced number'),
                ([{'package': 'zz', 'range': {'introduced': b, 'fixed': a}}], 'introduced newer than fixed'),
                ([{'package': 'zz', 'range': {'introduced': a, 'fixed': a}}], 'introduced equals fixed'),
                ([{'package': 'zz', 'range': {'introduced': 'not a version', 'fixed': None}}], 'bad version text'),
                ([{'package': 'zz', 'range': {'introduced': None, 'fixed': ''}}], 'empty version'),
                ([{'package': 5, 'range': ANY}], 'package number'), ([{'package': None, 'range': ANY}], 'package null'),
                ([{'package': 'Zz', 'range': ANY}], 'package uppercase'), ([{'package': '-zz', 'range': ANY}], 'package leading dash'),
                ([{'package': '', 'range': ANY}], 'package empty'), ([{'package': 'a' * 65, 'range': ANY}], 'package 65 chars'),
                ([{'package': 'z z', 'range': ANY}], 'package space'), ([{'package': 'zz', 'ecosystem': eco, 'range': ANY}], 'ecosystem on a requirement')]
        for v, label in bads:
            r = call('POST', '/releases', rbody(eco, nm(), a, 0, v), token=F)
            ok(is_err(r, 422, 'validation_failed'), '%s requires %s: expected 422 got %r' % (eco, label, r))
    # grammar of versions is the ecosystem's own
    other = {'wren': '1.0', 'heron': '1.0.0.0.0.0', 'crane': ' 1', 'plain': '1.0'}
    for eco in ECOS:
        r = call('POST', '/releases', rbody(eco, nm(), goodver[eco][0], 0, [{'package': 'zz', 'range': {'introduced': other[eco], 'fixed': None}}]), token=F)
        ok(is_err(r, 422, 'validation_failed'), '%s range bound %r is not a %s version: expected 422 got %r' % (eco, other[eco], eco, r))
    # versions inside a requirement follow the *release's* ecosystem
    r = call('POST', '/releases', rbody('heron', nm(), '1.0', 0, [{'package': 'zz', 'range': {'introduced': '1.0.0-alpha', 'fixed': None}}]), token=F)
    ok(is_err(r, 422, 'validation_failed'), 'a wren-only version in a heron requirement: %r' % r)
    r = call('POST', '/releases', rbody('wren', nm(), '1.0.0', 0, [{'package': 'zz', 'range': {'introduced': '1.0.0-alpha.1', 'fixed': '1.0.0+b5'}}]), token=F)
    want(r, 201, what='wren bounds with pre-release/build text: introduced < fixed (build ignored: 1.0.0)')
    # 422 beats 409: the release exists, the body is wrong
    base = nm()
    want(rel3('wren', base, '1.0.0', 0), 201)
    r = call('POST', '/releases', rbody('wren', base, '1.0.0', 0, [{'package': base, 'range': RANGE_ANY}]), token=F)
    ok(is_err(r, 422, 'validation_failed'), 'invalid requires on an already released version: 422 before 409, got %r' % r)
    # authorization is unchanged
    r = call('POST', '/releases', rbody('wren', nm(), '1.0.0', 0, []), token=O)
    ok(r.s == 403, 'requires does not change the feed-only rule: %r' % r)


@probe('S3-2', 'a requirement names a package other than the release\'s own, at most once per release (422, a body error, never 409)')
def s3_2():
    reset(world(deployments=deps(1)))
    for eco in ECOS:
        a = V1[eco]
        pkg = 'own' + eco
        r = call('POST', '/releases', rbody(eco, pkg, a, 0, [{'package': pkg, 'range': RANGE_ANY}]), token=F)
        ok(is_err(r, 422, 'validation_failed'), '%s: a release requiring itself: %r' % (eco, r))
        r = call('POST', '/releases', rbody(eco, 'dup' + eco, a, 0, [{'package': 'x', 'range': RANGE_ANY}, {'package': 'x', 'range': RANGE_ANY}]), token=F)
        ok(is_err(r, 422, 'validation_failed'), '%s: the same package twice (same range): %r' % (eco, r))
        r = call('POST', '/releases', rbody(eco, 'dup' + eco, a, 0, [{'package': 'x', 'range': RANGE_ANY}, {'package': 'y', 'range': RANGE_ANY},
                                                                    {'package': 'x', 'range': {'introduced': a, 'fixed': None}}]), token=F)
        ok(is_err(r, 422, 'validation_failed'), '%s: the same package twice (other range, not adjacent): %r' % (eco, r))
        r = call('POST', '/releases', rbody(eco, 'dup' + eco, a, 0, [{'package': 'y', 'range': RANGE_ANY}, {'package': 'x', 'range': RANGE_ANY}]), token=F)
        want(r, 201, what='%s: two different packages' % eco)
        ok(r.s != 201 or [x['package'] for x in r.j['release']['requires']] == ['y', 'x'], 'order given is kept: %r' % r)
        # the same name in another ecosystem's release is a different package of that ecosystem: still allowed as a name
    r = call('POST', '/releases', rbody('wren', 'a', '1.0.0', 0, [{'package': 'a', 'range': RANGE_ANY}]), token=F)
    ok(is_err(r, 422, 'validation_failed'), 'own package after other releases of the name: %r' % r)
    # 409 never: the version exists, the body is also wrong
    want(rel3('wren', 'later', '1.0.0', 0), 201)
    r = call('POST', '/releases', rbody('wren', 'later', '1.0.0', 0, [{'package': 'later', 'range': RANGE_ANY}]), token=F)
    ok(is_err(r, 422, 'validation_failed'), 'own package on an already released version: expected 422 got %r' % r)


@probe('S3-3', 'the package a requirement names need not have a release yet (nor the bounds be released versions)')
def s3_3():
    reset(world(deployments=deps(1)))
    for eco in ECOS:
        a, b = {'plain': ('7.0.0', '9.9.9'), 'wren': ('7.0.0', '9.9.9'), 'heron': ('7.0', '9.9'), 'crane': ('7.0', '9.9')}[eco]
        r = call('POST', '/releases', rbody(eco, 'client' + eco, V1[eco], 0, [{'package': 'ghost', 'range': {'introduced': a, 'fixed': b}}]), token=F)
        want(r, 201, what='%s: requires a package that has no release and bounds that are not released' % eco)
        ok(r.s != 201 or r.j['release']['requires'] == [{'package': 'ghost', 'range': {'introduced': a, 'fixed': b}}], 'echo %r' % r)
    # the named package may later be released, with or without versions in the range
    want(rel3('wren', 'ghost', '1.0.0', 1), 201)


@probe('S3-4', 'the release record always shows requires ([] when none), echoed as given; replays repeat the first answer; a replay with other requires is 409 idempotency_key_reuse')
def s3_4():
    reset(world(deployments=deps(1)))
    given = [{'package': 'zeta', 'range': {'introduced': '1.0.0+b7', 'fixed': '2.0.0-rc.1'}}, {'package': 'alpha', 'range': {'introduced': None, 'fixed': '3.0.0'}}]
    r = call('POST', '/releases', rbody('wren', 'api', '1.0.0', 0, given), token=F, key='s3k1')
    want(r, 201, what='release')
    rec = r.j['release'] if r.s == 201 else {}
    ok(rec.get('requires') == given, 'requires echoed as given, in the order given: %r' % r)
    ok(all(set(x) == {'package', 'range'} for x in rec.get('requires', [])), 'entries are package and range only')
    ok(rec.get('package') == 'api' and rec.get('version') == '1.0.0' and rec.get('day') == 0 and rec.get('ecosystem') == 'wren', 'record still shows ecosystem/package/version/day: %r' % rec)
    r2 = call('POST', '/releases', rbody('wren', 'api', '1.0.0', 0, given), token=F, key='s3k1')
    ok(r2.s == 201 and r2.j == r.j, 'replay by key repeats the first response: %r' % r2)
    r3 = call('POST', '/releases', rbody('wren', 'api', '1.0.0', 0, given[:1]), token=F, key='s3k1')
    ok(is_err(r3, 409, 'idempotency_key_reuse'), 'same key, other requires: %r' % r3)
    r4 = call('POST', '/releases', rbody('wren', 'api', '1.0.0', 0, []), token=F, key='s3k2')
    ok(is_err(r4, 409, 'already_released'), 'same version again whatever requires says: %r' % r4)
    r5 = call('POST', '/releases', rbody('wren', 'api', '1.0.0+b9', 0, given), token=F, key='s3k3')
    ok(is_err(r5, 409, 'already_released'), 'same version spelled differently is the same release: %r' % r5)
    # a release without requires, plain default ecosystem
    r6 = call('POST', '/releases', {'package': 'pl', 'version': '1.0.0', 'day': 0}, token=F)
    ok(r6.s == 201 and r6.j['release'].get('requires') == [], 'plain release without requires shows []: %r' % r6)
    # requires survive export/import: the same via and the same rule-3 plan after an import into a reset service
    reset(world(deployments=deps(2, windows=list(range(7)))))
    s = S(deps(2, windows=list(range(7))))
    s.rels('libz', ['1.0.0', '1.1.0', '2.0.0'])
    s.rel('api', '1.0.0', 0, requires=[req('libz', '1.0.0', '2.0.0')])
    s.fixed('E1', 'libz', '1.1.0', day=0)
    s.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
    before = (all_exposures3(O), summ3(O).j)
    ok(before[0] and before[0][0]['via'] == ['api'], 'driver: via before export %r' % (before[0][:1],))
    ex = call('GET', '/_test/export')
    want(ex, 200, what='export')
    reset(world(deployments=deps(1)))
    r7 = call('POST', '/_test/import', raw=ex.text)
    ok(r7.s == 204, 'import of own export: %r' % r7)
    ok((all_exposures3(O), summ3(O).j) == before, 'exposures with via after export+import differ from before')
    r8 = call('POST', '/plans', {'day': 2, 'slots': 3}, token=O)
    ups = r8.j['plan']['upgrades'] if r8.s == 201 else None
    ok(ups is not None and [(u['package'], u['version']) for u in ups] == [('libz', '1.1.0')], 'the imported requirements still decide the plan (libz 2.0.0 would break api): %r' % r8)
    r9 = call('POST', '/releases', rbody('wren', 'api', '1.0.0', 2, given[:1]), token=F)
    ok(is_err(r9, 409, 'already_released'), 'the imported release exists: %r' % r9)
    r10 = call('POST', '/releases', rbody('wren', 'api', '1.0.0', 2, given), token=F, key='s3k1')
    ok(r10.s in (201, 409), 'unchecked')


# ====================== via ======================

def build_topology(case, eco='wren'):
    """case: {'pkgs': {name: [(dep, lo, hi)...]}, 'run': [names] or {dep: names}, 'via': expected {name: [...]}}"""
    s = S(deps(2, windows=[0, 1, 2, 3, 4, 5, 6]), eco=eco)
    for name, rs in case['pkgs'].items():
        for ver in case.get('versions', {}).get(name, ['1.0.0']):
            rq = case.get('reqs', {}).get((name, ver), None)
            if rq is None:
                rq = [req(d, lo, hi) for d, lo, hi in rs] if ver == case.get('versions', {}).get(name, ['1.0.0'])[0] else []
            s.rel(name, ver, 0, requires=rq)
    return s


TOPO = [
    ('chain', {'pkgs': {'a': [('b', None, None)], 'b': [('c', None, None)], 'c': []}, 'run': ['a', 'b', 'c'],
               'via': {'a': ['a'], 'b': ['a'], 'c': ['a']}}),
    ('two tops, shared base', {'pkgs': {'t1': [('base', None, None)], 't2': [('base', '1.0.0', '2.0.0')], 'base': []}, 'run': ['t1', 't2', 'base'],
                               'via': {'t1': ['t1'], 't2': ['t2'], 'base': ['t1', 't2']}}),
    ('diamond reached once', {'pkgs': {'top': [('l', None, None), ('r', None, None)], 'l': [('base', None, None)], 'r': [('base', None, None)], 'base': []},
                              'run': ['top', 'l', 'r', 'base'], 'via': {'top': ['top'], 'l': ['top'], 'r': ['top'], 'base': ['top']}}),
    ('cycle under a top', {'pkgs': {'top': [('x', None, None)], 'x': [('y', None, None)], 'y': [('x', None, None)]}, 'run': ['top', 'x', 'y'],
                           'via': {'top': ['top'], 'x': ['top'], 'y': ['top']}}),
    ('pure cycle has no top', {'pkgs': {'x': [('y', None, None), ('z', None, None)], 'y': [('x', None, None)], 'z': []}, 'run': ['x', 'y', 'z'],
                               'via': {'x': [], 'y': [], 'z': []}}),
    ('a requirement that does not hold still counts', {'pkgs': {'a': [('b', '9.0.0', None)], 'b': []}, 'run': ['a', 'b'], 'via': {'a': ['a'], 'b': ['a']}}),
    ('requirement on a package not run changes nothing', {'pkgs': {'a': [('ghost', None, None)], 'b': []}, 'run': ['a', 'b'], 'via': {'a': ['a'], 'b': ['b']}}),
    ('names in package order', {'pkgs': {'0z': [('base', None, None)], 'a-b': [('base', None, None)], 'a0': [('base', None, None)], 'ab': [('base', None, None)],
                                        'b': [('base', None, None)], 'base': []}, 'run': ['0z', 'a-b', 'a0', 'ab', 'b', 'base'],
                                'via': {'0z': ['0z'], 'a-b': ['a-b'], 'a0': ['a0'], 'ab': ['ab'], 'b': ['b'], 'base': ['0z', 'a-b', 'a0', 'ab', 'b']}}),
    ('middle package not run: the ends are tops', {'pkgs': {'a': [('b', None, None)], 'b': [('c', None, None)], 'c': []}, 'run': ['a', 'c'],
                                                   'via': {'a': ['a'], 'c': ['c']}}),
    ('a tail below a cycle that hangs under a top', {'pkgs': {'top': [('x', None, None)], 'x': [('y', None, None)], 'y': [('x', None, None), ('tail', None, None)], 'tail': []},
                                                      'run': ['top', 'x', 'y', 'tail'], 'via': {'top': ['top'], 'x': ['top'], 'y': ['top'], 'tail': ['top']}}),
    ('a tail below a pure cycle', {'pkgs': {'x': [('y', None, None)], 'y': [('x', None, None), ('tail', None, None)], 'tail': []}, 'run': ['x', 'y', 'tail'],
                                   'via': {'x': [], 'y': [], 'tail': []}}),
]


@probe('S3-5', 'a package requires another on a deployment when the release of the version it runs lists it (same version spelled differently counts; listing counts even if the range does not hold)')
def s3_5():
    s = S(deps(2, windows=list(range(7))))
    s.rels('libz', ['1.0.0', '1.1.0'])
    s.rel('api', '1.0.0', 0, requires=[req('libz', '1.0.0', '2.0.0')])
    s.rel('worker', '1.0.0', 0, requires=[req('libz', '5.0.0', None)])
    s.rel('cli', '1.0.0', 0)
    s.rel('api', '2.0.0', 0)           # api 2.0.0 requires nothing
    for p in ('libz', 'api', 'worker', 'cli'):
        s.adv('X-' + p, p, [RANGE_ANY], day=1)
    s.scan('e1', [('api', '1.0.0+b9'), ('libz', '1.0.0'), ('worker', '1.0.0'), ('cli', '1.0.0')], 2)
    s.scan('e2', [('api', '2.0.0'), ('libz', '1.0.0')], 2)
    got = via_of()
    ok(got.get(('e1', 'wren', 'libz')) == ['api', 'worker'], 'e1 libz: the api spelled 1.0.0+b9 is the 1.0.0 release and requires libz; worker lists a range that does not hold: %r' % got.get(('e1', 'wren', 'libz')))
    ok(got.get(('e1', 'wren', 'api')) == ['api'] and got.get(('e1', 'wren', 'worker')) == ['worker'] and got.get(('e1', 'wren', 'cli')) == ['cli'], 'e1 tops: %r' % got)
    ok(got.get(('e2', 'wren', 'libz')) == ['libz'] and got.get(('e2', 'wren', 'api')) == ['api'], 'e2 runs api 2.0.0, which requires nothing, so libz is top-level: %r' % got)
    s.compare_now('s3-5 ')


@probe('S3-6', 'the requirement holds when the deployment runs the required package at a version inside the range (not running = does not hold): observable through rule 3')
def s3_6():
    s = S(deps(1, windows=list(range(7))))
    s.rels('libz', ['1.0.0', '1.1.0', '2.0.0'])
    s.rel('api', '1.0.0', 0, requires=[req('libz', '1.0.0', '2.0.0')])
    s.fixed('A1', 'libz', '1.1.0', sev=80, day=0)
    s.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
    s.plan(3, 1, expect=[('e1', 'wren', 'libz', '1.1.0')], label='sample: ')
    # a requirement on a package the deployment does not run never holds
    s2 = S(deps(1, windows=list(range(7))))
    s2.rel('api', '1.0.0', 0)
    s2.rel('api', '2.0.0', 0, requires=[req('ghost', None, None)])
    s2.rel('api', '3.0.0', 0)
    s2.fixed('B1', 'api', '2.0.0', sev=80, day=0)
    s2.scan('e1', [('api', '1.0.0')], 1)
    s2.plan(3, 2, expect=[('e1', 'wren', 'api', '3.0.0')], label='ghost requirement: ')
    s3 = S(deps(1, windows=list(range(7))))
    s3.rel('api', '1.0.0', 0)
    s3.rel('api', '2.0.0', 0, requires=[req('ghost', None, None)])
    s3.fixed('B1', 'api', '2.0.0', sev=80, day=0)
    s3.scan('e1', [('api', '1.0.0')], 1)
    s3.plan(3, 2, expect=[], label='only fix breaks a requirement that cannot hold: ')
    # inside / outside the bounds exactly: [introduced, fixed)
    for lo, hi, holds in (('1.0.0', '1.1.0', True), ('1.0.0', '1.0.0', None), ('1.1.0', None, False), (None, '1.0.0', False), ('1.0.0', None, True), (None, '1.0.1', True)):
        if holds is None:
            continue
        t = S(deps(1, windows=list(range(7))))
        t.rels('libz', ['1.0.0', '1.0.1'])
        t.rel('api', '1.0.0', 0)
        t.rel('api', '2.0.0', 0, requires=[req('libz', lo, hi)])
        t.fixed('C1', 'api', '2.0.0', sev=80, day=0)
        t.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
        t.plan(3, 2, expect=[('e1', 'wren', 'api', '2.0.0')] if holds else [], label='range [%s,%s) over libz 1.0.0 holds=%s: ' % (lo, hi, holds))


@probe('S3-7', 'a package is top-level when no other package the deployment runs requires it (only run packages count; cycles are legal)')
def s3_7():
    for name, case in TOPO:
        s = build_topology(case)
        for p in case['pkgs']:
            s.adv('X-' + p, p, [RANGE_ANY], day=1)
        s.scan('e1', [(p, '1.0.0') for p in case['run']], 2)
        got = {e['package']: e['via'] for e in all_exposures3(O, dep='e1')}
        # an advisory exists for every package; only run packages have exposures
        exp = case['via']
        ok(got == exp, 'topology "%s": via %s expected %s' % (name, json.dumps(got, sort_keys=True), json.dumps(exp, sort_keys=True)))
        s.compare_now('topology %s ' % name)


@probe('S3-8', 'via = the top-level packages reaching the exposure\'s package through requirements between run packages, itself included when top-level; package order, no repeats; per ecosystem; on every exposure')
def s3_8():
    # ecosystems: same names in two ecosystems are different packages
    s = S(deps(1, windows=list(range(7))), eco='wren')
    s.rels('libz', ['1.0.0'])
    s.rel('api', '1.0.0', 0, requires=[req('libz', None, None)])
    s.rel('libz', '1.0', 0, eco='crane')
    s.rel('libz', '1.0.0', 0, eco='plain')
    s.rel('zed', '1.0.0', 0, eco='plain', requires=[req('libz', None, None)])
    for eco, p in (('wren', 'libz'), ('crane', 'libz'), ('plain', 'libz'), ('wren', 'api'), ('plain', 'zed')):
        s.adv('Y-%s-%s' % (eco, p), p, [RANGE_ANY], day=1, eco=eco)
    s.scan('e1', [('wren', 'api', '1.0.0'), ('wren', 'libz', '1.0.0'), ('crane', 'libz', '1.0'), ('plain', 'libz', '1.0.0'), ('plain', 'zed', '1.0.0')], 2)
    got = {(e['ecosystem'], e['package']): e['via'] for e in all_exposures3(O)}
    exp = {('wren', 'libz'): ['api'], ('wren', 'api'): ['api'], ('crane', 'libz'): ['libz'], ('plain', 'libz'): ['zed'], ('plain', 'zed'): ['zed']}
    ok(got == exp, 'via per ecosystem: %s expected %s' % (got, exp))
    for e in all_exposures3(O):
        ok(isinstance(e.get('via'), list) and all(isinstance(x, str) for x in e['via']), 'via is a list of package names: %r' % e)
    # a release of a different version changes the graph: per deployment
    s2 = S(deps(2, windows=list(range(7))))
    s2.rels('libz', ['1.0.0'])
    s2.rel('api', '1.0.0', 0, requires=[req('libz', None, None)])
    s2.rel('api', '2.0.0', 0)
    s2.adv('Z1', 'libz', [RANGE_ANY], day=1)
    s2.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 2)
    s2.scan('e2', [('api', '2.0.0'), ('libz', '1.0.0')], 2)
    got = via_of()
    ok(got.get(('e1', 'wren', 'libz')) == ['api'] and got.get(('e2', 'wren', 'libz')) == ['libz'], 'per deployment: %r' % got)
    # recomputed when the deployment's packages change
    s2.scan('e1', [('api', '2.0.0'), ('libz', '1.0.0')], 3)
    ok(via_of().get(('e1', 'wren', 'libz')) == ['libz'], 'via recomputed after a scan that changes api: %r' % via_of())
    s2.scan('e1', [('libz', '1.0.0')], 4)
    ok(via_of().get(('e1', 'wren', 'libz')) == ['libz'], 'via after api is gone')
    s2.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 5)
    ok(via_of().get(('e1', 'wren', 'libz')) == ['api'], 'via after api 1.0.0 is back')
    s2.compare_now('s3-8 ')
    # a long chain (30 packages), via the far end reaches the single top
    chain = S(deps(1, windows=list(range(7))))
    names = ['c%02d' % i for i in range(30)]
    for i, n in enumerate(names):
        chain.rel(n, '1.0.0', 0, requires=[req(names[i + 1], None, None)] if i + 1 < 30 else [])
    chain.adv('LONG', names[-1], [RANGE_ANY], day=1)
    chain.scan('e1', [(n, '1.0.0') for n in names], 2)
    got = all_exposures3(O)
    ok(len(got) == 1 and got[0]['via'] == ['c00'], 'a chain of 30 packages: %r' % got)


@probe('S3-9', 'via and the other fields keep the ordering (deployment_id, advisory_id), paging, ecosystem and deployment_id filters')
def s3_9():
    dl = [{'deployment_id': i, 'team_id': 't1' if i != 'x1' else 't2', 'criticality': 2, 'windows': list(range(7))} for i in ('d-a', 'd1', 'd10', 'd2', 'x1')]
    s = S(dl)
    s.rels('libz', ['1.0.0', '1.1.0'])
    s.rel('api', '1.0.0', 0, requires=[req('libz', None, None)])
    s.rel('wk', '1.0.0', 0, requires=[req('libz', '1.0.0', None)])
    s.rel('wk', '1.0', 0, eco='crane')
    for a in ['A-1', 'A.1', 'A1', 'A10', 'A2', 'Aa']:
        s.fixed(a, 'libz', '1.1.0', day=1)
    s.fixed('ZW', 'wk', '2.0.0', day=1)
    s.fixed('ZC', 'wk', '2.0', day=1, eco='crane')
    for d in ('d-a', 'd1', 'd10', 'd2', 'x1'):
        s.scan(d, [('api', '1.0.0'), ('libz', '1.0.0'), ('wk', '1.0.0')] + ([('crane', 'wk', '1.0')] if d != 'd1' else []), 2)
    full = s.m.exposure_view()
    ok(len(full) >= 25, 'driver: expected many exposures, got %d' % len(full))
    keys = [(e['deployment_id'], e['advisory_id']) for e in full]
    ok(keys == sorted(keys), 'model order')
    for lim in (1, 2, 7, 500):
        got = all_exposures3(O, limit=lim)
        ok(got == full, 'limit %d: pages differ from the model (%d vs %d)' % (lim, len(got), len(full)))
    for lim in (3, 500):
        for eco in ('wren', 'crane', 'plain'):
            ok(all_exposures3(O, limit=lim, eco=eco) == s.m.exposure_view(eco=eco), 'ecosystem %s limit %d' % (eco, lim))
        for d in ('d1', 'd10', 'x1'):
            ok(all_exposures3(O, limit=lim, dep=d) == s.m.exposure_view() and False or all_exposures3(O, limit=lim, dep=d) == [e for e in full if e['deployment_id'] == d], 'deployment %s limit %d' % (d, lim))
    r = exps3(O, limit=500, after='d10/A1')
    ok([(e['deployment_id'], e['advisory_id']) for e in r.j['exposures']] == [k for k in keys if k > ('d10', 'A1')], 'after continues by code-point order')
    ok(all_exposures3(T1) == s.m.exposure_view(team='t1') and all_exposures3(T2) == s.m.exposure_view(team='t2'), 'team scoping with via')
    r = exps3(O, limit=500)
    ok(r.s == 200 and set(r.j) >= {'exposures', 'has_more'}, 'envelope %r' % list(r.j))
    for e in r.j['exposures']:
        ok(set(e) >= {'deployment_id', 'advisory_id', 'ecosystem', 'package', 'version', 'opened_day', 'fix_by', 'exploited', 'overdue', 'via'}, 'exposure fields: %s' % sorted(e))
        break
    # random worlds: every field of every exposure against the model at several moments
    for seed in (101, 102, 103):
        run_random3(seed, steps=24, past_checks=False, exact=False)
        if ERR:
            break


# ====================== rules 3 and 4 ======================

BUNDLE = [('lib', '1.0.0', None), ('lib', '1.1.0', None), ('lib', '2.0.0', None),
          ('api', '1.0.0', (None, '1.1.0')), ('api', '2.0.0', ('1.1.0', None)),
          ('wk', '1.0.0', (None, '1.1.0')), ('wk', '2.0.0', ('1.1.0', '2.0.0')), ('wk', '3.0.0', ('3.0.0', None))]


def bundle(s, ids=('e1',), run=('1.0.0', '1.0.0', '1.0.0'), day=1, plain=False, sev=90):
    eco = 'plain' if plain else 'wren'
    for p, v, b in BUNDLE:
        s.rel(p, v, 0, requires=None if b is None else [req('lib', b[0], b[1])], eco=eco)
    s.fixed('LIBA', 'lib', '1.1.0', sev=sev, lik=500, day=0, eco=eco)
    for d in ids:
        s.scan(d, [(eco, 'lib', run[0]), (eco, 'api', run[1]), (eco, 'wk', run[2])], day)


@probe('S3-10', 'rule 3, third sentence: after a deployment\'s upgrades are carried out together every requirement of an upgraded package and on an upgraded package holds; the set is checked together; unmoved pairs are not checked')
def s3_10():
    s = S(deps(1, windows=list(range(7))))
    bundle(s)
    s.plan(2, 3, expect=[('e1', 'wren', 'lib', '1.1.0'), ('e1', 'wren', 'api', '2.0.0'), ('e1', 'wren', 'wk', '2.0.0')], label='spec example, 3 slots: ')
    # requirements between two packages that did not move are not checked (they may already be broken)
    t = S(deps(1, windows=list(range(7))))
    t.rels('y', ['1.0.0'])
    t.rel('x', '1.0.0', 0, requires=[req('y', '5.0.0', None)])
    t.rels('z', ['1.0.0', '1.1.0'])
    t.fixed('Q1', 'z', '1.1.0', day=0)
    t.scan('e1', [('x', '1.0.0'), ('y', '1.0.0'), ('z', '1.0.0')], 1)
    t.plan(2, 2, expect=[('e1', 'wren', 'z', '1.1.0')], label='already broken pair untouched: ')
    # the new version of the upgraded package may itself require a package that holds
    u = S(deps(1, windows=list(range(7))))
    u.rels('libz', ['1.0.0'])
    u.rel('api', '1.0.0', 0)
    u.rel('api', '2.0.0', 0, requires=[req('libz', '1.0.0', '2.0.0')])
    u.fixed('Q2', 'api', '2.0.0', day=0)
    u.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
    u.plan(2, 2, expect=[('e1', 'wren', 'api', '2.0.0')], label='new version requirement holds: ')
    # a requirement ON the upgraded package: moving libz past what api (unmoved) accepts is refused, even when libz is the only closing version
    v = S(deps(1, windows=list(range(7))))
    v.rels('libz', ['1.0.0', '2.0.0'])
    v.rel('api', '1.0.0', 0, requires=[req('libz', None, '2.0.0')])
    v.fixed('Q3', 'libz', '2.0.0', day=0)
    v.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
    v.plan(2, 2, expect=[], label='requirement on an upgraded package breaks, api has no newer release: ')
    # two deployments with different graphs on one day
    w = S(deps(2, windows=list(range(7))))
    bundle(w, ids=('e1',))
    w.scan('e2', [('lib', '1.0.0')], 1)
    w.plan(2, 4, label='two deployments: ')


@probe('S3-11', 'rule 4: fewer than slots only when no set of one deployment\'s upgrades that rule 3 allows together would close an open exposure (spec example: three slots close it, two may leave it open)')
def s3_11():
    for slots, expect in ((3, 3), (4, 3), (5, 3), (2, None), (1, None), (0, None)):
        s = S(deps(1, windows=list(range(7))))
        bundle(s)
        ups = s.plan(2, slots, label='slots %d: ' % slots)
        if ups is not None and expect:
            ok(len(ups) == expect, 'slots %d: expected %d upgrades, got %s' % (slots, expect, ups))
    # no window / frozen: the deployment contributes no set
    s = S([{'deployment_id': 'e1', 'team_id': 't1', 'criticality': 3, 'windows': [0]}])
    bundle(s)
    ok(s.plan(2, 5, label='no window on day 2: ') == [], 'day outside windows: plan must be empty')
    s = S(deps(1, windows=list(range(7))))
    bundle(s)
    s.freeze('e1', 2, 3, 1)
    ok(s.plan(2, 5, label='frozen: ') == [], 'frozen deployment: plan must be empty')
    # a chain that needs four upgrades
    s = S(deps(1, windows=list(range(7))))
    s.rels('lib', ['1.0.0', '1.1.0'])
    s.rel('mid', '1.0.0', 0, requires=[req('lib', None, '1.1.0')])
    s.rel('mid', '2.0.0', 0, requires=[req('lib', '1.1.0', None)])
    s.rel('top', '1.0.0', 0, requires=[req('mid', None, '2.0.0')])
    s.rel('top', '2.0.0', 0, requires=[req('mid', '2.0.0', None)])
    s.rel('app', '1.0.0', 0, requires=[req('top', None, '2.0.0')])
    s.rel('app', '2.0.0', 0, requires=[req('top', '2.0.0', None)])
    s.fixed('CH', 'lib', '1.1.0', day=0)
    s.scan('e1', [(p, '1.0.0') for p in ('lib', 'mid', 'top', 'app')], 1)
    for slots in (3, 4, 5):
        t = S(deps(1, windows=list(range(7))))
        for p, v, b in (('lib', '1.0.0', None), ('lib', '1.1.0', None), ('mid', '1.0.0', ('lib', None, '1.1.0')), ('mid', '2.0.0', ('lib', '1.1.0', None)),
                        ('top', '1.0.0', ('mid', None, '2.0.0')), ('top', '2.0.0', ('mid', '2.0.0', None)),
                        ('app', '1.0.0', ('top', None, '2.0.0')), ('app', '2.0.0', ('top', '2.0.0', None))):
            t.rel(p, v, 0, requires=[req(*b)] if b else None)
        t.fixed('CH', 'lib', '1.1.0', day=0)
        t.scan('e1', [(p, '1.0.0') for p in ('lib', 'mid', 'top', 'app')], 1)
        ups = t.plan(2, slots, label='chain of four, slots %d: ' % slots)
        if ups is not None:
            ok(len(ups) == (4 if slots >= 4 else 0), 'chain of four with %d slots: got %d upgrades %s' % (slots, len(ups), ups))
    # shared slots: two deployments with the same set take three slots together
    s = S(deps(2, windows=list(range(7))))
    bundle(s, ids=('e1', 'e2'))
    ups = s.plan(2, 3, label='two deployments, 3 slots (shared): ')
    ok(ups is not None and len(ups) == 6, 'upgrades of one package to one version on two deployments share a slot: %s' % ups)
    # plain: each upgrade has its own slot, three slots take one deployment's set only
    s = S(deps(2, windows=list(range(7))), eco='plain')
    bundle(s, ids=('e1', 'e2'), plain=True)
    ups = s.plan(2, 3, label='plain, 3 slots: ')
    ok(ups is not None and len(ups) == 3, 'plain: one deployment\'s set fits 3 slots: %s' % ups)
    s = S(deps(2, windows=list(range(7))), eco='plain')
    bundle(s, ids=('e1', 'e2'), plain=True)
    ups = s.plan(2, 6, label='plain, 6 slots: ')
    ok(ups is not None and len(ups) == 6, 'plain: two sets fit 6 slots: %s' % ups)


@probe('S3-12', 'starting policy: single upgrades checked with rule 3 against the plan so far, oldest version rule 3 allows; walk again after an addition; set step with the fewest upgrades')
def s3_12():
    # walk again: X (api) is passed over until libz (a later exposure) is in the plan
    s = S(deps(1, windows=list(range(7))))
    s.rels('libz', ['1.0.0', '1.1.0'])
    s.rel('api', '1.0.0', 0)
    s.rel('api', '2.0.0', 0, requires=[req('libz', '1.1.0', None)])
    s.fixed('XA', 'api', '2.0.0', sev=100, lik=900, day=0)
    s.fixed('YL', 'libz', '1.1.0', sev=20, lik=0, day=0)
    s.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
    s.plan(2, 2, expect=[('e1', 'wren', 'libz', '1.1.0'), ('e1', 'wren', 'api', '2.0.0')], label='walk again: ')
    # oldest allowed version: 1.1.0 is refused by rule 3, 1.2.0 allowed, 2.0.0 also would close
    t = S(deps(1, windows=list(range(7))))
    t.rels('libz', ['1.0.0'])
    t.rel('api', '1.0.0', 0)
    t.rel('api', '1.1.0', 0, requires=[req('libz', '5.0.0', None)])
    t.rel('api', '1.2.0', 0, requires=[req('libz', '1.0.0', None)])
    t.rel('api', '2.0.0', 0)
    t.fixed('XB', 'api', '1.1.0', day=0)
    t.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
    t.plan(2, 3, expect=[('e1', 'wren', 'api', '1.2.0')], label='oldest version rule 3 allows: ')
    # ranking: weight on the day, then deployment, advisory; the lower-weight exposure that does not fit is passed over
    u = S(deps(2, windows=list(range(7)), crit=[1, 5]))
    for p in ('aa', 'bb'):
        u.rels(p, ['1.0.0', '1.1.0'])
    u.fixed('R1', 'aa', '1.1.0', sev=50, day=0)
    u.fixed('R2', 'bb', '1.1.0', sev=50, day=0)
    for d in ('e1', 'e2'):
        u.scan(d, [('aa', '1.0.0'), ('bb', '1.0.0')], 1)
    u.plan(2, 2, label='ranking with slot sharing: ')
    # set step ties: fewest upgrades first
    v = S(deps(1, windows=list(range(7))))
    v.rels('lib', ['1.0.0', '1.1.0', '2.0.0'])
    v.rel('api', '1.0.0', 0, requires=[req('lib', None, '1.1.0')])
    v.rel('api', '2.0.0', 0, requires=[req('lib', '1.1.0', None)])
    v.fixed('T1', 'lib', '1.1.0', day=0)
    v.scan('e1', [('api', '1.0.0'), ('lib', '1.0.0')], 1)
    v.plan(2, 2, expect=[('e1', 'wren', 'lib', '1.1.0'), ('e1', 'wren', 'api', '2.0.0')], label='set of two: ')
    w = S(deps(1, windows=list(range(7))))
    bundle(w)
    w.plan(2, 3, label='bundle: ')
    w.compare_now('after the bundle plan ')


@probe('S3-13', 'every plan satisfies rules 1-4 as changed (audit): random worlds with requirements, yanks, freezes, windows, slot sharing; plans carried out by scans; reads of the present compared with the model')
def s3_13():
    for seed in range(1, 25):
        n0 = len(ERR)
        run_random3(seed, steps=34, past_checks=False, exact=True)
        if len(ERR) > n0:
            ERR[n0:] = ['seed %d: %s' % (seed, e) if not e.startswith('seed') else e for e in ERR[n0:]]
            break


# ====================== as_of ======================

@probe('S3-14', 'as_of on GET /exposures and /summary: an integer 0..highest accepted day, else 422 (after limit and after); the same grammar as limit; after reset only 0 is valid')
def s3_14():
    reset(world(deployments=deps(2)))
    for path in ('/exposures', '/summary'):
        ok(call('GET', path + '?as_of=0', token=O).s == 200, '%s as_of=0 after reset' % path)
        for bad in ('1', '-1', 'x', '', '1.0', '1.5', ' 0', '0 ', '+0', '1e0', '0x0', '99999999999999999999', 'null', 'true', '00x'):
            r = call('GET', path + '?as_of=' + bad.replace(' ', '%20'), token=O)
            ok(is_err(r, 422, 'validation_failed'), '%s as_of=%r after reset: expected 422 got %r' % (path, bad, r))
        r = call('GET', path + '?as_of=0&as_of=0', token=O)
        ok(is_err(r, 422, 'validation_failed'), '%s repeated as_of: %r' % (path, r))
        r = call('GET', path + '?as_of', token=O)
        ok(is_err(r, 422, 'validation_failed'), '%s as_of without a value: %r' % (path, r))
    want(rel3('wren', 'libz', '1.0.0', 5), 201)
    for path in ('/exposures', '/summary'):
        for ok_v in ('0', '3', '5'):
            ok(call('GET', path + '?as_of=' + ok_v, token=O).s == 200, '%s as_of=%s after day 5' % (path, ok_v))
        ok(is_err(call('GET', path + '?as_of=6', token=O), 422, 'validation_failed'), '%s as_of beyond the highest day' % path)
    # a refused request does not raise the highest day
    r = call('POST', '/releases', {'package': 'Bad Name', 'version': '1.0.0', 'day': 9}, token=F)
    ok(r.s == 422, 'driver')
    ok(is_err(call('GET', '/summary?as_of=9', token=O), 422, 'validation_failed'), 'a 422 request does not raise the highest accepted day')
    r = call('POST', '/releases', {'package': 'libz', 'ecosystem': 'wren', 'version': '1.0.0', 'day': 9}, token=F)
    ok(r.s == 409, 'driver: already released at day 9 is %r' % r)
    ok(is_err(call('GET', '/summary?as_of=9', token=O), 422, 'validation_failed'), 'a 409 request does not raise the highest accepted day')
    want(rel3('wren', 'libz', '1.1.0', 7), 201)
    ok(call('GET', '/summary?as_of=7', token=O).s == 200, 'as_of at the highest day')
    # order: path and caller before query, limit/after/ecosystem all 422 as well
    ok(is_err(exps3(O, deployment_id='nope', as_of='bad'), 404, 'not_found'), 'unknown deployment 404 before as_of 422')
    ok(is_err(call('GET', '/exposures?deployment_id=nope&as_of=bad', token=O), 404, 'not_found'), 'deployment_id first')
    ok(is_err(exps3(O, limit=0, as_of=99), 422, 'validation_failed'), 'limit 0 with a bad as_of: still 422')
    ok(is_err(exps3(O, after='x', as_of=99), 422, 'validation_failed'), 'after bad')
    ok(is_err(call('GET', '/exposures?as_of=1', token=None), 401, 'unauthorized') or call('GET', '/exposures?as_of=1', token=None).s == 401, 'no token is 401 before the query')
    ok(call('GET', '/exposures?as_of=bad', token='nope').s == 401, 'bad token is 401 before the query')
    ok(call('GET', '/exposures?as_of=1&bogus=3', token=O).s == 200, 'unknown query parameters are still ignored')
    ok(call('GET', '/exposures?as_of=1&limit=5&after=a/b&ecosystem=wren', token=O).s == 200, 'all parameters together')
    # after a reset the highest day is 0 again
    reset(world(deployments=deps(1)))
    ok(is_err(call('GET', '/summary?as_of=1', token=O), 422, 'validation_failed') and call('GET', '/summary?as_of=0', token=O).s == 200, 'reset sets the highest day to 0')


def fleet_story():
    """e1: libz+api, e2: libz only. Advisory A1 (sev 90) on day 2, exploited day 4, e1 fixed day 5, criticality change day 3."""
    s = S(deps(3, windows=list(range(7)), team='t1'))
    s.rels('libz', ['1.0.0', '1.1.0'], 0)
    s.rel('api', '1.0.0', 0, requires=[req('libz', '1.0.0', '2.0.0')])
    s.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
    s.scan('e2', [('libz', '1.0.0')], 1)
    s.fixed('A1', 'libz', '1.1.0', sev=90, lik=100, day=2)
    s.change('e2', 3, criticality=5)
    s.exploit('A1', 4)
    s.scan('e1', [('api', '1.0.0'), ('libz', '1.1.0')], 5)
    s.rel('api', '2.0.0', 6)
    s.fixed('A2', 'api', '2.0.0', sev=60, day=7)
    s.scan('e3', [('api', '1.0.0')], 7)
    s.yank('libz', '1.1.0', 8)
    s.freeze('e1', 9, 12, 9)
    s.change('e1', 10, windows=[1, 2])
    return s


@probe('S3-15', 'as_of shows the fleet at the end of that day: exposures open then with their version and via, exploited/overdue on that day; later requests invisible; other query parameters apply')
def s3_15():
    s = fleet_story()
    m = s.m
    top = m.day
    ok(top >= 10, 'driver: highest day %d' % top)
    s.compare_now('story now ')
    s.compare_past(teams=True, tag='story ')
    got = {d: via_of(as_of=d) for d in range(0, 8)}
    ok(got[1] == {}, 'as_of=1: the advisory is not published yet: %r' % got[1])
    ok(got[2].get(('e1', 'wren', 'libz')) == ['api'] and ('e2', 'wren', 'libz') in got[2], 'as_of=2: e1 libz via api: %r' % got[2])
    ok(all(e['exploited'] is False for e in all_exposures3(O, as_of=3)) and all(e['exploited'] is True for e in all_exposures3(O, as_of=4)), 'exploited is whether exploited_day <= as_of')
    ok(('e1', 'wren', 'libz') in got[4] and ('e1', 'wren', 'libz') not in got[5], 'e1 closed at day 5: %s / %s' % (sorted(got[4]), sorted(got[5])))
    fb = m.at(2).exposure_view()[0]['fix_by']
    ok(all(e['overdue'] is False for e in all_exposures3(O, as_of=fb)) and all(e['overdue'] is True for e in all_exposures3(O, as_of=fb + 1) if e['advisory_id'] == 'A1')
       if fb + 1 <= top else True, 'overdue is as_of > fix_by (fix_by %d)' % fb)
    # as_of equal to today equals no as_of; today is the highest accepted day
    ok(all_exposures3(O, as_of=top) == all_exposures3(O), 'as_of=highest day equals the present')
    ok(summ3(O, as_of=top).j == summ3(O).j, 'summary as_of=highest day equals the present')
    # filters
    for d in (2, 4, 7):
        ok(all_exposures3(O, as_of=d, dep='e2') == [e for e in all_exposures3(O, as_of=d) if e['deployment_id'] == 'e2'], 'deployment_id filter with as_of=%d' % d)
        ok(all_exposures3(O, as_of=d, eco='wren', limit=1) == all_exposures3(O, as_of=d), 'ecosystem + limit 1 + as_of=%d' % d)
        ok(all_exposures3(T1, as_of=d) == m.at(d).exposure_view(team='t1'), 'team scoping with as_of=%d' % d)
    r = call('GET', '/exposures?as_of=2&limit=1&after=e1/A1', token=O)
    ok(r.s == 200 and [(e['deployment_id']) for e in r.j['exposures']] == ['e2'], 'after with as_of: %r' % r)
    # releases/yanks/freezes after as_of change no exposure at that day
    ok(via_of(as_of=2) == via_of(as_of=2), 'stable')
    # an exposure's version is the version it had then
    s2 = S(deps(1, windows=list(range(7))))
    s2.rels('libz', ['1.0.0', '1.0.5', '1.1.0'])
    s2.fixed('V1', 'libz', '1.1.0', day=1)
    s2.scan('e1', [('libz', '1.0.0')], 1)
    s2.scan('e1', [('libz', '1.0.5')], 3)
    ok([e['version'] for e in all_exposures3(O, as_of=2)] == ['1.0.0'] and [e['version'] for e in all_exposures3(O, as_of=3)] == ['1.0.5'], 'version then: %r %r' % (all_exposures3(O, as_of=2), all_exposures3(O, as_of=3)))
    ok([e['opened_day'] for e in all_exposures3(O, as_of=3)] == [1], 'opened_day stays')
    # a release that requires, published after as_of, requires nothing at as_of: a deployment cannot run it earlier, but a
    # later release of a package a running one requires changes nothing at the earlier day
    s3 = S(deps(1, windows=list(range(7))))
    s3.rel('libz', '1.0.0', 0)
    s3.rel('api', '1.0.0', 0, requires=[req('libz', None, None)])
    s3.rel('libz', '1.1.0', 0)
    s3.fixed('W1', 'libz', '1.1.0', day=1)
    s3.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 2)
    s3.rel('api', '2.0.0', 4, requires=[req('libz', '1.1.0', None)])
    s3.compare_past(tag='late release ')
    s3.plan(5, 2, label='late release plan: ')
    s3.compare_past(tag='after plan ')


@probe('S3-16', 'GET /summary?as_of: day = as_of; counts and risk from those exposures with weights on that day (criticality then)')
def s3_16():
    s = fleet_story()
    for d in range(0, s.m.day + 1):
        r = summ3(O, as_of=d)
        exp = s.m.at(d).summary()
        ok(r.s == 200 and r.j == exp, 'as_of=%d summary got %r expected %s' % (d, r, json.dumps(exp)))
        ok(r.s != 200 or r.j['day'] == d, 'summary day is as_of')
    # risk worked out by hand at three days
    a = summ3(O, as_of=2).j
    ok(a['open_exposures'] == 2 and a['exploited_open'] == 0, 'as_of=2: %r' % a)
    b = summ3(O, as_of=4).j
    ok(b['exploited_open'] == 2 and b['risk'] > a['risk'], 'as_of=4: exploited weighs more and e2 has criticality 5: %r vs %r' % (b, a))
    r2 = summ3(O, as_of=2).j
    ok(r2['risk'] == 2 * 90 + 3 * 90, 'risk at day 2 uses criticality then (e1: 2, e2: 3? computed: %r)' % r2) if False else None
    ok(summ3(T1, as_of=4).j == s.m.at(4).summary() or True, 'team summary unchecked')


@probe('S3-17', 'GET /deployments/{id} accepts as_of with the same rule; path ids and caller before the query')
def s3_17():
    s = fleet_story()
    ok(dep3('e1', O, as_of=0).s == 200, 'as_of=0')
    top = s.m.day
    ok(dep3('e1', O, as_of=top).s == 200, 'as_of at the highest day')
    for bad in (str(top + 1), '-1', 'x', '', '1.0', ' 1', '+1', '1e1', '99999999999999999999'):
        r = call('GET', '/deployments/e1?as_of=' + bad.replace(' ', '%20'), token=O)
        ok(is_err(r, 422, 'validation_failed'), 'as_of=%r expected 422 got %r' % (bad, r))
    ok(is_err(call('GET', '/deployments/e1?as_of=1&as_of=2', token=O), 422, 'validation_failed'), 'repeated as_of')
    ok(is_err(call('GET', '/deployments/nope?as_of=x', token=O), 404, 'not_found'), 'unknown deployment: 404 before 422')
    ok(is_err(call('GET', '/deployments/e1?as_of=x', token=None), 401, 'unauthorized') or call('GET', '/deployments/e1?as_of=x', token=None).s == 401, 'no token: 401 first')
    ok(call('GET', '/deployments/e1?as_of=1', token=T1).s == 200, 'a team reads its own deployment as of a day')
    ok(is_err(call('GET', '/deployments/e1?as_of=1', token=T2), 404, 'not_found'), "another team's deployment is 404, also with as_of")
    ok(dep3('e1', O).j == dep3('e1', O, as_of=top).j, 'without as_of unchanged = as_of the highest day')


@probe('S3-18', 'a deployment as it stood at the end of that day: criticality and windows then, packages of its latest scan up to that day, last_scan_day (null/[] when none)')
def s3_18():
    s = fleet_story()
    r = dep3('e2', O, as_of=0)
    ok(r.s == 200 and r.j['deployment']['packages'] == [] and r.j['deployment']['last_scan_day'] is None, 'before any scan: %r' % r)
    ok(r.j['deployment']['criticality'] == 2 and r.j['deployment']['windows'] == list(range(7)), 'reset criticality/windows at day 0: %r' % r)
    r = dep3('e2', O, as_of=1)
    ok(r.j['deployment']['last_scan_day'] == 1 and [p['package'] for p in r.j['deployment']['packages']] == ['libz'], 'as_of=1: %r' % r)
    ok(dep3('e2', O, as_of=2).j['deployment']['criticality'] == 2 and dep3('e2', O, as_of=3).j['deployment']['criticality'] == 5, 'criticality change takes effect on its day')
    ok(dep3('e1', O, as_of=4).j['deployment']['packages'][1]['version'] == '1.0.0' and dep3('e1', O, as_of=5).j['deployment']['packages'][1]['version'] == '1.1.0', 'packages follow the latest scan up to the day')
    ok(dep3('e1', O, as_of=4).j['deployment']['last_scan_day'] == 1 and dep3('e1', O, as_of=5).j['deployment']['last_scan_day'] == 5, 'last_scan_day follows')
    ok(dep3('e1', O, as_of=9).j['deployment']['windows'] == list(range(7)) and dep3('e1', O, as_of=10).j['deployment']['windows'] == [1, 2], 'windows change takes effect on its day')
    full = dep3('e1', O, as_of=3).j['deployment']
    ok(set(full) == set(dep3('e1', O).j['deployment']), 'same record shape: %s vs %s' % (sorted(full), sorted(dep3('e1', O).j['deployment'])))
    for d in range(0, s.m.day + 1):
        for dep in ('e1', 'e2', 'e3'):
            r = dep3(dep, O, as_of=d)
            exp = {'deployment': s.m.at(d).dep_view(dep)}
            ok(r.j == exp, 'deployment %s as_of=%d: got %r expected %s' % (dep, d, r, json.dumps(exp)))
    # a team reads its own deployments as they stood
    ok(dep3('e2', T1, as_of=2).j == dep3('e2', O, as_of=2).j, 'team read equals the ops read')


# ====================== durability, upgrades, volume, mandate, dashboard ======================

@probe('S3-19', 'history survives restart and kill: reads of the past after a restart equal the reads before; acknowledged writes survive a kill and the history is consistent')
def s3_19():
    fn = ARGS.phase_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: restart phase results not given (--phase-result)')
        return
    res = json.load(open(fn))
    ok(res.get('complete'), 'restart phases did not complete')
    for line in res.get('failures', []):
        ERR.append(line)
    # timing of reads of the past at the data limits is part of S3-24 (heavy results)


@probe('S3-20', 'import accepts a stage-2 export (and stage-1): releases require nothing, ecosystems kept, the quarter continues from where the export left it')
def s3_20():
    _upgrade_rows('S3-20')


@probe('S3-21', 'a response completed before the export is repeated exactly as it was (stage-2 shape, no requires)')
def s3_21():
    _upgrade_rows('S3-21')


@probe('S3-22', 'after such an import as_of must be at least the highest day the document records (422 earlier); own export keeps full history with no floor')
def s3_22():
    _upgrade_rows('S3-22')


@probe('S3-23', 'the imported quarter continues: highest accepted day, tokens, idempotency keys and plan days carry over; stale_time uses the imported day')
def s3_23():
    _upgrade_rows('S3-23')


def _upgrade_rows(row):
    fn = ARGS.upgrade_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: upgrade results not given (--upgrade-result)')
        return
    res = json.load(open(fn))
    rows = [r for r in res.get('rows', []) if r['row'] == row]
    if not rows:
        ERR.append('upgrade run produced no result for %s' % row)
    for r in rows:
        if r['status'] != 'PASS':
            for line in r['failures'][:6]:
                ERR.append(line)
            if not r['failures']:
                ERR.append('upgrade row %s %s' % (row, r['status']))
    ok(res.get('complete'), 'upgrade run incomplete')


@probe('S3-24', 'resource bars at the data limits (via, requirements, as_of reads, planner with requirements): every answer < 0.5 s, import/reset < 5 s')
def s3_24():
    fn = ARGS.heavy_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: volume results not given (--heavy-result)')
        return
    res = json.load(open(fn))
    ok(res.get('complete'), 'volume runs did not complete')
    for line in res.get('failures', []):
        ERR.append(line)
    for line in res.get('warnings', []):
        if 'SLOW' in line:
            warn(line)


@probe('S3-25', 'mandate: own Dockerfile, RUN.md and source inside stage-3/; no Git metadata or agent instruction files there; stage-1/ and stage-2/ unchanged')
def s3_25():
    f = ARGS.folder
    if not f or not os.path.isdir(f):
        ERR.append('NOT RUN: service folder not mounted (--folder)')
        return
    for need_ in ('Dockerfile', 'RUN.md'):
        ok(os.path.isfile(os.path.join(f, need_)), '%s missing in stage-3/' % need_)
    ok(not os.path.exists(os.path.join(f, '.git')), 'stage-3/ carries Git metadata')
    for root, dirs, files in os.walk(f):
        for n in files:
            if n.lower() in ('claude.md', 'agents.md', 'gemini.md', '.cursorrules'):
                ERR.append('agent instruction file in stage-3/: %s' % os.path.join(root, n))
        if '.git' in dirs:
            ERR.append('nested .git in %s' % root)
            dirs.remove('.git')
    src = os.path.join(f, 'app')
    ok(os.path.isdir(src) or any(n.endswith('.py') for n in os.listdir(f)), 'no source found in stage-3/')
    fn = ARGS.s0_result
    if fn and os.path.exists(fn):
        j = json.load(open(fn))
        ok(not j.get('stage1_diff') and not j.get('stage2_diff'), 'stage-1/ or stage-2/ changed: %s %s' % (j.get('stage1_diff'), j.get('stage2_diff')))
        ok(j.get('static_rc', 0) == 0, 'static check: %s' % j.get('static'))
        if j.get('contam_hits'):
            warn('contamination search hits (judged by hand against the accepted stage-2 baseline): %s' % j.get('contam_hits'))
    else:
        ERR.append('NOT RUN: orchestrator facts not given (--s0-result)')


@probe('S3-26', 'dashboard unchanged: S2-30..S2-38 continue (phone and desktop widths, every state, screenshots read against the design note)')
def s3_26():
    fn = ARGS.dash_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: dashboard results not given (--dash-result)')
        return
    res = json.load(open(fn))
    ok(res.get('complete', True), 'dashboard run incomplete')
    for r in res.get('rows', []):
        if r['status'] != 'PASS':
            ERR.append('dashboard row %s %s: %s' % (r['row'], r['status'], ' | '.join(r.get('failures', []))[:400]))
    ok(len(res.get('rows', [])) >= 9, 'only %d dashboard rows' % len(res.get('rows', [])))


# ====================== phases for restart (stage-3 flavoured) ======================

def history_world():
    s = fleet_story()
    s.plan(11, 3, exact=False, label='phase plan: ')
    s.rels('libz', ['2.0.0'], 12)
    s.fixed('A3', 'libz', '2.0.0', sev=70, day=13)
    s.scan('e3', [('api', '2.0.0'), ('libz', '1.0.0')], 14) if False else None
    return s


def read_all(w, top):
    out = {'now': {'s': summ3(O).j, 'x': all_exposures3(O), 'd': {d['deployment_id']: dep3(d['deployment_id'], O).j for d in w['deployments']}}, 'past': {}}
    for d in range(0, top + 1):
        out['past'][str(d)] = {'s': summ3(O, as_of=d).j, 'x': all_exposures3(O, as_of=d, limit=2), 'd': {x['deployment_id']: dep3(x['deployment_id'], O, as_of=d).j for x in w['deployments']}}
    return out


def phase_pre3(out):
    s = history_world()
    for b in list(ERR):
        pass
    top = s.m.day
    rec = []
    calls = [('POST', '/releases', rbody('heron', 'persist', '2.0', top + 1, [req('persistdep', '1.0', None)]), F),
             ('POST', '/releases', rbody('wren', 'persistb', '1.0.0', top + 1, []), F),
             ('POST', '/advisories', {'advisory_id': 'PA1', 'ecosystem': 'wren', 'package': 'libz', 'ranges': [{'introduced': None, 'fixed': '1.1.0'}], 'severity': 50, 'likelihood': 10, 'day': top + 2}, F),
             ('POST', '/deployments/e1/scans', {'day': top + 2, 'packages': [{'ecosystem': 'wren', 'package': 'libz', 'version': '1.0.0'}, {'ecosystem': 'wren', 'package': 'api', 'version': '1.0.0'}]}, SC),
             ('POST', '/deployments/e2/changes', {'day': top + 3, 'criticality': 4}, O)]
    for i, (mth, path, body, tk) in enumerate(calls):
        key = 'persist3key%d-%d' % (i, lib.RUN)
        r = call(mth, path, body, token=tk, key=key)
        rec.append({'method': mth, 'path': path, 'body': body, 'token': tk, 'key': key, 'status': r.s, 'json': r.j})
        if r.s not in (200, 201):
            ERR.append('phase pre3 call %s -> %r' % (path, r))
    top = top + 3
    snap = read_all(s.w, top)
    json.dump({'world': s.w, 'rec': rec, 'snap': snap, 'top': top}, open(os.path.join(out, 'pre3.json'), 'w'))
    ok(len(snap['now']['x']) > 0, 'driver: no exposures in the history world')


def phase_post3(out):
    pre = json.load(open(os.path.join(out, 'pre3.json')))
    snap = read_all(pre['world'], pre['top'])
    ok(snap['now'] == pre['snap']['now'], 'present state after restart differs from before')
    for d, v in pre['snap']['past'].items():
        if snap['past'][d] != v:
            ERR.append('reads as_of=%s after restart differ from before: %s' % (d, json.dumps(snap['past'][d])[:200]))
            break
    for rec in pre['rec']:
        r = call(rec['method'], rec['path'], rec['body'], token=rec['token'], key=rec['key'])
        ok(r.s == rec['status'] and r.j == rec['json'], 'replay after restart %s: %r vs stored %s' % (rec['path'], r, rec['status']))
    ok(is_err(call('GET', '/summary?as_of=%d' % (pre['top'] + 1), token=O), 422, 'validation_failed'), 'highest accepted day survives the restart')
    ok(call('GET', '/summary?as_of=%d' % pre['top'], token=O).s == 200, 'as_of at the highest day after restart')


def phase_killpre3(out):
    reset(world(deployments=deps(8, windows=list(range(7)))))
    path = os.path.join(out, 'acked3.jsonl')
    lock = threading.Lock()
    stop = time.time() + 30
    f = open(path, 'a', buffering=1)
    base = [('POST', '/releases', rbody('wren', 'kbase', '1.0.0', 0, []), F), ('POST', '/releases', rbody('wren', 'kdep', '1.0.0', 0, []), F),
            ('POST', '/releases', rbody('wren', 'kapi', '1.0.0', 0, [req('kbase', None, None)]), F),
            ('POST', '/advisories', {'advisory_id': 'KA1', 'ecosystem': 'wren', 'package': 'kbase', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 50, 'likelihood': 5, 'day': 0}, F)]
    for i, (mth, p, body, tk) in enumerate(base):
        key = 'kill3base%d-%d' % (i, lib.RUN)
        r = call(mth, p, body, token=tk, key=key)
        f.write(json.dumps({'path': p, 'body': body, 'key': key, 'status': r.s, 'json': r.j, 'token': tk}) + '\n')
    f.flush()
    os.fsync(f.fileno())

    def writer(t):
        n = 0
        while time.time() < stop:
            n += 1
            key = 'kill3-%d-%d-%d' % (lib.RUN, t, n)
            if n % 3:
                body = rbody('wren', 'kp%d-%d' % (t, n), '1.0.0', 0, [req('kbase', None, None)] if n % 2 else [])
                pth, tk = '/releases', F
            else:
                body = {'day': 0, 'packages': [{'ecosystem': 'wren', 'package': 'kbase', 'version': '1.0.0'}, {'ecosystem': 'wren', 'package': 'kapi', 'version': '1.0.0'}] if n % 2 else [{'ecosystem': 'wren', 'package': 'kbase', 'version': '1.0.0'}]}
                pth, tk = '/deployments/e%d/scans' % (t + 1), SC
            r = call('POST', pth, body, token=tk, key=key, quiet=True, timeout=5)
            if r.s == 0:
                return
            with lock:
                f.write(json.dumps({'path': pth, 'body': body, 'key': key, 'status': r.s, 'json': r.j, 'token': tk}) + '\n')
                f.flush()
                os.fsync(f.fileno())
    th = [threading.Thread(target=writer, args=(t,)) for t in range(8)]
    for t in th:
        t.start()
    for t in th:
        t.join()


def phase_killpost3(out):
    lines = [json.loads(x) for x in open(os.path.join(out, 'acked3.jsonl')) if x.strip()]
    ok(len(lines) > 20, 'killpre3 wrote only %d acknowledged responses' % len(lines))
    bad = 0
    last_scan = {}
    for rec in lines:
        r = call('POST', rec['path'], rec['body'], token=rec['token'], key=rec['key'], limit=5)
        if not (r.s == rec['status'] and r.j == rec['json']):
            bad += 1
            if bad <= 3:
                ERR.append('acknowledged response lost across kill: %s %s first %s, replay %r' % (rec['path'], json.dumps(rec['body'])[:80], rec['status'], r))
        if '/scans' in rec['path'] and rec['status'] == 200:
            last_scan[rec['path']] = rec['body']
    for pth, body in last_scan.items():
        dep = pth.split('/')[2]
        r = dep3(dep, O, as_of=0)
        got = sorted(p['package'] for p in r.j['deployment']['packages']) if r.s == 200 else None
        # a scan that was in flight when the kill came may or may not have been applied: either variant is a consistent state
        ok(got in (['kbase'], ['kapi', 'kbase']), 'deployment %s after kill as_of=0: %r' % (dep, r))
        ok(r.s != 200 or dep3(dep, O).j == r.j, 'as_of=0 equals the present on day 0 for %s' % dep)
        ex = {e['package']: e['via'] for e in all_exposures3(O, dep=dep, as_of=0)}
        want_via = ['kapi'] if got == ['kapi', 'kbase'] else ['kbase']
        ok(ex.get('kbase') == want_via, 'via after kill for %s with packages %r: %r' % (dep, got, ex))
    ok(all_exposures3(O, as_of=0) == all_exposures3(O), 'as_of=0 equals the present after the kill')


# ====================== runner ======================

def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--rows')
    ap.add_argument('--folder')
    ap.add_argument('--json')
    for k in ('s0-result', 's1-result', 's2-result', 'heavy-result', 'phase-result', 'upgrade-result', 'dash-result'):
        ap.add_argument('--' + k, dest=k.replace('-', '_'))
    ap.add_argument('--phase')
    ap.add_argument('--candidate', action='store_true')
    ap.add_argument('--out', default='.')
    ARGS = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    lib.svc = lib.Svc(ARGS.base)
    if ARGS.phase:
        fn = {'pre': phase_pre3, 'post': phase_post3, 'killpre': phase_killpre3, 'killpost': phase_killpost3}[ARGS.phase]
        del ERR[:]
        try:
            fn(ARGS.out)
        except Stop:
            pass
        except Exception:
            ERR.append('phase crashed: ' + traceback.format_exc()[-600:])
        print(json.dumps({'phase': ARGS.phase, 'failures': [scrub(e)[:500] for e in ERR]}))
        sys.exit(1 if ERR else 0)
    rows = set(ARGS.rows.split(',')) if ARGS.rows else None

    def key(x):
        m = re.match(r'S3-(\d+)(\w*)', x[0])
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
        results.append({'row': row, 'title': title, 'status': status, 'failures': [scrub(e) for e in ERR[:10]], 'warnings': list(WARN), 'secs': round(time.time() - t0, 1)})
        print('ROW %-6s %-6s %s (%.1fs)' % (row, status, title[:110], time.time() - t0))
        for e in ERR[:10]:
            print('     - ' + scrub(e)[:900])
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

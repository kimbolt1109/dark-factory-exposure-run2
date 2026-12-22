"""Verifier probe list for stage 4: one probe per ledger row S4-0 .. S4-34 (written from stage-4.md and ledger/stage-4.md
before any stage-4 service code was read).

python -I probes4.py --base URL [--rows S4-4,S4-8] [--json out.json] [--folder DIR] [--s0-result f] [--s1-result f] [--s2-result f]
        [--s3-result f] [--heavy-result f] [--phase-result f] [--upgrade-result f] [--dash-result f] [--phase NAME --out DIR]
Rows that need a browser (S4-2), two services (S4-30..32), restarts (S4-22) or volume (S4-3) read the result files of
dash4.py, upgrade4.py, the restart phases and heavy4.py.  Credentials are short letter-only placeholders, scrubbed from output.
PROBE_CANDIDATE=1: starting-policy exactness off (rules 1-4 still audited).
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
import lib4  # noqa: E402
import lib  # noqa: E402
from lib4 import (F, SC, O, T1, T2, ERR, call, reset, world, ok, need, warn, scrub, rel3, req, scan2, adv2, all_exposures4,
                  exps4, summ4, dep4, Model4, S4, deps, V1, RANGE_ANY, is_err, want, q, amend, withdraw, flag, accept, inrange2,
                  canon, cmp, sort_versions, ECOS)  # noqa: E402
from lib import WARN, Stop  # noqa: E402
import lib2  # noqa: E402
from lib2 import POOLS, pick_ranges  # noqa: E402

PROBES = []
ARGS = None


def probe(row, title):
    def deco(fn):
        PROBES.append((row, title, fn))
        return fn
    return deco


def libz(n=3, crit=None):
    """libz 1.0.0 .. 2.0.0 (wren), A1 (severity 50: fix-by +90) covering below 1.1.0 published day 0, e3 running 1.0.0 from day 0."""
    s = S4(deps(max(n, 3), crit=crit))
    s.rels('libz', ['1.0.0', '1.1.0', '1.2.0', '2.0.0'], 0)
    s.fixed('A1', 'libz', '1.1.0', sev=50, day=0)
    s.scan('e3', [('libz', '1.0.0')], 0)
    return s


def advrec(aid, tok=O):
    r = call('GET', '/advisories/%s' % aid, token=tok)
    return r.j.get('advisory') if r.s == 200 and isinstance(r.j, dict) else None


def adv_fields_ok(a, what):
    need_ = {'advisory_id', 'package', 'ranges', 'severity', 'likelihood', 'published_day', 'exploited_day', 'amended_day', 'withdrawn_day'}
    ok(isinstance(a, dict) and need_ <= set(a), '%s: advisory record lacks %s: %r' % (what, sorted(need_ - set(a or {})), a))


def rnd_ranges(eco='wren', hi='1.2.0'):
    return [{'introduced': None, 'fixed': hi}]


# ====================== S4-0 ======================

@probe('S4-0', 'stage-1..3 requirements continue: every stage-1, stage-2 and stage-3 probe re-run against stage-4/ (adapted only where a row changes an answer); stage-1/2/3 untouched')
def s4_0():
    for fn, label, minrows in ((ARGS.s1_result, 'stage-1', 60), (ARGS.s2_result, 'stage-2', 38), (ARGS.s3_result, 'stage-3', 20)):
        if not fn or not os.path.exists(fn):
            ERR.append('NOT RUN: %s probe results not given' % label)
            continue
        rows = json.load(open(fn))
        ok(len(rows) >= minrows, 'only %d %s rows were run' % (len(rows), label))
        for r in rows:
            if r['status'] != 'PASS':
                ERR.append('%s row %s %s: %s' % (label, r['row'], r['status'], ' | '.join(r['failures'])[:500]))
    fn = ARGS.s0_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: orchestrator facts not given (--s0-result)')
    else:
        j = json.load(open(fn))
        for k in ('stage1_diff', 'stage2_diff', 'stage3_diff'):
            ok(not j.get(k), '%s differs from the accepted revision: %s' % (k[:6], j.get(k)))


# ====================== S4-1..3: mandate rows from result files ======================

@probe('S4-1', 'mandate: own Dockerfile, RUN.md and source inside stage-4/; no Git metadata or agent instruction files; stage-1/2/3 unchanged; no copied test/measurement material')
def s4_1():
    f = ARGS.folder
    if not f or not os.path.isdir(f):
        ERR.append('NOT RUN: service folder not mounted (--folder)')
        return
    for need_ in ('Dockerfile', 'RUN.md'):
        ok(os.path.isfile(os.path.join(f, need_)), '%s missing in stage-4/' % need_)
    ok(not os.path.exists(os.path.join(f, '.git')), 'stage-4/ carries Git metadata')
    for root, dirs, files in os.walk(f):
        for n in files:
            if n.lower() in ('claude.md', 'agents.md', 'gemini.md', '.cursorrules'):
                ERR.append('agent instruction file in stage-4/: %s' % os.path.join(root, n))
        if '.git' in dirs:
            ERR.append('nested .git in %s' % root)
            dirs.remove('.git')
    ok(os.path.isdir(os.path.join(f, 'app')) or any(n.endswith('.py') for n in os.listdir(f)), 'no source found in stage-4/')
    fn = ARGS.s0_result
    if fn and os.path.exists(fn):
        j = json.load(open(fn))
        ok(not j.get('stage1_diff') and not j.get('stage2_diff') and not j.get('stage3_diff'),
           'stage-1/2/3 changed: %s %s %s' % (j.get('stage1_diff'), j.get('stage2_diff'), j.get('stage3_diff')))
        ok(j.get('static_rc', 0) == 0, 'static check: %s' % j.get('static'))
        if j.get('contam_hits'):
            warn('contamination search hits (judged by hand): %s' % j.get('contam_hits'))
    else:
        ERR.append('NOT RUN: orchestrator facts not given (--s0-result)')


@probe('S4-2', 'app quality: dashboard states at 390x844 and 1280x800 (S2-30..S2-38 continue), screenshots read against DASHBOARD.md')
def s4_2():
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


@probe('S4-3', 'resource bars at the data limits (amendments, late scans, acceptances, known/as_of reads): every answer < 0.5 s, import/reset < 5 s')
def s4_3():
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


# ====================== S4-4 amendments ======================

@probe('S4-4', 'POST /advisories/{id}/amendments: day + at least one of ranges/severity, each as §7; 200 {"advisory"}; check order token, caller, path, body, key, stale_time, state')
def s4_4():
    s = libz()
    # caller and token
    ok(call('POST', '/advisories/A1/amendments', {'day': 1, 'severity': 60}, token=None).s == 401, 'no token must be 401')
    ok(call('POST', '/advisories/A1/amendments', {'day': 1, 'severity': 60}, token='nosuchtoken').s == 401, 'bad token must be 401')
    for tk, nm in ((O, 'ops'), (T1, 'team'), (SC, 'scanner')):
        want(call('POST', '/advisories/A1/amendments', {'day': 1, 'severity': 60}, token=tk), 403, 'forbidden', what='%s caller' % nm)
    # path before body
    want(call('POST', '/advisories/NOPE/amendments', {'day': 1, 'severity': 60}, token=F), 404, 'not_found', what='unknown advisory')
    want(call('POST', '/advisories/NOPE/amendments', {'bogus': 1}, token=F), 404, 'not_found', what='unknown advisory with a bad body: path before body')
    # body validation
    good = {'introduced': None, 'fixed': '1.2.0'}
    bad = [
        ({'day': 1}, 'neither ranges nor severity'),
        ({}, 'empty body'),
        ({'severity': 60}, 'no day'),
        ({'day': 1, 'severity': 60, 'extra': 1}, 'extra field'),
        ({'day': 1, 'ranges': [good], 'likelihood': 5}, 'likelihood is not amendable'),
        ({'day': -1, 'severity': 60}, 'negative day'),
        ({'day': '1', 'severity': 60}, 'string day'),
        ({'day': True, 'severity': 60}, 'bool day'),
        ({'day': 1.5, 'severity': 60}, 'float day'),
        ({'day': None, 'severity': 60}, 'null day'),
        ({'day': 1, 'severity': -1}, 'severity -1'),
        ({'day': 1, 'severity': 101}, 'severity 101'),
        ({'day': 1, 'severity': True}, 'bool severity'),
        ({'day': 1, 'severity': 50.5}, 'float severity'),
        ({'day': 1, 'severity': '50'}, 'string severity'),
        ({'day': 1, 'severity': None}, 'null severity'),
        ({'day': 1, 'ranges': []}, 'empty ranges'),
        ({'day': 1, 'ranges': None}, 'null ranges'),
        ({'day': 1, 'ranges': good}, 'ranges not a list'),
        ({'day': 1, 'ranges': [good] * 11}, '11 ranges'),
        ({'day': 1, 'ranges': [{'introduced': None}]}, 'range without fixed'),
        ({'day': 1, 'ranges': [{'introduced': None, 'fixed': '1.2.0', 'x': 1}]}, 'range with extra key'),
        ({'day': 1, 'ranges': [{'introduced': None, 'fixed': 'not.a.version!'}]}, 'invalid version text'),
        ({'day': 1, 'ranges': [{'introduced': '1.2.0', 'fixed': '1.1.0'}]}, 'introduced above fixed'),
        ({'day': 1, 'ranges': [{'introduced': '1.1.0', 'fixed': '1.1.0'}]}, 'introduced equal fixed'),
        ({'day': 1, 'ranges': ['x']}, 'range not an object'),
    ]
    for body, what in bad:
        want(call('POST', '/advisories/A1/amendments', body, token=F), 422, 'validation_failed', what='amendment with %s' % what)
    ok(call('POST', '/advisories/A1/amendments', raw='[1]', token=F).s == 422, 'array body must be 422')
    ok(call('POST', '/advisories/A1/amendments', raw='not json', token=F).s == 422, 'non-json body must be 422')
    ok(advrec('A1') and advrec('A1').get('amended_day') is None, 'refused amendments must leave no trace (amended_day null)')
    # severity extremes and each variant accepted
    s.amend('A1', 1, sev=0)
    ok((advrec('A1') or {}).get('severity') == 0, 'severity 0 accepted')
    s.amend('A1', 1, sev=100)
    s.amend('A1', 2, ranges=[good])
    s.amend('A1', 3, ranges=[good, {'introduced': '1.2.0', 'fixed': None}], sev=70)
    r = amend('A1', 4, [{'introduced': '0.1.0', 'fixed': None}], 30)
    want(r, 200, what='amendment with both')
    s.m.amend('A1', 4, [{'introduced': '0.1.0', 'fixed': None}], 30)
    a = r.j.get('advisory') if isinstance(r.j, dict) else None
    adv_fields_ok(a, 'amendment answer')
    ok(isinstance(r.j, dict) and set(r.j) == {'advisory'}, 'answer must be exactly {"advisory": ...}: %r' % r)
    if a:
        ok(a['ranges'] == [{'introduced': '0.1.0', 'fixed': None}] and a['severity'] == 30 and a['amended_day'] == 4 and a['withdrawn_day'] is None,
           'amendment answer values: %r' % a)
        ok(a.get('advisory_id') == 'A1' and a.get('package') == 'libz' and a.get('published_day') == 0, 'amendment answer keeps identity fields: %r' % a)
    ok(advrec('A1') == a, 'GET /advisories/A1 differs from the amendment answer')
    # stale_time after the repeated key, before state; 404 before stale
    want(call('POST', '/advisories/A1/amendments', {'day': 2, 'severity': 10}, token=F), 409, 'stale_time', what='amendment below the highest day')
    want(call('POST', '/advisories/NOPE/amendments', {'day': 2, 'severity': 10}, token=F), 404, 'not_found', what='unknown advisory before stale_time')
    want(call('POST', '/advisories/A1/amendments', {'day': 2, 'severity': 101}, token=F), 422, 'validation_failed', what='bad body before stale_time')
    ok(advrec('A1') == a, 'refused amendments changed the advisory')
    s.compare(tag='after amendments ')


@probe('S4-5', 'POST /advisories/{id}/withdrawal: body exactly day; 200 {"advisory"}; exposes nothing from then on; twice = 409 withdrawn')
def s4_5():
    s = libz()
    ok(call('POST', '/advisories/A1/withdrawal', {'day': 1}, token=None).s == 401, 'no token must be 401')
    for tk in (O, T1, SC):
        want(call('POST', '/advisories/A1/withdrawal', {'day': 1}, token=tk), 403, 'forbidden', what='non-feed caller')
    want(call('POST', '/advisories/NOPE/withdrawal', {'day': 1}, token=F), 404, 'not_found', what='unknown advisory')
    for body, what in (({}, 'no day'), ({'day': 1, 'x': 1}, 'extra field'), ({'day': -1}, 'negative'), ({'day': '1'}, 'string'),
                       ({'day': True}, 'bool'), ({'day': 1.0}, 'float'), ({'day': None}, 'null'), ({'day': 1, 'severity': 5}, 'severity field')):
        want(call('POST', '/advisories/A1/withdrawal', body, token=F), 422, 'validation_failed', what='withdrawal with %s' % what)
    ok((advrec('A1') or {}).get('withdrawn_day') is None, 'refused withdrawals must leave no trace')
    s.scan('e1', [('libz', '1.0.0')], 2)
    r = withdraw('A1', 4)
    want(r, 200, what='withdrawal')
    s.m.withdraw('A1', 4)
    a = r.j.get('advisory') if isinstance(r.j, dict) else None
    adv_fields_ok(a, 'withdrawal answer')
    if a:
        ok(a['withdrawn_day'] == 4 and a['amended_day'] is None, 'withdrawal answer: %r' % a)
    ok(isinstance(r.j, dict) and set(r.j) == {'advisory'}, 'withdrawal answer shape %r' % r)
    ok(all_exposures4(O) == [], 'a withdrawn advisory exposes nothing now: %s' % json.dumps(all_exposures4(O))[:200])
    ok(len(all_exposures4(O, as_of=3)) == 2, 'as_of before the withdrawal still shows the exposures: %s' % json.dumps(all_exposures4(O, as_of=3))[:200])
    ok(len(all_exposures4(O, as_of=2)) == 2 and len(all_exposures4(O, as_of=4)) == 0, 'as_of 2 shows two, as_of 4 none')
    want(call('POST', '/advisories/A1/withdrawal', {'day': 5}, token=F), 409, 'withdrawn', what='second withdrawal')
    # a plan never uses a withdrawn advisory
    p = lib.plan(5, 5)
    ok(p.s == 201 and p.j['plan']['upgrades'] == [], 'plan with only a withdrawn advisory must be empty: %r' % p)
    s.m.rec('plan', 5)
    summ = summ4(O).j
    ok(summ and summ.get('open_exposures') == 0 and summ.get('risk') == 0, 'summary after withdrawal: %r' % summ)
    s.compare_all(tag='withdraw ')


# ====================== S4-6 withdrawn is final; idempotency ======================

@probe('S4-6', 'amending, withdrawing, flagging a withdrawn advisory = 409 withdrawn (after stale_time); keys on amendments, withdrawals, acceptances repeat the first answer')
def s4_6():
    s = libz()
    s.fixed('A2', 'libz', '1.2.0', sev=40, day=0)
    s.scan('e1', [('libz', '1.0.0')], 1)
    s.withdraw('A1', 5)
    for what, r in (('amendment', amend('A1', 6, severity=10)), ('withdrawal', withdraw('A1', 6)), ('flag', flag('A1', 6)),
                    ('flag with since', flag('A1', 6, since=3)), ('flag with since before publication', flag('A1', 6, since=0))):
        want(r, 409, 'withdrawn', what=what + ' of a withdrawn advisory')
    # 422 before 409; stale_time before withdrawn
    want(amend('A1', 6, severity=101), 422, 'validation_failed', what='bad body on a withdrawn advisory')
    want(amend('A1', 3, severity=10), 409, 'stale_time', what='stale amendment on a withdrawn advisory')
    want(withdraw('A1', 3), 409, 'stale_time', what='stale withdrawal on a withdrawn advisory')
    want(flag('A1', 3), 409, 'stale_time', what='stale flag on a withdrawn advisory')
    # withdrawn is checked before before_publication
    s.fixed('A3', 'libz', '1.2.0', sev=40, day=8)
    s.withdraw('A3', 8)
    want(flag('A3', 9, since=2), 409, 'withdrawn', what='withdrawn before before_publication')
    # keys: same key same body repeats the first answer, also after the day moved on; other body = reuse
    k = 'kamend%d' % lib.RUN
    r1 = call('POST', '/advisories/A2/amendments', {'day': 9, 'severity': 80}, token=F, key=k)
    want(r1, 200, what='amendment with a key')
    s.m.amend('A2', 9, None, 80)
    s.rel('other', '1.0.0', 12)
    r2 = call('POST', '/advisories/A2/amendments', {'day': 9, 'severity': 80}, token=F, key=k)
    ok(r2.s == 200 and r2.j == r1.j, 'replay of an amendment after the day moved on must repeat the first answer, got %r' % r2)
    want(call('POST', '/advisories/A2/amendments', {'day': 12, 'severity': 80}, token=F, key=k), 409, 'idempotency_key_reuse', what='key with another body')
    k = 'kwd%d' % lib.RUN
    r1 = call('POST', '/advisories/A2/withdrawal', {'day': 12}, token=F, key=k)
    want(r1, 200, what='withdrawal with a key')
    s.m.withdraw('A2', 12)
    r2 = call('POST', '/advisories/A2/withdrawal', {'day': 12}, token=F, key=k)
    ok(r2.s == 200 and r2.j == r1.j, 'replay of a withdrawal must repeat the first answer (not 409 withdrawn), got %r' % r2)
    s.fixed('A4', 'libz', '1.2.0', sev=40, day=12)
    s.scan('e2', [('libz', '1.0.0')], 12)
    k = 'kacc%d' % lib.RUN
    r1 = call('POST', '/acceptances', {'deployment_id': 'e2', 'advisory_id': 'A4', 'until': 20, 'day': 12}, token=O, key=k)
    want(r1, 201, what='acceptance with a key')
    s.m.accept('e2', 'A4', 12, 20)
    s.withdraw('A4', 13)
    r2 = call('POST', '/acceptances', {'deployment_id': 'e2', 'advisory_id': 'A4', 'until': 20, 'day': 12}, token=O, key=k)
    ok(r2.s == 201 and r2.j == r1.j, 'replay of an acceptance must repeat the first answer, got %r' % r2)
    want(call('POST', '/acceptances', {'deployment_id': 'e2', 'advisory_id': 'A4', 'until': 21, 'day': 13}, token=O, key=k), 409, 'idempotency_key_reuse',
         what='acceptance key with another body')
    k = 'kflag%d' % lib.RUN
    s.fixed('A5', 'libz', '1.2.0', sev=40, day=13)
    r1 = call('POST', '/advisories/A5/exploited', {'day': 14, 'since': 13}, token=F, key=k)
    want(r1, 200, what='flag with since and a key')
    s.m.exploit('A5', 14, 13)
    r2 = call('POST', '/advisories/A5/exploited', {'day': 14, 'since': 13}, token=F, key=k)
    ok(r2.s == 200 and r2.j == r1.j, 'flag replay: %r' % r2)
    want(call('POST', '/advisories/A5/exploited', {'day': 14, 'since': 12}, token=F, key=k), 409, 'idempotency_key_reuse', what='flag key with another since')
    s.compare_all(tag='withdrawn ', knowns=False)


# ====================== S4-7 advisory record ======================

@probe('S4-7', 'the advisory record shows current ranges and severity and always carries amended_day and withdrawn_day (create, amend, withdraw, flag, GET, list, export)')
def s4_7():
    s = libz()
    r = adv2('A9', 'wren', 'libz', [{'introduced': None, 'fixed': '2.0.0'}, {'introduced': None, 'fixed': '1.2.0'}], sev=33, lik=7, day=1)
    want(r, 201, what='new advisory')
    s.m.advisory('A9', 'wren', 'libz', [{'introduced': None, 'fixed': '2.0.0'}, {'introduced': None, 'fixed': '1.2.0'}], 33, 7, 1)
    a = r.j.get('advisory') if isinstance(r.j, dict) else None
    adv_fields_ok(a, 'POST /advisories answer')
    if a:
        ok(a['amended_day'] is None and a['withdrawn_day'] is None, 'new advisory: amended_day and withdrawn_day must be null: %r' % a)
        ok(a['ranges'] == [{'introduced': None, 'fixed': '2.0.0'}, {'introduced': None, 'fixed': '1.2.0'}], 'ranges echoed as given: %r' % a['ranges'])
    adv_fields_ok(advrec('A1'), 'GET A1')
    lst = call('GET', '/advisories?limit=500', token=O)
    ok(lst.s == 200 and isinstance(lst.j, dict), 'GET /advisories list: %r' % lst)
    if lst.s == 200 and isinstance(lst.j, dict):
        items = lst.j.get('advisories', [])
        ok(items and all('amended_day' in x and 'withdrawn_day' in x for x in items), 'every advisory in the list carries amended_day and withdrawn_day: %r' % items[:1])
    s.amend('A9', 2, sev=44)
    s.amend('A9', 3, ranges=[{'introduced': None, 'fixed': '1.1.0'}])
    a = advrec('A9')
    if a:
        ok(a['severity'] == 44 and a['ranges'] == [{'introduced': None, 'fixed': '1.1.0'}] and a['amended_day'] == 3 and a['withdrawn_day'] is None,
           'after two amendments: %r' % a)
    f = flag('A9', 4, since=2)
    want(f, 200, what='flag with since')
    s.m.exploit('A9', 4, 2)
    af = f.j.get('advisory') if isinstance(f.j, dict) else None
    adv_fields_ok(af, 'flag answer')
    if af:
        ok(af['exploited_day'] == 2 and af['amended_day'] == 3 and af['withdrawn_day'] is None, 'flag answer: %r' % af)
    s.withdraw('A9', 5)
    a = advrec('A9')
    if a:
        ok(a['withdrawn_day'] == 5 and a['amended_day'] == 3 and a['exploited_day'] == 2 and a['severity'] == 44, 'after withdrawal: %r' % a)
    for nm in ('A1',):
        a = advrec(nm)
        ok(a and a['amended_day'] is None and a['withdrawn_day'] is None, 'untouched advisory keeps nulls: %r' % a)
    # the amended advisory shows the current values when read at an earlier day (the record is current, not historical)
    ok((advrec('A9') or {}).get('severity') == 44, 'record is the current one')


# ====================== S4-8 .. S4-10 amendment moments, flags ======================

@probe('S4-8', 'an amendment or withdrawal takes effect from its moment on: closes/opens exposures on its day; closed then covered again = a new exposure (§9)')
def s4_8():
    s = libz()
    s.scan('e1', [('libz', '1.1.0')], 2)
    want(amend('A1', 3, [{'introduced': None, 'fixed': '1.2.0'}]), 200, what='sample amendment')
    s.m.amend('A1', 3, [{'introduced': None, 'fixed': '1.2.0'}])
    got = [(e['deployment_id'], e['opened_day']) for e in all_exposures4(O)]
    ok(got == [('e1', 3), ('e3', 0)], 'after the amendment e1 opened on day 3 and e3 on day 0: %s' % got)
    ok([(e['deployment_id']) for e in all_exposures4(O, as_of=2)] == ['e3'], 'as_of=2 shows only e3 (the amendment is from day 3 on)')
    # narrowing: e3's 1.0.0 stops being covered: introduced 1.1.0
    s.amend('A1', 5, [{'introduced': '1.1.0', 'fixed': '1.2.0'}])
    ok([(e['deployment_id']) for e in all_exposures4(O)] == ['e1'], 'narrowing closes e3 on day 5: %s' % [e['deployment_id'] for e in all_exposures4(O)])
    ok([(e['deployment_id']) for e in all_exposures4(O, as_of=4)] == ['e1', 'e3'], 'as_of=4 still shows both')
    # widening again: e3 is exposed again = a new exposure opened on day 8 (not 0)
    s.amend('A1', 8, [{'introduced': None, 'fixed': '1.2.0'}])
    rows = {e['deployment_id']: e for e in all_exposures4(O)}
    ok(rows.get('e3', {}).get('opened_day') == 8, 'closed then covered again is a new exposure opened on day 8: %r' % rows.get('e3'))
    ok(rows.get('e1', {}).get('opened_day') == 3, 'e1 stays opened on day 3 across the narrowing? it was closed on day 5 only if 1.1.0 left the range: %r' % rows.get('e1'))
    s.compare_all(tag='amend moments ')


@probe('S4-9', 'POST /advisories/{id}/exploited may carry since: integer 0..the flag\'s day; anything else = 422; without since as §7')
def s4_9():
    s = libz()
    s.fixed('A2', 'libz', '1.2.0', sev=50, day=0)
    for since, what in ((True, 'bool'), (1.5, 'float'), ('2', 'string'), (-1, 'negative'), (11, 'above the flag day'), ([1], 'list'), ({}, 'object')):
        want(call('POST', '/advisories/A2/exploited', {'day': 10, 'since': since}, token=F), 422, 'validation_failed', what='since %s' % what)
    want(call('POST', '/advisories/A2/exploited', {'day': 10, 'since': 3, 'x': 1}, token=F), 422, 'validation_failed', what='extra field')
    ok((advrec('A2') or {}).get('exploited_day') is None, 'refused flags must leave exploited_day null')
    r = flag('A2', 10, since=10)
    want(r, 200, what='since = day')
    s.m.exploit('A2', 10, 10)
    ok(r.j['advisory']['exploited_day'] == 10, 'since = day: %r' % r.j)
    s.fixed('A3', 'libz', '1.2.0', sev=50, day=10)
    r = flag('A3', 12, since=10)
    want(r, 200, what='since at publication')
    s.m.exploit('A3', 12, 10)
    ok(r.j['advisory']['exploited_day'] == 10, 'since = published day: %r' % r.j)
    s.fixed('A4', 'libz', '1.2.0', sev=50, day=12)
    r = flag('A4', 13)
    want(r, 200, what='no since')
    s.m.exploit('A4', 13, None)
    ok(r.j['advisory']['exploited_day'] == 13, 'without since the flag day: %r' % r.j)
    s.compare_all(tag='since ', knowns=False)


@probe('S4-10', 'since earlier than published_day = 409 before_publication; exploited_day becomes since; reads at a day >= since show exploited true')
def s4_10():
    s = libz()
    s.fixed('A2', 'libz', '1.2.0', sev=50, day=5)
    s.scan('e1', [('libz', '1.0.0')], 5)
    s.rel('x', '1.0.0', 8)
    want(flag('A2', 8, since=4), 409, 'before_publication', what='since 4 before publication 5')
    want(flag('A2', 7, since=4), 409, 'stale_time', what='stale before before_publication')
    want(call('POST', '/advisories/NOPE/exploited', {'day': 8, 'since': 4}, token=F), 404, 'not_found', what='unknown advisory')
    want(flag('A2', 8, since=9), 422, 'validation_failed', what='since above day beats before_publication (422 first)')
    ok((advrec('A2') or {}).get('exploited_day') is None, 'refused flag left exploited_day set')
    r = flag('A2', 8, since=5)
    want(r, 200, what='since = published_day')
    s.m.exploit('A2', 8, 5)
    ok(r.j['advisory']['exploited_day'] == 5, 'exploited_day = since: %r' % r.j)
    rows = {(e['deployment_id'], e['advisory_id']): e for e in all_exposures4(O, as_of=6)}
    ok(rows.get(('e1', 'A2'), {}).get('exploited') is True, 'as_of=6 (>= since, < flag day) shows exploited true: %r' % rows.get(('e1', 'A2')))
    ok({k: v['exploited'] for k, v in {(e['deployment_id'], e['advisory_id']): e for e in all_exposures4(O, as_of=5)}.items()}.get(('e1', 'A2')) is True,
       'as_of=5 (= since) shows exploited true')
    # known: the flag was not known at the end of day 7
    rows = {(e['deployment_id'], e['advisory_id']): e for e in all_exposures4(O, as_of=6, known=7)}
    ok(rows.get(('e1', 'A2'), {}).get('exploited') is False, 'as_of=6 known=7: the flag (day 8) was not known: %r' % rows.get(('e1', 'A2')))
    rows = {(e['deployment_id'], e['advisory_id']): e for e in all_exposures4(O, as_of=6, known=8)}
    ok(rows.get(('e1', 'A2'), {}).get('exploited') is True, 'as_of=6 known=8: known by then: %r' % rows.get(('e1', 'A2')))
    sm = summ4(O, as_of=6).j
    ok(sm and sm['exploited_open'] == 2, 'summary as_of=6 counts exploited open exposures: %r' % sm)
    s.compare_all(tag='since reads ')


# ====================== S4-11 .. S4-14 moments ======================

@probe('S4-11', 'requests ordered by (day, acceptance order); same-day requests by the order accepted (scan/amendment/withdrawal interleavings)')
def s4_11():
    s = libz()
    s.scan('e1', [('libz', '1.0.0')], 3)
    s.scan('e1', [('libz', '1.1.0')], 3)          # same day, later: wins
    ok([e['deployment_id'] for e in all_exposures4(O)] == ['e3'], 'later same-day scan wins: e1 is no longer exposed')
    s.scan('e2', [('libz', '1.0.0')], 3)
    s.amend('A1', 3, [{'introduced': None, 'fixed': '1.0.0'}])   # same day, after the scans: closes everything
    ok(all_exposures4(O) == [], 'amendment accepted after the scans, same day: nothing is exposed now')
    s.amend('A1', 3, [{'introduced': None, 'fixed': '1.2.0'}])   # same day again: e1 (1.1.0) and e2/e3 expose again
    rows = {e['deployment_id']: e['opened_day'] for e in all_exposures4(O)}
    ok(rows == {'e1': 3, 'e2': 3, 'e3': 3}, 'after reopening on day 3 all three opened on day 3: %s' % rows)
    s.compare_all(tag='same day order ')
    s2 = libz()
    s2.scan('e1', [('libz', '1.0.0')], 4)
    s2.withdraw('A1', 4)
    s2.scan('e1', [('libz', '1.0.0')], 4)
    ok(all_exposures4(O) == [], 'a withdrawal accepted before a same-day scan keeps the advisory closed')
    s2.compare_all(tag='same day withdrawal ')


@probe('S4-12', 'a deployment runs, at a moment, what its last scan up to that moment reported; late scan inserted by (day, order)')
def s4_12():
    s = libz()
    s.rel('pad', '1.0.0', 17)
    s.scan('e1', [('libz', '1.2.0')], 5)     # late scan day 5, accepted at day 17: runs 1.2.0 from 5 on
    s.scan('e1', [('libz', '1.0.0')], 3)     # later accepted, earlier day (14 lower): runs 1.0.0 only from 3 to 5
    rows = {(e['deployment_id'], e['opened_day']) for e in all_exposures4(O, as_of=4)}
    ok(('e1', 3) in rows, 'as_of=4: e1 runs 1.0.0 from day 3: %s' % sorted(rows))
    ok(all('e1' != e['deployment_id'] for e in all_exposures4(O, as_of=5)), 'as_of=5: the day-5 scan (1.2.0) is the last up to then, e1 not exposed')
    ok(all('e1' != e['deployment_id'] for e in all_exposures4(O)), 'now: the last scan by day is the day-5 one (1.2.0)')
    d = dep4('e1', O).j
    ok(d and d['deployment']['packages'] == [{'ecosystem': 'wren', 'package': 'libz', 'version': '1.2.0'}] and d['deployment']['last_scan_day'] == 5,
       'deployment e1 now: packages of the last scan by day, last_scan_day 5: %r' % d)
    s.compare_all(tag='late scan order ')


@probe('S4-13', 'an advisory has, at a moment, the ranges and severity of its last amendment up to then, or those it was published with; nothing before publication or after withdrawal')
def s4_13():
    s = libz()
    s.scan('e1', [('libz', '1.1.0')], 0)
    s.amend('A1', 4, [{'introduced': None, 'fixed': '1.2.0'}], sev=95)
    s.amend('A1', 6, sev=10)
    s.rel('pad', '1.0.0', 15)
    # a late scan on day 2 for e2 (before the amendment): covered by the ranges as published, not by the amended ones
    s.scan('e2', [('libz', '1.1.0')], 2)
    rows = {(e['deployment_id'], e['opened_day']) for e in all_exposures4(O)}
    ok(('e2', 4) in rows, 'e2 (late scan day 2 running 1.1.0) becomes exposed at the amendment of day 4, not on day 2: %s' % sorted(rows))
    ok(('e1', 4) in rows, 'e1 exposed from day 4')
    r6 = {e['deployment_id']: e for e in all_exposures4(O, as_of=6)}
    r4 = {e['deployment_id']: e for e in all_exposures4(O, as_of=4)}
    ok(r4.get('e1', {}).get('fix_by') == 4 + 7, 'as_of=4 severity 95: fix_by 4+7: %r' % r4.get('e1'))
    ok(r6.get('e1', {}).get('fix_by') == 4 + 180, 'as_of=6 severity 10: fix_by 4+180: %r' % r6.get('e1'))
    # before publication: a late scan for a day before the advisory's publication shows nothing earlier than publication
    s.fixed('A7', 'libz', '2.0.0', sev=50, day=21)
    s.rel('pad', '2.0.0', 22)
    s.scan('e1', [('libz', '1.1.0')], 12)   # late 10 days: e1 already ran that
    ok(all(e['opened_day'] >= 21 for e in all_exposures4(O) if e['advisory_id'] == 'A7'), 'no exposure to A7 opened before its publication on day 21')
    s.compare_all(tag='covering ')


@probe('S4-14', 'an exposure runs from the moment rule 2 starts to hold until it stops; opened_day = day of its first moment (late scan / amendment can open before the highest day)')
def s4_14():
    s = libz()
    s.rel('pad', '1.0.0', 30)
    s.scan('e1', [('libz', '1.0.0')], 17)    # late 13 days: opened_day 17 although the highest day is 30
    ok({e['deployment_id']: e['opened_day'] for e in all_exposures4(O)}.get('e1') == 17, 'e1 opened on 17 (the late scan day), not 30')
    ok(all('e1' != e['deployment_id'] for e in all_exposures4(O, as_of=16)) and any('e1' == e['deployment_id'] for e in all_exposures4(O, as_of=17)),
       'as_of=16 does not show e1, as_of=17 does')
    s.scan('e1', [('libz', '1.2.0')], 20)    # closes on day 20
    ok(all('e1' != e['deployment_id'] for e in all_exposures4(O)), 'closed on day 20')
    s.scan('e1', [('libz', '1.0.0')], 29)    # late scan day 29: running again from 29 (a new exposure, opened 29)
    rows = {e['deployment_id']: e['opened_day'] for e in all_exposures4(O)}
    ok(rows.get('e1') == 29, 'reopened exposure is a new one opened on 29: %s' % rows)
    s.compare_all(tag='opened_day ')


# ====================== S4-15 / S4-16 / S4-17 ======================

@probe('S4-15', 'rule 5: fix_by = opened_day + days of the severity on the day read (amendment moves fix_by/overdue from its day on; reads before it show the old severity)')
def s4_15():
    s = libz()
    # opened day 0 with severity 50 (fix_by 90); amend at day 10 to 95 (fix_by 7): overdue from day 10 on
    s.amend('A1', 10, sev=95)
    s.rel('pad', '1.0.0', 12)
    now = {e['deployment_id']: e for e in all_exposures4(O)}['e3']
    ok(now['fix_by'] == 7 and now['overdue'] is True, 'now: severity 95 => fix_by 7 and overdue on day 12: %r' % now)
    for d, fb, od in ((9, 90, False), (10, 7, True), (11, 7, True)):
        e = {x['deployment_id']: x for x in all_exposures4(O, as_of=d)}['e3']
        ok(e['fix_by'] == fb and e['overdue'] is od, 'as_of=%d: fix_by %d overdue %s, got %r' % (d, fb, od, e))
    # the other way: lower severity moves fix_by later and clears overdue
    s.fixed('A2', 'libz', '1.1.0', sev=95, day=12)
    s.amend('A2', 20, sev=5)
    s.rel('pad2', '1.0.0', 30)
    e = [x for x in all_exposures4(O, as_of=20) if x['advisory_id'] == 'A2'][0]
    ok(e['fix_by'] == 12 + 180 and e['overdue'] is False, 'as_of=20 after lowering A2 to 5: fix_by 192 not overdue: %r' % e)
    e19 = [x for x in all_exposures4(O, as_of=19) if x['advisory_id'] == 'A2'][0]
    ok(e19['fix_by'] == 19 and e19['overdue'] is False, 'as_of=19: fix_by 19, not overdue (day 19 is not above 19): %r' % e19)
    s.compare_all(tag='fix_by by day read ')
    sm = summ4(O).j
    ok(sm == s.m.summary(), 'summary %r vs model %r' % (sm, s.m.summary()))


@probe('S4-16', 'reading the past shows each day as known now, including what a late scan received afterwards says about it')
def s4_16():
    s = libz()
    s.rel('pad', '1.0.0', 20)
    ok(len(all_exposures4(O, as_of=10)) == 1, 'before the late scan: one exposure on day 10')
    s.scan('e1', [('libz', '1.0.0')], 10)
    ok(len(all_exposures4(O, as_of=10)) == 2 and len(all_exposures4(O, as_of=9)) == 1, 'after the late scan day 10: as_of=10 shows 2, as_of=9 shows 1')
    ok(summ4(O, as_of=10).j['open_exposures'] == 2, 'summary as_of=10 shows the late scan too')
    s.scan('e1', [('libz', '1.2.0')], 12)
    ok(len(all_exposures4(O, as_of=11)) == 2 and len(all_exposures4(O, as_of=12)) == 1, 'later scan closes: as_of=11 two, as_of=12 one')
    s.compare_all(tag='past as known now ')


@probe('S4-17', 'GET /deployments/{id}?as_of= packages = last scan by (day, order) with day <= as_of, last_scan_day = highest scan day <= as_of; without as_of: last by day, highest day among all scans')
def s4_17():
    s = S4(deps(2))
    s.rels('libz', ['1.0.0', '1.1.0', '1.2.0'], 0)
    s.scan('e1', [('libz', '1.0.0')], 0)
    s.scan('e1', [('libz', '1.2.0')], 20)
    s.scan('e1', [('libz', '1.1.0')], 6)      # late, accepted last
    ok(dep4('e1').j['deployment']['packages'][0]['version'] == '1.2.0' and dep4('e1').j['deployment']['last_scan_day'] == 20,
       'now: the day-20 scan is the last by day; last_scan_day 20: %r' % dep4('e1').j)
    for d, v, l in ((0, '1.0.0', 0), (5, '1.0.0', 0), (6, '1.1.0', 6), (19, '1.1.0', 6), (20, '1.2.0', 20)):
        got = dep4('e1', as_of=d).j
        ok(got and got['deployment']['packages'][0]['version'] == v and got['deployment']['last_scan_day'] == l, 'e1 as_of=%d: %s %d, got %r' % (d, v, l, got))
    # late scan as the only newer-by-day scan: last_scan_day is its day
    s.scan('e2', [('libz', '1.0.0')], 8)
    got = dep4('e2').j['deployment']
    ok(got['last_scan_day'] == 8 and dep4('e2', as_of=7).j['deployment']['last_scan_day'] is None and dep4('e2', as_of=7).j['deployment']['packages'] == [],
       'e2: only a scan dated 8: last_scan_day 8 now, null with no packages as_of=7: %r' % got)
    s.compare_all(tag='deployments ', knowns=False)


# ====================== S4-18 .. S4-19 late scans ======================

@probe('S4-18', 'a scan may be up to 14 days lower than the highest day (409 stale_time below); every other request keeps §3; late scans do not move the highest day')
def s4_18():
    s = libz()
    s.rel('pad', '1.0.0', 20)
    s.scan('e1', [('libz', '1.0.0')], 6)           # 14 lower: accepted
    want(scan2('e2', [('wren', 'libz', '1.0.0')], 5), 409, 'stale_time', what='scan 15 lower')
    ok(len(all_exposures4(O, as_of=6)) == 2, 'refused scan left no trace')
    want(call('POST', '/deployments/e2/scans', {'day': 5, 'packages': 'x'}, token=SC), 422, 'validation_failed', what='bad body before stale_time')
    want(call('POST', '/deployments/NOPE/scans', {'day': 5, 'packages': []}, token=SC), 404, 'not_found', what='unknown deployment before stale_time')
    want(call('POST', '/deployments/e2/scans', {'day': 5, 'packages': [{'ecosystem': 'wren', 'package': 'libz', 'version': '9.9.9'}]}, token=SC), 409, None,
         what='scan of an unreleased version 15 lower is some 409')
    # every other request: below the highest day = stale_time as before
    want(call('POST', '/releases', {'package': 'z', 'version': '1.0.0', 'ecosystem': 'wren', 'day': 19}, token=F), 409, 'stale_time', what='release 1 lower')
    want(call('POST', '/advisories', {'advisory_id': 'ZZ', 'package': 'libz', 'ecosystem': 'wren', 'ranges': [RANGE_ANY], 'severity': 5, 'likelihood': 1, 'day': 19}, token=F),
         409, 'stale_time', what='advisory 1 lower')
    want(call('POST', '/deployments/e1/changes', {'day': 19, 'criticality': 2}, token=O), 409, 'stale_time', what='change 1 lower')
    want(amend('A1', 19, severity=5), 409, 'stale_time', what='amendment 1 lower')
    want(accept('e3', 'A1', 30, 19), 409, 'stale_time', what='acceptance 1 lower')
    want(call('POST', '/plans', {'day': 19, 'slots': 1}, token=O), 409, 'stale_time', what='plan 1 lower')
    # the late scan did not lower or raise the highest day
    ok(summ4(O).j['day'] == 20, 'summary day stays 20 after the late scan: %r' % summ4(O).j)
    ok(summ4(O, as_of=21).s == 422, 'as_of 21 is above the highest accepted day 20')
    ok(call('GET', '/summary?as_of=20', token=O).s == 200, 'as_of 20 ok')
    # a late scan above the highest day raises it like any request
    s.scan('e2', [('libz', '1.0.0')], 22)
    ok(summ4(O).j['day'] == 22, 'a scan on day 22 raises the highest day')
    s.scan('e2', [('libz', '1.0.0')], 8)         # 14 lower than 22: accepted
    want(scan2('e2', [('wren', 'libz', '1.0.0')], 7), 409, 'stale_time', what='scan 15 lower than the new highest day')
    # replay of a scan that became stale is answered from the key
    k = 'klate%d' % lib.RUN
    body = {'day': 21, 'packages': [{'ecosystem': 'wren', 'package': 'libz', 'version': '1.0.0'}]}
    r1 = call('POST', '/deployments/e1/scans', body, token=SC, key=k)
    want(r1, 200, what='scan with key')
    s.m.scan('e1', [('wren', 'libz', '1.0.0')], 21)
    s.rel('pad2', '1.0.0', 40)
    r2 = call('POST', '/deployments/e1/scans', body, token=SC, key=k)
    ok(r2.s == 200 and r2.j == r1.j, 'replay after the window closed repeats the first answer: %r' % r2)
    s.compare_all(tag='stale window ', knowns=False)


@probe('S4-19', 'a scan with a lower day than another scan of the same deployment changes what it runs only until the later scan; last_scan_day = highest day; exposures re-derived (sample: opened 6, fix_by 96)')
def s4_19():
    s = libz()
    s.rel('libq', '1.0.0', 20)
    s.scan('e1', [('libz', '1.0.0')], 6)
    got = [e for e in all_exposures4(O, dep='e1')]
    ok(len(got) == 1 and got[0]['opened_day'] == 6 and got[0]['fix_by'] == 96, 'sample: opened 6, fix_by 96: %r' % got)
    ok([e['deployment_id'] for e in all_exposures4(O, as_of=6)] == ['e1', 'e3'] and [e['deployment_id'] for e in all_exposures4(O, as_of=5)] == ['e3'], 'as_of 6 / 5 as in the sample')
    # a scan dated 10 then a late one dated 8 accepted later: 8's packages run only until 10's scan
    s.scan('e2', [('libz', '1.2.0')], 10)
    s.scan('e2', [('libz', '1.0.0')], 8)
    ok([e['deployment_id'] for e in all_exposures4(O, as_of=9)] == ['e1', 'e2', 'e3'], 'e2 runs 1.0.0 on day 9: %s' % [e['deployment_id'] for e in all_exposures4(O, as_of=9)])
    ok([e['deployment_id'] for e in all_exposures4(O, as_of=10)] == ['e1', 'e3'], 'e2 runs 1.2.0 again from day 10')
    ok(dep4('e2').j['deployment']['packages'][0]['version'] == '1.2.0' and dep4('e2').j['deployment']['last_scan_day'] == 10, 'e2 record: packages of the day-10 scan, last_scan_day 10')
    # equal days: the later accepted wins
    s.scan('e2', [('libz', '1.0.0')], 10)
    ok(dep4('e2').j['deployment']['packages'][0]['version'] == '1.0.0', 'equal days: the later accepted scan wins')
    ok(any(e['deployment_id'] == 'e2' for e in all_exposures4(O)), 'e2 exposed again by the later day-10 scan')
    s.compare_all(tag='late scans ')


# ====================== S4-20 .. S4-22 known ======================

def known_world():
    """Requests of days 0..12; a scan dated 7 accepted last (after the day-12 requests); an acceptance, a flag with since."""
    s = libz()
    s.fixed('A2', 'libz', '1.2.0', sev=95, day=2)
    s.scan('e1', [('libz', '1.2.0')], 3)
    s.rel('r', '1.0.0', 6)
    s.amend('A1', 8, sev=95)
    s.accept('e3', 'A1', 40, 9)
    s.flag('A1', 10, since=4)
    s.scan('e2', [('libz', '1.0.0')], 10)
    s.rel('r', '1.1.0', 12)
    s.scan('e2', [('libz', '1.2.0')], 11)    # late 1 day: closes e2 from day 11
    s.scan('e1', [('libz', '1.2.0')], 12)
    s.scan('e1', [('libz', '1.0.0')], 7)     # late 5 days, accepted last: e1 exposed on days 7..11
    return s


@probe('S4-20', 'GET /exposures and /summary accept known with as_of (as_of <= known <= highest day); known alone or anything else = 422, checked after as_of')
def s4_20():
    s = known_world()
    top = s.m.top()
    for path in ('/exposures', '/summary'):
        want(call('GET', path + '?known=5', token=O), 422, 'validation_failed', what='%s known without as_of' % path)
        for as_of, known, what in ((5, 4, 'known below as_of'), (5, top + 1, 'known above the highest day'), (5, -1, 'negative known'),
                                   (5, 'abc', 'text'), (5, '5.5', 'decimal'), (5, True, 'bool text'), (5, '', 'empty'), (5, '05', 'leading zero'),
                                   (5, ' 6', 'leading space'), (5, '6 ', 'trailing space'), (5, '+6', 'plus sign'), (5, '1e1', 'exponent'),
                                   (5, '٦', 'arabic digit')):
            r = call('GET', '%s?as_of=%s&known=%s' % (path, as_of, str(known).lower() if isinstance(known, bool) else known), token=O)
            want(r, 422, 'validation_failed', what='%s as_of=5 known=%r (%s)' % (path, known, what))
        want(call('GET', path + '?as_of=5&known=6&known=7', token=O), 422, 'validation_failed', what='%s repeated known' % path)
        want(call('GET', path + '?as_of=%d&known=6' % (top + 1), token=O), 422, 'validation_failed', what='%s as_of above the highest day' % path)
        for k in (5, 6, top):
            want(call('GET', path + '?as_of=5&known=%d' % k, token=O), 200, what='%s as_of=5 known=%d' % (path, k))
    want(call('GET', '/exposures?as_of=5&known=6&deployment_id=NOPE', token=O), 404, 'not_found', what='deployment_id 404 before known')
    want(call('GET', '/exposures?as_of=5&known=6&limit=0', token=O), 422, 'validation_failed', what='bad limit')
    want(call('GET', '/exposures?as_of=5&known=6&ecosystem=nope', token=O), 422, 'validation_failed', what='bad ecosystem')
    ok(call('GET', '/exposures?as_of=5&known=6', token=None).s == 401, 'no token 401 before 422')
    # team scoping and filters with known
    ok(all_exposures4(T2, as_of=5, known=6) == [], 'team t2 owns nothing here')
    ok(all_exposures4(T1, as_of=9, known=top) == all_exposures4(O, as_of=9, known=top), 'team t1 owns everything here')


@probe('S4-21', 'known: day as_of as the service knew it at the end of day known = the log prefix before the first accepted request with day > known (a later-accepted late scan is not in it)')
def s4_21():
    s = known_world()
    top = s.m.top()
    # literal: the day-7 scan of e1 was accepted after requests of days 8..12
    for k in (7, 10, 11):
        rows = {e['deployment_id'] for e in all_exposures4(O, as_of=7, known=k)}
        ok('e1' not in rows, 'as_of=7 known=%d: the late day-7 scan of e1 (accepted after the requests of days 8..12) is not known: %s' % (k, sorted(rows)))
    rows = {e['deployment_id'] for e in all_exposures4(O, as_of=7, known=top)}
    ok('e1' in rows, 'as_of=7 known=%d: the late scan is known by then: %s' % (top, sorted(rows)))
    ok('e1' in {e['deployment_id'] for e in all_exposures4(O, as_of=7)}, 'as_of=7 without known: all is known now')
    # flag of day 10 with since 4 (A1 at e3)
    def e3a1(as_of, known):
        return {(e['deployment_id'], e['advisory_id']): e for e in all_exposures4(O, as_of=as_of, known=known)}.get(('e3', 'A1'))
    r = e3a1(9, 9)
    ok(r and r['accepted_until'] == 40 and r['exploited'] is False, 'as_of=9 known=9: the day-10 flag is not known yet: %r' % r)
    r = e3a1(9, 10)
    ok(r and r['exploited'] is True, 'as_of=9 known=10: flag since 4 is known and shows exploited at day 9: %r' % r)
    r = e3a1(3, 9)
    ok(r and r['exploited'] is False and r['fix_by'] == 90, 'as_of=3 known=9: since 4 is not <= 3: %r' % r)
    r = e3a1(4, 10)
    ok(r and r['exploited'] is True, 'as_of=4 known=10: exploited from since=4: %r' % r)
    # summary with known: day = as_of, weights on as_of with what was known
    for a, k in ((9, 9), (9, 10), (7, 7), (7, top), (11, 11)):
        sm = summ4(O, as_of=a, known=k).j
        ok(sm == s.m.summary(a, k) and sm['day'] == a, 'summary as_of=%d known=%d: %r vs %r' % (a, k, sm, s.m.summary(a, k)))
    s.compare_all(tag='known ')


@probe('S4-22', 'known and as_of reads survive restart and export/import (phase files)')
def s4_22():
    fn = ARGS.phase_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: restart phase results not given (--phase-result)')
        return
    res = json.load(open(fn))
    for ph in ('pre4', 'post4', 'killpre4', 'killpost4'):
        r = res.get(ph)
        if r is None:
            ERR.append('NOT RUN: phase %s missing' % ph)
            continue
        for line in r.get('failures', []):
            ERR.append('phase %s: %s' % (ph, line))


# ====================== S4-23 .. S4-28 acceptances ======================

@probe('S4-23', 'POST /acceptances (team own deployments, ops): body exactly deployment_id, advisory_id, until, day; 201 {"acceptance":{deployment_id, advisory_id, from, until}}')
def s4_23():
    s = libz()
    body = {'deployment_id': 'e3', 'advisory_id': 'A1', 'until': 20, 'day': 5}
    ok(call('POST', '/acceptances', body, token=None).s == 401, 'no token 401')
    want(call('POST', '/acceptances', body, token=F), 403, 'forbidden', what='feed caller')
    want(call('POST', '/acceptances', body, token=SC), 403, 'forbidden', what='scanner caller')
    for k in body:
        b = dict(body)
        del b[k]
        want(call('POST', '/acceptances', b, token=O), 422, 'validation_failed', what='missing %s' % k)
    want(call('POST', '/acceptances', {**body, 'x': 1}, token=O), 422, 'validation_failed', what='extra field')
    for patch, what in (({'until': 4}, 'until below day'), ({'until': -1}, 'negative until'), ({'until': '20'}, 'string until'), ({'until': True}, 'bool until'),
                        ({'until': 20.5}, 'float until'), ({'until': None}, 'null until'), ({'day': -1}, 'negative day'), ({'day': '5'}, 'string day'),
                        ({'day': True}, 'bool day'), ({'deployment_id': 5}, 'integer deployment id'), ({'advisory_id': 5}, 'integer advisory id'),
                        ({'deployment_id': None}, 'null deployment id'), ({'advisory_id': ''}, 'empty advisory id'), ({'advisory_id': 'a b'}, 'advisory id with a space'),
                        ({'deployment_id': 'e 3'}, 'deployment id with a space')):
        want(call('POST', '/acceptances', {**body, **patch}, token=O), 422, 'validation_failed', what='acceptance with %s' % what)
    ok(call('POST', '/acceptances', raw='[1]', token=O).s == 422, 'array body 422')
    # until = day is allowed (a one-day acceptance)
    r = call('POST', '/acceptances', {**body, 'until': 5}, token=O)
    want(r, 201, what='until = day')
    s.m.accept('e3', 'A1', 5, 5)
    ok(isinstance(r.j, dict) and set(r.j) == {'acceptance'} and r.j['acceptance'] == {'deployment_id': 'e3', 'advisory_id': 'A1', 'from': 5, 'until': 5},
       'acceptance answer must be exactly {"acceptance": {deployment_id, advisory_id, from, until}}: %r' % r)
    # team own deployments
    r = call('POST', '/acceptances', {**body, 'until': 20, 'day': 6}, token=T1)
    ok(r.s == 201 and r.j['acceptance'] == {'deployment_id': 'e3', 'advisory_id': 'A1', 'from': 6, 'until': 20}, 'team accepting its own deployment: %r' % r)
    s.m.accept('e3', 'A1', 6, 20)
    r = call('POST', '/acceptances', {**body, 'until': 20, 'day': 6}, token=T2)
    want(r, 404, 'not_found', what="team t2 for t1's deployment")
    s.compare_all(tag='acceptances ', knowns=False)


@probe('S4-24', 'unknown deployment, or another team\'s to a team = 404 not_found (a state step: after stale_time, after body validation)')
def s4_24():
    s = libz()
    s.rel('pad', '1.0.0', 10)
    b = {'deployment_id': 'NOPE', 'advisory_id': 'A1', 'until': 30, 'day': 10}
    want(call('POST', '/acceptances', b, token=O), 404, 'not_found', what='unknown deployment (ops)')
    want(call('POST', '/acceptances', b, token=T1), 404, 'not_found', what='unknown deployment (team)')
    want(call('POST', '/acceptances', {**b, 'deployment_id': 'e3'}, token=T2), 404, 'not_found', what='foreign deployment')
    want(call('POST', '/acceptances', {**b, 'day': 9}, token=O), 409, 'stale_time', what='stale_time before the 404')
    want(call('POST', '/acceptances', {**b, 'until': 5}, token=O), 422, 'validation_failed', what='422 before the 404')
    want(call('POST', '/acceptances', {**b, 'advisory_id': 'NOADV'}, token=O), 404, 'not_found', what='unknown deployment and unknown advisory: 404 first')
    want(call('POST', '/acceptances', {**b, 'deployment_id': 'e3', 'advisory_id': 'NOADV'}, token=T2), 404, 'not_found', what='foreign deployment and unknown advisory: 404 first')
    ok(all_exposures4(O)[0]['accepted_until'] is None, 'refused acceptances left no trace')


@probe('S4-25', 'an advisory to which the deployment has no open exposure (incl. unknown) = 409 not_exposed; "open" = holds now; idempotent as §12')
def s4_25():
    s = libz()
    s.fixed('A2', 'libz', '1.2.0', sev=50, day=0)
    s.scan('e1', [('libz', '1.2.0')], 1)        # e1 is exposed to nothing
    s.rel('pad', '1.0.0', 5)
    for dep, aid, what in (('e1', 'A1', 'a deployment that runs a fixed version'), ('e3', 'NOADV', 'an unknown advisory'), ('e2', 'A1', 'a deployment that runs nothing')):
        want(call('POST', '/acceptances', {'deployment_id': dep, 'advisory_id': aid, 'until': 20, 'day': 5}, token=O), 409, 'not_exposed', what=what)
    s.withdraw('A2', 5)
    want(call('POST', '/acceptances', {'deployment_id': 'e3', 'advisory_id': 'A2', 'until': 20, 'day': 5}, token=O), 409, 'not_exposed', what='withdrawn advisory')
    s.scan('e3', [('libz', '1.2.0')], 6)
    want(call('POST', '/acceptances', {'deployment_id': 'e3', 'advisory_id': 'A1', 'until': 20, 'day': 6}, token=O), 409, 'not_exposed', what='closed exposure')
    s.scan('e3', [('libz', '1.0.0')], 7)
    k = 'kacc2%d' % lib.RUN
    r1 = call('POST', '/acceptances', {'deployment_id': 'e3', 'advisory_id': 'A1', 'until': 20, 'day': 7}, token=O, key=k)
    want(r1, 201, what='exposed again')
    s.m.accept('e3', 'A1', 7, 20)
    s.scan('e3', [('libz', '1.2.0')], 8)
    r2 = call('POST', '/acceptances', {'deployment_id': 'e3', 'advisory_id': 'A1', 'until': 20, 'day': 7}, token=O, key=k)
    ok(r2.s == 201 and r2.j == r1.j, 'same key and body repeats the first answer even after the exposure closed: %r' % r2)
    r3 = call('POST', '/acceptances', {'deployment_id': 'e3', 'advisory_id': 'A1', 'until': 20, 'day': 8}, token=O)
    want(r3, 409, 'not_exposed', what='a new key after the exposure closed')
    s.compare_all(tag='not_exposed ', knowns=False)


@probe('S4-26', 'accepted: acceptance of the pair with from <= day <= until (any number, overlapping); accepted_until = highest until covering the day read, else null; an accepted exposure stays listed')
def s4_26():
    s = libz()
    s.rel('pad', '1.0.0', 5)
    s.accept('e3', 'A1', 20, 5)
    s.rel('pad2', '1.0.0', 8)
    s.accept('e3', 'A1', 40, 8)
    s.accept('e3', 'A1', 12, 8)
    s.rel('pad3', '1.0.0', 50)
    exp = {4: None, 5: 20, 7: 20, 8: 40, 9: 40, 20: 40, 40: 40, 41: None, 50: None}
    for d, u in exp.items():
        rows = [e for e in all_exposures4(O, as_of=d) if e['deployment_id'] == 'e3']
        ok(len(rows) == 1 and rows[0]['accepted_until'] == u, 'as_of=%d accepted_until %s: %r' % (d, u, rows))
    ok(len(all_exposures4(O)) == 1 and all_exposures4(O)[0]['accepted_until'] is None, 'now (day 50): the acceptance has expired: %r' % all_exposures4(O))
    # acceptances apply to whatever exposure of the pair is open on the covered days (reopened exposure too)
    s = libz()
    s.rel('pad', '1.0.0', 10)
    s.accept('e3', 'A1', 40, 10)
    s.scan('e3', [('libz', '1.2.0')], 12)
    s.scan('e3', [('libz', '1.0.0')], 14)
    rows = [e for e in all_exposures4(O) if e['deployment_id'] == 'e3']
    ok(len(rows) == 1 and rows[0]['opened_day'] == 14 and rows[0]['accepted_until'] == 40, 'the exposure reopened on 14 is covered by the acceptance until 40: %r' % rows)
    rows = [e for e in all_exposures4(O, as_of=11) if e['deployment_id'] == 'e3']
    ok(rows and rows[0]['accepted_until'] == 40 and rows[0]['opened_day'] == 0, 'as_of=11 accepted: %r' % rows)
    # accepted exposures stay in the listing and in the summary count
    ok(summ4(O).j['open_exposures'] == 1, 'accepted exposure still counts as open')
    s.compare_all(tag='accepted_until ')


@probe('S4-27', 'on a day it is accepted an exposure is not overdue and its weight is 0 (summary: counted open and exploited, not overdue, risk 0)')
def s4_27():
    s = libz(crit=[1, 2, 3])
    s.fixed('A2', 'libz', '1.1.0', sev=90, day=0)         # fix_by 7
    s.flag('A2', 1)
    s.rel('pad', '1.0.0', 10)
    before = summ4(O).j
    ok(before['overdue'] == 1 and before['open_exposures'] == 2 and before['exploited_open'] == 1, 'before: A2 overdue, exploited: %r' % before)
    want_risk = 3 * 50 + 3 * 90 * 10 * 5
    ok(before['risk'] == want_risk, 'before: risk %d, got %r' % (want_risk, before))
    s.accept('e3', 'A2', 20, 10)
    now = summ4(O).j
    ok(now == {'day': 10, 'open_exposures': 2, 'overdue': 0, 'exploited_open': 1, 'risk': 3 * 50} or now['risk'] == 3 * 50, 'after accepting A2 until 20: counts the same, overdue 0, risk only A1 (150): %r' % now)
    e = [x for x in all_exposures4(O) if x['advisory_id'] == 'A2'][0]
    ok(e['overdue'] is False and e['accepted_until'] == 20 and e['exploited'] is True, 'A2 now accepted, not overdue, still exploited: %r' % e)
    p = summ4(O, as_of=9).j
    ok(p['overdue'] == 1 and p['risk'] == want_risk, 'as_of=9 (before the acceptance from day 10): as before: %r' % p)
    s.rel('pad2', '1.0.0', 21)
    after = summ4(O).j
    ok(after['overdue'] == 1 and after['risk'] == want_risk, 'after the acceptance expired (day 21): weight and overdue return: %r' % after)
    s.accept('e3', 'A1', 25, 21)
    s.compare_all(tag='weights ')


@probe('S4-28', 'rule 4 does not count an exposure accepted on the plan\'s day; an accepted exposure is never a candidate (plans with acceptances)')
def s4_28():
    s = S4(deps(3, crit=[1, 2, 3]))
    s.rels('libz', ['1.0.0', '1.1.0'], 0)
    s.rels('libq', ['1.0.0', '1.1.0'], 0)
    s.fixed('A1', 'libz', '1.1.0', sev=95, day=0)
    s.fixed('A2', 'libq', '1.1.0', sev=60, day=0)
    s.scan('e1', [('libz', '1.0.0')], 0)
    s.scan('e2', [('libq', '1.0.0')], 0)
    s.scan('e3', [('libz', '1.0.0'), ('libq', '1.0.0')], 0)
    s.accept('e1', 'A1', 30, 1)
    # slots 5: e1's accepted exposure is left off; the others are upgraded
    ups = s.plan(2, 5, label='accepted left off: ', apply=False)
    got = sorted((u['deployment_id'], u['package']) for u in ups or [])
    ok(('e1', 'libz') not in got, 'the accepted exposure of e1 must not be upgraded: %s' % got)
    ok(got == [('e2', 'libq'), ('e3', 'libq'), ('e3', 'libz')] or os.environ.get('PROBE_CANDIDATE') == '1', 'plan with slots 5 upgrades the three open exposures: %s' % got)
    ok(len(got) <= 5, 'slots')
    # slots 1 and 2: the first slot goes to the heaviest not accepted
    ups = s.plan(2, 1, label='slots 1: ', apply=False) or []
    ok(len(ups) == 1 and (ups[0]['deployment_id'], ups[0]['package']) != ('e1', 'libz'), 'slot 1 not spent on the accepted exposure: %s' % ups)
    # only accepted exposures left: empty plan, rule 4 not violated by it
    s.accept('e2', 'A2', 30, 2)
    s.accept('e3', 'A1', 30, 2)
    s.accept('e3', 'A2', 30, 2)
    ups = s.plan(2, 3, label='all accepted: ', apply=False)
    ok(ups == [], 'every open exposure accepted on day 2: the plan is empty (slots 3): %s' % json.dumps(ups))
    # an acceptance that has expired by the plan's day counts again
    s2 = S4(deps(2, crit=[1, 2]))
    s2.rels('libz', ['1.0.0', '1.1.0'], 0)
    s2.fixed('A1', 'libz', '1.1.0', sev=95, day=0)
    s2.scan('e1', [('libz', '1.0.0')], 0)
    s2.accept('e1', 'A1', 3, 1)
    ups = s2.plan(3, 2, label='accepted on the plan day: ', apply=False)
    ok(ups == [], 'accepted until 3, plan on day 3: still accepted on the plan day, left off: %s' % json.dumps(ups))
    ups = s2.plan(4, 2, label='expired: ', apply=False)
    ok(ups and ups[0]['deployment_id'] == 'e1', 'accepted until 3, plan on day 4: the exposure is listed again: %s' % json.dumps(ups))


@probe('S4-29', 'upgrades that fail: the service changes nothing for a plan; a scan with unchanged packages only updates the scan record')
def s4_29():
    s = libz()
    s.scan('e1', [('libz', '1.0.0')], 1)
    before = (all_exposures4(O), dep4('e1').j)
    ups = s.plan(2, 5, label='fail: ', apply=False)
    ok(ups and len(ups) == 2, 'plan upgrades e1 and e3: %s' % json.dumps(ups))
    ok((all_exposures4(O), dep4('e1').j) == before, 'a plan changes nothing by itself')
    # the team fails: scanners report the same packages later
    s.scan('e1', [('libz', '1.0.0')], 3)
    ok(dep4('e1').j['deployment']['last_scan_day'] == 3 and dep4('e1').j['deployment']['packages'] == before[1]['deployment']['packages'], 'unchanged scan updates last_scan_day only')
    after = all_exposures4(O)
    ok(after == before[0], 'exposures unchanged by a scan with the same packages (opened_day, via): %s vs %s' % (json.dumps(after)[:200], json.dumps(before[0])[:200]))
    # one upgrade carried out, the other failed
    ups = s.plan(4, 5, label='partial: ', apply=False) or []
    only = [u for u in ups if u['deployment_id'] == 'e1']
    if only:
        s.scan('e1', [('libz', only[0]['version'])], 4)
    rows = {e['deployment_id'] for e in all_exposures4(O)}
    ok('e1' not in rows and 'e3' in rows, 'e1 upgraded, e3 failed: %s' % sorted(rows))
    s.compare_all(tag='failed upgrades ')


# ====================== S4-30..32 from the upgrade run, S4-33/34 random worlds ======================

def _upgrade_rows(rowids):
    fn = ARGS.upgrade_result
    if not fn or not os.path.exists(fn):
        ERR.append('NOT RUN: upgrade results not given (--upgrade-result)')
        return
    res = json.load(open(fn))
    for row in rowids:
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


@probe('S4-30', 'POST /_test/import also accepts a document exported by the stage-3 service (advisories get amended_day/withdrawn_day null; requires, via, as_of history kept; stage-1/2 documents still import)')
def s4_30():
    _upgrade_rows(['S4-30'])


@probe('S4-31', 'a response completed before the export is repeated exactly as it was (old shape kept)')
def s4_31():
    _upgrade_rows(['S4-31'])


@probe('S4-32', 'after a stage-3 import: scan below the highest recorded day = 409 stale_time, known at least that day (else 422); a stage-4 export imported again keeps the full log')
def s4_32():
    _upgrade_rows(['S4-32'])


def rand_requires(rng, eco, pkg, names):
    others = [n for n in names if n != pkg]
    out = []
    if not others or rng.random() < 0.6:
        return out
    for n in rng.sample(others, min(len(others), rng.randint(1, 2))):
        rg = rng.choice([RANGE_ANY, pick_ranges(rng, eco)[0]])
        out.append(req(n, rg['introduced'], rg['fixed']))
    return out


def run_random4(seed, steps=40, exact=True, final=True, requires=True, legacy=False):
    """legacy: only features a stage-3 service has (no amendments, withdrawals, late scans, since, acceptances); no reads compared."""
    rng = random.Random(seed * 104729 + 11)
    ecos = rng.choice([['wren'], ['wren', 'heron'], ['crane', 'plain'], ['heron'], ['wren', 'crane'], ['plain']])
    dl = []
    for i in range(rng.randint(3, 5)):
        dl.append({'deployment_id': 'dep%d' % i if i % 2 else 'Dep-%d' % i, 'team_id': 't1' if i % 2 else 't2',
                   'criticality': rng.randint(1, 5), 'windows': sorted(rng.sample(range(7), rng.randint(3, 7)))})
    sc = S4(dl, eco='wren')
    m = sc.m
    names = ['aa', 'ab', 'b-c'][:rng.randint(2, 3)]
    pkgs = [(e, p) for e in ecos for p in names]
    for (eco, pkg) in pkgs:
        seen = set()
        for v in rng.sample(POOLS[eco], min(len(POOLS[eco]), rng.randint(3, 6))):
            c = canon(eco, v)
            if c in seen:
                continue
            seen.add(c)
            sc.rel(pkg, v, 0, requires=rand_requires(rng, eco, pkg, names) if requires else None, eco=eco)
    depids = [d['deployment_id'] for d in dl]
    day = 0
    nadv = 0
    flagged, gone = set(), set()
    adv_eco = {}
    for step in range(steps):
        day += rng.choice([0, 1, 1, 2, 3, 5])
        act = rng.choice(['adv', 'adv', 'scan', 'scan', 'scan', 'late', 'late', 'amend', 'amend', 'withdraw', 'exp', 'accept', 'accept', 'chg', 'rel',
                          'yank', 'freeze', 'plan', 'plan', 'plan'] if not legacy else
                         ['adv', 'adv', 'scan', 'scan', 'scan', 'exp', 'chg', 'rel', 'yank', 'freeze', 'plan', 'plan', 'plan'])
        tag = 'seed %d step %d %s day %d: ' % (seed, step, act, day)
        n0 = len(ERR)
        top = m.top()
        day = max(day, top)
        if act == 'adv':
            nadv += 1
            eco, pkg = rng.choice(pkgs)
            aid = 'A%d' % nadv
            sc.adv(aid, pkg, pick_ranges(rng, eco), sev=rng.choice([10, 45, 75, 95, 100]), lik=rng.randint(0, 1000), day=day, eco=eco)
            adv_eco[aid] = (eco, pkg)
        elif act in ('scan', 'late'):
            dep = rng.choice(depids)
            d = day if act == 'scan' else max(0, top - rng.randint(1, 14))
            ents = []
            for (eco, pkg) in pkgs:
                if rng.random() < 0.7:
                    texts = list(m.derive(len(m.log))['rel'][(eco, pkg)].values())
                    ents.append((eco, pkg, rng.choice(texts)))
            sc.scan(dep, ents, d)
        elif act == 'amend' and adv_eco:
            aid = rng.choice(sorted(adv_eco))
            if aid not in gone:
                eco = adv_eco[aid][0]
                kind = rng.choice(['r', 's', 'b'])
                sc.amend(aid, day, ranges=pick_ranges(rng, eco) if kind in 'rb' else None, sev=rng.choice([5, 30, 60, 95]) if kind in 'sb' else None)
        elif act == 'withdraw' and adv_eco and rng.random() < 0.5:
            aid = rng.choice(sorted(adv_eco))
            if aid not in gone:
                sc.withdraw(aid, day)
                gone.add(aid)
        elif act == 'exp' and adv_eco:
            aid = rng.choice(sorted(adv_eco))
            if aid not in gone and aid not in flagged:
                pub = m.derive(len(m.log))['adv'][aid]['rev'][0][0]
                since = rng.choice([None, rng.randint(pub, day)]) if not legacy else None
                sc.flag(aid, day, since)
                flagged.add(aid)
        elif act == 'accept':
            rows = m.rows(None, None)
            if rows:
                r = rng.choice(rows)
                sc.accept(r['deployment_id'], r['advisory_id'], day + rng.choice([0, 1, 3, 10, 40]), day)
        elif act == 'chg':
            f = {}
            if rng.random() < 0.7:
                f['criticality'] = rng.randint(1, 5)
            if rng.random() < 0.6 or not f:
                f['windows'] = sorted(rng.sample(range(7), rng.randint(2, 7)))
            sc.change(rng.choice(depids), day, **f)
        elif act == 'rel':
            eco, pkg = rng.choice(pkgs)
            have = {canon(eco, t) for t in m.derive(len(m.log))['rel'].get((eco, pkg), {}).values()}
            cand = [v for v in POOLS[eco] if canon(eco, v) not in have]
            if cand:
                sc.rel(pkg, rng.choice(cand), day, requires=rand_requires(rng, eco, pkg, names) if requires else None, eco=eco)
        elif act == 'yank':
            eco, pkg = rng.choice(pkgs)
            texts = list(m.derive(len(m.log))['rel'][(eco, pkg)].values())
            base = rng.choice(texts)
            if not any(r['kind'] == 'yank' and (r['eco'], r['pkg'], canon(r['eco'], r['ver'])) == (eco, pkg, canon(eco, base)) for r in m.log):
                sc.yank(pkg, base, day, eco=eco)
        elif act == 'freeze':
            dep = rng.choice(depids)
            frm = day + rng.choice([0, 0, 1])
            sc.freeze(dep, frm, frm + rng.choice([0, 1, 3]), day)
        elif act == 'plan':
            slots = rng.choice([0, 1, 2, 3, 4, 6, 1000])
            ups = sc.plan(day, slots, exact=exact, label=tag, failed=set())
            if ups:
                # a share of the upgrades fail: apply again for the carried ones is done in plan(); re-do by scans
                pass
        if len(ERR) > n0:
            ERR[n0:] = [tag + e for e in ERR[n0:]]
        if len(ERR) > 5:
            break
        if rng.random() < 0.4 and len(ERR) < 3 and not legacy:
            sc.compare(None, None, tag + 'now ', rng=rng)
            t = m.top()
            if t:
                a = rng.randint(0, t)
                sc.compare(a, None, tag + 'as_of=%d ' % a, rng=rng)
                k = rng.randint(a, t)
                sc.compare(a, k, tag + 'as_of=%d known=%d ' % (a, k), deps_too=False, rng=rng)
    if final and len(ERR) < 3 and not legacy:
        t = m.top()
        sc.compare(None, None, 'seed %d end now ' % seed, teams=True)
        days = sorted(set(range(0, t + 1)) if t <= 12 else set(random.Random(seed).sample(range(0, t + 1), 12)) | {t})
        for a in days:
            sc.compare(a, None, 'seed %d end as_of=%d ' % (seed, a), teams=a == t)
            ks = sorted({a, t} | set(random.Random(seed + a).sample(range(a, t + 1), min(3, t - a + 1))))
            for k in ks:
                sc.compare(a, k, 'seed %d end as_of=%d known=%d ' % (seed, a, k), deps_too=False)
    return sc


@probe('S4-33', 'the starting policy of stage 3 applies with every open exposure accepted on the plan\'s day left off the list (exact policy on random worlds, default planner)')
def s4_33():
    for seed in range(1, 13):
        n0 = len(ERR)
        run_random4(seed, steps=30, exact=True, final=False)
        if len(ERR) > n0:
            break


@probe('S4-34', 'every plan satisfies rules 1-4 as changed (frozen, yanked, requirements, slots, windows, accepted exposures) on random worlds with late scans, amendments, withdrawals, flags, acceptances; reads equal the model')
def s4_34():
    for seed in range(101, 125):
        n0 = len(ERR)
        run_random4(seed, steps=40, exact=False, final=True)
        if len(ERR) > n0:
            break


# ====================== phases for restart ======================

def rbody(eco, pkg, ver, day, requires):
    b = {'package': pkg, 'version': ver, 'day': day, 'requires': requires}
    if eco is not None:
        b['ecosystem'] = eco
    return b


def history_world4():
    s = known_world()
    s.plan(13, 3, exact=False, label='phase plan: ')
    s.amend('A2', 14, sev=10)
    s.withdraw('A2', 15)
    return s


def read_all4(w, top):
    out = {'now': {'s': summ4(O).j, 'x': all_exposures4(O), 'd': {d['deployment_id']: dep4(d['deployment_id'], O).j for d in w['deployments']}}, 'past': {}, 'known': {}}
    for d in range(0, top + 1):
        out['past'][str(d)] = {'s': summ4(O, as_of=d).j, 'x': all_exposures4(O, as_of=d, limit=2),
                               'd': {x['deployment_id']: dep4(x['deployment_id'], O, as_of=d).j for x in w['deployments']}}
        for k in sorted({d, top, (d + top) // 2}):
            out['known']['%d/%d' % (d, k)] = {'s': summ4(O, as_of=d, known=k).j, 'x': all_exposures4(O, as_of=d, known=k, limit=3)}
    return out


def phase_pre4(out):
    s = history_world4()
    top = s.m.top()
    rec = []
    calls = [('POST', '/releases', rbody('wren', 'persistb', '1.0.0', top + 1, []), F),
             ('POST', '/advisories/A1/amendments', {'day': top + 1, 'severity': 77}, F),
             ('POST', '/advisories', {'advisory_id': 'PA1', 'ecosystem': 'wren', 'package': 'libz', 'ranges': [{'introduced': None, 'fixed': '1.1.0'}], 'severity': 50, 'likelihood': 10, 'day': top + 2}, F),
             ('POST', '/deployments/e1/scans', {'day': top + 1, 'packages': [{'ecosystem': 'wren', 'package': 'libz', 'version': '1.0.0'}]}, SC),
             ('POST', '/acceptances', {'deployment_id': 'e3', 'advisory_id': 'PA1', 'until': top + 30, 'day': top + 2}, O),
             ('POST', '/advisories/PA1/exploited', {'day': top + 3, 'since': top + 2}, F)]
    for i, (mth, path, body, tk) in enumerate(calls):
        key = 'persist4key%d-%d' % (i, lib.RUN)
        r = call(mth, path, body, token=tk, key=key)
        rec.append({'method': mth, 'path': path, 'body': body, 'token': tk, 'key': key, 'status': r.s, 'json': r.j})
        if r.s not in (200, 201):
            ERR.append('phase pre4 call %s -> %r' % (path, r))
    top = top + 3
    snap = read_all4(s.w, top)
    json.dump({'world': s.w, 'rec': rec, 'snap': snap, 'top': top}, open(os.path.join(out, 'pre4.json'), 'w'))
    ok(len(snap['now']['x']) > 0, 'driver: no exposures in the history world')


def phase_post4(out):
    pre = json.load(open(os.path.join(out, 'pre4.json')))
    snap = read_all4(pre['world'], pre['top'])
    ok(snap['now'] == pre['snap']['now'], 'present state after restart differs from before')
    for d, v in pre['snap']['past'].items():
        if snap['past'][d] != v:
            ERR.append('reads as_of=%s after restart differ from before: %s' % (d, json.dumps(snap['past'][d])[:200]))
            break
    for d, v in pre['snap']['known'].items():
        if snap['known'][d] != v:
            ERR.append('reads as_of/known=%s after restart differ from before: %s' % (d, json.dumps(snap['known'][d])[:200]))
            break
    for rec in pre['rec']:
        r = call(rec['method'], rec['path'], rec['body'], token=rec['token'], key=rec['key'])
        ok(r.s == rec['status'] and r.j == rec['json'], 'replay after restart %s: %r vs stored %s' % (rec['path'], r, rec['status']))
    ok(is_err(call('GET', '/summary?as_of=%d' % (pre['top'] + 1), token=O), 422, 'validation_failed'), 'highest accepted day survives the restart')


def phase_killpre4(out):
    reset(world(deployments=deps(8, windows=list(range(7)))))
    path = os.path.join(out, 'acked4.jsonl')
    lock = threading.Lock()
    stop = time.time() + 30
    f = open(path, 'a', buffering=1)
    base = [('POST', '/releases', rbody('wren', 'kbase', '1.0.0', 0, []), F), ('POST', '/releases', rbody('wren', 'kbase', '1.1.0', 0, []), F),
            ('POST', '/advisories', {'advisory_id': 'KA1', 'ecosystem': 'wren', 'package': 'kbase', 'ranges': [{'introduced': None, 'fixed': '1.1.0'}], 'severity': 50, 'likelihood': 5, 'day': 0}, F)]
    for i, (mth, p, body, tk) in enumerate(base):
        key = 'kill4base%d-%d' % (i, lib.RUN)
        r = call(mth, p, body, token=tk, key=key)
        f.write(json.dumps({'path': p, 'body': body, 'key': key, 'status': r.s, 'json': r.j, 'token': tk}) + '\n')
    f.flush()
    os.fsync(f.fileno())

    def writer(t):
        n = 0
        while time.time() < stop:
            n += 1
            key = 'kill4-%d-%d-%d' % (lib.RUN, t, n)
            if n % 4 == 0:
                pth, tk = '/advisories/KA1/amendments', F
                body = {'day': 0, 'severity': 10 + n % 80}
            elif n % 4 == 1:
                pth, tk = '/acceptances', O
                body = {'deployment_id': 'e%d' % (t + 1), 'advisory_id': 'KA1', 'until': 100 + n, 'day': 0}
            else:
                pth, tk = '/deployments/e%d/scans' % (t + 1), SC
                body = {'day': 0, 'packages': [{'ecosystem': 'wren', 'package': 'kbase', 'version': '1.0.0' if n % 2 else '1.1.0'}]}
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


def phase_killpost4(out):
    lines = [json.loads(x) for x in open(os.path.join(out, 'acked4.jsonl')) if x.strip()]
    ok(len(lines) > 20, 'killpre4 wrote only %d acknowledged responses' % len(lines))
    bad = 0
    for rec in lines:
        r = call('POST', rec['path'], rec['body'], token=rec['token'], key=rec['key'], limit=5)
        if not (r.s == rec['status'] and r.j == rec['json']):
            bad += 1
            if bad <= 3:
                ERR.append('acknowledged response lost across kill: %s %s first %s, replay %r' % (rec['path'], json.dumps(rec['body'])[:80], rec['status'], r))
    ok(all_exposures4(O, as_of=0) == all_exposures4(O), 'as_of=0 equals the present on day 0 after the kill')
    ok(all_exposures4(O, as_of=0, known=0) == all_exposures4(O), 'as_of=0 known=0 equals the present on day 0 after the kill')
    a = advrec('KA1')
    ok(a and a.get('amended_day') == 0, 'advisory KA1 amended_day after the kill: %r' % a)


# ====================== runner ======================

def main():
    global ARGS
    ap = argparse.ArgumentParser()
    ap.add_argument('--base', required=True)
    ap.add_argument('--rows')
    ap.add_argument('--folder')
    ap.add_argument('--json')
    for k in ('s0-result', 's1-result', 's2-result', 's3-result', 'heavy-result', 'phase-result', 'upgrade-result', 'dash-result'):
        ap.add_argument('--' + k, dest=k.replace('-', '_'))
    ap.add_argument('--phase')
    ap.add_argument('--out', default='.')
    ARGS = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    lib.svc = lib.Svc(ARGS.base)
    if ARGS.phase:
        fn = {'pre': phase_pre4, 'post': phase_post4, 'killpre': phase_killpre4, 'killpost': phase_killpost4}[ARGS.phase]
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
        m = re.match(r'S4-(\d+)(\w*)', x[0])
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

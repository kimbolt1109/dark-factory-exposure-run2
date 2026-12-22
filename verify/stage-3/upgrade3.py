"""Rows S3-20..S3-23: the upgrade path.  Phase 'drive' runs against an accepted OLDER service (stage-2 image: ecosystems, yanks, freezes,
slot sharing; or the stage-1 image through upgrade2.drive): it drives a quarter, keeps every POST with its key and answer, takes every
GET, exports the document.  Phase 'check' runs against the stage-3 service: imports that document and checks that
  S3-20  the document imports (204), releases require nothing (via = the package itself), ecosystems/yanks/freezes/tokens kept, the quarter continues;
  S3-21  every stored response is repeated exactly (status and bytes, no requires, no via);
  S3-22  as_of below the highest day of the document is 422, from it up is answered from the imported state plus later changes;
         a stage-3 export imported again keeps its full history (same answers as before for every as_of);
  S3-23  highest accepted day, tokens, idempotency keys and plan days carry over; stale_time uses the imported day.
python -I upgrade3.py --phase drive|check --from s2|s1 --base URL --dir DIR
"""
import argparse
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib3  # noqa: E402
import scn3  # noqa: E402
import lib  # noqa: E402
import lib2  # noqa: E402
import upgrade2  # noqa: E402
from lib import F, SC, O, T1, T2, ERR, call, world, reset, summary, scrub  # noqa: E402
from lib2 import rel2, adv2, scan2, yank, freeze, all_exposures2, POOLS  # noqa: E402
from lib3 import Model3, rel3, req, all_exposures3, exps3, summ3, dep3, is_err  # noqa: E402
from vers import ECOS, canon, cmp  # noqa: E402

FAIL = {'S3-20': [], 'S3-21': [], 'S3-22': [], 'S3-23': []}
LOG = []
OPS = []
FEED2 = 'upgradeextra'


def bad(row, msg):
    FAIL[row].append(scrub(msg)[:500])


def post(path, body, tok, key=None):
    k = key or 'upg3%d-%d' % (lib.RUN, len(LOG) + 1)
    r = call('POST', path, body, token=tok, key=k)
    LOG.append({'method': 'POST', 'path': path, 'body': body, 'token': tok, 'key': k, 'status': r.s, 'text': r.text})
    return r


def drive_s2(base, d):
    lib.svc = lib.Svc(base)
    w = world()
    reset(w)
    rng = random.Random(3033)
    day = 0
    advs = []
    nadv = 0
    pkgs = [(e, p) for e in ECOS for p in ('aa', 'ab')]
    released = {k: [] for k in pkgs}
    yanked = set()
    for (e, p) in pkgs:
        for v in rng.sample(POOLS[e], 5):
            if any(canon(e, v) == canon(e, x) for x in released[(e, p)]):
                continue
            r = post('/releases', dict({'package': p, 'version': v, 'day': day}, **({} if e == 'plain' and rng.random() < 0.5 else {'ecosystem': e})), F)
            if r.s == 201:
                released[(e, p)].append(v)
                OPS.append(['release', e, p, v, day])
    depids = [x['deployment_id'] for x in w['deployments']]
    cur = {dep: {} for dep in depids}
    for step in range(70):
        day += rng.choice([0, 1, 1, 2, 3, 8])
        act = rng.choice(['adv', 'adv', 'scan', 'scan', 'scan', 'exp', 'chg', 'rel', 'yank', 'freeze', 'plan', 'plan', 'bad'])
        if act == 'adv':
            nadv += 1
            aid = 'A%d' % nadv
            e, p = rng.choice(pkgs)
            a, b = rng.sample(POOLS[e], 2)
            if cmp(e, a, b) == 0:
                continue
            if cmp(e, a, b) > 0:
                a, b = b, a
            rg = [{'introduced': None if rng.random() < 0.3 else a, 'fixed': b}]
            sev = rng.choice([0, 40, 70, 90, 100])
            body = {'advisory_id': aid, 'package': p, 'ranges': rg, 'severity': sev, 'likelihood': 100, 'day': day}
            if e != 'plain' or rng.random() < 0.5:
                body['ecosystem'] = e
            r = post('/advisories', body, F)
            if r.s == 201:
                advs.append(aid)
                OPS.append(['adv', aid, e, p, rg, sev, 100, day])
        elif act == 'scan':
            dep = rng.choice(depids)
            ents = []
            for (e, p) in pkgs:
                if rng.random() < 0.55 and released[(e, p)]:
                    ents.append((e, p, rng.choice(released[(e, p)])))
            r = post('/deployments/%s/scans' % dep, {'day': day, 'packages': [dict({'package': p, 'version': v}, **({'ecosystem': e} if e != 'plain' else {})) for e, p, v in ents]}, SC)
            if r.s == 200:
                OPS.append(['scan', dep, ents, day])
                cur[dep] = {(e, p): v for e, p, v in ents}
        elif act == 'exp' and advs:
            aid = rng.choice(advs)
            r = post('/advisories/%s/exploited' % aid, {'day': day}, F)
            if r.s == 200:
                OPS.append(['exp', aid, day])
        elif act == 'chg':
            dep = rng.choice(depids)
            f = {'criticality': rng.randint(1, 5), 'windows': rng.sample(range(7), 4)}
            r = post('/deployments/%s/changes' % dep, dict(f, day=day), O)
            if r.s == 200:
                OPS.append(['chg', dep, day, f['criticality'], f['windows']])
        elif act == 'rel':
            e, p = rng.choice(pkgs)
            v = rng.choice(POOLS[e])
            r = post('/releases', dict({'package': p, 'version': v, 'day': day}, **({'ecosystem': e} if e != 'plain' else {})), F)
            if r.s == 201:
                released[(e, p)].append(v)
                OPS.append(['release', e, p, v, day])
        elif act == 'yank':
            e, p = rng.choice(pkgs)
            if released[(e, p)]:
                v = rng.choice(released[(e, p)])
                r = post('/yanks', dict({'package': p, 'version': v, 'day': day}, **({'ecosystem': e} if e != 'plain' else {})), F)
                if r.s == 200:
                    OPS.append(['yank', e, p, v, day])
        elif act == 'freeze':
            dep = rng.choice(depids)
            frm = day + rng.choice([0, 1])
            until = frm + rng.choice([0, 3, 9])
            r = post('/freezes', {'deployment_id': dep, 'from': frm, 'until': until, 'day': day}, O)
            if r.s == 201:
                OPS.append(['freeze', dep, frm, until, day])
        elif act == 'plan':
            r = post('/plans', {'day': day, 'slots': rng.choice([2, 3, 6])}, O)
            if r.s == 201:
                OPS.append(['plan', day])
                by = {}
                for u in r.j['plan']['upgrades']:
                    by.setdefault(u['deployment_id'], {})[(u['ecosystem'], u['package'])] = u['version']
                for dep, ch in sorted(by.items()):
                    now = {(x['ecosystem'], x['package']): x['version'] for x in call('GET', '/deployments/' + dep, token=O).j['deployment']['packages']}
                    now.update(ch)
                    ents = [(e, p, v) for (e, p), v in sorted(now.items())]
                    r2 = post('/deployments/%s/scans' % dep, {'day': day, 'packages': [dict({'package': p, 'version': v}, **({'ecosystem': e} if e != 'plain' else {})) for e, p, v in ents]}, SC)
                    if r2.s == 200:
                        OPS.append(['scan', dep, ents, day])
        else:
            post('/releases', {'package': 'aa', 'version': 'not a version', 'day': day}, F)
    # an open, exploited, overdue exposure on a known deployment; a yank; a freeze; a plan on the last day
    day += 1
    e, p = 'wren', 'aa'
    if not released[(e, p)]:
        post('/releases', {'package': p, 'ecosystem': e, 'version': '1.0.0', 'day': day}, F)
        released[(e, p)].append('1.0.0')
        OPS.append(['release', e, p, '1.0.0', day])
    r = post('/advisories', {'advisory_id': 'AX1', 'ecosystem': e, 'package': p, 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 90, 'likelihood': 100, 'day': day}, F)
    if r.s == 201:
        OPS.append(['adv', 'AX1', e, p, [{'introduced': None, 'fixed': None}], 90, 100, day])
        advs.append('AX1')
    ents = [(e, p, released[(e, p)][0])]
    post('/deployments/d1/scans', {'day': day, 'packages': [{'ecosystem': e, 'package': p, 'version': ents[0][2]}]}, SC)
    OPS.append(['scan', 'd1', ents, day])
    post('/advisories/AX1/exploited', {'day': day}, F)
    OPS.append(['exp', 'AX1', day])
    post('/releases', {'package': 'aa', 'version': 'bad version', 'day': day}, F)         # refused, with a key
    post('/releases', {'package': 'zz', 'version': '1.0.0', 'day': 0}, F)                 # stale
    post('/deployments/nope/scans', {'day': day, 'packages': []}, SC)
    post('/tokens', {'role': 'feed', 'token': FEED2, 'day': day}, O)
    OPS.append(['token', day])
    day += 1
    r = post('/plans', {'day': day, 'slots': 4}, O)
    OPS.append(['plan', day])
    top = day
    w_adv = advs
    snap = upgrade2.snapshot(w, w_adv, 'old')
    snap['eco'] = {e_: all_exposures2(O, eco=e_) for e_ in ECOS}
    ex = call('GET', '/_test/export')
    if ex.s != 200:
        bad('S3-20', 'older export %r' % ex)
    open(os.path.join(d, 'upg3-s2-export.json'), 'w', encoding='utf-8').write(ex.text)
    json.dump({'log': LOG, 'ops': OPS, 'snap': snap, 'world': w, 'advs': w_adv, 'top': top}, open(os.path.join(d, 'upg3-s2.json'), 'w'))
    print(json.dumps({'phase': 'drive', 'from': 's2', 'failures': sum(FAIL.values(), []), 'ops': len(OPS), 'posts': len(LOG), 'top': top}))
    return 0


def build_model(w, ops, eco_default='plain'):
    m = Model3(w)
    for o in ops:
        k = o[0]
        if k == 'release':
            m.release(o[1], o[2], o[3], o[4])
        elif k == 'adv':
            m.advisory(o[1], o[2], o[3], o[4], o[5], o[6], o[7])
        elif k == 'scan':
            m.scan(o[1], o[2], o[3])
        elif k == 'exp':
            m.exploit(o[1], o[2])
        elif k == 'chg':
            m.change(o[1], o[2], o[3], o[4])
        elif k == 'yank':
            m.yank(o[1], o[2], o[3], o[4])
        elif k == 'freeze':
            m.freeze(o[1], o[2], o[3], o[4])
        elif k == 'plan':
            m.day = o[1]
    return m


def with_via(rows):
    return [dict(r, via=[r['package']]) for r in rows]


def check_s2(base, d):
    lib.svc = lib.Svc(base)
    s = json.load(open(os.path.join(d, 'upg3-s2.json')))
    doc = open(os.path.join(d, 'upg3-s2-export.json'), encoding='utf-8').read()
    w, top = s['world'], s['top']
    reset(world(teams=[{'team_id': 'zz', 'token': 'zzzzaaaa'}], deployments=[]))
    r = call('POST', '/_test/import', raw=doc)
    if r.s != 204 or r.text != '':
        bad('S3-20', 'import of the stage-2 export: %r' % r)
        return
    old = s['snap']
    new = upgrade2.snapshot(w, s['advs'], 'new')
    # S3-20: same answers; every exposure now has via = [its package]; ecosystems kept
    for key in ('summary', 'deps', 'advs'):
        if old[key] != new[key]:
            bad('S3-20', 'GET %s after import differs from the stage-2 answer: %s ... %s' % (key, json.dumps(old[key])[:200], json.dumps(new[key])[:200]))
    if with_via(old['exposures']) != new['exposures']:
        bad('S3-20', 'GET /exposures after import: expected the stage-2 rows plus via=[package]: %s vs %s' % (json.dumps(with_via(old['exposures'])[:2])[:300], json.dumps(new['exposures'][:2])[:300]))
    for k in ('filtered',):
        for dep, rows in old[k].items():
            if with_via(rows) != new[k][dep]:
                bad('S3-20', 'GET /exposures?deployment_id=%s after import differs' % dep)
                break
    for e_, rows in s['snap']['eco'].items():
        if with_via(rows) != all_exposures3(O, eco=e_):
            bad('S3-20', 'GET /exposures?ecosystem=%s after import differs' % e_)
    if len({e['ecosystem'] for e in old['exposures']}) < 2:
        bad('S3-20', 'driver: only one ecosystem among the exposures')
    if not old['exposures']:
        bad('S3-20', 'driver: no exposures')
    # model of the old quarter, now a stage-3 model; every new event goes to both
    m = build_model(w, s['ops'])
    v_wren = next(o[3] for o in s['ops'] if o[0] == 'release' and o[1] == 'wren' and o[2] == 'aa')
    # S3-23: the quarter continues from where the export left it
    r = call('POST', '/releases', {'package': 'stale', 'version': '1.0.0', 'day': top - 1}, token=FEED2)
    if not (r.s == 409 and r.code() == 'stale_time'):
        bad('S3-23', 'a request dated before the imported highest day (%d) must be 409 stale_time: %r' % (top, r))
    r = call('POST', '/plans', {'day': top, 'slots': 3}, token=O)
    if not (r.s == 409 and r.code() == 'already_planned'):
        bad('S3-23', 'the last plan of the document was made on day %d; a second plan that day must be 409 already_planned: %r' % (top, r))
    old_feed = call('POST', '/releases', {'package': 'oldtok', 'version': '1.0.0', 'day': top}, token=F)
    if old_feed.s != 401:
        bad('S3-23', 'the feed token replaced before the export must not work after import: %r' % old_feed)
    day = top + 1
    r = call('POST', '/releases', {'package': 'newpkg', 'ecosystem': 'heron', 'version': '1.0', 'day': day}, token=FEED2, key='impnew1')
    if not (r.s == 201 and r.j['release'].get('requires') == [] and r.j['release'].get('ecosystem') == 'heron'):
        bad('S3-20', 'a new release after import shows requires []: %r' % r)
    else:
        m.release('heron', 'newpkg', '1.0', day, [])
    r = call('POST', '/releases', {'package': 'newreq', 'ecosystem': 'heron', 'version': '1.0', 'day': day, 'requires': [req('newpkg', None, None)]}, token=FEED2, key='impnew2')
    if r.s != 201:
        bad('S3-20', 'a release with requires after import: %r' % r)
    else:
        m.release('heron', 'newreq', '1.0', day, [req('newpkg', None, None)])
    r = call('POST', '/releases', {'package': 'newtok', 'version': '1.0.0', 'day': day}, token=FEED2)
    if r.s != 201:
        bad('S3-23', 'the replaced feed token must work after import: %r' % r)
    else:
        m.release('plain', 'newtok', '1.0.0', day, [])
    # S3-22: floor and later changes
    for bad_asof in sorted({0, top - 1, top // 2}):
        if bad_asof >= top:
            continue
        for path in ('/summary', '/exposures', '/deployments/d1'):
            rr = call('GET', '%s?as_of=%d' % (path, bad_asof), token=O)
            if not (rr.s == 422 and rr.code() == 'validation_failed'):
                bad('S3-22', 'GET %s?as_of=%d below the document\'s highest day %d must be 422: %r' % (path, bad_asof, top, rr))
    rr = summ3(O, as_of=top)
    if rr.j != old['summary']:
        bad('S3-22', 'summary as_of=%d (the floor) differs from the imported state: %r vs %s' % (top, rr, json.dumps(old['summary'])))
    if all_exposures3(O, as_of=top) != with_via(old['exposures']):
        bad('S3-22', 'exposures as_of=%d (the floor) differ from the imported state' % top)
    for dep_, dd in old['deps'].items():
        if dep3(dep_, O, as_of=top).j != dd:
            bad('S3-22', 'deployment %s as_of=%d differs from the imported state' % (dep_, top))
            break
    rr = call('GET', '/summary?as_of=%d' % (day + 1), token=O)
    if not (rr.s == 422):
        bad('S3-22', 'as_of above the highest day must be 422: %r' % rr)
    rr = summ3(O, as_of=day)
    if not (rr.s == 200 and rr.j['day'] == day):
        bad('S3-22', 'as_of at the new highest day: %r' % rr)
    day2 = day + 1
    ents = [('wren', 'aa', v_wren)]
    rs = call('POST', '/deployments/d2/scans', {'day': day2, 'packages': [{'ecosystem': 'wren', 'package': 'aa', 'version': v_wren}]}, token=lib.SC, key='impscan1')
    if rs.s != 200:
        bad('S3-22', 'scan after import: %r' % rs)
    else:
        m.scan('d2', ents, day2)
        if dep3('d2', O, as_of=top).j != old['deps']['d2'] or all_exposures3(O, as_of=top) != with_via(old['exposures']):
            bad('S3-22', 'as_of=%d changed after a later scan' % top)
        if dep3('d2', O, as_of=day2).j != {'deployment': m.dep_view('d2')}:
            bad('S3-22', 'as_of=%d does not show the later scan: %r' % (day2, dep3('d2', O, as_of=day2)))
        if all_exposures3(O, as_of=day2) != m.exposure_view():
            bad('S3-22', 'exposures as_of=%d differ from the model: %s vs %s' % (day2, json.dumps(all_exposures3(O, as_of=day2))[:200], json.dumps(m.exposure_view())[:200]))
        if all_exposures3(O) != m.exposure_view():
            bad('S3-20', 'present exposures differ from the model after later changes')
        for dd in (top, day, day2):
            if summ3(O, as_of=dd).j != (m.at(dd).summary() if dd > top else old['summary']):
                bad('S3-22', 'summary as_of=%d differs from the model: %r' % (dd, summ3(O, as_of=dd)))
    # S3-21: every stored response is repeated exactly
    nrep = 0
    for rec in s['log']:
        r = call('POST', rec['path'], rec['body'], token=(FEED2 if rec['token'] == F else rec['token']), key=rec['key'])
        nrep += 1
        if r.s != rec['status'] or r.text != rec['text']:
            bad('S3-21', 'replay of %s key %s: stored %s %s, got %s %s' % (rec['path'], rec['key'][:12], rec['status'], rec['text'][:120], r.s, r.text[:120]))
            if len(FAIL['S3-21']) > 4:
                break
        if '"requires"' in rec['text'] or '"via"' in rec['text']:
            bad('S3-21', 'driver: a stored stage-2 response already has requires/via')
            break
    if nrep < 60:
        bad('S3-21', 'only %d stored responses replayed' % nrep)
    first = next((x for x in s['log'] if x['status'] in (200, 201) and x['path'] == '/releases'), None)
    if first:
        r = call('POST', first['path'], dict(first['body'], requires=[req('zzz', None, None)]), token=(FEED2 if first['token'] == F else first['token']), key=first['key'])
        if not (r.s == 409 and r.code() == 'idempotency_key_reuse'):
            bad('S3-21', 'a stored key with a different body (now with requires) should be 409 idempotency_key_reuse: %r' % r)
    # plans continue; yanks and freezes of the document still hold
    p3 = call('POST', '/plans', {'day': day2 + 2, 'slots': 4}, token=O)
    if p3.s != 201:
        bad('S3-23', 'plan after import: %r' % p3)
    else:
        m.day = day2 + 2
        for b in m.check_plan(day2 + 2, 4, p3.j['plan']['upgrades']):
            bad('S3-20', 'plan after import: ' + b)
        alts = m.policy_groups(day2 + 2, 4)
        if os.environ.get('PROBE_CANDIDATE') != '1' and not any(lib3.groups_match(p3.j['plan']['upgrades'], g) for g in alts):
            bad('S3-20', 'plan after import differs from the stage-3 starting policy: got %s expected %s' % (json.dumps(p3.j['plan']['upgrades'])[:300], json.dumps(alts[0])[:300]))
    if any(o[0] == 'yank' for o in s['ops']):
        o = next(o for o in s['ops'] if o[0] == 'yank')
        rr = call('POST', '/yanks', {'package': o[2], 'ecosystem': o[1], 'version': o[3], 'day': day2 + 3}, token=FEED2)
        if not (rr.s == 409 and rr.code() == 'already_yanked'):
            bad('S3-20', 'a yank made before the export must still be a yank after the import: %r' % rr)
    else:
        bad('S3-20', 'driver: no yank in the older quarter')
    # S3-22: a stage-3 export imported again keeps its full history
    roundtrip_history(base, d)


def read_everything(w, top, deps_):
    out = {}
    for a in range(0, top + 3):
        r1 = call('GET', '/summary?as_of=%d' % a, token=O)
        r2 = call('GET', '/exposures?limit=500&as_of=%d' % a, token=O)
        out[a] = (r1.s, r1.text, r2.s, r2.text, [(dd, call('GET', '/deployments/%s?as_of=%d' % (dd, a), token=O).text) for dd in deps_])
    out['now'] = (call('GET', '/summary', token=O).text, call('GET', '/exposures?limit=500', token=O).text)
    return out


def roundtrip_history(base, d):
    """A stage-3 export imported again (into a service that has been reset to another world) answers every as_of as before."""
    s = scn3.S(scn3.deps(3, windows=list(range(7))))
    m = s.m
    s.rels('libz', ['1.0.0', '1.1.0'], 0)
    s.rel('api', '1.0.0', 0, requires=[req('libz', '1.0.0', '2.0.0')])
    s.scan('e1', [('api', '1.0.0'), ('libz', '1.0.0')], 1)
    s.fixed('A1', 'libz', '1.1.0', sev=90, day=2)
    s.change('e2', 3, criticality=5)
    s.exploit('A1', 4)
    s.scan('e1', [('api', '1.0.0'), ('libz', '1.1.0')], 5)
    s.plan(6, 3, exact=False)
    top = m.day
    deps_ = ['e1', 'e2', 'e3']
    before = read_everything(s.w, top, deps_)
    ex = call('GET', '/_test/export')
    reset(world(deployments=[{'deployment_id': 'zz1', 'team_id': 't1', 'criticality': 1, 'windows': [0]}]))
    r = call('POST', '/_test/import', raw=ex.text)
    if r.s != 204:
        bad('S3-22', 'import of a stage-3 export: %r' % r)
        return
    after = read_everything(s.w, top, deps_)
    for a in sorted(k for k in before if k != 'now'):
        if before[a] != after[a]:
            bad('S3-22', 'as_of=%s after export+import differs from before: %s vs %s' % (a, str(before[a])[:160], str(after[a])[:160]))
            break
    if before['now'] != after['now']:
        bad('S3-22', 'present state after export+import differs from before')
    if before[0][0] != 200:
        bad('S3-22', 'driver: as_of=0 not valid before export (%s)' % before[0][0])
    # the old key replays
    r = call('POST', '/releases', {'package': 'api', 'ecosystem': 'wren', 'version': '1.0.0', 'day': 0, 'requires': [req('libz', '1.0.0', '2.0.0')]}, token=F)
    if r.s != 409:
        bad('S3-22', 'release exists after export+import: %r' % r)


# ---- stage-1 documents
def drive_s1(base, d):
    return upgrade2.drive(base, d)


def strip3(o):
    if isinstance(o, dict):
        return {k: strip3(v) for k, v in o.items() if not (k == 'ecosystem' and v == 'plain') and k != 'via' and not (k == 'requires' and v == [])}
    if isinstance(o, list):
        return [strip3(x) for x in o]
    return o


def check_s1(base, d):
    lib.svc = lib.Svc(base)
    s1 = json.load(open(os.path.join(d, 'upg-s1.json')))
    doc = open(os.path.join(d, 'upg-export.json'), encoding='utf-8').read()
    w = s1['world']
    reset(world(teams=[{'team_id': 'zz', 'token': 'zzzzaaaa'}], deployments=[]))
    r = call('POST', '/_test/import', raw=doc)
    if r.s != 204 or r.text != '':
        bad('S3-20', '[stage-1 document] import: %r' % r)
        return
    snap = upgrade2.snapshot(w, s1['advs'], 'stage3')
    old = s1['snap']
    for key in ('summary', 'deps', 'advs', 'exposures', 'filtered'):
        a, b = old[key], strip3(snap[key])
        if a != b:
            bad('S3-20', '[stage-1 document] GET %s after import differs from the stage-1 answer: %s ... %s' % (key, json.dumps(a)[:200], json.dumps(b)[:200]))
    for e in snap['exposures']:
        if e.get('ecosystem') != 'plain' or e.get('via') != [e['package']]:
            bad('S3-20', '[stage-1 document] an imported exposure should be plain with via=[package]: %r' % e)
            break
    top = s1['day']
    rr = call('GET', '/summary?as_of=%d' % (top - 1), token=O)
    if not (rr.s == 422):
        bad('S3-22', '[stage-1 document] as_of below the document\'s highest day (%d) must be 422: %r' % (top, rr))
    rr = summ3(O, as_of=top)
    if rr.s != 200 or rr.j != old['summary']:
        bad('S3-22', '[stage-1 document] as_of at the floor: %r' % rr)
    nrep = 0
    for rec in s1['log']:
        r = call('POST', rec['path'], rec['body'], token=(FEED2 if rec['token'] == F else rec['token']), key=rec['key'])
        nrep += 1
        if r.s != rec['status'] or r.text != rec['text']:
            bad('S3-21', '[stage-1 document] replay of %s: stored %s %s, got %s %s' % (rec['path'], rec['status'], rec['text'][:100], r.s, r.text[:100]))
            if len(FAIL['S3-21']) > 4:
                break
    if nrep < 40:
        bad('S3-21', '[stage-1 document] only %d stored responses replayed' % nrep)
    r = call('POST', '/releases', {'package': 'stale', 'version': '1.0.0', 'day': top - 1}, token=FEED2)
    if not (r.s == 409 and r.code() == 'stale_time'):
        bad('S3-23', '[stage-1 document] stale_time uses the imported highest day: %r' % r)
    r = call('POST', '/releases', {'package': 'fresh', 'version': '1.0.0', 'day': top + 1}, token=FEED2)
    if not (r.s == 201 and r.j['release'].get('requires') == [] and r.j['release'].get('ecosystem') == 'plain'):
        bad('S3-20', '[stage-1 document] a new release after import: %r' % r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', required=True)
    ap.add_argument('--base', required=True)
    ap.add_argument('--dir', required=True)
    ap.add_argument('--from', dest='src', required=True)
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    if a.phase == 'drive':
        lib.svc = lib.Svc(a.base)
        sys.exit(drive_s2(a.base, a.dir) if a.src == 's2' else drive_s1(a.base, a.dir))
    try:
        (check_s2 if a.src == 's2' else check_s1)(a.base, a.dir)
    except Exception:
        import traceback
        for k in FAIL:
            FAIL[k].append('upgrade check crashed: ' + traceback.format_exc()[-500:])
            break
    rows = [{'row': k, 'status': 'PASS' if not v else 'FAIL', 'failures': [scrub(x)[:500] for x in v + (ERR[:3] if k == 'S3-20' else [])]} for k, v in sorted(FAIL.items())]
    for r in rows:
        if r['row'] == 'S3-20' and ERR:
            r['status'] = 'FAIL'
    json.dump({'complete': True, 'from': a.src, 'rows': rows}, open(os.path.join(a.dir, 'upgrade-%s.json' % a.src), 'w'), indent=1)
    for r in rows:
        print(a.src, r['row'], r['status'], r['failures'][:3])
    sys.exit(0 if all(r['status'] == 'PASS' for r in rows) else 1)


if __name__ == '__main__':
    main()

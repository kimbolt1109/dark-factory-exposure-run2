"""Rows S2-27..S2-29: the upgrade path. Phase 'drive' runs against the accepted stage-1 service (plain API, no ecosystems):
drives releases, advisories, scans, plans carried out by scans, an exploited flag, a refused request with a key, a token,
exports the document and takes every GET. Phase 'check' runs against the stage-2 service: imports that stage-1 export,
compares every GET (stage-2 answer with ecosystem "plain" removed must equal the stage-1 answer), replays every stored
key (status and bytes identical, no ecosystem fields), checks new answers, continues the world, damaged documents, round trip.
python -I upgrade2.py --phase drive|check --base URL --dir DIR
"""
import argparse
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib2  # noqa: E402
import lib  # noqa: E402
from lib import F, SC, O, T1, T2, ERR, call, world, reset, summary, scrub, strip_plain  # noqa: E402
from lib2 import Model2, rel2, adv2, scan2, yank, freeze, all_exposures2  # noqa: E402

FAIL = []
CAND = False
LOG = []     # every POST: method, path, body, token, key, status, text
OPS = []     # model ops


def bad(msg):
    FAIL.append(scrub(msg)[:500])


def post(path, body, tok, key=None):
    k = key or 'upg%d-%d' % (lib.RUN, len(LOG) + 1)
    r = call('POST', path, body, token=tok, key=k)
    LOG.append({'method': 'POST', 'path': path, 'body': body, 'token': tok, 'key': k, 'status': r.s, 'text': r.text})
    return r


VERS = ['0.9.9', '1.0.0', '1.1.0', '1.9.0', '1.10.0', '2.0.0', '2.1.5', '10.0.0']
PK = ['aa', 'ab', 'b-c']


def snapshot(w, advs, tag):
    s = {'summary': summary().j, 'exposures': all_exposures2(O), 'deps': {}, 'advs': {}, 'team': {}}
    for d in w['deployments']:
        s['deps'][d['deployment_id']] = call('GET', '/deployments/' + d['deployment_id'], token=O).j
        s['team'][d['team_id']] = None
    for a in advs:
        s['advs'][a] = call('GET', '/advisories/' + a, token=O).j
    s['team']['t1'] = all_exposures2(T1)
    s['team']['t2'] = all_exposures2(T2)
    s['filtered'] = {d['deployment_id']: all_exposures2(O, dep=d['deployment_id']) for d in w['deployments']}
    return s


def drive(base, d):
    lib.svc = lib.Svc(base)
    w = world()
    reset(w)
    rng = random.Random(2025)
    day = 0
    advs = []
    nadv = 0
    for p in PK:
        for v in rng.sample(VERS, 5):
            post('/releases', {'package': p, 'version': v, 'day': day}, F)
            OPS.append(['release', p, v, day])
    held = {}
    depids = [x['deployment_id'] for x in w['deployments']]
    for step in range(60):
        day += rng.choice([0, 1, 1, 2, 3, 8])
        act = rng.choice(['adv', 'adv', 'scan', 'scan', 'scan', 'exp', 'chg', 'rel', 'plan', 'plan', 'bad'])
        if act == 'adv':
            nadv += 1
            aid = 'A%d' % nadv
            p = rng.choice(PK)
            vs = sorted(rng.sample(VERS, 2), key=lambda v: [int(x) for x in v.split('.')])
            rg = [{'introduced': None if rng.random() < 0.3 else vs[0], 'fixed': vs[1]}]
            sev = rng.choice([0, 40, 70, 90, 100])
            r = post('/advisories', {'advisory_id': aid, 'package': p, 'ranges': rg, 'severity': sev, 'likelihood': 100, 'day': day}, F)
            if r.s == 201:
                advs.append(aid)
                OPS.append(['adv', aid, p, rg, sev, 100, day])
        elif act == 'scan':
            dep = rng.choice(depids)
            ents = []
            for p in PK:
                if rng.random() < 0.6:
                    rr = [o for o in OPS if o[0] == 'release' and o[1] == p]
                    ents.append((p, rng.choice(rr)[2]))
            r = post('/deployments/%s/scans' % dep, {'day': day, 'packages': [{'package': p, 'version': v} for p, v in ents]}, SC)
            if r.s == 200:
                OPS.append(['scan', dep, ents, day])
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
                OPS.append(['chg', dep, f['criticality'], f['windows'], day])
        elif act == 'rel':
            p = rng.choice(PK)
            v = rng.choice(VERS)
            r = post('/releases', {'package': p, 'version': v, 'day': day}, F)
            if r.s == 201:
                OPS.append(['release', p, v, day])
        elif act == 'plan':
            r = post('/plans', {'day': day, 'slots': rng.choice([1, 2, 4])}, O)
            if r.s == 201:
                OPS.append(['plan', day])
                for u in r.j['plan']['upgrades']:
                    OPS.append(['apply', u['deployment_id'], u['package'], u['version'], day])
                by = {}
                for u in r.j['plan']['upgrades']:
                    by.setdefault(u['deployment_id'], {})[u['package']] = u['version']
                for dep, ch in sorted(by.items()):
                    cur = {x['package']: x['version'] for x in call('GET', '/deployments/' + dep, token=O).j['deployment']['packages']}
                    cur.update(ch)
                    ents = sorted(cur.items())
                    r2 = post('/deployments/%s/scans' % dep, {'day': day, 'packages': [{'package': p, 'version': v} for p, v in ents]}, SC)
                    if r2.s == 200:
                        OPS.append(['scan', dep, ents, day])
        else:
            post('/releases', {'package': 'aa', 'version': VERS[1], 'day': day}, F)   # may be a refusal; the refusal is recorded with its key
    # make sure there is an exploited, open exposure and an overdue one
    rr = [o for o in OPS if o[0] == 'release' and o[1] == 'aa'][0]
    day += 1
    r = post('/advisories', {'advisory_id': 'AX1', 'package': 'aa', 'ranges': [{'introduced': None, 'fixed': None}], 'severity': 90, 'likelihood': 100, 'day': day}, F)
    OPS.append(['adv', 'AX1', 'aa', [{'introduced': None, 'fixed': None}], 90, 100, day])
    advs.append('AX1')
    cur = {x['package']: x['version'] for x in call('GET', '/deployments/d1', token=O).j['deployment']['packages']}
    cur['aa'] = rr[2]
    ents = sorted(cur.items())
    post('/deployments/d1/scans', {'day': day, 'packages': [{'package': p, 'version': v} for p, v in ents]}, SC)
    OPS.append(['scan', 'd1', ents, day])
    post('/advisories/AX1/exploited', {'day': day}, F)
    OPS.append(['exp', 'AX1', day])
    # refused requests with keys
    post('/releases', {'package': 'aa', 'version': 'not a version', 'day': day}, F)
    post('/releases', {'package': 'aa', 'version': VERS[0], 'day': 0}, F)       # stale
    post('/deployments/nope/scans', {'day': day, 'packages': []}, SC)
    post('/tokens', {'role': 'feed', 'token': 'upgradeextra', 'day': day}, O)
    OPS.append(['token', day])
    LOG.append({'ops_day': day})
    snap = snapshot(w, advs, 'stage1')
    ex = call('GET', '/_test/export')
    if ex.s != 200:
        bad('stage-1 export %r' % ex)
    open(os.path.join(d, 'upg-export.json'), 'w', encoding='utf-8').write(ex.text)
    json.dump({'log': [x for x in LOG if 'ops_day' not in x], 'ops': OPS, 'snap': snap, 'world': w, 'advs': advs, 'day': day, 'nlog': len(LOG)},
              open(os.path.join(d, 'upg-s1.json'), 'w'))
    print(json.dumps({'phase': 'drive', 'failures': FAIL, 'ops': len(OPS), 'posts': len(LOG)}))
    return 1 if FAIL else 0


def build_model(w, ops):
    m = Model2(w)
    for o in ops:
        k = o[0]
        if k == 'release':
            m.release('plain', o[1], o[2], o[3])
        elif k == 'adv':
            m.advisory(o[1], 'plain', o[2], o[3], o[4], o[5], o[6])
        elif k == 'scan':
            m.scan(o[1], [('plain', p, v) for p, v in o[2]], o[3])
        elif k == 'exp':
            m.exploit(o[1], o[2])
        elif k == 'chg':
            m.change(o[1], o[4], o[2], o[3])
        elif k == 'plan':
            m.day = o[1]
    return m


def check(base, d, results):
    lib.svc = lib.Svc(base)
    s1 = json.load(open(os.path.join(d, 'upg-s1.json')))
    doc = open(os.path.join(d, 'upg-export.json'), encoding='utf-8').read()
    w = s1['world']
    reset(world(teams=[{'team_id': 'zz', 'token': 'zzzzaaaa'}], deployments=[]))
    rows = {'S2-27': [], 'S2-28': [], 'S2-29': []}
    FEED = 'upgradeextra'   # the drive replaced the feed token (stage-1: a new token of a role replaces the old one)
    r = call('POST', '/_test/import', raw=doc)
    if r.s != 204 or r.text != '':
        rows['S2-27'].append('import of the stage-1 export: %r' % r)
        results.update(rows)
        return
    snap = snapshot(w, s1['advs'], 'stage2')
    old = s1['snap']
    for key in ('summary', 'deps', 'advs', 'exposures', 'filtered', 'team'):
        a, b = old[key], strip_plain(snap[key])
        if key == 'team':
            a = {k: v for k, v in a.items() if v is not None}
            b = {k: v for k, v in b.items() if v is not None}
        if a != b:
            rows['S2-27'].append('GET %s after import differs from the stage-1 answer: first stage-1 %s ... stage-2 %s' % (key, json.dumps(a)[:200], json.dumps(b)[:200]))
    for e in snap['exposures']:
        if e.get('ecosystem') != 'plain':
            rows['S2-27'].append('an imported exposure has no ecosystem plain: %r' % e)
            break
    for dd in snap['deps'].values():
        for p in dd['deployment']['packages']:
            if p.get('ecosystem') != 'plain':
                rows['S2-27'].append('an imported deployment package has no ecosystem plain: %r' % p)
    if not snap['exposures']:
        rows['S2-27'].append('stage-1 scenario produced no exposures (driver problem)')
    # S2-28: every stored key replays exactly
    nrep = 0
    for rec in s1['log']:
        r = call('POST', rec['path'], rec['body'], token=(FEED if rec['token'] == F else rec['token']), key=rec['key'])
        nrep += 1
        if r.s != rec['status'] or r.text != rec['text']:
            rows['S2-28'].append('replay of %s key %s: stored %s %s, got %s %s' % (rec['path'], rec['key'][:12], rec['status'], rec['text'][:120], r.s, r.text[:120]))
            if len(rows['S2-28']) > 4:
                break
        if 'ecosystem' in rec['text']:
            rows['S2-28'].append('stored stage-1 response unexpectedly contains ecosystem (driver ran against the wrong service?)')
            break
    if nrep < 40:
        rows['S2-28'].append('only %d stored responses replayed' % nrep)
    first = next((x for x in s1['log'] if x['status'] in (200, 201)), None)
    r = call('POST', first['path'], dict(first['body'], day=first['body'].get('day', 0) + 1) if 'day' in first['body'] else {}, token=(FEED if first['token'] == F else first['token']), key=first['key'])
    if not (r.s == 409 and r.code() == 'idempotency_key_reuse'):
        rows['S2-28'].append('a stored key with a different body should be 409 idempotency_key_reuse: %r' % r)
    # new requests answer in the stage-2 shape; the world continues
    m = build_model(w, s1['ops'])
    day = s1['day'] + 1
    r = rel2(None, 'newpkg', '1.0.0', day, tok=FEED)
    if not (r.s == 201 and r.j['release'].get('ecosystem') == 'plain'):
        rows['S2-27'].append('a new release after import: %r' % r)
    m.release('plain', 'newpkg', '1.0.0', day)
    r = rel2('wren', 'aa', '1.0.0', day, tok=FEED)
    if r.s != 201:
        rows['S2-27'].append('wren package with a name used by a plain package: %r' % r)
    r = rel2(None, 'aa', VERS[1], day, tok=FEED)
    ok1 = r.s in (409, 201)
    if not ok1:
        rows['S2-27'].append('release of a release imported: %r' % r)
    if r.s == 201:
        rows['S2-27'].append('a stage-1 release can be released again after import: %r' % r)
    for dday in (day + 7, day + 14):
        ref = m.plan(dday, 3)
        pr = lib.plan(dday, 3)
        if pr.s != 201:
            rows['S2-27'].append('plan after import %r' % pr)
            continue
        ups = pr.j['plan']['upgrades']
        if ups != ref and not CAND:
            rows['S2-27'].append('plan after import differs from the stage-2 reference policy: got %s expected %s' % (json.dumps(ups)[:300], json.dumps(ref)[:300]))
        for b in m.check_plan(dday, 3, ups):
            rows['S2-27'].append('plan after import: ' + b)
        for u in ups:
            if u.get('ecosystem') != 'plain':
                rows['S2-27'].append('plan upgrade without ecosystem plain: %r' % u)
                break
    rr = call('POST', '/yanks', {'package': 'aa', 'version': VERS[1], 'day': day + 15}, token=FEED)
    if rr.s != 200 or rr.j['yank']['ecosystem'] != 'plain':
        rows['S2-27'].append('yank of an imported release: %r' % rr)
    rr = freeze(w['deployments'][0]['deployment_id'], day + 20, day + 22, day + 15)
    if rr.s != 201:
        rows['S2-27'].append('freeze of an imported deployment: %r' % rr)
    # S2-29: damaged and foreign documents, round trip of the stage-2 export
    try:
        j = json.loads(doc)
    except Exception:
        j = None

    def digest_keys(o, path=''):
        out = []
        if isinstance(o, dict):
            for k, v in o.items():
                if 'digest' in k.lower() or 'checksum' in k.lower() or 'hash' in k.lower():
                    out.append((path + '/' + k, o, k))
                out += digest_keys(v, path + '/' + k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                out += digest_keys(v, path + '/%d' % i)
        return out
    state_before = (summary().j, all_exposures2(O))
    dk = digest_keys(j) if j is not None else []
    if dk:
        path, holder, k = dk[0]
        old_v = holder[k]
        if isinstance(old_v, str) and old_v:
            holder[k] = ('0' if old_v[0] != '0' else '1') + old_v[1:]
        else:
            holder[k] = 'x'
        r = call('POST', '/_test/import', raw=json.dumps(j))
        if not (r.s == 422 and r.code() == 'validation_failed'):
            rows['S2-29'].append('stage-1 export with a wrong digest (%s): expected 422 validation_failed got %r' % (path, r))
        holder[k] = old_v
    else:
        rows['S2-29'].append('could not find the digest in the stage-1 export document (%s)' % (list(j)[:6] if isinstance(j, dict) else type(j)))
    # damage the content, keep the digest
    dmg = doc.replace('"severity":', '"severity" :', 1) if False else None
    for src, dst in (('"day":', '"day": 1'), ('"package":"aa"', '"package":"ab"'), ('"criticality":', '"criticality":9')):
        pass
    tampered = None
    try:
        j2 = json.loads(doc)
        stack = [j2]
        done = False
        while stack and not done:
            o = stack.pop()
            if isinstance(o, dict):
                for k, v in o.items():
                    if k == 'severity' and isinstance(v, int):
                        o[k] = (v + 1) % 101
                        done = True
                        break
                    stack.append(v)
            elif isinstance(o, list):
                stack.extend(o)
        tampered = json.dumps(j2) if done else None
    except Exception:
        pass
    if tampered:
        r = call('POST', '/_test/import', raw=tampered)
        if r.s != 422:
            rows['S2-29'].append('stage-1 export with changed content and old digest: expected 422 got %r' % r)
    for junk in ('', 'not json', '[]', '{}', '{"version":1}', '{"digest":"abc"}'):
        r = call('POST', '/_test/import', raw=junk)
        if r.s != 422:
            rows['S2-29'].append('import of %r: expected 422 got %r' % (junk, r))
    r = summary()
    if r.s != 200:
        rows['S2-29'].append('service unusable after refused imports: %r' % r)
    ex2 = call('GET', '/_test/export')
    mark = rel2('heron', 'roundtrip', '1.0', day + 30, tok=FEED)
    r = call('POST', '/_test/import', raw=ex2.text)
    if r.s != 204:
        rows['S2-29'].append('stage-2 export imports back: %r' % r)
    r = rel2('heron', 'roundtrip', '1.0', day + 31, tok=FEED)
    if r.s != 201:
        rows['S2-29'].append('import restores the exported state (mutation after export is gone): %r' % r)
    reset(world(teams=[{'team_id': 'zz', 'token': 'zzzzaaaa'}], deployments=[]))
    r = call('POST', '/_test/import', raw=ex2.text)
    snap3 = snapshot(w, s1['advs'], 'stage2b')
    if snap3['exposures'] != all_exposures2(O) or not r.s == 204:
        rows['S2-29'].append('import into a reset world: %r' % r)
    results.update(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', required=True)
    ap.add_argument('--base', required=True)
    ap.add_argument('--dir', required=True)
    ap.add_argument('--candidate', action='store_true')
    a = ap.parse_args()
    global CAND
    CAND = a.candidate
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    if a.phase == 'drive':
        sys.exit(drive(a.base, a.dir))
    res = {}
    try:
        check(a.base, a.dir, res)
    except Exception:
        import traceback
        for k in ('S2-27', 'S2-28', 'S2-29'):
            res.setdefault(k, []).append('upgrade check crashed: ' + traceback.format_exc()[-500:])
    out = {'complete': True, 'rows': [{'row': k, 'status': 'PASS' if not (v or ERR) else 'FAIL', 'failures': [scrub(x)[:500] for x in (v + (ERR[:3] if k == 'S2-27' else []))]} for k, v in sorted(res.items())]}
    json.dump(out, open(os.path.join(a.dir, 'upgrade.json'), 'w'), indent=1)
    for r in out['rows']:
        print(r['row'], r['status'], r['failures'][:3])
    sys.exit(0 if all(r['status'] == 'PASS' for r in out['rows']) else 1)


if __name__ == '__main__':
    main()

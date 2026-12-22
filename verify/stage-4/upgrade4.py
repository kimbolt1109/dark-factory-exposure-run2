"""Rows S4-30..S4-32: the upgrade path from the accepted stage-3 service.
Phase 'drive' runs against the accepted stage-3 image: it drives a quarter (releases with requirements, advisories, scans, flags, changes, yanks,
freezes, plans), keeps every POST with its key and answer, takes every GET (every as_of day), exports the document, and saves the model's log.
Phase 'check' runs against the stage-4 service: imports that document and checks that
  S4-30  it imports (204, empty), every read equals the stage-3 answer (exposures with accepted_until null, advisories with amended_day and
         withdrawn_day null), requires/via/as_of history kept, the quarter continues (new events agree with the model, known reads included);
  S4-31  every stored response is repeated exactly (status and bytes: old shape, no amended_day, no accepted_until);
  S4-32  after the import a scan dated before the highest day the document records = 409 stale_time (even within 14 days), known below that day
         = 422, as_of below it = 422; a stage-4 export imported again keeps the full log (no floor, same answers, late scans accepted again).
python -I upgrade4.py --phase drive|check --base URL --dir DIR
"""
import argparse
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib4  # noqa: E402
import lib  # noqa: E402
import probes4  # noqa: E402
from lib4 import (F, SC, O, T1, T2, ERR, call, world, reset, scrub, S4, Model4, deps, all_exposures4, summ4, dep4, exps4, amend, flag, accept, scan2,
                  rel3, req, is_err)  # noqa: E402

FAIL = {'S4-30': [], 'S4-31': [], 'S4-32': []}
LOG = []
FEED2 = 'upgradeextra'


def bad(row, msg):
    FAIL[row].append(scrub(msg)[:500])


class LoggingSvc(lib.Svc):
    def call(self, method, path, body=None, token=None, key=lib.AUTO, headers=None, raw=None, timeout=30, limit=None, quiet=False):
        if key is lib.AUTO:
            key = 'upg4%d-%d' % (lib.RUN, len(LOG) + 1) if method == 'POST' and not path.startswith('/_test/') else None
        r = super().call(method, path, body, token, key, headers, raw, timeout, limit, quiet)
        if method == 'POST' and not path.startswith('/_test/'):
            LOG.append({'path': path, 'body': body, 'raw': raw, 'token': token, 'key': key, 'status': r.s, 'text': r.text})
        return r


def read_all(w, top, advs):
    out = {}
    for a in range(0, top + 1):
        r1 = call('GET', '/summary?as_of=%d' % a, token=O)
        rows = all_exposures4(O, as_of=a)
        out[a] = {'summary': r1.j, 'rows': rows, 'deps': {d['deployment_id']: call('GET', '/deployments/%s?as_of=%d' % (d['deployment_id'], a), token=O).j for d in w['deployments']}}
    out['now'] = {'summary': call('GET', '/summary', token=O).j, 'rows': all_exposures4(O),
                  'deps': {d['deployment_id']: call('GET', '/deployments/%s' % d['deployment_id'], token=O).j for d in w['deployments']}}
    out['advs'] = {a: call('GET', '/advisories/%s' % a, token=O).j for a in advs}
    return out


def drive(base, d):
    lib.svc = LoggingSvc(base)
    n0 = len(ERR)
    sc = probes4.run_random4(7, steps=70, exact=False, final=False, legacy=True)
    m = sc.m
    top = m.top()
    advs = sorted(m.derive(len(m.log))['adv'])
    # an exploited, overdue exposure on a known deployment, and a token rotation (a stored response of an old token)
    snap = read_all(sc.w, top, advs)
    ex = call('GET', '/_test/export')
    if ex.s != 200:
        bad('S4-30', 'stage-3 export %r' % ex)
    open(os.path.join(d, 'upg4-export.json'), 'w', encoding='utf-8').write(ex.text)
    json.dump({'log': LOG, 'snap': snap, 'world': sc.w, 'advs': advs, 'top': top, 'model': m.log, 'errs': [scrub(e) for e in ERR[n0:]][:5]},
              open(os.path.join(d, 'upg4.json'), 'w'))
    print(json.dumps({'phase': 'drive', 'failures': sum(FAIL.values(), []) + [scrub(e) for e in ERR[n0:]][:5], 'posts': len(LOG), 'top': top,
                      'exposures_now': len(snap['now']['rows'])}))
    return 0


def restore_model(w, mlog):
    m = Model4(w)
    for r in mlog:
        r = dict(r)
        k = r.pop('kind')
        day = r.pop('day')
        if k == 'scan':
            r['entries'] = tuple(tuple(e) for e in r['entries'])
        m.rec(k, day, **r)
    return m


def with_null_fields(rows):
    return [dict(r, accepted_until=None) for r in rows]


def adv_with_null(j):
    if not isinstance(j, dict) or 'advisory' not in j:
        return j
    return {'advisory': dict(j['advisory'], amended_day=None, withdrawn_day=None)}


def check(base, d):
    lib.svc = lib.Svc(base)
    s = json.load(open(os.path.join(d, 'upg4.json')))
    doc = open(os.path.join(d, 'upg4-export.json'), encoding='utf-8').read()
    w, top = s['world'], s['top']
    m = restore_model(w, s['model'])
    old = s['snap']
    reset(world(teams=[{'team_id': 'zz', 'token': 'zzzzaaaa'}], deployments=[]))
    r = call('POST', '/_test/import', raw=doc)
    if r.s != 204 or r.text != '':
        bad('S4-30', 'import of the stage-3 export: %r' % r)
        return
    new = json.loads(json.dumps(read_all(w, top, s['advs'])))
    nbad = 0
    for k in [x for x in old if x not in ('advs',)]:
        o, n = old[k], new[k]
        if o['summary'] != n['summary']:
            bad('S4-30', 'summary %s after import differs from the stage-3 answer: %s ... %s' % (k, json.dumps(o['summary'])[:200], json.dumps(n['summary'])[:200]))
            nbad += 1
        if with_null_fields(o['rows']) != n['rows']:
            bad('S4-30', 'exposures %s after import: expected the stage-3 rows plus accepted_until null: %s ... %s' % (k, json.dumps(o['rows'][:1])[:260], json.dumps(n['rows'][:1])[:260]))
            nbad += 1
        if o['deps'] != n['deps']:
            bad('S4-30', 'deployments %s after import differ from the stage-3 answers' % k)
            nbad += 1
        if nbad > 3:
            break
    for a, j in old['advs'].items():
        if adv_with_null(j) != new['advs'][a]:
            bad('S4-30', 'advisory %s after import: expected the stage-3 record plus amended_day/withdrawn_day null: %s vs %s' % (a, json.dumps(j)[:200], json.dumps(new['advs'][a])[:200]))
            break
    if not old['now']['rows']:
        bad('S4-30', 'driver: no exposures in the stage-3 quarter')
    if not any(x['via'] != [x['package']] for x in old['now']['rows']) and not any(x['via'] for x in old['now']['rows']):
        bad('S4-30', 'driver: no via at all')
    # S4-32: the floor
    rr = call('POST', '/deployments/%s/scans' % w['deployments'][0]['deployment_id'], {'day': max(0, top - 1), 'packages': []}, token=lib.SC, key='impfloor1')
    if top >= 1 and not (rr.s == 409 and rr.code() == 'stale_time'):
        bad('S4-32', 'a scan dated top-1 (%d) after a stage-3 import must be 409 stale_time (the floor replaces the 14-day window): %r' % (top - 1, rr))
    rr = call('POST', '/deployments/%s/scans' % w['deployments'][0]['deployment_id'], {'day': max(0, top - 14), 'packages': []}, token=lib.SC, key='impfloor2')
    if top >= 14 and not (rr.s == 409 and rr.code() == 'stale_time'):
        bad('S4-32', 'a scan dated top-14 after a stage-3 import must be 409 stale_time: %r' % rr)
    for path in ('/summary', '/exposures'):
        for a_, k_ in ((top, top - 1), (max(0, top - 1), max(0, top - 1))):
            if top == 0:
                continue
            rr = call('GET', '%s?as_of=%d&known=%d' % (path, a_, k_), token=O)
            if not (rr.s == 422 and rr.code() == 'validation_failed'):
                bad('S4-32', 'GET %s?as_of=%d&known=%d after a stage-3 import (floor %d) must be 422: %r' % (path, a_, k_, top, rr))
    for path in ('/summary', '/exposures'):
        rr = call('GET', '%s?as_of=%d&known=%d' % (path, top, top), token=O)
        ok_ = rr.s == 200
        if not ok_:
            bad('S4-32', 'GET %s?as_of=%d&known=%d at the floor: %r' % (path, top, top, rr))
    if str(top) in old and call('GET', '/summary?as_of=%d&known=%d' % (top, top), token=O).j != old[str(top)]['summary']:
        bad('S4-32', 'as_of=known=floor differs from the imported state')
    # S4-30 continue: stage-4 events on top of the imported state, compared with the model
    day = top + 1
    sc = S4.__new__(S4)
    sc.w, sc.m, sc.eco = w, m, 'wren'
    ents = None
    st = m.derive(len(m.log))
    dep = w['deployments'][0]['deployment_id']
    some = sorted(k_ for k_ in st['adv'] if st['adv'][k_]['exp'] is None and st['adv'][k_]['gone'] is None)
    if some:
        aid = some[0]
        r = call('POST', '/releases', {'package': 'pad', 'ecosystem': 'wren', 'version': '1.0.0', 'day': day}, token=F)
        if r.s != 201:
            r = call('POST', '/releases', {'package': 'pad', 'ecosystem': 'wren', 'version': '1.0.0', 'day': day}, token=FEED2)
        if r.s == 201:
            m.release('wren', 'pad', '1.0.0', day, [])
        sc.amend(aid, day, sev=95)
        sc.flag(aid, day, since=st['adv'][aid]['rev'][0][0])
        sc.scan(dep, [('wren', 'pad', '1.0.0')], day)
        rows = m.rows(None, None)
        if rows:
            rr = rows[0]
            sc.accept(rr['deployment_id'], rr['advisory_id'], day + 20, day)
        sc.scan(w['deployments'][-1]['deployment_id'], [('wren', 'pad', '1.0.0')], day)
        sc.compare(None, None, 'after import, now ', teams=True)
        sc.compare(top, None, 'after import, as_of=%d ' % top, deps_too=True)
        for a_ in range(top, day + 1):
            sc.compare(a_, None, 'after import, as_of=%d ' % a_, deps_too=False)
            for k_ in range(max(a_, top), day + 1):
                sc.compare(a_, k_, 'after import, as_of=%d known=%d ' % (a_, k_), deps_too=False)
    # S4-31: every stored response is repeated exactly
    nrep = 0
    for rec in s['log']:
        tok = rec['token']
        r = call('POST', rec['path'], rec['body'], token=tok, key=rec['key'], raw=rec['raw']) if rec['raw'] is None else call('POST', rec['path'], token=tok, key=rec['key'], raw=rec['raw'])
        nrep += 1
        if r.s != rec['status'] or r.text != rec['text']:
            bad('S4-31', 'replay of %s key %s: stored %s %s, got %s %s' % (rec['path'], rec['key'][:12], rec['status'], rec['text'][:140], r.s, r.text[:140]))
            if len(FAIL['S4-31']) > 4:
                break
        if '"amended_day"' in rec['text'] or '"accepted_until"' in rec['text']:
            bad('S4-31', 'driver: a stored stage-3 response already has stage-4 fields')
            break
    if nrep < 60:
        bad('S4-31', 'only %d stored responses replayed' % nrep)
    first = next((x for x in s['log'] if x['status'] in (200, 201) and x['path'] == '/releases' and x['body']), None)
    if first:
        r = call('POST', first['path'], dict(first['body'], requires=[req('zzz', None, None)]), token=first['token'], key=first['key'])
        if not (r.s == 409 and r.code() == 'idempotency_key_reuse'):
            bad('S4-31', 'a stored key with a different body should be 409 idempotency_key_reuse: %r' % r)
    # S4-32: a stage-4 export imported again keeps the full log
    roundtrip4(base, d)


def read_everything(sc, top):
    out = {}
    deps_ = [x['deployment_id'] for x in sc.w['deployments']]
    for a in range(0, top + 1):
        out[(a, None)] = (call('GET', '/summary?as_of=%d' % a, token=O).text, call('GET', '/exposures?limit=500&as_of=%d' % a, token=O).text,
                          [call('GET', '/deployments/%s?as_of=%d' % (x, a), token=O).text for x in deps_])
        for k in range(a, top + 1):
            out[(a, k)] = (call('GET', '/summary?as_of=%d&known=%d' % (a, k), token=O).text, call('GET', '/exposures?limit=500&as_of=%d&known=%d' % (a, k), token=O).text)
    out['now'] = (call('GET', '/summary', token=O).text, call('GET', '/exposures?limit=500', token=O).text)
    return out


def roundtrip4(base, d):
    """A stage-4 export imported again (into a service reset to another world) answers every as_of and every known as before."""
    s = probes4.known_world()
    sc = s
    s.amend('A1', 12, sev=60)
    s.withdraw('A2', 13)
    top = s.m.top()
    before = read_everything(s, top)
    ex = call('GET', '/_test/export')
    reset(world(deployments=[{'deployment_id': 'zz1', 'team_id': 't1', 'criticality': 1, 'windows': [0]}]))
    r = call('POST', '/_test/import', raw=ex.text)
    if r.s != 204:
        bad('S4-32', 'import of a stage-4 export: %r' % r)
        return
    after = read_everything(s, top)
    for key in sorted((k for k in before if k != 'now'), key=str):
        if before[key] != after[key]:
            bad('S4-32', 'as_of/known=%s after export+import differs from before: %s vs %s' % (key, str(before[key])[:160], str(after[key])[:160]))
            break
    if before['now'] != after['now']:
        bad('S4-32', 'present state after export+import differs from before')
    # no floor: a late scan within 14 days of the highest day, and a read at a lower known, still work
    r = call('POST', '/deployments/e2/scans', {'day': max(0, top - 5), 'packages': [{'ecosystem': 'wren', 'package': 'libz', 'version': '1.0.0'}]}, token=SC, key='rt4late1')
    if r.s != 200:
        bad('S4-32', 'a stage-4 export has no floor: a late scan (day %d, highest %d) after import must be 200: %r' % (top - 5, top, r))
    else:
        s.m.scan('e2', [('wren', 'libz', '1.0.0')], max(0, top - 5))
    for a_, k_ in ((3, 5), (7, 9), (7, top)):
        r = call('GET', '/summary?as_of=%d&known=%d' % (a_, k_), token=O)
        if r.s != 200:
            bad('S4-32', 'GET /summary?as_of=%d&known=%d after a stage-4 import must be 200 (no floor): %r' % (a_, k_, r))
    s.compare_all(tag='after stage-4 round trip ', knowns=True, teams=False)
    r = call('POST', '/acceptances', {'deployment_id': 'e3', 'advisory_id': 'A1', 'until': top + 9, 'day': top}, token=O)
    if r.s != 201:
        bad('S4-32', 'acceptance after a stage-4 round trip: %r' % r)
    else:
        s.m.accept('e3', 'A1', top, top + 9)
        s.compare(None, None, 'after round trip and acceptance ')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', required=True)
    ap.add_argument('--base', required=True)
    ap.add_argument('--dir', required=True)
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    if a.phase == 'drive':
        sys.exit(drive(a.base, a.dir))
    try:
        check(a.base, a.dir)
    except Exception:
        import traceback
        FAIL['S4-30'].append('upgrade check crashed: ' + traceback.format_exc()[-500:])
    rows = [{'row': k, 'status': 'PASS' if not v else 'FAIL', 'failures': [scrub(x)[:500] for x in v + (ERR[:3] if k == 'S4-30' else [])]} for k, v in sorted(FAIL.items())]
    for r in rows:
        if r['row'] == 'S4-30' and ERR:
            r['status'] = 'FAIL'
    json.dump({'complete': True, 'from': 's3', 'rows': rows}, open(os.path.join(a.dir, 'upgrade-s3.json'), 'w'), indent=1)
    for r in rows:
        print('s3', r['row'], r['status'], r['failures'][:3])
    sys.exit(0 if all(r['status'] == 'PASS' for r in rows) else 1)


if __name__ == '__main__':
    main()

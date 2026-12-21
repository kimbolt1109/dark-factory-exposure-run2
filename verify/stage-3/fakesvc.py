"""In-process stand-in for a stage-3 service built from the verifier's own model: used only to debug the probes
(plumbing, literal expectations); it proves nothing about any real service.  python -I fakesvc.py [--rows S3-1,...]"""
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib3  # noqa: E402
import lib  # noqa: E402
from lib3 import Model3, inrange2, canon, cmp, valid  # noqa: E402

PKG = re.compile(r'\A[a-z0-9][a-z0-9-]{0,63}\Z')
INT = re.compile(r'\A(0|[1-9][0-9]*)\Z')


class Fake:
    def __init__(self):
        self.keys = {}
        self.maxlat = 0
        self.m = None
        self.top = 0
        self.rel = {}

    def err(self, st, code, msg='x'):
        return st, {'error': {'code': code, 'message': msg}}

    def role(self, token):
        return {lib.F: 'feed', lib.SC: 'scanner', lib.O: 'ops', lib.T1: 't1', lib.T2: 't2'}.get(token)

    def call(self, method, path, body=None, token=None, key=lib.AUTO, headers=None, raw=None, timeout=30, limit=None, quiet=False):
        if key is lib.AUTO:
            key = None if method != 'POST' or path.startswith('/_test/') else 'k%d' % next(self.n)
        if raw is not None:
            try:
                body = json.loads(raw)
            except Exception:
                body = None
        if method == 'POST' and key and not path.startswith('/_test/'):
            sig = json.dumps([path, body], sort_keys=True)
            if key in self.keys:
                s0, j0, sig0 = self.keys[key]
                if sig0 != sig:
                    return self.r(*self.err(409, 'idempotency_key_reuse'))
                return self.r(s0, j0)
        st, j = self.handle(method, path, body, token)
        if method == 'POST' and key and not path.startswith('/_test/') and st in (200, 201, 409):
            self.keys[key] = (st, j, json.dumps([path, body], sort_keys=True))
        return self.r(st, j)

    def r(self, st, j):
        return lib.R(st, json.dumps(j) if j is not None else '', {}, 0.001)

    def qs(self, path):
        from urllib.parse import urlsplit, parse_qsl
        u = urlsplit(path)
        return u.path, parse_qsl(u.query, keep_blank_values=True)

    def as_of(self, params):
        vals = [v for k, v in params if k == 'as_of']
        if not vals:
            return None, None
        if len(vals) > 1 or not INT.match(vals[0]) or len(vals[0]) > 12 or int(vals[0]) > self.top:
            return None, self.err(422, 'validation_failed')
        return int(vals[0]), None

    def validate_requires(self, eco, pkg, body):
        rq = body['requires']
        if not isinstance(rq, list) or len(rq) > 10:
            return False
        seen = set()
        for e in rq:
            if not isinstance(e, dict) or set(e) != {'package', 'range'}:
                return False
            p = e['package']
            if not isinstance(p, str) or not PKG.match(p) or p == pkg or p in seen:
                return False
            seen.add(p)
            rg = e['range']
            if not isinstance(rg, dict) or set(rg) != {'introduced', 'fixed'}:
                return False
            for k in ('introduced', 'fixed'):
                v = rg[k]
                if v is not None and (not isinstance(v, str) or not valid(eco, v)):
                    return False
            if rg['introduced'] is not None and rg['fixed'] is not None and cmp(eco, rg['introduced'], rg['fixed']) >= 0:
                return False
        return True

    def handle(self, method, path, body, token):
        path, params = self.qs(path)
        role = self.role(token)
        if path == '/_test/reset':
            self.m = Model3(body)
            self.top = 0
            self.keys = {}
            self.w = body
            return 204, None
        if path == '/_test/export':
            return 200, {'m': 'fake'}
        if path == '/_test/import':
            return 204, None
        if role is None:
            return self.err(401, 'unauthorized')
        m = self.m
        if method == 'POST':
            if not isinstance(body, dict):
                return self.err(422, 'validation_failed')
            day = body.get('day')
            if path == '/releases':
                if role != 'feed':
                    return self.err(403, 'forbidden')
                eco = body.get('ecosystem', 'plain')
                if eco not in lib3.ECOS or not isinstance(body.get('package'), str) or not PKG.match(body['package']) or not valid(eco, body.get('version')):
                    return self.err(422, 'validation_failed')
                allowed = {'package', 'version', 'day', 'ecosystem', 'requires'}
                if set(body) - allowed:
                    return self.err(422, 'validation_failed', "unknown field")
                if 'requires' in body and not self.validate_requires(eco, body['package'], body):
                    return self.err(422, 'validation_failed')
                if canon(eco, body['version']) in m.rel.get((eco, body['package']), {}):
                    return self.err(409, 'already_released')
                m.release(eco, body['package'], body['version'], day, body.get('requires', []))
                self.top = max(self.top, day)
                return 201, {'release': {'ecosystem': eco, 'package': body['package'], 'version': body['version'], 'day': day, 'requires': body.get('requires', [])}}
            if path == '/advisories':
                eco = body.get('ecosystem', 'plain')
                m.advisory(body['advisory_id'], eco, body['package'], body['ranges'], body['severity'], body['likelihood'], day)
                self.top = max(self.top, day)
                return 201, {'advisory': {}}
            if re.match(r'/advisories/[^/]+/exploited', path):
                m.exploit(path.split('/')[2], day)
                self.top = max(self.top, day)
                return 200, {}
            if path == '/yanks':
                eco = body.get('ecosystem', 'plain')
                text = m.rel[(eco, body['package'])][canon(eco, body['version'])]
                m.yank(eco, body['package'], body['version'], day)
                self.top = max(self.top, day)
                return 200, {'yank': {'ecosystem': eco, 'package': body['package'], 'version': text, 'day': day}}
            if path == '/freezes':
                m.freeze(body['deployment_id'], body['from'], body['until'], day)
                self.top = max(self.top, day)
                return 201, {}
            mt = re.match(r'/deployments/([^/]+)/scans', path)
            if mt:
                ents = []
                for p in body['packages']:
                    eco = p.get('ecosystem', 'plain')
                    if canon(eco, p['version']) not in m.rel.get((eco, p['package']), {}):
                        return self.err(409, 'unknown_release')
                    ents.append((eco, p['package'], p['version']))
                m.scan(mt.group(1), ents, day)
                self.top = max(self.top, day)
                return 200, {}
            mt = re.match(r'/deployments/([^/]+)/changes', path)
            if mt:
                m.change(mt.group(1), day, body.get('criticality'), body.get('windows'))
                self.top = max(self.top, day)
                return 200, {}
            if path == '/plans':
                ups = m.plan_policy(day, body['slots'])
                m.day = day
                self.top = max(self.top, day)
                return 201, {'plan': {'day': day, 'slots': body['slots'], 'upgrades': ups}}
            return self.err(404, 'not_found')
        # GET
        mm = m
        team = {'t1': 't1', 't2': 't2'}.get(role)
        if path == '/exposures':
            a, e = self.as_of(params)
            for k, v in params:
                if k == 'limit' and not (INT.match(v) and 1 <= int(v) <= 500):
                    return self.err(422, 'validation_failed')
            dep = [v for k, v in params if k == 'deployment_id']
            if dep and dep[0] not in m.deps:
                return self.err(404, 'not_found')
            if e:
                return e
            if a is not None:
                mm = m.at(a)
            eco = [v for k, v in params if k == 'ecosystem']
            rows = mm.exposure_view(team=team, eco=eco[0] if eco else None)
            if dep:
                rows = [r for r in rows if r['deployment_id'] == dep[0]]
            after = [v for k, v in params if k == 'after']
            if after:
                rows = [r for r in rows if (r['deployment_id'] + '/' + r['advisory_id']).split('/') > after[0].split('/')]
            limit = int(([v for k, v in params if k == 'limit'] or ['100'])[0])
            return 200, {'exposures': rows[:limit], 'has_more': len(rows) > limit}
        if path == '/summary':
            a, e = self.as_of(params)
            if e:
                return e
            if a is not None:
                mm = m.at(a)
            else:
                mm.day = self.top
            return 200, mm.summary()
        mt = re.match(r'/deployments/([^/]+)$', path)
        if mt:
            dep = mt.group(1)
            if dep not in m.deps or (team and m.deps[dep]['team'] != team):
                return self.err(404, 'not_found')
            a, e = self.as_of(params)
            if e:
                return e
            if a is not None:
                mm = m.at(a)
            return 200, {'deployment': mm.dep_view(dep)}
        return self.err(404, 'not_found')


def main():
    import itertools
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--rows')
    a = ap.parse_args()
    fk = Fake()
    fk.n = itertools.count(1)

    class Svc:
        maxlat = 0

        def call(self, *x, **k):
            return fk.call(*x, **k)
    lib.svc = Svc()
    sys.argv = [sys.argv[0], '--base', 'http://x'] + (['--rows', a.rows] if a.rows else [])
    import probes3
    probes3.lib.svc = Svc()
    # main() builds lib.Svc from --base: patch it
    lib.Svc = lambda base: Svc()
    probes3.main()


main()

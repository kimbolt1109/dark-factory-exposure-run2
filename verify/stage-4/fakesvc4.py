"""In-process stand-in for a stage-4 service built from the verifier's own Model4: used only to debug the probes (plumbing, literal
expectations); it proves nothing about any real service.  python -I fakerun4.py probes4.py [--rows S4-4,...]"""
import itertools
import json
import os
import re
import sys
from urllib.parse import urlsplit, parse_qsl

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib4  # noqa: E402
import lib  # noqa: E402
from lib4 import Model4, inrange2, canon, cmp  # noqa: E402
from vers import valid  # noqa: E402

PKG = re.compile(r'\A[a-z0-9][a-z0-9-]{0,63}\Z')
IDG = re.compile(r'\A[A-Za-z0-9_.:-]{1,64}\Z')
INT = re.compile(r'\A(0|[1-9][0-9]*)\Z')


def isint(x):
    return isinstance(x, int) and not isinstance(x, bool)


class Fake4:
    def __init__(self):
        self.keys = {}
        self.m = None
        self.n = itertools.count(1)

    def err(self, st, code, msg='x'):
        return st, {'error': {'code': code, 'message': msg}}

    def role(self, token):
        if getattr(self, 'tokmap', None) is not None:
            return self.tokmap.get(token)
        return {lib.F: 'feed', lib.SC: 'scanner', lib.O: 'ops', lib.T1: 't1', lib.T2: 't2'}.get(token)

    def r(self, st, j):
        return lib.R(st, json.dumps(j) if j is not None else '', {}, 0.001)

    def call(self, method, path, body=None, token=None, key=lib.AUTO, headers=None, raw=None, timeout=30, limit=None, quiet=False):
        if key is lib.AUTO:
            key = None if method != 'POST' or path.startswith('/_test/') else 'k%d' % next(self.n)
        bad = False
        if raw is not None:
            try:
                body = json.loads(raw)
            except Exception:
                body, bad = None, True
        st, j = self.handle(method, path, body, token, key, bad)
        return self.r(st, j)

    # ---- helpers
    def top(self):
        return self.m.top()

    def advisory_rec(self, aid):
        st = self.m.derive(len(self.m.log))
        a = st['adv'][aid]
        rev = a['rev'][-1]
        first = a['rev'][0]
        return {'advisory_id': aid, 'ecosystem': a['eco'], 'package': a['pkg'], 'ranges': rev[2], 'severity': rev[3],
                'likelihood': self.lik[aid], 'published_day': first[0], 'exploited_day': a['exp'],
                'amended_day': a.get('amended'), 'withdrawn_day': a['gone'][0] if a['gone'] else None}

    def range_ok(self, eco, rg):
        if not isinstance(rg, dict) or set(rg) != {'introduced', 'fixed'}:
            return False
        for k in rg:
            if rg[k] is not None and (not isinstance(rg[k], str) or not valid(eco, rg[k])):
                return False
        if rg['introduced'] is not None and rg['fixed'] is not None and cmp(eco, rg['introduced'], rg['fixed']) >= 0:
            return False
        return True

    def ranges_ok(self, eco, rs):
        return isinstance(rs, list) and 1 <= len(rs) <= 10 and all(self.range_ok(eco, r) for r in rs)

    def known_adv(self, aid):
        return aid in self.advs

    def gone(self, aid):
        return self.advs[aid]['gone']

    def handle(self, method, path, body, token, key, badjson):
        u = urlsplit(path)
        path, params = u.path, parse_qsl(u.query, keep_blank_values=True)
        if path == '/_test/reset':
            self.m = Model4(body)
            self.w = body
            self.keys = {}
            self.lik = {}
            self.advs = {}
            self.relset = set()
            self.tokmap = {body['feed_token']: 'feed', body['scanner_token']: 'scanner', body['ops_token']: 'ops',
                           **{t['token']: t['team_id'] for t in body['teams']}}
            self.teams = {t['team_id'] for t in body['teams']}
            return 204, None
        if path in ('/_test/export', '/_test/import'):
            return 204, None
        role = self.role(token)
        if role is None:
            return self.err(401, 'unauthorized')
        m = self.m
        if method == 'POST':
            sig = json.dumps([path, body], sort_keys=True)

            def done(st, j):
                if key and st in (200, 201):
                    self.keys[key] = (st, j, sig)
                return st, j

            def replay():
                if key and key in self.keys:
                    st, j, s0 = self.keys[key]
                    return (st, j) if s0 == sig else self.err(409, 'idempotency_key_reuse')
                return None
            if badjson or not isinstance(body, dict):
                return self.err(422, 'validation_failed')
            day = body.get('day')
            dayok = isint(day) and day >= 0
            if path == '/releases':
                if role != 'feed':
                    return self.err(403, 'forbidden')
                eco = body.get('ecosystem', 'plain')
                if eco not in lib4.ECOS or set(body) - {'package', 'version', 'day', 'ecosystem', 'requires'} or not dayok \
                        or not isinstance(body.get('package'), str) or not PKG.match(body['package']) or not valid(eco, body.get('version')):
                    return self.err(422, 'validation_failed')
                rq = body.get('requires', [])
                if not isinstance(rq, list) or len(rq) > 10:
                    return self.err(422, 'validation_failed')
                rp = replay()
                if rp:
                    return rp
                if day < self.top():
                    return self.err(409, 'stale_time')
                if (eco, body['package'], canon(eco, body['version'])) in self.relset:
                    return self.err(409, 'already_released')
                self.relset.add((eco, body['package'], canon(eco, body['version'])))
                m.release(eco, body['package'], body['version'], day, rq)
                return done(201, {'release': {'ecosystem': eco, 'package': body['package'], 'version': body['version'], 'day': day, 'requires': rq}})
            if path == '/advisories':
                if role != 'feed':
                    return self.err(403, 'forbidden')
                eco = body.get('ecosystem', 'plain')
                if eco not in lib4.ECOS or not dayok or not self.ranges_ok(eco, body.get('ranges')) or not isint(body.get('severity')) \
                        or not 0 <= body['severity'] <= 100 or not isint(body.get('likelihood')) or not isinstance(body.get('advisory_id'), str) \
                        or not IDG.match(body['advisory_id']):
                    return self.err(422, 'validation_failed')
                rp = replay()
                if rp:
                    return rp
                if day < self.top():
                    return self.err(409, 'stale_time')
                if self.known_adv(body['advisory_id']):
                    return self.err(409, 'already_exists')
                m.advisory(body['advisory_id'], eco, body['package'], body['ranges'], body['severity'], body['likelihood'], day)
                self.advs[body['advisory_id']] = {'eco': eco, 'gone': False, 'pub': day}
                self.lik[body['advisory_id']] = body['likelihood']
                return done(201, {'advisory': self.advisory_rec(body['advisory_id'])})
            mt = re.match(r'/advisories/([^/]+)/(amendments|withdrawal|exploited)\Z', path)
            if mt:
                aid, what = mt.groups()
                if role != 'feed':
                    return self.err(403, 'forbidden')
                if not self.known_adv(aid):
                    return self.err(404, 'not_found')
                eco = self.advs[aid]['eco']
                allowed = {'amendments': {'day', 'ranges', 'severity'}, 'withdrawal': {'day'}, 'exploited': {'day', 'since'}}[what]
                if set(body) - allowed or not dayok:
                    return self.err(422, 'validation_failed')
                if what == 'amendments':
                    if 'ranges' not in body and 'severity' not in body:
                        return self.err(422, 'validation_failed')
                    if 'ranges' in body and not self.ranges_ok(eco, body['ranges']):
                        return self.err(422, 'validation_failed')
                    if 'severity' in body and (not isint(body['severity']) or not 0 <= body['severity'] <= 100):
                        return self.err(422, 'validation_failed')
                if what == 'exploited' and 'since' in body and (not isint(body['since']) or not 0 <= body['since'] <= day):
                    return self.err(422, 'validation_failed')
                rp = replay()
                if rp:
                    return rp
                if day < self.top():
                    return self.err(409, 'stale_time')
                if self.gone(aid):
                    return self.err(409, 'withdrawn')
                if what == 'amendments':
                    m.amend(aid, day, body.get('ranges'), body.get('severity'))
                elif what == 'withdrawal':
                    m.withdraw(aid, day)
                    self.advs[aid]['gone'] = True
                else:
                    pub = self.advs[aid]['pub']
                    if 'since' in body and body['since'] < pub:
                        return self.err(409, 'before_publication')
                    m.exploit(aid, day, body.get('since'))
                return done(200, {'advisory': self.advisory_rec(aid)})
            mt = re.match(r'/deployments/([^/]+)/scans\Z', path)
            if mt:
                dep = mt.group(1)
                if role != 'scanner':
                    return self.err(403, 'forbidden')
                if dep not in m.base:
                    return self.err(404, 'not_found')
                if not dayok or set(body) - {'day', 'packages'} or not isinstance(body.get('packages'), list):
                    return self.err(422, 'validation_failed')
                ents = []
                for p in body['packages']:
                    if not isinstance(p, dict):
                        return self.err(422, 'validation_failed')
                    eco = p.get('ecosystem', 'plain')
                    if eco not in lib4.ECOS or not valid(eco, p.get('version')):
                        return self.err(422, 'validation_failed')
                    ents.append((eco, p['package'], p['version']))
                rp = replay()
                if rp:
                    return rp
                if day < self.top() - 14:
                    return self.err(409, 'stale_time')
                for e, p, v in ents:
                    if (e, p, canon(e, v)) not in self.relset:
                        return self.err(409, 'unknown_release')
                m.scan(dep, ents, day)
                return done(200, {'deployment_id': dep})
            if path == '/acceptances':
                if role not in ('ops',) and role not in self.teams:
                    return self.err(403, 'forbidden')
                if set(body) != {'deployment_id', 'advisory_id', 'until', 'day'} or not dayok or not isint(body['until']) or body['until'] < day \
                        or not isinstance(body['deployment_id'], str) or not isinstance(body['advisory_id'], str) or not IDG.match(body['deployment_id']) \
                        or not IDG.match(body['advisory_id']):
                    return self.err(422, 'validation_failed')
                rp = replay()
                if rp:
                    return rp
                if day < self.top():
                    return self.err(409, 'stale_time')
                dep = body['deployment_id']
                if dep not in m.base or (role in self.teams and m.base[dep]['team'] != role):
                    return self.err(404, 'not_found')
                if (dep, body['advisory_id']) not in m.open_pairs(max(day, self.top())):
                    return self.err(409, 'not_exposed')
                m.accept(dep, body['advisory_id'], day, body['until'])
                return done(201, {'acceptance': {'deployment_id': dep, 'advisory_id': body['advisory_id'], 'from': day, 'until': body['until']}})
            if path == '/plans':
                if role != 'ops':
                    return self.err(403, 'forbidden')
                if not dayok or not isint(body.get('slots')) or body['slots'] < 0:
                    return self.err(422, 'validation_failed')
                if day < self.top():
                    return self.err(409, 'stale_time')
                snap = m.snapshot3(day)
                ups = snap.plan_policy(day, body['slots'])
                m.rec('plan', day)
                return done(201, {'plan': {'day': day, 'slots': body['slots'], 'upgrades': ups}})
            mt = re.match(r'/deployments/([^/]+)/changes\Z', path)
            if mt:
                if day < self.top():
                    return self.err(409, 'stale_time')
                m.change(mt.group(1), day, body.get('criticality'), body.get('windows'))
                return done(200, {})
            if path == '/tokens':
                if role != 'ops':
                    return self.err(403, 'forbidden')
                if 'role' in body:
                    old = [t for t, r in self.tokmap.items() if r == body['role']]
                else:
                    old = [t for t, r in self.tokmap.items() if r == body['team_id']]
                for t in old:
                    del self.tokmap[t]
                self.tokmap[body['token']] = body.get('role', body.get('team_id'))
                return done(200, {})
            if path == '/yanks':
                eco = body.get('ecosystem', 'plain')
                m.yank(eco, body['package'], body['version'], day)
                return done(200, {'yank': {}})
            if path == '/freezes':
                m.freeze(body['deployment_id'], body['from'], body['until'], day)
                return done(201, {})
            return self.err(404, 'not_found')
        # ---- GET
        team = role if role in self.teams else None
        pd = dict(params)
        vals = lambda k: [v for kk, v in params if kk == k]

        def grammar(k):
            v = vals(k)
            if not v:
                return None, None
            if len(v) > 1 or not INT.match(v[0]) or len(v[0]) > 12:
                return None, self.err(422, 'validation_failed')
            return int(v[0]), None
        if path == '/exposures':
            dep = vals('deployment_id')
            if dep and dep[0] not in m.base:
                return self.err(404, 'not_found')
            for k in vals('limit'):
                if not INT.match(k) or not 1 <= int(k) <= 500:
                    return self.err(422, 'validation_failed')
            eco = vals('ecosystem')
            if eco and eco[0] not in lib4.ECOS:
                return self.err(422, 'validation_failed')
            a, e = grammar('as_of')
            if e:
                return e
            if a is not None and a > self.top():
                return self.err(422, 'validation_failed')
            k, e = grammar('known')
            if e:
                return e
            if k is not None and (a is None or k < a or k > self.top()):
                return self.err(422, 'validation_failed')
            rows = m.rows(a, k, team=team, eco=eco[0] if eco else None)
            if dep:
                rows = [r for r in rows if r['deployment_id'] == dep[0]]
            after = vals('after')
            if after:
                rows = [r for r in rows if [r['deployment_id'], r['advisory_id']] > after[0].split('/')]
            lim = int((vals('limit') or ['100'])[0])
            return 200, {'exposures': rows[:lim], 'has_more': len(rows) > lim}
        if path == '/summary':
            a, e = grammar('as_of')
            if e:
                return e
            if a is not None and a > self.top():
                return self.err(422, 'validation_failed')
            k, e = grammar('known')
            if e:
                return e
            if k is not None and (a is None or k < a or k > self.top()):
                return self.err(422, 'validation_failed')
            return 200, m.summary(a, k)
        mt = re.match(r'/deployments/([^/]+)\Z', path)
        if mt:
            dep = mt.group(1)
            if dep not in m.base or (team and m.base[dep]['team'] != team):
                return self.err(404, 'not_found')
            a, e = grammar('as_of')
            if e or (a is not None and a > self.top()):
                return e or self.err(422, 'validation_failed')
            return 200, {'deployment': m.dep_view(dep, a)}
        mt = re.match(r'/advisories/([^/]+)\Z', path)
        if mt:
            if not self.known_adv(mt.group(1)):
                return self.err(404, 'not_found')
            return 200, {'advisory': self.advisory_rec(mt.group(1))}
        if path == '/advisories':
            ids = sorted(self.m.derive(len(m.log))['adv'])
            return 200, {'advisories': [self.advisory_rec(i) for i in ids], 'has_more': False}
        return self.err(404, 'not_found')

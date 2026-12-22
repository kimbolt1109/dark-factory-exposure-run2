"""Verifier library for stage 1: HTTP client, fixtures, and an independent model of the spec.

The model below is written from the specification text only (sections 1, 3, 8-11, 14).
All credentials here are short letter-only placeholders; they are scrubbed from any output.
"""
import http.client
import os
import itertools
import json
import random
import threading
import time
from urllib.parse import urlencode, urlparse

TOKENS = set()


def mk(name):
    TOKENS.add(name)
    return name


F = mk('feedtokaa')
SC = mk('scantokaa')
O = mk('opstokaaa')
T1 = mk('teamoneaa')
T2 = mk('teamtwoaa')
RUN = int(time.time()) % 100000


class Fail(Exception):
    pass


class Stop(Exception):
    pass


ERR = []
WARN = []
LAST_WORLD = None


def scrub(s):
    s = str(s)
    for t in sorted(TOKENS, key=len, reverse=True):
        s = s.replace(t, '<tok>')
    return s


def ok(cond, msg):
    if not cond:
        ERR.append(scrub(msg))
    return bool(cond)


def need(cond, msg):
    if not ok(cond, msg):
        raise Stop()


def warn(msg):
    WARN.append(scrub(msg))


STRIP_PLAIN = False


STRIP_S3 = os.environ.get('PROBE_STRIP_S3') == '1'   # stage-3 service answering stage-1/2 probes: ignore `via` and empty `requires`
STRIP_S4 = os.environ.get('PROBE_STRIP_S4') == '1'   # stage-4 service answering stage-1..3 probes: ignore accepted_until, amended_day, withdrawn_day


def strip_plain(o):
    if isinstance(o, dict):
        return {k: strip_plain(v) for k, v in o.items() if not (STRIP_PLAIN and k == 'ecosystem' and v == 'plain')
                and not (STRIP_S3 and (k == 'via' or (k == 'requires' and v == [])))
                and not (STRIP_S4 and k in ('accepted_until', 'amended_day', 'withdrawn_day'))}
    if isinstance(o, list):
        return [strip_plain(x) for x in o]
    return o


class R:
    def __init__(self, status, text, headers, t):
        self.s = status
        self.text = text
        self.h = headers
        self.t = t
        try:
            self.j = json.loads(text) if text else None
        except Exception:
            self.j = None
        if (STRIP_PLAIN or STRIP_S3 or STRIP_S4) and self.j is not None:
            self.j = strip_plain(self.j)

    def code(self):
        j = self.j
        if isinstance(j, dict) and isinstance(j.get('error'), dict):
            return j['error'].get('code')
        return None

    def __repr__(self):
        return scrub('%s %s' % (self.s, self.text[:260]))


AUTO = object()
svc = None


class Svc:
    def __init__(self, base):
        u = urlparse(base)
        self.host = u.hostname
        self.port = u.port
        self.n = itertools.count(1)
        self.maxlat = 0.0
        self.lock = threading.Lock()

    def call(self, method, path, body=None, token=None, key=AUTO, headers=None,
             raw=None, timeout=30, limit=None, quiet=False):
        h = {}
        data = None
        if raw is not None:
            data = raw if isinstance(raw, bytes) else raw.encode()
            h['Content-Type'] = 'application/json'
        elif body is not None:
            data = json.dumps(body).encode()
            h['Content-Type'] = 'application/json'
        if token is not None:
            h['Authorization'] = 'Bearer ' + token
        if key is AUTO:
            if method == 'POST' and not path.startswith('/_test/'):
                key = 'k%d-%d' % (RUN, next(self.n))
            else:
                key = None
        if key is not None:
            h['Idempotency-Key'] = key
        if headers:
            for k, v in headers.items():
                if v is None:
                    h.pop(k, None)
                else:
                    h[k] = v
        if limit is None:
            limit = 5.0 if path in ('/_test/reset', '/_test/import') else 0.5
        t0 = time.perf_counter()
        try:
            conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
            conn.request(method, path, body=data, headers=h)
            resp = conn.getresponse()
            text = resp.read().decode('utf-8', 'replace')
            hd = {k.lower(): v for k, v in resp.getheaders()}
            st = resp.status
            conn.close()
        except Exception as e:  # connection error / timeout
            el = time.perf_counter() - t0
            if not quiet:
                ERR.append('request failed %s %s: %s after %.2fs' % (method, scrub(path[:80]), type(e).__name__, el))
            return R(0, '', {}, el)
        el = time.perf_counter() - t0
        with self.lock:
            if el > self.maxlat:
                self.maxlat = el
        if not quiet and el > limit:
            ERR.append('slow answer %.3fs (> %.1fs bar) for %s %s' % (el, limit, method, scrub(path[:80])))
        return R(st, text, hd, el)


def call(*a, **k):
    return svc.call(*a, **k)


# ---------- fixtures ----------

def world(**over):
    w = {
        'teams': [{'team_id': 't1', 'token': T1}, {'team_id': 't2', 'token': T2}],
        'deployments': [
            {'deployment_id': 'd1', 'team_id': 't1', 'criticality': 3, 'windows': [0, 3]},
            {'deployment_id': 'd2', 'team_id': 't1', 'criticality': 2, 'windows': [1, 4]},
            {'deployment_id': 'd3', 'team_id': 't2', 'criticality': 5, 'windows': [0, 1, 2, 3, 4, 5, 6]},
            {'deployment_id': 'd4', 'team_id': 't2', 'criticality': 1, 'windows': [6]},
        ],
        'feed_token': F, 'scanner_token': SC, 'ops_token': O,
    }
    w.update(over)
    return w


def reset(w=None):
    r = call('POST', '/_test/reset', w if w is not None else world())
    need(r.s == 204, 'reset expected 204 got %r' % r)
    return r


def rel(pkg, ver, day, tok=F, **k):
    return call('POST', '/releases', {'package': pkg, 'version': ver, 'day': day}, token=tok, **k)


def adv(aid, pkg, ranges, sev=50, lik=100, day=0, tok=F, **k):
    return call('POST', '/advisories', {'advisory_id': aid, 'package': pkg, 'ranges': ranges,
                                        'severity': sev, 'likelihood': lik, 'day': day}, token=tok, **k)


def expl(aid, day, tok=F, **k):
    return call('POST', '/advisories/%s/exploited' % aid, {'day': day}, token=tok, **k)


def pk(pairs):
    return [{'package': p, 'version': v} for p, v in pairs]


def scan(dep, pairs, day, tok=SC, **k):
    return call('POST', '/deployments/%s/scans' % dep, {'day': day, 'packages': pk(pairs)}, token=tok, **k)


def chg(dep, day, tok=O, **fields):
    b = {'day': day}
    b.update(fields)
    return call('POST', '/deployments/%s/changes' % dep, b, token=tok)


def plan(day, slots, tok=O, **k):
    return call('POST', '/plans', {'day': day, 'slots': slots}, token=tok, **k)


def toks(body, tok=O, **k):
    return call('POST', '/tokens', body, token=tok, **k)


def exps(tok=O, **q):
    p = '/exposures'
    if q:
        p += '?' + urlencode(q)
    return call('GET', p, token=tok)


def depget(dep, tok=O):
    return call('GET', '/deployments/%s' % dep, token=tok)


def advget(aid, tok=O):
    return call('GET', '/advisories/%s' % aid, token=tok)


def summary(tok=O):
    return call('GET', '/summary', token=tok)


def all_exposures(tok=O, limit=500, dep=None):
    out = []
    after = None
    for _ in range(100000):
        q = {'limit': limit}
        if dep:
            q['deployment_id'] = dep
        if after:
            q['after'] = after
        r = exps(tok, **q)
        if r.s != 200 or not isinstance(r.j, dict):
            ERR.append('exposures page failed %r' % r)
            return out
        page = r.j.get('exposures', [])
        out.extend(page)
        if not r.j.get('has_more'):
            return out
        if not page:
            ERR.append('has_more true with empty page')
            return out
        after = '%s/%s' % (page[-1]['deployment_id'], page[-1]['advisory_id'])
    return out


# ---------- independent model of the specification ----------

def vt(v):
    return tuple(int(x) for x in v.split('.'))


def inrange(v, ranges):
    x = vt(v)
    for r in ranges:
        lo, hi = r['introduced'], r['fixed']
        if (lo is None or x >= vt(lo)) and (hi is None or x < vt(hi)):
            return True
    return False


def fixoff(sev):
    if sev >= 90:
        return 7
    if sev >= 70:
        return 30
    if sev >= 40:
        return 90
    return 180


class Model:
    def __init__(self, w):
        self.deps = {}
        for d in w['deployments']:
            self.deps[d['deployment_id']] = {'team': d['team_id'], 'crit': d['criticality'],
                                             'windows': list(d['windows']), 'pkgs': {}, 'last': None}
        self.teams = [t['team_id'] for t in w['teams']]
        self.day = 0
        self.rel = {}
        self.adv = {}
        self.exp = {}
        self.plans = {}

    # events
    def release(self, pkg, ver, day):
        self.rel.setdefault(pkg, set()).add(ver)
        self.day = day

    def advisory(self, aid, pkg, ranges, sev, lik, day):
        self.adv[aid] = {'id': aid, 'package': pkg, 'ranges': ranges, 'sev': sev, 'lik': lik,
                         'pub': day, 'exp': None}
        for dep, d in self.deps.items():
            v = d['pkgs'].get(pkg)
            if v is not None and inrange(v, ranges):
                self.exp[(dep, aid)] = {'opened': day, 'version': v, 'fix_by': day + fixoff(sev)}
        self.day = day

    def exploit(self, aid, day):
        self.adv[aid]['exp'] = day
        self.day = day

    def scan(self, dep, pairs, day):
        d = self.deps[dep]
        d['pkgs'] = dict(pairs)
        d['last'] = day
        for aid, a in self.adv.items():
            v = d['pkgs'].get(a['package'])
            key = (dep, aid)
            if v is not None and inrange(v, a['ranges']):
                if key in self.exp:
                    self.exp[key]['version'] = v
                else:
                    self.exp[key] = {'opened': day, 'version': v, 'fix_by': day + fixoff(a['sev'])}
            else:
                self.exp.pop(key, None)
        self.day = day

    def change(self, dep, day, crit=None, windows=None):
        d = self.deps[dep]
        if crit is not None:
            d['crit'] = crit
        if windows is not None:
            d['windows'] = list(windows)
        self.day = day

    # views
    def weight(self, key, day):
        dep, aid = key
        e = self.exp[key]
        a = self.adv[aid]
        w = self.deps[dep]['crit'] * a['sev']
        if a['exp'] is not None and a['exp'] <= day:
            w *= 10
        if day > e['fix_by']:
            w *= 5
        return w

    def exposure_view(self, team=None):
        out = []
        for (dep, aid) in sorted(self.exp):
            if team is not None and self.deps[dep]['team'] != team:
                continue
            e = self.exp[(dep, aid)]
            a = self.adv[aid]
            out.append({'deployment_id': dep, 'advisory_id': aid, 'package': a['package'],
                        'version': e['version'], 'opened_day': e['opened'], 'fix_by': e['fix_by'],
                        'exploited': a['exp'] is not None, 'overdue': self.day > e['fix_by']})
        return out

    def summary(self):
        ex = self.exposure_view()
        risk = sum(self.weight((e['deployment_id'], e['advisory_id']), self.day) for e in ex)
        return {'day': self.day, 'open_exposures': len(ex),
                'overdue': sum(1 for e in ex if e['overdue']),
                'exploited_open': sum(1 for e in ex if e['exploited']), 'risk': risk}

    def dep_view(self, dep):
        d = self.deps[dep]
        return {'deployment_id': dep, 'team_id': d['team'], 'criticality': d['crit'],
                'windows': d['windows'],
                'packages': [{'package': p, 'version': d['pkgs'][p]} for p in sorted(d['pkgs'])],
                'last_scan_day': d['last']}

    # planning
    def closing_version(self, pkg, cur, a):
        best = None
        for v in self.rel.get(pkg, ()):
            if vt(v) > vt(cur) and not inrange(v, a['ranges']):
                if best is None or vt(v) < vt(best):
                    best = v
        return best

    def plan(self, day, slots):
        cands = []
        for key in self.exp:
            dep, aid = key
            d = self.deps[dep]
            if day % 7 not in d['windows']:
                continue
            a = self.adv[aid]
            cur = d['pkgs'][a['package']]
            v = self.closing_version(a['package'], cur, a)
            if v is None:
                continue
            cands.append((-self.weight(key, day), dep, aid, v))
        cands.sort()
        out = []
        seen = set()
        for w, dep, aid, v in cands:
            if len(out) >= slots:
                break
            pkg = self.adv[aid]['package']
            if (dep, pkg) in seen:
                continue
            seen.add((dep, pkg))
            out.append({'deployment_id': dep, 'package': pkg, 'version': v})
        self.day = day
        return out

    def check_plan(self, day, slots, ups):
        """Rules 3 and 4 as invariants. Returns a list of problems."""
        bad = []
        if len(ups) > slots:
            bad.append('more than slots upgrades (%d > %d)' % (len(ups), slots))
        seen = set()
        for u in ups:
            dep, pkg, ver = u.get('deployment_id'), u.get('package'), u.get('version')
            if (dep, pkg) in seen:
                bad.append('two upgrades for %s/%s' % (dep, pkg))
            seen.add((dep, pkg))
            d = self.deps.get(dep)
            if d is None:
                bad.append('unknown deployment %s' % dep)
                continue
            if day % 7 not in d['windows']:
                bad.append('%s not in window on day %d' % (dep, day))
            cur = d['pkgs'].get(pkg)
            if cur is None:
                bad.append('%s does not run %s' % (dep, pkg))
                continue
            if ver not in self.rel.get(pkg, ()):
                bad.append('%s %s not released' % (pkg, ver))
            elif not vt(ver) > vt(cur):
                bad.append('%s %s not newer than %s' % (pkg, ver, cur))
        if len(ups) < slots:
            for (dep, aid) in self.exp:
                d = self.deps[dep]
                if day % 7 not in d['windows']:
                    continue
                a = self.adv[aid]
                if (dep, a['package']) in seen:
                    continue
                if self.closing_version(a['package'], d['pkgs'][a['package']], a) is not None:
                    bad.append('fewer than slots (%d<%d) but %s/%s could close %s' % (len(ups), slots, dep, a['package'], aid))
                    break
        return bad


# ---------- random scenarios (deterministic per seed) ----------

POOL = ['1.0.0', '1.1.0', '1.2.0', '1.9.0', '1.10.0', '1.10.1', '2.0.0', '2.1.5', '10.0.0', '0.9.9']
PKGS = ['aa', 'ab', 'b-c', 'z9']
SEVS = [0, 39, 40, 69, 70, 89, 90, 100]


def rand_ranges(rng):
    out = []
    for _ in range(rng.randint(1, 3)):
        a, b = sorted(rng.sample(POOL, 2), key=vt)
        lo = None if rng.random() < 0.2 else a
        hi = None if rng.random() < 0.2 else b
        out.append({'introduced': lo, 'fixed': hi})
    return out


def rand_world(rng):
    deps = []
    for i in range(rng.randint(3, 7)):
        ws = sorted(rng.sample(range(7), rng.randint(1, 7)))
        if rng.random() < 0.3:
            rng.shuffle(ws)
        deps.append({'deployment_id': 'dep%d' % i if i % 2 else 'Dep-%d' % i,
                     'team_id': 't1' if i % 2 else 't2',
                     'criticality': rng.randint(1, 5), 'windows': ws})
    return world(deployments=deps)


def compare_state(m, w, rng=None, tag=''):
    """Compare service state (via API) with model m; returns problems list."""
    bad = []
    rng = rng or random.Random(1)
    lim = rng.choice([1, 2, 3, 500])
    got = all_exposures(O, limit=lim)
    exp = m.exposure_view()
    if got != exp:
        bad.append('%s exposures differ (ops, limit %d): got %s expected %s' % (tag, lim, json.dumps(got)[:300], json.dumps(exp)[:300]))
    for team, tk in (('t1', T1), ('t2', T2)):
        g = all_exposures(tk, limit=rng.choice([2, 500]))
        if g != m.exposure_view(team):
            bad.append('%s exposures differ for team %s' % (tag, team))
    r = summary()
    if r.j != m.summary():
        bad.append('%s summary got %r expected %s' % (tag, r, json.dumps(m.summary())))
    for d in w['deployments']:
        r = depget(d['deployment_id'])
        if r.j != {'deployment': m.dep_view(d['deployment_id'])}:
            bad.append('%s deployment %s got %r expected %s' % (tag, d['deployment_id'], r, json.dumps(m.dep_view(d['deployment_id']))))
    return bad


def run_random(seed, checks=('state', 'inv', 'exact'), steps=26, collect_loss=False):
    """Play a deterministic random world on the service and on the model.
    Returns (problems, loss_service, loss_reference, plans)."""
    global LAST_WORLD
    rng = random.Random(seed)
    w = rand_world(rng)
    LAST_WORLD = w
    reset(w)
    m = Model(w)
    problems = []
    day = 0
    plans_out = []
    loss = 0
    nadv = 0
    for pkg in PKGS:
        for v in rng.sample(POOL, rng.randint(4, 8)):
            r = rel(pkg, v, 0)
            if r.s != 201:
                problems.append('seed %d release %s %s -> %r' % (seed, pkg, v, r))
            else:
                m.release(pkg, v, 0)
    depids = [d['deployment_id'] for d in w['deployments']]
    for step in range(steps):
        day += rng.choice([0, 1, 1, 2, 3, 5, 8, 20])
        act = rng.choice(['adv', 'adv', 'scan', 'scan', 'scan', 'exp', 'chg', 'rel', 'plan', 'plan', 'plan'])
        tag = 'seed %d step %d %s day %d' % (seed, step, act, day)
        if act == 'adv':
            nadv += 1
            aid = rng.choice(['A', 'a', 'B-', 'X.']) + str(nadv)
            pkg = rng.choice(PKGS)
            rg = rand_ranges(rng)
            sev = rng.choice(SEVS) if rng.random() < 0.7 else rng.randint(0, 100)
            r = adv(aid, pkg, rg, sev=sev, lik=rng.randint(0, 1000), day=day)
            if r.s != 201:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.advisory(aid, pkg, rg, sev, 0, day)
        elif act == 'scan':
            dep = rng.choice(depids)
            pairs = []
            for p in PKGS:
                if rng.random() < 0.6 and m.rel.get(p):
                    pairs.append((p, rng.choice(sorted(m.rel[p], key=vt))))
            r = scan(dep, pairs, day)
            if r.s != 200:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.scan(dep, pairs, day)
        elif act == 'exp':
            open_ = [a for a, v in m.adv.items() if v['exp'] is None]
            if not open_:
                continue
            aid = rng.choice(sorted(open_))
            r = expl(aid, day)
            if r.s != 200:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.exploit(aid, day)
        elif act == 'chg':
            dep = rng.choice(depids)
            fields = {}
            if rng.random() < 0.7:
                fields['criticality'] = rng.randint(1, 5)
            if rng.random() < 0.6 or not fields:
                fields['windows'] = rng.sample(range(7), rng.randint(1, 7))
            r = chg(dep, day, **fields)
            if r.s != 200:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.change(dep, day, fields.get('criticality'), fields.get('windows'))
        elif act == 'rel':
            pkg = rng.choice(PKGS)
            cand = [v for v in POOL if v not in m.rel.get(pkg, ())]
            if not cand:
                continue
            v = rng.choice(cand)
            r = rel(pkg, v, day)
            if r.s != 201:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.release(pkg, v, day)
        else:
            if day in m.plans:
                continue
            slots = rng.choice([0, 1, 2, 3, 5, 8, 1000])
            r = plan(day, slots)
            ref = m.plan(day, slots)
            m.plans[day] = ref
            if r.s != 201 or not isinstance(r.j, dict) or 'plan' not in r.j:
                problems.append('%s plan -> %r' % (tag, r))
                continue
            p = r.j['plan']
            ups = p.get('upgrades', [])
            plans_out.append((day, slots, ups))
            if p.get('day') != day or p.get('slots') != slots:
                problems.append('%s plan echo wrong %r' % (tag, r))
            if 'inv' in checks:
                for b in m.check_plan(day, slots, ups):
                    problems.append('%s: %s' % (tag, b))
            if 'exact' in checks and ups != ref:
                problems.append('%s: plan differs from reference policy: got %s expected %s' % (tag, json.dumps(ups), json.dumps(ref)))
            # teams carry out the plan
            apply = ups if 'exact' not in checks else ref
            if not isinstance(apply, list):
                apply = []
            by = {}
            for u in apply:
                by.setdefault(u['deployment_id'], {})[u['package']] = u['version']
            for dep in sorted(by):
                pairs = dict(m.deps[dep]['pkgs'])
                pairs.update(by[dep])
                pr = sorted(pairs.items())
                r2 = scan(dep, pr, day)
                if r2.s != 200:
                    problems.append('%s apply scan -> %r' % (tag, r2))
                else:
                    m.scan(dep, pr, day)
            if collect_loss:
                loss += m.summary()['risk']
        if 'state' in checks and len(problems) < 3:
            problems.extend(compare_state(m, w, rng, tag))
        if len(problems) >= 6:
            break
    return problems, loss, m, plans_out


def mk_ranges_split(lo_minor, hi_minor, k):
    """Split minor interval [lo,hi) into <=k adjacent ranges 1.a.0..1.b.0."""
    n = hi_minor - lo_minor
    k = max(1, min(k, n))
    cuts = [lo_minor + (n * i) // k for i in range(k + 1)]
    return [{'introduced': '1.%d.0' % cuts[i], 'fixed': '1.%d.0' % cuts[i + 1]} for i in range(k)]

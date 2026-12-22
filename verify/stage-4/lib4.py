"""Stage-4 helpers: wrappers for the new endpoints and an independent model by moments (day, acceptance order).

Written from the stage-4 specification text and the ledger (ledger/stage-4.md) before any stage-4 code was read; the supplied
world_4 is only used as a second opinion (play4.py), never copied.  Credentials are short letter-only placeholders.

Model4 keeps the log of accepted requests in acceptance order and derives everything from it:
  * moments are the accepted scans, publications, amendments and withdrawals, ordered by (day, acceptance index);
  * an exposure of (deployment, advisory) holds at a moment when the deployment runs (last scan up to the moment) a version
    inside the ranges the advisory has then (last amendment up to the moment, none before publication or after withdrawal);
  * a record opens at the first moment it holds and closes at the first moment it stops; opened_day = day of that moment;
  * the day read D shows the records opened_day <= D and not closed by D (closed day > D), with the running version at the end
    of D, fix_by = opened_day + days(severity at the end of D), accepted_until = highest until of the acceptances with
    from <= D <= until, overdue = D > fix_by and not accepted, weight 0 when accepted;
  * `known` K cuts the log: the prefix before the first accepted request whose day is greater than K.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'stage-3'))
sys.path.insert(0, os.path.join(HERE, '..', 'stage-2'))
sys.path.insert(0, os.path.join(HERE, '..', 'stage-1'))
sys.path.insert(0, HERE)
import lib  # noqa: E402
import lib2  # noqa: E402
import lib3  # noqa: E402
from lib3 import (F, SC, O, T1, T2, ERR, call, reset, world, ok, need, warn, scrub, rel3, req, scan2, adv2, yank, freeze,
                  all_exposures3, exps3, summ3, dep3, Model3, is_err, want, q, inrange2)  # noqa: E402
from vers import ECOS, canon, cmp, sort_versions  # noqa: E402

RUN = lib.RUN
FIXOFF = lib.fixoff


# --------------------------------------------------------------------------- wrappers

def amend(aid, day, ranges=None, severity=None, tok=F, **k):
    b = {'day': day}
    if ranges is not None:
        b['ranges'] = ranges
    if severity is not None:
        b['severity'] = severity
    return call('POST', '/advisories/%s/amendments' % aid, b, token=tok, **k)


def withdraw(aid, day, tok=F, **k):
    return call('POST', '/advisories/%s/withdrawal' % aid, {'day': day}, token=tok, **k)


def flag(aid, day, since=None, tok=F, **k):
    b = {'day': day}
    if since is not None:
        b['since'] = since
    return call('POST', '/advisories/%s/exploited' % aid, b, token=tok, **k)


def accept(dep, aid, until, day, tok=O, **k):
    return call('POST', '/acceptances', {'deployment_id': dep, 'advisory_id': aid, 'until': until, 'day': day}, token=tok, **k)


def exps4(tok=O, **kw):
    return call('GET', q('/exposures', **kw), token=tok)


def summ4(tok=O, as_of=None, known=None):
    return call('GET', q('/summary', as_of=as_of, known=known), token=tok)


def dep4(dep, tok=O, as_of=None):
    return call('GET', q('/deployments/%s' % dep, as_of=as_of), token=tok)


def all_exposures4(tok=O, limit=500, dep=None, eco=None, as_of=None, known=None):
    out = []
    after = None
    for _ in range(100000):
        kw = {'limit': limit}
        if dep:
            kw['deployment_id'] = dep
        if eco is not None:
            kw['ecosystem'] = eco
        if as_of is not None:
            kw['as_of'] = as_of
        if known is not None:
            kw['known'] = known
        if after:
            kw['after'] = after
        r = exps4(tok, **kw)
        if r.s != 200 or not isinstance(r.j, dict):
            ERR.append('exposures page failed %r (as_of=%s known=%s)' % (r, as_of, known))
            return out
        page = r.j.get('exposures', [])
        out.extend(page)
        if not r.j.get('has_more'):
            return out
        if not page:
            ERR.append('has_more with empty page')
            return out
        after = '%s/%s' % (page[-1]['deployment_id'], page[-1]['advisory_id'])
    return out


# --------------------------------------------------------------------------- the model

class Model4:
    def __init__(self, w):
        self.w = w
        self.log = []                 # accepted requests in acceptance order
        self._cache = {}
        self.base = {}                # deployment -> initial {team, crit, windows}
        for d in w['deployments']:
            self.base[d['deployment_id']] = {'team': d['team_id'], 'crit': d['criticality'], 'windows': list(d['windows'])}

    # ---- the log
    def rec(self, kind, day, **a):
        self.log.append(dict(kind=kind, day=day, **a))
        self._cache.clear()

    def release(self, eco, pkg, ver, day, requires=()):
        self.rec('release', day, eco=eco, pkg=pkg, ver=ver, requires=[(r['package'], r['range']) for r in requires])

    def advisory(self, aid, eco, pkg, ranges, sev, lik, day):
        self.rec('advisory', day, aid=aid, eco=eco, pkg=pkg, ranges=ranges, sev=sev, lik=lik)

    def amend(self, aid, day, ranges=None, sev=None):
        self.rec('amend', day, aid=aid, ranges=ranges, sev=sev)

    def withdraw(self, aid, day):
        self.rec('withdraw', day, aid=aid)

    def exploit(self, aid, day, since=None):
        self.rec('exploit', day, aid=aid, since=since)

    def scan(self, dep, entries, day):
        self.rec('scan', day, dep=dep, entries=tuple(entries))

    def change(self, dep, day, crit=None, windows=None):
        self.rec('change', day, dep=dep, crit=crit, windows=windows)

    def yank(self, eco, pkg, ver, day):
        self.rec('yank', day, eco=eco, pkg=pkg, ver=ver)

    def freeze(self, dep, frm, until, day):
        self.rec('freeze', day, dep=dep, frm=frm, until=until)

    def accept(self, dep, aid, frm, until):
        self.rec('accept', frm, dep=dep, aid=aid, frm=frm, until=until)

    # ---- cuts
    def top(self, n=None):
        n = len(self.log) if n is None else n
        return max([r['day'] for r in self.log[:n]] + [0])

    def cut(self, known):
        """The number of requests in the prefix before the first accepted request with day > known."""
        for i, r in enumerate(self.log):
            if r['day'] > known:
                return i
        return len(self.log)

    # ---- derivation
    def derive(self, n):
        key = ('d', n)
        if key in self._cache:
            return self._cache[key]
        log = self.log[:n]
        adv = {}          # aid -> dict(eco, pkg, rev=[(day, idx, ranges, sev)], gone=(day, idx) or None, exp=exploited day)
        scans = {}        # dep -> [(day, idx, {(eco, pkg): text})]
        records = {}      # (dep, aid) -> [[opened, closed]]
        accs = {}         # (dep, aid) -> [(from, until)]
        reqs = {}         # (eco, pkg, canon) -> list of (pkg, range)   first release wins
        rel = {}
        changes = {}
        events = []
        for i, r in enumerate(log):
            k = r['kind']
            if k in ('scan', 'advisory', 'amend', 'withdraw'):
                events.append((r['day'], i, r))
            if k == 'release':
                c = (r['eco'], r['pkg'], canon(r['eco'], r['ver']))
                if c not in reqs:
                    reqs[c] = r['requires']
                rel.setdefault((r['eco'], r['pkg']), {}).setdefault(canon(r['eco'], r['ver']), r['ver'])
            elif k == 'accept':
                accs.setdefault((r['dep'], r['aid']), []).append((r['frm'], r['until']))
            elif k == 'change':
                changes.setdefault(r['dep'], []).append((r['day'], i, r['crit'], r['windows']))
            elif k == 'exploit':
                a = adv.setdefault(r['aid'], {'rev': [], 'gone': None, 'exp': None})
                a['exp'] = r['since'] if r['since'] is not None else r['day']
        # exploit may precede nothing: the advisory is always published first in an accepted log
        events.sort(key=lambda e: (e[0], e[1]))
        running = {}
        openrec = {}
        deps = sorted(self.base)
        by_pkg = {}
        state = {}
        for day, i, r in events:
            k = r['kind']
            if k == 'scan':
                running[r['dep']] = {(e, p): v for e, p, v in r['entries']}
                scans.setdefault(r['dep'], []).append((day, i, running[r['dep']]))
                check = [(r['dep'], aid) for aid in state]
            else:
                aid = r['aid']
                if k == 'advisory':
                    a = adv.setdefault(aid, {'rev': [], 'gone': None, 'exp': None})
                    a['eco'], a['pkg'] = r['eco'], r['pkg']
                    a['rev'].append((day, i, r['ranges'], r['sev']))
                    state[aid] = a
                elif k == 'amend':
                    a = adv[aid]
                    prev = a['rev'][-1]
                    a['rev'].append((day, i, r['ranges'] if r['ranges'] is not None else prev[2],
                                     r['sev'] if r['sev'] is not None else prev[3]))
                    a.setdefault('amended', day)
                    a['amended'] = day
                else:
                    adv[aid]['gone'] = (day, i)
                check = [(d, aid) for d in deps]
            for dep, aid in check:
                a = state[aid]
                cur = None
                if a['gone'] is None or a['gone'] > (day, i):
                    cur = [v for v in a['rev'] if v[:2] <= (day, i)]
                    cur = cur[-1] if cur else None
                if a['gone'] is not None and a['gone'] <= (day, i):
                    cur = None
                run = running.get(dep, {}).get((a['eco'], a['pkg']))
                holds = cur is not None and run is not None and inrange2(a['eco'], run, cur[2])
                kk = (dep, aid)
                rs = records.setdefault(kk, [])
                if holds and (not rs or rs[-1][1] is not None):
                    rs.append([day, None])
                elif not holds and rs and rs[-1][1] is None:
                    rs[-1][1] = day
        out = {'adv': adv, 'scans': scans, 'records': records, 'accs': accs, 'reqs': reqs, 'rel': rel, 'changes': changes,
               'n': n}
        self._cache[key] = out
        return out

    # ---- reading
    def sev_on(self, a, D):
        v = [x for x in a['rev'] if x[0] <= D]
        return v[-1][3]

    def run_at(self, st, dep, D):
        got = [s for s in st['scans'].get(dep, []) if s[0] <= D]
        return got[-1][2] if got else {}

    def via_map(self, st, running):
        edges = {}
        for (e, p), v in running.items():
            need_ = st['reqs'].get((e, p, canon(e, v)), [])
            edges[(e, p)] = [(e, d) for d, _ in need_ if (e, d) in running]
        required = {d for found in edges.values() for d in found}
        via = {k: set() for k in running}
        for top in sorted(set(running) - required):
            seen, stack = set(), [top]
            while stack:
                k = stack.pop()
                if k not in seen:
                    seen.add(k)
                    via[k].add(top[1])
                    stack.extend(edges[k])
        return {k: sorted(v) for k, v in via.items()}

    def crit_on(self, st, dep, D):
        c = self.base[dep]['crit']
        for day, i, crit, win in st['changes'].get(dep, []):
            if day <= D and crit is not None:
                c = crit
        return c

    def windows_on(self, st, dep, D):
        w = self.base[dep]['windows']
        for day, i, crit, win in st['changes'].get(dep, []):
            if day <= D and win is not None:
                w = list(win)
        return w

    def accepted_until(self, st, dep, aid, D):
        return max([u for f, u in st['accs'].get((dep, aid), []) if f <= D <= u], default=None)

    def rows(self, as_of=None, known=None, team=None, eco=None):
        n = len(self.log) if known is None else self.cut(known)
        st = self.derive(n)
        D = self.top(n) if as_of is None else as_of
        out = []
        via_cache = {}
        for (dep, aid), rs in sorted(st['records'].items()):
            if team is not None and self.base[dep]['team'] != team:
                continue
            a = st['adv'][aid]
            if eco is not None and a['eco'] != eco:
                continue
            for opened, closed in rs:
                if opened <= D and (closed is None or closed > D):
                    run = self.run_at(st, dep, D)
                    if dep not in via_cache:
                        via_cache[dep] = self.via_map(st, run)
                    sev = self.sev_on(a, D)
                    fb = opened + FIXOFF(sev)
                    until = self.accepted_until(st, dep, aid, D)
                    out.append({'deployment_id': dep, 'advisory_id': aid, 'ecosystem': a['eco'], 'package': a['pkg'],
                                'version': run[(a['eco'], a['pkg'])], 'opened_day': opened, 'fix_by': fb,
                                'exploited': a['exp'] is not None and a['exp'] <= D,
                                'overdue': D > fb and until is None, 'via': via_cache[dep][(a['eco'], a['pkg'])],
                                'accepted_until': until})
        return sorted(out, key=lambda r: (r['deployment_id'], r['advisory_id']))

    def weight(self, st, row, D):
        if row['accepted_until'] is not None:
            return 0
        a = st['adv'][row['advisory_id']]
        w = self.crit_on(st, row['deployment_id'], D) * self.sev_on(a, D)
        if a['exp'] is not None and a['exp'] <= D:
            w *= 10
        if D > row['fix_by']:
            w *= 5
        return w

    def summary(self, as_of=None, known=None):
        n = len(self.log) if known is None else self.cut(known)
        st = self.derive(n)
        D = self.top(n) if as_of is None else as_of
        rows = self.rows(as_of, known)
        return {'day': D, 'open_exposures': len(rows), 'overdue': sum(1 for r in rows if r['overdue']),
                'exploited_open': sum(1 for r in rows if r['exploited']), 'risk': sum(self.weight(st, r, D) for r in rows)}

    def dep_view(self, dep, as_of=None):
        st = self.derive(len(self.log))
        D = self.top() if as_of is None else as_of
        scans = [s for s in st['scans'].get(dep, []) if (as_of is None or s[0] <= D)]
        cur = scans[-1][2] if scans else {}
        pk = [{'ecosystem': e, 'package': p, 'version': cur[(e, p)]} for (e, p) in sorted(cur)]
        return {'deployment_id': dep, 'team_id': self.base[dep]['team'], 'criticality': self.crit_on(st, dep, D),
                'windows': self.windows_on(st, dep, D), 'packages': pk,
                'last_scan_day': max([s[0] for s in scans], default=None)}

    def advisory_view_fields(self, aid):
        st = self.derive(len(self.log))
        a = st['adv'][aid]
        rev = a['rev'][-1]
        return {'ranges': rev[2], 'severity': rev[3], 'amended_day': a.get('amended'), 'withdrawn_day': a['gone'][0] if a['gone'] else None,
                'exploited_day': a['exp']}

    # ---- a Model3 for the plan checks: the state now, exposures not accepted on the plan's day
    def snapshot3(self, day):
        st = self.derive(len(self.log))
        D = max(day, self.top())
        m = Model3(self.w)
        for (e, p), cs in st['rel'].items():
            m.rel[(e, p)] = dict(cs)
        for (e, p, c), rq in st['reqs'].items():
            m.reqs.setdefault((e, p), {})[c] = [(pp, r) for pp, r in rq]
        for r in self.log:
            if r['kind'] == 'yank':
                m.yanked.add((r['eco'], r['pkg'], canon(r['eco'], r['ver'])))
            elif r['kind'] == 'freeze':
                m.deps[r['dep']]['freezes'].append((r['frm'], r['until']))
        for dep in self.base:
            m.deps[dep]['pkgs'] = dict(self.run_at(st, dep, 10 ** 9))
            m.deps[dep]['crit'] = self.crit_on(st, dep, D)
            m.deps[dep]['windows'] = self.windows_on(st, dep, D)
            sc = st['scans'].get(dep, [])
            m.deps[dep]['last'] = max([s[0] for s in sc], default=None)
        for aid, a in st['adv'].items():
            if 'eco' not in a:
                continue
            m.adv[aid] = {'id': aid, 'eco': a['eco'], 'package': a['pkg'], 'ranges': a['rev'][-1][2], 'sev': self.sev_on(a, D),
                          'lik': 0, 'pub': a['rev'][0][0], 'exp': a['exp']}
        for r in self.rows(D, None):
            if r['accepted_until'] is None:
                m.exp[(r['deployment_id'], r['advisory_id'])] = {'opened': r['opened_day'], 'text': r['version'], 'fix_by': r['fix_by']}
        m.day = D
        return m

    def open_pairs(self, D=None):
        return {(r['deployment_id'], r['advisory_id']) for r in self.rows(D)}


# --------------------------------------------------------------------------- scenario: service and model in step

def deps(n, windows=None, team='t1', crit=None):
    return [{'deployment_id': 'e%d' % (i + 1), 'team_id': team, 'criticality': crit[i] if crit else 1 + i % 5,
             'windows': windows or list(range(7))} for i in range(n)]


V1 = {'plain': '1.0.0', 'wren': '1.0.0', 'heron': '1.0', 'crane': '1.0'}
RANGE_ANY = {'introduced': None, 'fixed': None}


class S4:
    """Service + Model4 in step. Calls that the service accepts are logged in the model in the order accepted."""

    def __init__(self, dl=None, eco='wren', **over):
        self.w = world(deployments=dl if dl is not None else deps(3), **over)
        lib.LAST_WORLD = self.w
        reset(self.w)
        self.m = Model4(self.w)
        self.eco = eco

    def _eco(self, eco):
        return self.eco if eco is None else eco

    def rel(self, pkg, ver, day=0, requires=None, eco=None, status=201):
        eco = self._eco(eco)
        r = rel3(eco, pkg, ver, day, requires)
        if r.s != status:
            ERR.append('release %s/%s %s day %d -> %r (expected %d)' % (eco, pkg, ver, day, r, status))
        elif status == 201:
            self.m.release(eco, pkg, ver, day, requires or [])
        return r

    def rels(self, pkg, versions, day=0, eco=None):
        for v in versions:
            self.rel(pkg, v, day, eco=eco)

    def adv(self, aid, pkg, ranges, sev=50, lik=100, day=0, eco=None):
        eco = self._eco(eco)
        r = adv2(aid, eco, pkg, ranges, sev=sev, lik=lik, day=day)
        if r.s != 201:
            ERR.append('advisory %s -> %r' % (aid, r))
        else:
            self.m.advisory(aid, eco, pkg, ranges, sev, lik, day)
        return r

    def fixed(self, aid, pkg, fixed, sev=50, lik=100, day=0, eco=None):
        return self.adv(aid, pkg, [{'introduced': None, 'fixed': fixed}], sev, lik, day, eco)

    def amend(self, aid, day, ranges=None, sev=None, status=200):
        r = amend(aid, day, ranges, sev)
        if r.s != status:
            ERR.append('amend %s day %d -> %r (expected %d)' % (aid, day, r, status))
        elif status == 200:
            self.m.amend(aid, day, ranges, sev)
        return r

    def withdraw(self, aid, day, status=200):
        r = withdraw(aid, day)
        if r.s != status:
            ERR.append('withdraw %s day %d -> %r (expected %d)' % (aid, day, r, status))
        elif status == 200:
            self.m.withdraw(aid, day)
        return r

    def flag(self, aid, day, since=None, status=200):
        r = flag(aid, day, since)
        if r.s != status:
            ERR.append('flag %s day %d since %s -> %r (expected %d)' % (aid, day, since, r, status))
        elif status == 200:
            self.m.exploit(aid, day, since)
        return r

    def scan(self, dep, pairs, day=0, eco=None, status=200):
        ents = []
        for p in pairs:
            ents.append(p if len(p) == 3 else (self._eco(eco), p[0], p[1]))
        r = scan2(dep, ents, day)
        if r.s != status:
            ERR.append('scan %s day %d -> %r (expected %d)' % (dep, day, r, status))
        elif status == 200:
            self.m.scan(dep, ents, day)
        return r

    def accept(self, dep, aid, until, day, status=201, tok=O):
        r = accept(dep, aid, until, day, tok=tok)
        if r.s != status:
            ERR.append('accept %s %s day %d -> %r (expected %d)' % (dep, aid, day, r, status))
        elif status == 201:
            self.m.accept(dep, aid, day, until)
        return r

    def change(self, dep, day, **f):
        r = lib.chg(dep, day, **f)
        if r.s != 200:
            ERR.append('change %s -> %r' % (dep, r))
        else:
            self.m.change(dep, day, f.get('criticality'), f.get('windows'))

    def yank(self, pkg, ver, day=0, eco=None):
        eco = self._eco(eco)
        r = yank(eco, pkg, ver, day)
        if r.s != 200:
            ERR.append('yank -> %r' % r)
        else:
            self.m.yank(eco, pkg, ver, day)

    def freeze(self, dep, frm, until, day=0):
        r = freeze(dep, frm, until, day)
        if r.s != 201:
            ERR.append('freeze -> %r' % r)
        else:
            self.m.freeze(dep, frm, until, day)

    # ---- plans: rules 1-4 always (accepted exposures are not counted); the starting policy exactly unless PROBE_CANDIDATE=1
    def plan(self, day, slots, label='', exact=True, failed=(), apply=True):
        r = lib.plan(day, slots)
        if r.s != 201 or not isinstance(r.j, dict) or 'plan' not in r.j:
            ERR.append('%splan day %d slots %d -> %r' % (label, day, slots, r))
            return None
        self.m.rec('plan', day)
        ups = r.j['plan'].get('upgrades', [])
        snap = self.m.snapshot3(day)
        for b in snap.check_plan(day, slots, ups):
            ERR.append('%splan day %d slots %d: %s; plan %s' % (label, day, slots, b, json.dumps(ups)))
        if exact and os.environ.get('PROBE_CANDIDATE') != '1':
            gal = snap.policy_groups(day, slots)
            if not any(lib3.groups_match(ups, g) for g in gal):
                flat = [[u for g in x for u in g] for x in gal]
                ERR.append('%splan day %d slots %d differs from the starting policy (accepted exposures left off): got %s expected %s%s' % (
                    label, day, slots, json.dumps(ups), json.dumps(flat[0]), '' if flat[0] == flat[1] else ' (or, restarting the walk: %s)' % json.dumps(flat[1])))
        if apply:
            by = {}
            for i, u in enumerate(ups):
                if (u['deployment_id'], u['ecosystem'], u['package']) in failed:
                    continue
                by.setdefault(u['deployment_id'], {})[(u['ecosystem'], u['package'])] = u['version']
            st = self.m.derive(len(self.m.log))
            for dep in sorted(by):
                cur = dict(self.m.run_at(st, dep, 10 ** 9))
                cur.update(by[dep])
                self.scan(dep, [(e, p, v) for (e, p), v in sorted(cur.items())], day)
        return ups

    # ---- reads compared with the model
    def compare(self, as_of=None, known=None, tag='', teams=False, deps_too=True, rng=None):
        import random
        rng = rng or random.Random(3)
        bad = []
        lim = rng.choice([1, 3, 500])
        got = all_exposures4(O, limit=lim, as_of=as_of, known=known)
        exp = self.m.rows(as_of, known)
        if got != exp:
            bad.append('%sexposures differ (limit %d): got %s expected %s' % (tag, lim, json.dumps(got)[:520], json.dumps(exp)[:520]))
        for eco in sorted({e['ecosystem'] for e in exp} | {'wren'}):
            g = all_exposures4(O, limit=rng.choice([2, 500]), eco=eco, as_of=as_of, known=known)
            if g != self.m.rows(as_of, known, eco=eco):
                bad.append('%sexposures ecosystem=%s differ' % (tag, eco))
        if teams:
            for team, tk in (('t1', T1), ('t2', T2)):
                if all_exposures4(tk, as_of=as_of, known=known) != self.m.rows(as_of, known, team=team):
                    bad.append('%steam %s exposures differ' % (tag, team))
        r = summ4(O, as_of=as_of, known=known)
        if r.j != self.m.summary(as_of, known):
            bad.append('%ssummary got %r expected %s' % (tag, r, json.dumps(self.m.summary(as_of, known))))
        if deps_too and known is None:
            for d in self.w['deployments']:
                dep = d['deployment_id']
                r = dep4(dep, O, as_of=as_of)
                if r.j != {'deployment': self.m.dep_view(dep, as_of)}:
                    bad.append('%sdeployment %s got %r expected %s' % (tag, dep, r, json.dumps(self.m.dep_view(dep, as_of))))
                if len(bad) > 4:
                    break
        for b in bad:
            ERR.append(b)
        return not bad

    def compare_all(self, tag='', knowns=True, teams=True):
        top = self.m.top()
        for d in range(0, top + 1):
            self.compare(as_of=d, tag=tag + 'as_of=%d ' % d, teams=teams and d == top)
            if knowns:
                for k in range(d, top + 1):
                    self.compare(as_of=d, known=k, tag=tag + 'as_of=%d known=%d ' % (d, k), deps_too=False)

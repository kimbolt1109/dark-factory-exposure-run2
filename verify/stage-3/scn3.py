"""Scenario helper and random-world driver for stage-3 probes: every call goes to the service and to Model3."""
import json
import os
import random

import lib3
from lib3 import (F, SC, O, T1, T2, ERR, call, reset, world, ok, need, warn, scrub, rel3, scan2, adv2, yank, freeze, req,
                  all_exposures3, exps3, summ3, dep3, Model3, POOLS, pick_ranges, inrange2)
import lib
from vers import ECOS, canon, cmp, sort_versions


def deps(n, windows=None, team='t1', crit=None):
    return [{'deployment_id': 'e%d' % (i + 1), 'team_id': team, 'criticality': crit[i] if crit else 1 + i % 5,
             'windows': windows or list(range(7))} for i in range(n)]


V1 = {'plain': '1.0.0', 'wren': '1.0.0', 'heron': '1.0', 'crane': '1.0'}
RANGE_ANY = {'introduced': None, 'fixed': None}


class S:
    """A synchronised scenario: service + model."""

    def __init__(self, dl=None, eco='wren', **over):
        self.w = world(deployments=dl if dl is not None else deps(3), **over)
        lib.LAST_WORLD = self.w
        reset(self.w)
        self.m = Model3(self.w)
        self.eco = eco
        self.day = 0
        self.problems = []

    def _eco(self, eco):
        return self.eco if eco is None else eco

    def rel(self, pkg, ver, day=0, requires=None, eco=None, status=201):
        eco = self._eco(eco)
        r = rel3(None if eco == 'plain' and ver and False else eco, pkg, ver, day, requires)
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

    def scan(self, dep, pairs, day=0, eco=None):
        """pairs: (pkg, ver) in the scenario ecosystem or (eco, pkg, ver)."""
        ents = []
        for p in pairs:
            ents.append(p if len(p) == 3 else (self._eco(eco), p[0], p[1]))
        r = scan2(dep, ents, day)
        if r.s != 200:
            ERR.append('scan %s -> %r' % (dep, r))
        else:
            self.m.scan(dep, ents, day)
        return r

    def exploit(self, aid, day):
        r = lib.expl(aid, day)
        if r.s != 200:
            ERR.append('exploit %s -> %r' % (aid, r))
        else:
            self.m.exploit(aid, day)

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

    def plan(self, day, slots, apply=True, exact=True, expect=None, label=''):
        """POST /plans; model checks: rules 1-4 invariants (always), the starting policy (exact); apply by scans."""
        r = lib.plan(day, slots)
        if r.s != 201 or not isinstance(r.j, dict) or 'plan' not in r.j:
            ERR.append('%splan day %d slots %d -> %r' % (label, day, slots, r))
            return None
        ups = r.j['plan'].get('upgrades', [])
        for b in self.m.check_plan(day, slots, ups):
            ERR.append('%splan day %d slots %d: %s; plan %s' % (label, day, slots, b, json.dumps(ups)))
        if exact and os.environ.get('PROBE_CANDIDATE') != '1':
            gal = self.m.policy_groups(day, slots)
            if not any(lib3.groups_match(ups, g) for g in gal):
                flat = [[u for g in x for u in g] for x in gal]
                ERR.append('%splan day %d slots %d differs from the stage-3 starting policy (set members in any order): got %s expected %s%s' % (
                    label, day, slots, json.dumps(ups), json.dumps(flat[0]), '' if flat[0] == flat[1] else ' (or, restarting the walk: %s)' % json.dumps(flat[1])))
        if expect is not None:
            got = sorted((u['deployment_id'], u['ecosystem'], u['package'], u['version']) for u in ups)
            if got != sorted(expect):
                ERR.append('%splan day %d slots %d: expected %s got %s' % (label, day, slots, sorted(expect), got))
        self.m.day = day
        if apply:
            self.m.apply(ups, day)
            by = {}
            for u in ups:
                by.setdefault(u['deployment_id'], {})[(u['ecosystem'], u['package'])] = u['version']
            # the model.apply above issued the model scans; replay the same scans to the service
            for dep in sorted(by):
                cur = self.m.deps[dep]['pkgs']
                rr = scan2(dep, [(e, p, v) for (e, p), v in sorted(cur.items())], day)
                if rr.s != 200:
                    ERR.append('apply scan %s -> %r' % (dep, rr))
        return ups

    # ---- reads compared with the model
    def compare_now(self, tag=''):
        bad = compare_view(self.m, self.w, None, tag)
        for b in bad:
            ERR.append(b)
        return not bad

    def compare_past(self, days=None, tag='', teams=False):
        top = self.m.day
        for d in (range(0, top + 1) if days is None else days):
            for b in compare_view(self.m.at(d), self.w, d, tag + 'as_of=%d ' % d, teams=teams):
                ERR.append(b)


def compare_view(m, w, as_of, tag, teams=False, rng=None):
    """Compare exposures (several page sizes, filters), summary and deployments of the service (as_of or now) to model view `m`."""
    bad = []
    rng = rng or random.Random(5)
    lim = rng.choice([1, 3, 500])
    got = all_exposures3(O, limit=lim, as_of=as_of)
    exp = m.exposure_view()
    if got != exp:
        bad.append('%sexposures differ (limit %d): got %s expected %s' % (tag, lim, json.dumps(got)[:420], json.dumps(exp)[:420]))
    ecos = {e['ecosystem'] for e in exp} | {'wren'}
    for eco in sorted(ecos):
        g = all_exposures3(O, limit=rng.choice([2, 500]), eco=eco, as_of=as_of)
        if g != m.exposure_view(eco=eco):
            bad.append('%sexposures ecosystem=%s differ' % (tag, eco))
    if teams:
        for team, tk in (('t1', T1), ('t2', T2)):
            if all_exposures3(tk, as_of=as_of) != m.exposure_view(team=team):
                bad.append('%steam %s exposures differ' % (tag, team))
    r = summ3(O, as_of=as_of)
    if r.j != m.summary():
        bad.append('%ssummary got %r expected %s' % (tag, r, json.dumps(m.summary())))
    for d in w['deployments']:
        dep = d['deployment_id']
        r = dep3(dep, O, as_of=as_of)
        if r.j != {'deployment': m.dep_view(dep)}:
            bad.append('%sdeployment %s got %r expected %s' % (tag, dep, r, json.dumps(m.dep_view(dep))))
        if len(bad) > 4:
            break
    return bad


# ---------------------------------------------------------------- random worlds with requirements

PN = ['aa', 'ab', 'b-c', 'ac']


def rand_requires(rng, eco, pkg, names, pool=None):
    others = [n for n in names if n != pkg]
    out = []
    if not others or rng.random() < 0.4:
        return out
    for n in rng.sample(others, min(len(others), rng.randint(1, 2))):
        rg = rng.choice([RANGE_ANY, pick_ranges(rng, eco)[0], pick_ranges(rng, eco)[0]])
        out.append(req(n, rg['introduced'], rg['fixed']))
    return out


def run_random3(seed, steps=34, plain_ok=True, exact=True, past_checks=True):
    rng = random.Random(seed * 7919 + 3)
    ecos = rng.choice([['wren'], ['wren', 'heron'], ['crane', 'plain'], ['heron'], ['wren', 'crane'], ['plain']])
    dl = []
    for i in range(rng.randint(3, 5)):
        dl.append({'deployment_id': 'dep%d' % i if i % 2 else 'Dep-%d' % i, 'team_id': 't1' if i % 2 else 't2',
                   'criticality': rng.randint(1, 5), 'windows': sorted(rng.sample(range(7), rng.randint(3, 7)))})
    sc = S(dl, eco='wren')
    m = sc.m
    names = PN[:rng.randint(3, 4)]
    pkgs = [(e, p) for e in ecos for p in names]
    nrel = {}
    for (eco, pkg) in pkgs:
        seen = set()
        for v in rng.sample(POOLS[eco], min(len(POOLS[eco]), rng.randint(3, 6))):
            c = canon(eco, v)
            if c in seen:
                continue
            seen.add(c)
            sc.rel(pkg, v, 0, requires=rand_requires(rng, eco, pkg, names), eco=eco)
    depids = [d['deployment_id'] for d in dl]
    day = 0
    nadv = 0
    for step in range(steps):
        day += rng.choice([0, 1, 1, 2, 3])
        act = rng.choice(['adv', 'adv', 'scan', 'scan', 'scan', 'scan', 'exp', 'chg', 'rel', 'rel', 'yank', 'freeze', 'plan', 'plan', 'plan', 'plan', 'bundle', 'bundle'])
        tag = 'seed %d step %d %s day %d: ' % (seed, step, act, day)
        n0 = len(ERR)
        if act == 'adv':
            nadv += 1
            eco, pkg = rng.choice(pkgs)
            sc.adv('A%d' % nadv, pkg, pick_ranges(rng, eco), sev=rng.choice([10, 45, 75, 95, 100]), lik=rng.randint(0, 1000), day=day, eco=eco)
        elif act == 'scan':
            dep = rng.choice(depids)
            ents = []
            for (eco, pkg) in pkgs:
                if rng.random() < 0.65:
                    texts = list(m.rel[(eco, pkg)].values())
                    base = rng.choice(texts)
                    alt = [v for v in POOLS[eco] if canon(eco, v) == canon(eco, base)]
                    ents.append((eco, pkg, rng.choice(alt)))
            sc.scan(dep, ents, day)
        elif act == 'bundle':
            eco = rng.choice(ecos)
            vs = sort_versions(eco, [v for v in {canon(eco, t): t for t in POOLS[eco]}.values()])
            if len(vs) >= 4:
                v0, v1, v2, v3 = sorted(rng.sample(range(len(vs)), 4))
                v0, v1, v2, v3 = vs[v0], vs[v1], vs[v2], vs[v3]
                lb, ap_, wk = 'bl%d' % step, 'ba%d' % step, 'bw%d' % step
                for v in (v0, v1, v2):
                    sc.rel(lb, v, day, eco=eco)
                sc.rel(ap_, v0, day, requires=[req(lb, None, v1)], eco=eco)
                sc.rel(ap_, v1, day, requires=[req(lb, v1, None)], eco=eco)
                sc.rel(wk, v0, day, requires=[req(lb, None, v1)], eco=eco)
                sc.rel(wk, v1, day, requires=[req(lb, v1, v2)], eco=eco)
                sc.rel(wk, v2, day, requires=[req(lb, v3, None)], eco=eco)
                nadv += 1
                sc.fixed('B%d' % nadv, lb, v1, sev=rng.choice([60, 90]), lik=rng.randint(0, 1000), day=day, eco=eco)
                for dep in rng.sample(depids, rng.randint(1, 2)):
                    cur = [(e, p, list(m.rel[(e, p)].values())[0] if False else v) for (e, p), v in m.deps[dep]['pkgs'].items()]
                    cur += [(eco, lb, v0), (eco, ap_, v0), (eco, wk, v0)]
                    sc.scan(dep, cur, day)
        elif act == 'exp':
            open_ = sorted(a for a, v in m.adv.items() if v['exp'] is None)
            if open_:
                sc.exploit(rng.choice(open_), day)
        elif act == 'chg':
            f = {}
            if rng.random() < 0.7:
                f['criticality'] = rng.randint(1, 5)
            if rng.random() < 0.6 or not f:
                f['windows'] = sorted(rng.sample(range(7), rng.randint(2, 7)))
            sc.change(rng.choice(depids), day, **f)
        elif act == 'rel':
            eco, pkg = rng.choice(pkgs)
            have = {canon(eco, t) for t in m.rel.get((eco, pkg), {}).values()}
            cand = [v for v in POOLS[eco] if canon(eco, v) not in have]
            if cand:
                sc.rel(pkg, rng.choice(cand), day, requires=rand_requires(rng, eco, pkg, names), eco=eco)
        elif act == 'yank':
            eco, pkg = rng.choice(pkgs)
            texts = list(m.rel[(eco, pkg)].values())
            base = rng.choice(texts)
            if (eco, pkg, canon(eco, base)) not in m.yanked:
                sc.yank(pkg, base, day, eco=eco)
        elif act == 'freeze':
            dep = rng.choice(depids)
            frm = day + rng.choice([0, 0, 1])
            sc.freeze(dep, frm, frm + rng.choice([0, 1, 3]), day)
        else:
            if day in m.plans:
                continue
            m.plans[day] = True
            sc.plan(day, rng.choice([0, 1, 2, 3, 4, 6, 1000]), exact=exact, label=tag)
        if len(ERR) > n0:
            ERR[n0:] = [tag + e for e in ERR[n0:]]
        if len(ERR) > 5:
            break
        if rng.random() < 0.35 and len(ERR) < 3:
            for b in compare_view(m, sc.w, None, tag + 'now ', rng=rng):
                ERR.append(b)
            if past_checks and rng.random() < 0.5:
                d = rng.randint(0, day)
                for b in compare_view(m.at(d), sc.w, d, tag + 'as_of=%d ' % d, rng=rng):
                    ERR.append(b)
    if past_checks and len(ERR) < 3:
        sc.compare_now('seed %d end ' % seed)
        sc.compare_past(tag='seed %d ' % seed, teams=True)
    return sc

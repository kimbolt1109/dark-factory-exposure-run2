"""Stage-2 helpers: ecosystem-aware wrappers and an independent model (slots, yanks, freezes), spec text only."""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'stage-1'))
sys.path.insert(0, HERE)
import lib  # noqa: E402
from lib import (F, SC, O, T1, T2, ERR, call, reset, world, ok, need, warn, scrub, summary)  # noqa: E402
from vers import ECOS, canon, cmp, sort_versions, valid  # noqa: E402

RUN = lib.RUN
WALK_AGAIN = os.environ.get('PROBE_WALK_AGAIN') == '1'   # stage 3 policy: walk again after a walk that added an upgrade


def eco_of(e):
    return 'plain' if e is None else e


def rel2(eco, pkg, ver, day, tok=F, **k):
    b = {'package': pkg, 'version': ver, 'day': day}
    if eco is not None:
        b['ecosystem'] = eco
    return call('POST', '/releases', b, token=tok, **k)


def adv2(aid, eco, pkg, ranges, sev=50, lik=100, day=0, tok=F, **k):
    b = {'advisory_id': aid, 'package': pkg, 'ranges': ranges, 'severity': sev, 'likelihood': lik, 'day': day}
    if eco is not None:
        b['ecosystem'] = eco
    return call('POST', '/advisories', b, token=tok, **k)


def scan2(dep, entries, day, tok=SC, **k):
    """entries: (eco or None, package, version)"""
    pk = []
    for e, p, v in entries:
        d = {'package': p, 'version': v}
        if e is not None:
            d['ecosystem'] = e
        pk.append(d)
    return call('POST', '/deployments/%s/scans' % dep, {'day': day, 'packages': pk}, token=tok, **k)


def yank(eco, pkg, ver, day, tok=F, **k):
    b = {'package': pkg, 'version': ver, 'day': day}
    if eco is not None:
        b['ecosystem'] = eco
    return call('POST', '/yanks', b, token=tok, **k)


def freeze(dep, frm, until, day, tok=O, **k):
    return call('POST', '/freezes', {'deployment_id': dep, 'from': frm, 'until': until, 'day': day}, token=tok, **k)


def exps2(tok=O, **q):
    return lib.exps(tok, **q)


def all_exposures2(tok=O, limit=500, dep=None, eco=None):
    out = []
    after = None
    for _ in range(100000):
        q = {'limit': limit}
        if dep:
            q['deployment_id'] = dep
        if eco is not None:
            q['ecosystem'] = eco
        if after:
            q['after'] = after
        r = lib.exps(tok, **q)
        if r.s != 200 or not isinstance(r.j, dict):
            ERR.append('exposures page failed %r' % r)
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


# ---------------- model ----------------

def inrange2(eco, v, ranges):
    for r in ranges:
        lo, hi = r['introduced'], r['fixed']
        if (lo is None or cmp(eco, v, lo) >= 0) and (hi is None or cmp(eco, v, hi) < 0):
            return True
    return False


class Model2:
    def __init__(self, w):
        self.deps = {}
        for d in w['deployments']:
            self.deps[d['deployment_id']] = {'team': d['team_id'], 'crit': d['criticality'], 'windows': list(d['windows']),
                                             'pkgs': {}, 'last': None, 'freezes': []}
        self.day = 0
        self.rel = {}      # (eco, pkg) -> {canon: text as released}
        self.yanked = set()  # (eco, pkg, canon)
        self.adv = {}
        self.exp = {}      # (dep, aid) -> {opened, text, fix_by}
        self.plans = {}

    # events -------------------------------------------------------
    def release(self, eco, pkg, ver, day):
        self.rel.setdefault((eco, pkg), {}).setdefault(canon(eco, ver), ver)
        self.day = day

    def released(self, eco, pkg, ver):
        return canon(eco, ver) in self.rel.get((eco, pkg), {})

    def yank(self, eco, pkg, ver, day):
        self.yanked.add((eco, pkg, canon(eco, ver)))
        self.day = day

    def freeze(self, dep, frm, until, day):
        self.deps[dep]['freezes'].append((frm, until))
        self.day = day

    def advisory(self, aid, eco, pkg, ranges, sev, lik, day):
        self.adv[aid] = {'id': aid, 'eco': eco, 'package': pkg, 'ranges': ranges, 'sev': sev, 'lik': lik, 'pub': day, 'exp': None}
        for dep, d in self.deps.items():
            t = d['pkgs'].get((eco, pkg))
            if t is not None and inrange2(eco, t, ranges):
                self.exp[(dep, aid)] = {'opened': day, 'text': t, 'fix_by': day + lib.fixoff(sev)}
        self.day = day

    def exploit(self, aid, day):
        self.adv[aid]['exp'] = day
        self.day = day

    def scan(self, dep, entries, day):
        d = self.deps[dep]
        d['pkgs'] = {(e, p): v for e, p, v in entries}
        d['last'] = day
        for aid, a in self.adv.items():
            t = d['pkgs'].get((a['eco'], a['package']))
            key = (dep, aid)
            if t is not None and inrange2(a['eco'], t, a['ranges']):
                if key in self.exp:
                    self.exp[key]['text'] = t
                else:
                    self.exp[key] = {'opened': day, 'text': t, 'fix_by': day + lib.fixoff(a['sev'])}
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

    # views --------------------------------------------------------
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

    def exposure_view(self, team=None, eco=None):
        out = []
        for (dep, aid) in sorted(self.exp):
            if team is not None and self.deps[dep]['team'] != team:
                continue
            a = self.adv[aid]
            if eco is not None and a['eco'] != eco:
                continue
            e = self.exp[(dep, aid)]
            out.append({'deployment_id': dep, 'advisory_id': aid, 'ecosystem': a['eco'], 'package': a['package'],
                        'version': e['text'], 'opened_day': e['opened'], 'fix_by': e['fix_by'],
                        'exploited': a['exp'] is not None, 'overdue': self.day > e['fix_by']})
        return out

    def summary(self):
        ex = self.exposure_view()
        risk = sum(self.weight((e['deployment_id'], e['advisory_id']), self.day) for e in ex)
        return {'day': self.day, 'open_exposures': len(ex), 'overdue': sum(1 for e in ex if e['overdue']),
                'exploited_open': sum(1 for e in ex if e['exploited']), 'risk': risk}

    def dep_view(self, dep):
        d = self.deps[dep]
        return {'deployment_id': dep, 'team_id': d['team'], 'criticality': d['crit'], 'windows': d['windows'],
                'packages': [{'ecosystem': e, 'package': p, 'version': d['pkgs'][(e, p)]} for (e, p) in sorted(d['pkgs'])],
                'last_scan_day': d['last']}

    # planning -----------------------------------------------------
    def frozen(self, dep, day):
        return any(f <= day <= u for f, u in self.deps[dep]['freezes'])

    def eligible(self, dep, day):
        return day % 7 in self.deps[dep]['windows'] and not self.frozen(dep, day)

    def closing_versions(self, eco, pkg, cur_text, a):
        """Released, not yanked, newer than the running one, outside every range; oldest first; as released."""
        out = []
        for c, text in self.rel.get((eco, pkg), {}).items():
            if (eco, pkg, c) in self.yanked:
                continue
            if cmp(eco, text, cur_text) > 0 and not inrange2(eco, text, a['ranges']):
                out.append(text)
        return sort_versions(eco, out)

    def plan(self, day, slots):
        cands = []
        for key in self.exp:
            dep, aid = key
            if not self.eligible(dep, day):
                continue
            a = self.adv[aid]
            cur = self.deps[dep]['pkgs'][(a['eco'], a['package'])]
            if not self.closing_versions(a['eco'], a['package'], cur, a):
                continue
            cands.append((-self.weight(key, day), dep, aid))
        cands.sort()
        ups = []
        pairs = set()
        used = set()   # slots: plain -> unique per upgrade, others -> (eco,pkg,canon)
        nplain = 0
        again = True
        while again:
            again = False
            for w, dep, aid in cands:
                a = self.adv[aid]
                eco, pkg = a['eco'], a['package']
                if (dep, eco, pkg) in pairs:
                    continue
                cur = self.deps[dep]['pkgs'][(eco, pkg)]
                for v in self.closing_versions(eco, pkg, cur, a):
                    if eco == 'plain':
                        cost = 1
                    else:
                        cost = 0 if (eco, pkg, canon(eco, v)) in used else 1
                    if len(used) + nplain + cost <= slots:
                        if eco == 'plain':
                            nplain += 1
                        else:
                            used.add((eco, pkg, canon(eco, v)))
                        pairs.add((dep, eco, pkg))
                        ups.append({'deployment_id': dep, 'ecosystem': eco, 'package': pkg, 'version': v})
                        again = WALK_AGAIN      # stage 3: "When a walk adds an upgrade, walk the list again"
                        break
        self.day = day
        return ups

    def slots_used(self, ups):
        s = set()
        n = 0
        for u in ups:
            if u['ecosystem'] == 'plain':
                n += 1
            else:
                s.add((u['ecosystem'], u['package'], canon(u['ecosystem'], u['version'])))
        return n + len(s)

    def check_plan(self, day, slots, ups):
        bad = []
        if self.slots_used(ups) > slots:
            bad.append('plan takes %d slots, more than %d' % (self.slots_used(ups), slots))
        seen = set()
        for u in ups:
            dep, eco, pkg, ver = u.get('deployment_id'), u.get('ecosystem'), u.get('package'), u.get('version')
            if (dep, eco, pkg) in seen:
                bad.append('two upgrades for %s/%s %s' % (dep, eco, pkg))
            seen.add((dep, eco, pkg))
            d = self.deps.get(dep)
            if d is None:
                bad.append('unknown deployment %s' % dep)
                continue
            if day % 7 not in d['windows']:
                bad.append('%s outside windows on day %d' % (dep, day))
            if self.frozen(dep, day):
                bad.append('%s frozen on day %d' % (dep, day))
            cur = d['pkgs'].get((eco, pkg))
            if cur is None:
                bad.append('%s does not run %s %s' % (dep, eco, pkg))
                continue
            if not self.released(eco, pkg, ver):
                bad.append('%s %s %s not released' % (eco, pkg, ver))
                continue
            if self.rel[(eco, pkg)][canon(eco, ver)] != ver:
                bad.append('upgrade names %s, not the release as released (%s)' % (ver, self.rel[(eco, pkg)][canon(eco, ver)]))
            if (eco, pkg, canon(eco, ver)) in self.yanked:
                bad.append('upgrade to yanked release %s %s %s' % (eco, pkg, ver))
            if not cmp(eco, ver, cur) > 0:
                bad.append('%s %s not newer than %s' % (pkg, ver, cur))
        used = self.slots_used(ups)
        if used < slots:
            spare = slots - used
            have = {(u['ecosystem'], u['package'], canon(u['ecosystem'], u['version'])) for u in ups if u['ecosystem'] != 'plain'}
            for (dep, aid) in self.exp:
                if not self.eligible(dep, day):
                    continue
                a = self.adv[aid]
                eco, pkg = a['eco'], a['package']
                if (dep, eco, pkg) in seen:
                    continue
                cur = self.deps[dep]['pkgs'][(eco, pkg)]
                for v in self.closing_versions(eco, pkg, cur, a):
                    cost = 1 if eco == 'plain' else (0 if (eco, pkg, canon(eco, v)) in have else 1)
                    if cost <= spare:
                        bad.append('fewer than slots (%d<%d) yet %s %s %s could close %s in %d slots' % (used, slots, dep, eco, pkg, aid, cost))
                        return bad
        return bad


# ---------------- random worlds with all ecosystems ----------------

POOLS = {
    'plain': ['0.9.9', '1.0.0', '1.1.0', '1.9.0', '1.10.0', '2.0.0'],
    'wren': ['1.0.0-alpha', '1.0.0-alpha.beta', '1.0.0-alpha.1', '1.0.0-beta.2', '1.0.0-beta.11', '1.0.0-rc.1', '1.0.0', '1.0.0+b5', '1.0.1', '1.1.0-rc.1', '1.1.0', '1.0.0-1'],
    'heron': ['0.9', '1.0.dev1', '1.0a1', '1.0b2', '1.0rc1', '1.0', '1.0.0', '1.0.post1', '1.1', '2.0', '1!0.5', '2.0.0.0'],
    'crane': ['1.0~rc1-1', '1.0~rc1', '1.0', '1.0-1', '1.0-0', '1.01', '1.1', '1.0+dfsg.1', '1.10', '1.9', '1:0.5', '2:0.9~rc1-1'],
}
PNAMES = ['aa', 'ab', 'b-c']


def pick_ranges(rng, eco):
    out = []
    for _ in range(rng.randint(1, 3)):
        a, b = rng.sample(POOLS[eco], 2)
        if cmp(eco, a, b) == 0:
            a, b = POOLS[eco][0], POOLS[eco][-1]
        if cmp(eco, a, b) > 0:
            a, b = b, a
        lo = None if rng.random() < 0.2 else a
        hi = None if rng.random() < 0.2 else b
        out.append({'introduced': lo, 'fixed': hi})
    return out


def rand_world2(rng):
    deps = []
    for i in range(rng.randint(3, 7)):
        ws = sorted(rng.sample(range(7), rng.randint(1, 7)))
        deps.append({'deployment_id': 'dep%d' % i if i % 2 else 'Dep-%d' % i, 'team_id': 't1' if i % 2 else 't2',
                     'criticality': rng.randint(1, 5), 'windows': ws})
    return world(deployments=deps)


def compare_state2(m, w, rng, tag=''):
    bad = []
    lim = rng.choice([1, 3, 500])
    got = all_exposures2(O, limit=lim)
    exp = m.exposure_view()
    if got != exp:
        bad.append('%s exposures differ: got %s expected %s' % (tag, json.dumps(got)[:300], json.dumps(exp)[:300]))
    for eco in ECOS:
        g = all_exposures2(O, limit=rng.choice([2, 500]), eco=eco)
        if g != m.exposure_view(eco=eco):
            bad.append('%s exposures?ecosystem=%s differ' % (tag, eco))
    for team, tk in (('t1', T1), ('t2', T2)):
        if all_exposures2(tk) != m.exposure_view(team=team):
            bad.append('%s team %s exposures differ' % (tag, team))
    r = summary()
    if r.j != m.summary():
        bad.append('%s summary got %r expected %s' % (tag, r, json.dumps(m.summary())))
    for d in w['deployments']:
        r = lib.depget(d['deployment_id'])
        if r.j != {'deployment': m.dep_view(d['deployment_id'])}:
            bad.append('%s deployment %s got %r expected %s' % (tag, d['deployment_id'], r, json.dumps(m.dep_view(d['deployment_id']))))
    return bad


def run_random2(seed, checks=('state', 'inv', 'exact'), steps=30, first_loss=False):
    rng = random.Random(seed)
    w = rand_world2(rng)
    lib.LAST_WORLD = w
    reset(w)
    m = Model2(w)
    problems = []
    day = 0
    nadv = 0
    plans_out = []
    pkgs = [(e, p) for e in ECOS for p in PNAMES[:2]]
    for (eco, pkg) in pkgs:
        seen = set()
        for v in rng.sample(POOLS[eco], min(len(POOLS[eco]), rng.randint(4, 8))):
            c = canon(eco, v)
            if c in seen:
                continue
            seen.add(c)
            r = rel2(None if eco == 'plain' and rng.random() < 0.5 else eco, pkg, v, 0)
            if r.s != 201:
                problems.append('seed %d release %s %s %s -> %r' % (seed, eco, pkg, v, r))
            else:
                m.release(eco, pkg, v, 0)
    depids = [d['deployment_id'] for d in w['deployments']]
    for step in range(steps):
        day += rng.choice([0, 1, 1, 2, 3, 5, 8, 20])
        act = rng.choice(['adv', 'adv', 'scan', 'scan', 'scan', 'exp', 'chg', 'rel', 'yank', 'freeze', 'plan', 'plan', 'plan'])
        tag = 'seed %d step %d %s day %d' % (seed, step, act, day)
        if act == 'adv':
            nadv += 1
            aid = rng.choice(['A', 'a', 'B-']) + str(nadv)
            eco, pkg = rng.choice(pkgs)
            rg = pick_ranges(rng, eco)
            sev = rng.choice([0, 39, 40, 69, 70, 89, 90, 100]) if rng.random() < 0.7 else rng.randint(0, 100)
            r = adv2(aid, None if eco == 'plain' and rng.random() < 0.5 else eco, pkg, rg, sev=sev, day=day)
            if r.s != 201:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.advisory(aid, eco, pkg, rg, sev, 0, day)
        elif act == 'scan':
            dep = rng.choice(depids)
            entries = []
            for (eco, pkg) in pkgs:
                if rng.random() < 0.5 and m.rel.get((eco, pkg)):
                    texts = list(m.rel[(eco, pkg)].values())
                    base = rng.choice(texts)
                    # same version written differently when possible
                    alt = [v for v in POOLS[eco] if canon(eco, v) == canon(eco, base)]
                    entries.append((eco, pkg, rng.choice(alt)))
            r = scan2(dep, [(None if e == 'plain' and rng.random() < 0.5 else e, p, v) for e, p, v in entries], day)
            if r.s != 200:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.scan(dep, entries, day)
        elif act == 'exp':
            open_ = [a for a, v in m.adv.items() if v['exp'] is None]
            if not open_:
                continue
            aid = rng.choice(sorted(open_))
            r = lib.expl(aid, day)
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
            r = lib.chg(dep, day, **fields)
            if r.s != 200:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.change(dep, day, fields.get('criticality'), fields.get('windows'))
        elif act == 'rel':
            eco, pkg = rng.choice(pkgs)
            have = {canon(eco, t) for t in m.rel.get((eco, pkg), {}).values()}
            cand = [v for v in POOLS[eco] if canon(eco, v) not in have]
            if not cand:
                continue
            v = rng.choice(cand)
            r = rel2(eco if eco != 'plain' or rng.random() < 0.5 else None, pkg, v, day)
            if r.s != 201:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.release(eco, pkg, v, day)
        elif act == 'yank':
            eco, pkg = rng.choice(pkgs)
            texts = list(m.rel.get((eco, pkg), {}).values())
            if not texts:
                continue
            base = rng.choice(texts)
            if (eco, pkg, canon(eco, base)) in m.yanked:
                continue
            alt = [v for v in POOLS[eco] if canon(eco, v) == canon(eco, base)]
            spell = rng.choice(alt)
            r = yank(eco, pkg, spell, day)
            if r.s != 200 or r.j != {'yank': {'ecosystem': eco, 'package': pkg, 'version': base, 'day': day}}:
                problems.append('%s yank %s -> %r (expected release text %s)' % (tag, spell, r, base))
            else:
                m.yank(eco, pkg, spell, day)
        elif act == 'freeze':
            dep = rng.choice(depids)
            frm = day + rng.choice([0, 0, 1, 2])
            until = frm + rng.choice([0, 1, 3, 7])
            r = freeze(dep, frm, until, day, tok=rng.choice([O, T1 if m.deps[dep]['team'] == 't1' else T2]))
            if r.s != 201:
                problems.append('%s -> %r' % (tag, r))
            else:
                m.freeze(dep, frm, until, day)
        else:
            if day in m.plans:
                continue
            slots = rng.choice([0, 1, 2, 3, 4, 6, 1000])
            r = lib.plan(day, slots)
            ref = m.plan(day, slots)
            m.plans[day] = ref
            if r.s != 201 or not isinstance(r.j, dict) or 'plan' not in r.j:
                problems.append('%s plan -> %r' % (tag, r))
                continue
            ups = r.j['plan'].get('upgrades', [])
            plans_out.append((day, slots, ups))
            if 'inv' in checks:
                for b in m.check_plan(day, slots, ups):
                    problems.append('%s: %s' % (tag, b))
            if 'exact' in checks and ups != ref:
                problems.append('%s: plan differs from the stage-2 reference policy: got %s expected %s' % (tag, json.dumps(ups), json.dumps(ref)))
            apply = ref if 'exact' in checks else ups
            by = {}
            for u in apply:
                by.setdefault(u['deployment_id'], {})[(u['ecosystem'], u['package'])] = u['version']
            for dep in sorted(by):
                cur = dict(m.deps[dep]['pkgs'])
                cur.update(by[dep])
                entries = [(e, p, v) for (e, p), v in sorted(cur.items())]
                r2 = scan2(dep, entries, day)
                if r2.s != 200:
                    problems.append('%s apply scan -> %r' % (tag, r2))
                else:
                    m.scan(dep, entries, day)
        if 'state' in checks and len(problems) < 3:
            problems.extend(compare_state2(m, w, rng, tag))
        if len(problems) >= 6:
            break
    return problems, m, plans_out

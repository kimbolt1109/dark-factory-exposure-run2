"""Stage-3 helpers: requirement-aware wrappers and an independent model (requires, via, rules 3/4 with requirements,
the starting policy with the set step, reads of the past). Written from the stage-3 specification text and the
supplied world_3 semantics (World.broken, World.closing, tops, past).  Credentials are short letter-only placeholders.
"""
import json
import os
import random
import sys
from urllib.parse import urlencode

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'stage-1'))
sys.path.insert(0, os.path.join(HERE, '..', 'stage-2'))
sys.path.insert(0, HERE)
import lib  # noqa: E402
import lib2  # noqa: E402
from lib import (F, SC, O, T1, T2, ERR, call, reset, world, ok, need, warn, scrub)  # noqa: E402
from lib2 import Model2, rel2, adv2, scan2, yank, freeze, inrange2, POOLS, pick_ranges  # noqa: E402
from vers import ECOS, canon, cmp, sort_versions, valid  # noqa: E402

RUN = lib.RUN


def req(pkg, lo=None, hi=None):
    return {'package': pkg, 'range': {'introduced': lo, 'fixed': hi}}


def rel3(eco, pkg, ver, day, requires=None, tok=F, **k):
    b = {'package': pkg, 'version': ver, 'day': day}
    if eco is not None:
        b['ecosystem'] = eco
    if requires is not None:
        b['requires'] = requires
    return call('POST', '/releases', b, token=tok, **k)


def q(path, **kw):
    kw = {k: v for k, v in kw.items() if v is not None}
    return path + ('?' + urlencode(kw) if kw else '')


def exps3(tok=O, **kw):
    return call('GET', q('/exposures', **kw), token=tok)


def summ3(tok=O, as_of=None):
    return call('GET', q('/summary', as_of=as_of), token=tok)


def dep3(dep, tok=O, as_of=None):
    return call('GET', q('/deployments/%s' % dep, as_of=as_of), token=tok)


def all_exposures3(tok=O, limit=500, dep=None, eco=None, as_of=None):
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
        if after:
            kw['after'] = after
        r = exps3(tok, **kw)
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


def is_err(r, status, code):
    return r.s == status and r.code() == code and isinstance(r.j, dict) and set(r.j) == {'error'} \
        and isinstance(r.j['error'].get('message'), str)


def want(r, status, code=None, what=''):
    good = r.s == status and (code is None or r.code() == code)
    return ok(good, '%s expected %s%s got %r' % (what, status, ' ' + code if code else '', r))


# ---------------------------------------------------------------- model

STAT = {'set_steps': 0, 'set_upgrades': 0, 'walks_added': 0, 'plans': 0, 'nonempty': 0}


class Model3(Model2):
    """Model2 + requirements, via, rules 3/4 with requirements, the stage-3 starting policy, history by replay."""

    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self.reqs = {}        # (eco, pkg) -> {canon: [(pkg, range)]}
        self.log = []         # (day, name, args)
        self.replaying = False

    # ---- events (logged for replay)
    def _log(self, day, name, *args):
        if not self.replaying:
            self.log.append((day, name, args))

    def release(self, eco, pkg, ver, day, requires=()):
        c = canon(eco, ver)
        if c not in self.rel.get((eco, pkg), {}):
            self.reqs.setdefault((eco, pkg), {})[c] = [(r['package'], r['range']) for r in requires]
        super().release(eco, pkg, ver, day)
        self._log(day, 'release', eco, pkg, ver, tuple(requires))

    def yank(self, eco, pkg, ver, day):
        super().yank(eco, pkg, ver, day)
        self._log(day, 'yank', eco, pkg, ver)

    def freeze(self, dep, frm, until, day):
        super().freeze(dep, frm, until, day)
        self._log(day, 'freeze', dep, frm, until)

    def advisory(self, aid, eco, pkg, ranges, sev, lik, day):
        super().advisory(aid, eco, pkg, ranges, sev, lik, day)
        self._log(day, 'advisory', aid, eco, pkg, ranges, sev, lik)

    def exploit(self, aid, day):
        super().exploit(aid, day)
        self._log(day, 'exploit', aid)

    def scan(self, dep, entries, day):
        super().scan(dep, entries, day)
        self._log(day, 'scan', dep, tuple(entries))

    def change(self, dep, day, crit=None, windows=None):
        super().change(dep, day, crit, windows)
        self._log(day, 'change', dep, crit, windows)

    def at(self, as_of):
        """The model as it stood at the end of `as_of`: replay every logged event with day <= as_of."""
        m = Model3(self.w)
        m.replaying = True
        for day, name, args in self.log:
            if day > as_of:
                continue
            if name == 'release':
                m.release(*args[:3], day, args[3])
            elif name == 'change':
                m.change(args[0], day, args[1], args[2])
            else:
                getattr(m, name)(*args, day)
        m.day = as_of
        m.replaying = False
        return m

    # ---- requirements
    def needs(self, eco, pkg, ver):
        """What the release of `pkg` that `ver` is the same version as requires: [((eco, pkg), range)]."""
        got = self.reqs.get((eco, pkg), {}).get(canon(eco, ver), [])
        return [((eco, p), r) for p, r in got]

    def via_map(self, dep):
        running = self.deps[dep]['pkgs']          # {(eco, pkg): text}
        edges = {k: [d for d, _ in self.needs(k[0], k[1], v) if d in running] for k, v in running.items()}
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

    def exposure_view(self, team=None, eco=None):
        rows = super().exposure_view(team, eco)
        cache = {}
        for r in rows:
            d = r['deployment_id']
            if d not in cache:
                cache[d] = self.via_map(d)
            r['via'] = cache[d][(r['ecosystem'], r['package'])]
        return rows

    # ---- rule 3 / rule 4
    def broken(self, dep, ups):
        running = dict(self.deps[dep]['pkgs'])
        moved = set()
        for u in ups:
            if u['deployment_id'] == dep:
                k = (u['ecosystem'], u['package'])
                running[k] = u['version']
                moved.add(k)
        for k, v in running.items():
            for d, rng in self.needs(k[0], k[1], v):
                if (k in moved or d in moved):
                    there = running.get(d)
                    if there is None or not inrange2(d[0], there, [rng]):
                        return k, v, d, rng, there
        return None

    def conflict(self, ups):
        for dep in sorted({u['deployment_id'] for u in ups}):
            b = self.broken(dep, ups)
            if b:
                return '%s: %s %s requires %s in %s, which would run %s' % ((dep,) + (b[0][1], b[1], b[2][1], json.dumps(b[3]), b[4]))
        return None

    def targets(self, eco, pkg):
        return [t for c, t in self.rel.get((eco, pkg), {}).items() if (eco, pkg, c) not in self.yanked]

    def all_closings(self, ups, slots, done, dep, targets, key):
        """Every set (found by the order of World.closing) of upgrades of `dep`, moving `key` to one of `targets`, that
        rule 3 lets join `ups` together; cost within slots.  Returns a list of upgrade lists in discovery order."""
        running = self.deps[dep]['pkgs']
        seen = set()
        found = []

        def newer(pk):
            return [v for v in self.targets(pk[0], pk[1]) if (dep, pk) not in done and pk in running and cmp(pk[0], running[pk], v) < 0]

        def search(chosen):
            fz = frozenset(chosen.items())
            if fz in seen:
                return
            seen.add(fz)
            extra = [{'deployment_id': dep, 'ecosystem': k[0], 'package': k[1], 'version': v} for k, v in chosen.items()]
            if self.slots_used(ups + extra) > slots:
                return
            b = self.broken(dep, ups + extra)
            if b is None:
                found.append(extra)
                return
            holder, _, d, rng, _ = b
            options = [(d, v) for v in newer(d) if d not in chosen and inrange2(d[0], v, [rng])]
            options += [(holder, v) for v in newer(holder) if holder not in chosen]
            for p, v in options:
                search({**chosen, p: v})
        for v in targets:
            search({key: v})
        return found

    def closers(self, aid, dep):
        a = self.adv[aid]
        eco, pkg = a['eco'], a['package']
        cur = self.deps[dep]['pkgs'][(eco, pkg)]
        return [t for t in self.targets(eco, pkg) if cmp(eco, cur, t) < 0 and not inrange2(eco, t, a['ranges'])]

    def check_plan(self, day, slots, ups):
        bad = []
        used = self.slots_used(ups)
        if used > slots:
            bad.append('plan takes %d slots, more than %d' % (used, slots))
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
        c = self.conflict(ups) if not bad else None
        if c:
            bad.append('rule 3 requirements: ' + c)
        if not bad and used < slots:
            done = {(u['deployment_id'], (u['ecosystem'], u['package'])) for u in ups}
            for (dep, aid) in sorted(self.exp):
                a = self.adv[aid]
                key = (a['eco'], a['package'])
                if (dep, key) in done or not self.eligible(dep, day):
                    continue
                cl = self.closers(aid, dep)
                if cl:
                    sol = self.all_closings(ups, slots, done, dep, cl, key)
                    if sol:
                        bad.append('fewer than slots (%d<%d) yet %s could close %s with %s' % (used, slots, dep, aid, json.dumps(sol[0])))
                        break
        return bad

    # ---- the stage-3 starting policy
    def listing(self, day):
        L = []
        for key in self.exp:
            dep, aid = key
            if not self.eligible(dep, day):
                continue
            if self.closers(aid, dep):
                L.append((-self.weight(key, day), dep, aid))
        L.sort()
        return L

    def plan_policy(self, day, slots, mode='pass'):
        """mode 'pass': walk again after a whole walk that added; 'restart': walk again from the top right after an addition."""
        self.day = day
        STAT['plans'] += 1
        ups, done = [], set()
        groups = []

        def pair(dep, aid):
            a = self.adv[aid]
            return (dep, (a['eco'], a['package']))

        def walk():
            added = False
            for _, dep, aid in self.listing(day):
                p = pair(dep, aid)
                if p in done:
                    continue
                a = self.adv[aid]
                cl = sort_versions(a['eco'], self.closers(aid, dep))
                for v in cl:
                    up = {'deployment_id': dep, 'ecosystem': a['eco'], 'package': a['package'], 'version': v}
                    trial = ups + [up]
                    if self.slots_used(trial) <= slots and self.broken(dep, trial) is None:
                        ups.append(up)
                        groups.append([up])
                        done.add(p)
                        added = True
                        break
                if added and mode == 'restart':
                    return True
            return added
        while True:
            if walk():
                STAT['walks_added'] += 1
                continue
            chosen = None
            for _, dep, aid in self.listing(day):
                p = pair(dep, aid)
                if p in done:
                    continue
                a = self.adv[aid]
                cl = sort_versions(a['eco'], self.closers(aid, dep))
                sols = self.all_closings(ups, slots, done, dep, cl, p[1])
                if sols:
                    chosen = min(sols, key=lambda s: (len(s), self.slots_used(ups + s)))
                    break
            if chosen is None:
                break
            STAT['set_steps'] += 1
            STAT['set_upgrades'] += len(chosen)
            groups.append(list(chosen))
            for u in chosen:
                ups.append(u)
                done.add((u['deployment_id'], (u['ecosystem'], u['package'])))
        self.last_groups = groups
        return ups

    def policy_groups(self, day, slots):
        """Plans of both walk modes as lists of groups (a single upgrade, or one set step: members in any order)."""
        out = []
        for mode in ('pass', 'restart'):
            self.plan_policy(day, slots, mode)
            out.append(self.last_groups)
        return out


    def apply(self, ups, day):
        by = {}
        for u in ups:
            by.setdefault(u['deployment_id'], {})[(u['ecosystem'], u['package'])] = u['version']
        for dep in sorted(by):
            cur = dict(self.deps[dep]['pkgs'])
            cur.update(by[dep])
            self.scan(dep, [(e, p, v) for (e, p), v in sorted(cur.items())], day)


def groups_match(ups, groups):
    """The starting policy fixes the single upgrades exactly (deployment, package, version, in order). It fixes the first set step only
    as far as the spec does: a set with the fewest upgrades (which of several such sets, and its versions, is not ordered), so the
    comparison stops at the first set step: that many upgrades, all of that deployment."""
    key = lambda u: (u['deployment_id'], u['ecosystem'], u['package'], u['version'])
    i = 0
    for g in groups:
        part = ups[i:i + len(g)]
        if len(g) == 1:
            if [key(u) for u in part] != [key(u) for u in g]:
                return False
            i += 1
            continue
        return len(part) == len(g) and {u['deployment_id'] for u in part} == {u['deployment_id'] for u in g}
    return i == len(ups)

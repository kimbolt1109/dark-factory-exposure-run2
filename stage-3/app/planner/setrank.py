"""Candidate strategy "setrank": net, with the set step ranked by net gain per slot.

It is net (net.py) plus one phase between net's single upgrades and the reference
strategy's walks. When no single upgrade can be added any more and some
(deployment, package) pair that closes exposures was refused by rule 3 (a
requirement stands in the way), the sets of upgrades of that deployment that rule
3 allows are looked at: for each such pair, for each of its best options (by net
gain) the sets that move the package to the option and carry out together every
requirement it breaks (the library and its clients), of at most MAX_SET upgrades
(the search of the reference's set step, which stops at the first set that rule 3
allows). A set's net gain is the sum, over the packages it moves, of the weight
the move closes minus the weight it newly opens (as net.py counts them, on the
deployment's own open exposures). Its price is the slots it takes, counted as the
plans count them, with sharing.

Repeatedly the set with the best net gain per slot (a set that takes no slot
first; then the higher gain per slot; then the lower deployment_id, then the
lower package key, then the set itself) among the sets of positive net gain that
the slots still allow is added to the plan; then the single upgrades that this
may have made possible are added as net adds them. When no such set is left the
reference strategy goes on from the plan so far, with its walks and its set step
(fewest upgrades), so rules 1 to 4 hold as they do for the reference.

The phase has its own operation count, SET_BUDGET; past it the phase stops and
the reference goes on from the plan as it is (always valid). Nothing here depends
on the clock or on anything but the state.
"""
from bisect import bisect_left
from fractions import Fraction

from .net import _Package
from .reference import NODE_COST, ReferenceStrategy, _later_releases

SET_BUDGET = 30000    # operations of the set phase
MAX_TARGETS = 3       # options of a pair tried as the start of a set
MAX_SET = 3           # upgrades in a set
KEEP = 6              # sets kept for a pair

_REF = ReferenceStrategy()


class _Phase:
    def __init__(self, state, day, plan, recs, base, pkgs):
        self.state = state
        self.day = day
        self.plan = plan
        self.recs = recs
        self.base = base
        self.pkgs = pkgs
        self.ops = 0
        self.open = {}           # deployment id -> {package key: {advisory id: weight}}

    # ----- gains ---------------------------------------------------------
    def _open_of(self, dep):
        got = self.open.get(dep.id)
        if got is None:
            got = {}
            day = self.day
            exposures = self.state.exposures
            ids = self.state.dep_exps.get(dep.id, ())
            self.ops += len(ids)
            for adv_id in ids:
                e = exposures[(dep.id, adv_id)]
                w = dep.crit * e.adv.severity
                ed = e.adv.exploited_day
                if ed is not None and ed <= day:
                    w *= 10
                if day > e.fix_by:
                    w *= 5
                got.setdefault(e.adv.pkey, {})[adv_id] = w
            self.open[dep.id] = got
        return got

    def gain(self, dep, pkey, vk):
        """Weight the move of `pkey` on `dep` to `vk` closes minus the weight it
        newly opens; None when the release is unknown."""
        pk = self.pkgs.get(pkey)
        if pk is None:
            if pkey not in self.state.releases:
                return None
            pk = self.pkgs[pkey] = _Package(self.state, pkey, self.base)
            self.ops += len(pk.vers) * 4
        i = bisect_left(pk.vers, vk)
        if i >= len(pk.vers) or pk.vers[i] != vk:
            return None
        wopen = self._open_of(dep).get(pkey, {})
        cover = pk.covers[i]
        self.ops += len(cover) + len(wopen) + 1
        hit = [a for a in cover if a in wopen]
        closed = sum(wopen.values()) - sum(wopen[a] for a in hit)
        base = self.base
        opened = dep.crit * (pk.base[i] - sum(base[a] for a in hit))
        return closed - opened

    # ----- the sets of a pair --------------------------------------------
    def sets_of(self, rec):
        """[(net gain, set)] best first, the sets being {package key: (order key,
        text)}; only sets of positive net gain."""
        dep, pkey, opts, _p = rec
        plan = self.plan
        running = dep.pkgs
        moved = plan.moved.get(dep.id, {})
        targets = []
        seen_v = set()
        for _net, vk, text in opts:
            if vk not in seen_v:
                seen_v.add(vk)
                targets.append((vk, text))
                if len(targets) == MAX_TARGETS:
                    break
        sols = []
        seen = set()
        for vk, text in targets:
            self._dfs(dep, {pkey: (vk, text)}, running, moved, seen, sols)
            if self.ops > SET_BUDGET:
                return []
        scored = []
        for sol in sols:
            total = 0
            for k, (v, _t) in sol.items():
                g = self.gain(dep, k, v)
                if g is None:
                    break
                total += g
            else:
                if total > 0:
                    scored.append((-total, tuple(sorted((k, v[0]) for k, v in sol.items())), sol))
        scored.sort(key=lambda t: (t[0], t[1]))
        return [(-n, sol) for n, _key, sol in scored[:KEEP]]

    def _dfs(self, dep, chosen, running, moved, seen, sols):
        self.ops += NODE_COST
        if self.ops > SET_BUDGET:
            return
        sig = frozenset((k, v[0]) for k, v in chosen.items())
        if sig in seen:
            return
        seen.add(sig)
        problem = _REF._unmet(self.plan, dep, chosen)
        if problem is None:
            sols.append(dict(chosen))
            return
        if len(chosen) >= MAX_SET:
            return
        holder, dkey, lo, hi = problem
        state = self.state
        options = []
        if dkey in running and dkey not in chosen and dkey not in moved:
            vt = running[dkey][1]
            for vk, text in _later_releases(state, dkey, vt):
                if lo <= vk < hi:
                    options.append((dkey, vk, text))
        if holder in running and holder not in chosen and holder not in moved:
            vt = running[holder][1]
            for vk, text in _later_releases(state, holder, vt):
                options.append((holder, vk, text))
        for pkg, vk, text in options:
            chosen[pkg] = (vk, text)
            self._dfs(dep, chosen, running, moved, seen, sols)
            del chosen[pkg]

    # ----- the phase -----------------------------------------------------
    def _add(self, dep_id, extra):
        """Add to the plan; the pairs of that deployment that had no set are
        looked at again (its upgrades changed)."""
        self.plan.add(dep_id, extra)
        back = self.dead.pop(dep_id, None)
        if back:
            self.revived.extend(back)

    def _merge(self):
        if self.revived:
            self.left = sorted(set(self.left).union(self.revived))
            self.revived = []

    def _done(self, i):
        dep, pkey = self.recs[i][0], self.recs[i][1]
        mv = self.plan.moved.get(dep.id)
        return mv is not None and pkey in mv

    def singles(self, slots):
        """Single upgrades net adds, for the pairs still left."""
        plan = self.plan
        self._merge()
        added = True
        while added and self.ops <= SET_BUDGET:
            added = False
            keep = []
            for i in self.left:
                if self._done(i):
                    continue
                dep, pkey, opts, _p = self.recs[i]
                self.ops += 1
                for _net, vk, text in opts:
                    self.ops += 1
                    extra = {pkey: (vk, text)}
                    if plan.used + plan.cost(extra) <= slots and plan.meets1(dep, pkey, vk, text):
                        self._add(dep.id, extra)
                        added = True
                        break
                else:
                    keep.append(i)
            self.left = keep
            self._merge()

    def run(self, left, slots):
        plan = self.plan
        self.left = list(left)
        self.revived = []
        self.dead = {}                 # deployment id -> pairs without a set, until its upgrades change
        cache = {}
        while self.left and self.ops <= SET_BUDGET:
            best = None
            live = []
            for i in self.left:
                dep, pkey = self.recs[i][0], self.recs[i][1]
                if self._done(i):
                    continue
                g = plan.gen.get(dep.id, 0)
                c = cache.get(i)
                if c is None or c[0] != g:
                    c = cache[i] = (g, self.sets_of(self.recs[i]))
                    if self.ops > SET_BUDGET:
                        return
                if not c[1]:
                    self.dead.setdefault(dep.id, []).append(i)
                    continue
                live.append(i)
                self.ops += 1
                for net, sol in c[1]:
                    cost = plan.cost(sol)
                    if plan.used + cost > slots:
                        continue
                    key = (cost > 0, -Fraction(net, max(cost, 1)), dep.id, pkey,
                           tuple(sorted((k, v[0]) for k, v in sol.items())))
                    if best is None or key < best[0]:
                        best = (key, dep, sol)
            self.left = live
            if best is None:
                return
            self._add(best[1].id, best[2])
            self.singles(slots)


def set_phase(state, day, plan, recs, left, base, pkgs):
    """The hook net.py calls when pairs are left that rule 3 refused."""
    if not state.any_reqs:
        return
    _Phase(state, day, plan, recs, base, pkgs).run(left, plan.slots)

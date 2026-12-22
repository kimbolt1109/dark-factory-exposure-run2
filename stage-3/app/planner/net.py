"""Candidate strategy "net": best net gain first, under rule 3.

For each deployment whose windows include the plan's day (and that is not
frozen that day) and each package it runs that has an open exposure, every
released, not yanked version newer than the one run that closes at least one of
those exposures is an option. An option's net gain is the weight it closes (the
open exposures of that deployment and package whose advisory ranges do not
contain the version, weighed on the plan's day, spec section 11) minus the weight
it newly opens (advisories of the package that are not open on the deployment and
whose ranges contain the version, weighed as the deployment would carry them:
criticality x severity x exploited factor, not overdue). For one deployment and
package the best net gain wins and a tie goes to the newer release.

Repeatedly the (deployment, package) with the highest net gain (then the lower
deployment_id, then the lower package key) is moved to its best option that the
plan can still take: the slots allow it (slots counted as the plans count them,
with sharing) and rule 3 allows it together with the upgrades the plan already has
for the deployment. A pair none of whose options can be taken yet is looked at
again when the others are done. When no single upgrade can be added, the
reference strategy goes on from the plan so far: its walks (which also take any
single upgrade left) and its set step, so rules 1 to 4 hold as they do for the
reference.

Cost is counted in operations, never by the clock: past BUDGET operations, or
when more than MAX_EXPOSURES exposures are open, the whole plan is answered by
the reference strategy. The count depends only on the state, so the same state
always gives the same answer.
"""
from bisect import bisect_right
from heapq import heapify, heappop, heappush

from .fixtarget import refresh
from .reference import ReferenceStrategy, _Plan

BUDGET = 80000
MAX_EXPOSURES = 40000

_REFERENCE = ReferenceStrategy()


class _OverBudget(Exception):
    pass


class _Package:
    """The releases of one package as options see them."""
    __slots__ = ("vers", "strs", "yanked", "covers", "base")

    def __init__(self, state, pkey, base):
        rel = state.releases[pkey]
        self.vers = rel.vers
        self.strs = rel.strs
        self.yanked = rel.yanked
        advs = state.advs_by_pkg.get(pkey, ())
        # per release: the ids of the advisories whose ranges contain it, and
        # the sum of their base weights
        self.covers = []
        self.base = []
        for v in rel.vers:
            ids = frozenset(a.id for a in advs if a.covers(v))
            self.covers.append(ids)
            self.base.append(sum(base[a] for a in ids))


class NetStrategy:
    name = "net"

    def __init__(self, name="net", sets=None):
        self.name = name
        self.sets = sets       # optional set phase (see setrank.py), run before the reference goes on

    def plan(self, state, day, slots):
        if slots <= 0:
            return []
        if len(state.exposures) > MAX_EXPOSURES:
            return _REFERENCE.plan(state, day, slots)
        try:
            return self._plan(state, day, slots)
        except _OverBudget:
            return _REFERENCE.plan(state, day, slots)

    def _plan(self, state, day, slots):
        refresh(state)
        dow = day % 7
        exposures = state.exposures
        base = {}
        for adv in state.advs.values():
            ed = adv.exploited_day
            base[adv.id] = adv.severity * (10 if ed is not None and ed <= day else 1)
        pkgs = {}
        recs = []
        ops = 0
        for dep_id in state.dep_sorted:
            ids = state.dep_exps.get(dep_id)
            if not ids:
                continue
            dep = state.deps[dep_id]
            if dow not in dep.windows or state.is_frozen(dep_id, day):
                continue
            crit = dep.crit
            by_pkg = {}
            for adv_id in ids:
                e = exposures[(dep_id, adv_id)]
                by_pkg.setdefault(e.adv.pkey, []).append(e)
            for pkey in sorted(by_pkg):
                es = by_pkg[pkey]
                pk = pkgs.get(pkey)
                if pk is None:
                    if pkey not in state.releases:
                        continue
                    pk = pkgs[pkey] = _Package(state, pkey, base)
                    ops += len(pk.vers) * 4
                wopen = {}
                for e in es:
                    w = crit * e.adv.severity
                    ed = e.adv.exploited_day
                    if ed is not None and ed <= day:
                        w *= 10
                    if day > e.fix_by:
                        w *= 5
                    wopen[e.adv.id] = w
                total = sum(wopen.values())
                n_open = len(wopen)
                vers = pk.vers
                opts = []
                for i in range(bisect_right(vers, es[0].vt), len(vers)):
                    ops += 1
                    v = vers[i]
                    if v in pk.yanked:
                        continue
                    cover = pk.covers[i]
                    hit = [a for a in cover if a in wopen]
                    ops += len(cover)
                    if len(hit) == n_open:
                        continue          # closes nothing
                    closed = total - sum(wopen[a] for a in hit)
                    opened = crit * (pk.base[i] - sum(base[a] for a in hit))
                    opts.append((closed - opened, v, pk.strs[i]))
                if ops > BUDGET:
                    raise _OverBudget()
                if opts:
                    opts.sort(reverse=True)         # best net, then the newer release
                    recs.append([dep, pkey, opts, 0])
        plan = _Plan(state, slots)
        heap = [(-r[2][0][0], r[0].id, r[1], i) for i, r in enumerate(recs)]
        heapify(heap)
        stuck = []
        while heap:
            _, dep_id, pkey, i = heappop(heap)
            r = recs[i]
            dep, opts = r[0], r[2]
            ops += 1
            if ops > BUDGET:
                raise _OverBudget()
            net, vk, text = opts[r[3]]
            extra = {pkey: (vk, text)}
            if plan.used + plan.cost(extra) <= slots and plan.meets1(dep, pkey, vk, text):
                plan.add(dep_id, extra)
                continue
            r[3] += 1
            if r[3] < len(opts):
                heappush(heap, (-opts[r[3]][0], dep_id, pkey, i))
            else:
                r[3] = 0
                stuck.append(i)
        # pairs whose options were all refused when looked at: what the plan has
        # taken since may allow one now
        left = []
        while stuck:
            ops += len(stuck)
            if ops > BUDGET:
                raise _OverBudget()
            added = False
            rest = []
            for i in stuck:
                dep, pkey, opts, _p = recs[i]
                dep_id = dep.id
                mv = plan.moved.get(dep_id)
                if mv is not None and pkey in mv:
                    continue
                for net, vk, text in opts:
                    ops += 1
                    extra = {pkey: (vk, text)}
                    if plan.used + plan.cost(extra) <= slots and plan.meets1(dep, pkey, vk, text):
                        plan.add(dep_id, extra)
                        added = True
                        break
                else:
                    rest.append(i)
            if added:
                stuck = rest
            else:
                left = rest
                stuck = []
        if self.sets is not None and left:
            self.sets(state, day, plan, recs, left, base, pkgs)
        plan.ops = 0
        return _REFERENCE.plan(state, day, slots, seed=plan)

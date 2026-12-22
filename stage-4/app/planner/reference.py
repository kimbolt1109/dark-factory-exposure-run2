"""Reference planning strategy: the stage-3 starting policy.

The stage-2 policy (stage 1 section 14 with every package in its ecosystem,
versions in the ecosystem's order, slots counted with sharing, no frozen
deployment on the plan's day, no yanked release) with rule 3 extended by
requirements: an upgrade is added only when rule 3 allows it to be added to the
plan, that is, with the upgrades the plan already has for the deployment carried
out together every requirement of an upgraded package holds and so does every
requirement on an upgraded package, and the plan stays within `slots`.

List each open exposure (not one accepted on the plan's day) on a deployment whose windows include the plan's day
(and that is not frozen that day) and which some released, not yanked version
newer than the one run would close. Rank by weight on that day, highest first;
on a tie the lower deployment_id, then the lower advisory_id. Walk the list: if
the plan has no upgrade yet for the deployment and package, move it to the
oldest version that closes the exposure and that rule 3 allows; an exposure that
no such version closes is passed over and the walk goes on to the end of the
list. When a walk adds an upgrade, walk again. When a walk adds nothing, take the
first exposure on the list that a set of upgrades of its deployment, which rule 3
allows to be added to the plan together, would close; add such a set with the
fewest upgrades (among those, the first found, trying the oldest closing
versions first) and walk again. Stop when there is none.

Cost is counted in operations, never by the clock: past BUDGET operations the
plan so far is the answer (it is always valid). The count depends only on the
state, so the same state always gives the same answer.
"""
from heapq import heapify, heappop

from .fixtarget import MISS, closing_versions, fix_target, refresh

BUDGET = 100000      # operations: requirement checks, set search, and (with requirements) candidates
HOLDS_COST = 12      # operations charged for one check of rule 3 against requirements
NODE_COST = 12       # operations charged for one node of the set search


class _Plan:
    """The upgrades chosen so far and what they cost."""

    def __init__(self, state, slots):
        self.state = state
        self.slots = slots
        self.used = 0
        self.moved = {}        # deployment id -> {package key: (order key, text)}
        self.groups = {}       # package key -> {order key} of shared non-plain slots
        self.groups_text = {}  # (package key, order key) -> text as released
        self.chosen = []       # (deployment id, ecosystem, package, text) in order added
        self.ops = 0
        self.cut = False       # the set search stopped a branch at its size limit
        self.slotcut = False   # the set search stopped a branch for want of slots
        self.setfail = {}      # (deployment id, advisory id) -> gen when a search found nothing
        self.gen = {}          # deployment id -> number of upgrade batches added for it
        self.memo = {}         # (deployment id, package key, order key) -> (gen, holds)

    def cost(self, extra):
        """Slots `extra` ({package key: (order key, text)}) would add."""
        groups = self.groups
        c = 0
        seen = None
        for pkey, (vk, _t) in extra.items():
            if pkey[0] == "plain":
                c += 1
            elif vk not in groups.get(pkey, ()):
                if seen is None:
                    seen = set()
                if (pkey, vk) not in seen:
                    seen.add((pkey, vk))
                    c += 1
        return c

    def add(self, dep_id, extra):
        mv = self.moved.setdefault(dep_id, {})
        self.gen[dep_id] = self.gen.get(dep_id, 0) + 1
        self.used += self.cost(extra)
        for pkey, (vk, text) in sorted(extra.items()):
            mv[pkey] = (vk, text)
            if pkey[0] != "plain":
                self.groups.setdefault(pkey, set()).add(vk)
                self.groups_text[(pkey, vk)] = text
            self.chosen.append((dep_id, pkey[0], pkey[1], text))

    def meets(self, dep, extra):
        """Whether the upgrades of the deployment, the plan's together with
        `extra`, leave every requirement on or of a moved package holding.
        The plan's own upgrades already do, so only pairs that involve a
        package of `extra` are looked at."""
        state = self.state
        if not state.any_reqs:
            return True
        pkgs = dep.pkgs
        moved = self.moved.get(dep.id)
        allm = dict(moved) if moved else {}
        allm.update(extra)
        holders = state.graph(pkgs)[0]

        def eff(pkey):
            m = allm.get(pkey)
            if m is not None:
                return m[0]
            r = pkgs.get(pkey)
            return None if r is None else r[1]

        for pkey in extra:
            eco = pkey[0]
            # its own requirements, at the version it moves to
            for name, lo, hi in state.requires_of(pkey, allm[pkey][0]):
                v = eff((eco, name))
                if v is None or not lo <= v < hi:
                    return False
            # requirements on it, of what requires it at the version it will run
            name = pkey[1]
            vk = allm[pkey][0]
            for h in set(holders.get(pkey, ())).union(allm):
                if h == pkey:
                    continue
                hv = eff(h)
                for n2, lo, hi in state.requires_of(h, hv):
                    if n2 == name and not lo <= vk < hi:
                        return False
        return True

    def meets1(self, dep, pkey, vk, text):
        """`meets` for the one upgrade `pkey` -> `vk`, remembered while the
        deployment's upgrades in the plan stay the same."""
        key = (dep.id, pkey, vk)
        gen = self.gen.get(dep.id, 0)
        got = self.memo.get(key)
        if got is not None and got[0] == gen:
            return got[1]
        self.ops += HOLDS_COST
        ok = self.meets(dep, {pkey: (vk, text)})
        self.memo[key] = (gen, ok)
        return ok

    def allowed(self, dep, extra):
        return self.used + self.cost(extra) <= self.slots and self.meets(dep, extra)

    def full(self):
        return self.used >= self.slots


class ReferenceStrategy:
    name = "reference"

    def plan(self, state, day, slots, seed=None):
        """Return [(deployment_id, ecosystem, package, version text)] in the
        order added. `seed` is a _Plan that already holds upgrades (made by
        another strategy with the same checks): the walks go on from it."""
        if slots <= 0:
            return []
        dow = day % 7
        exposures = state.exposures
        refresh(state)
        cands = []
        add = cands.append
        shared = False         # some candidate is not plain: slots can be shared
        is_frozen = state.is_frozen
        acc = bool(state.acc)
        accepted = state.accepted_until
        for dep_id in state.dep_sorted:
            advs = state.dep_exps.get(dep_id)
            if not advs:
                continue
            dep = state.deps[dep_id]
            if dow not in dep.windows or is_frozen(dep_id, day):
                continue
            crit = dep.crit
            for adv_id in advs:
                if acc and accepted(dep_id, adv_id, day) is not None:
                    continue          # accepted on the plan's day: not owed, not counted
                e = exposures[(dep_id, adv_id)]
                adv = e.adv
                target = adv.fixc.get(e.version, MISS)
                if target is MISS:
                    target = fix_target(state, adv, e.vt, e.version)
                if target is None:
                    continue
                w = crit * adv.severity
                ed = adv.exploited_day
                if ed is not None and ed <= day:
                    w *= 10
                if day > e.fix_by:
                    w *= 5
                add((-w, dep_id, adv_id, e, target))
                if adv.pkey[0] != "plain":
                    shared = True
        # (deployment id, advisory id) is unique, so the tuples never compare further.
        # With plain packages only, the walk stops once the slots are taken: take the
        # candidates from a heap, which is much less than sorting them all.
        if shared:
            cands.sort()
            ordered = cands
        else:
            heapify(cands)
            ordered = _heap_order(cands)
        plan = seed if seed is not None else _Plan(state, slots)
        reqs = state.any_reqs
        blocked = []
        moved = plan.moved
        gen = plan.gen
        groups = plan.groups
        for _, dep_id, adv_id, e, target in ordered:
            pkey = e.adv.pkey
            mv = moved.get(dep_id)
            if mv is not None and pkey in mv:
                continue
            if plan.used >= slots:
                # slots are taken: only a non-plain package some upgrade of the
                # plan already moves can still be upgraded (to a version of that
                # group); with no such package nothing can ever be added
                if not groups:
                    return plan.chosen
                if pkey[0] == "plain" or pkey not in groups:
                    continue
            if reqs:
                plan.ops += 1
                if plan.ops > BUDGET:
                    return plan.chosen
            nf = plan.used < slots
            if not self._add_single(plan, e, target) and self._may_unblock(plan, pkey):
                # (deployment's upgrade count, slots were free) when it failed
                blocked.append((dep_id, e, target, gen.get(dep_id, 0) if nf else -1))
        while blocked:
            added = False
            rest = []
            plan.ops += len(blocked)
            if plan.ops > BUDGET:
                break
            for item in blocked:
                dep_id, e, target, g = item
                mv = moved.get(dep_id)
                if mv is not None and e.adv.pkey in mv:
                    continue
                # with a free slot only the deployment's own upgrades can change
                # the answer of a single upgrade, so one that failed before
                # with the same upgrades fails again
                if g >= 0 and g == gen.get(dep_id, 0) and plan.used < slots:
                    rest.append(item)
                    continue
                nf = plan.used < slots
                if self._add_single(plan, e, target):
                    added = True
                elif self._may_unblock(plan, e.adv.pkey):
                    rest.append((dep_id, e, target, gen.get(dep_id, 0) if nf else -1))
            blocked = rest
            if added:
                continue
            if not self._add_set(plan, blocked):
                break
        return plan.chosen

    # ----- one upgrade ---------------------------------------------------
    @staticmethod
    def _may_unblock(plan, pkey):
        """Whether an exposure of `pkey` that no upgrade closes now may be closed
        by a later one. With every slot taken only a plain upgrade (one more
        slot) or a non-plain one into no group of the plan never can."""
        if not plan.full():
            return True
        return pkey[0] != "plain" and pkey in plan.groups

    def _add_single(self, plan, e, target):
        """Add the oldest closing version rule 3 allows; True when one was."""
        dep = e.dep
        pkey = e.adv.pkey
        if plan.full():
            if pkey[0] == "plain" or pkey not in plan.groups:
                return False
            # only a version some deployment already moves this package to is free
            vt = e.vt
            adv = e.adv
            for vk in sorted(plan.groups[pkey]):
                if vk > vt and not adv.covers(vk):
                    plan.ops += 1
                    text = plan.groups_text[(pkey, vk)]
                    if plan.meets1(dep, pkey, vk, text):
                        plan.add(dep.id, {pkey: (vk, text)})
                        return True
            return False
        vk, text = target
        if plan.used + (1 if pkey[0] == "plain" or vk not in plan.groups.get(pkey, ()) else 0) <= plan.slots \
                and plan.meets1(dep, pkey, vk, text):
            plan.add(dep.id, {pkey: (vk, text)})
            return True
        first = True
        for vk, text in closing_versions(plan.state, e.adv, e.vt, e.version):
            if first:        # the oldest, tried above
                first = False
                continue
            plan.ops += 1
            extra = {pkey: (vk, text)}
            if plan.used + plan.cost(extra) <= plan.slots and plan.meets1(dep, pkey, vk, text):
                plan.add(dep.id, extra)
                return True
        return False

    # ----- a set of upgrades ---------------------------------------------
    def _add_set(self, plan, blocked):
        """Add, for the first exposure of `blocked` that some allowed set of
        upgrades of its deployment would close, such a set with the fewest
        upgrades; True when one was added."""
        state = plan.state
        for dep_id, e, target, _g in blocked:
            if plan.ops > BUDGET:
                return False
            dep = e.dep
            pkey = e.adv.pkey
            mv = plan.moved.get(dep_id)
            if mv is not None and pkey in mv:
                continue
            key = (dep_id, e.adv.id)
            g = plan.gen.get(dep_id, 0)
            if plan.setfail.get(key) == g:
                continue          # nothing to find until the deployment's upgrades change
            plan.ops += 1
            full = plan.used >= plan.slots
            if full and pkey[0] == "plain":
                continue
            targets = [(vk, text) for vk, text in closing_versions(state, e.adv, e.vt, e.version)
                       if not full or vk in plan.groups.get(pkey, ())]
            if not targets:
                continue
            plan.slotcut = False
            found = self._search(plan, dep, pkey, targets)
            if found is not None:
                plan.add(dep_id, found)
                return True
            if plan.ops <= BUDGET and not full and not plan.slotcut:
                plan.setfail[key] = g
        return False

    def _search(self, plan, dep, pkey, targets):
        """Fewest-upgrades set (as {package key: (order key, text)}) that
        moves `pkey` to one of `targets` (oldest first) and that rule 3 allows to
        be added to the plan together, or None. Among sets of that size, the one
        taking the fewest slots, then the first found."""
        running = dep.pkgs
        moved = plan.moved.get(dep.id, {})
        limit = 1
        while limit <= len(running):
            seen = set()
            sols = []
            plan.cut = False
            for vk, text in targets:
                self._dfs(plan, dep, {pkey: (vk, text)}, limit, running, moved, seen, sols)
                if plan.ops > BUDGET:
                    break
            if sols:
                best = None
                for cost, sol in sols:
                    if best is None or cost < best[0]:
                        best = (cost, sol)
                return best[1]
            if not plan.cut or plan.ops > BUDGET:
                return None
            limit += 1
        return None

    def _dfs(self, plan, dep, chosen, limit, running, moved, seen, sols):
        plan.ops += NODE_COST
        if plan.ops > BUDGET:
            return
        sig = frozenset((k, v[0]) for k, v in chosen.items())
        if sig in seen:
            return
        seen.add(sig)
        c = plan.cost(chosen)
        if plan.used + c > plan.slots:
            plan.slotcut = True
            return
        problem = self._unmet(plan, dep, chosen)
        if problem is None:
            sols.append((c, dict(chosen)))
            return
        if len(chosen) >= limit:
            plan.cut = True
            return
        holder, dkey, lo, hi = problem
        state = plan.state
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
            self._dfs(plan, dep, chosen, limit, running, moved, seen, sols)
            del chosen[pkg]

    def _unmet(self, plan, dep, chosen):
        """The first requirement left broken once `chosen` joins the plan's
        upgrades of the deployment: (holder, required package, lo, hi), or
        None. A requirement counts when its holder or its required package
        moves."""
        state = plan.state
        running = dep.pkgs
        moved = plan.moved.get(dep.id)
        allm = dict(moved) if moved else {}
        allm.update(chosen)

        def eff(pkey):
            m = allm.get(pkey)
            if m is not None:
                return m[0]
            r = running.get(pkey)
            return None if r is None else r[1]

        for holder in sorted(running):
            hv = eff(holder)
            for name, lo, hi in state.requires_of(holder, hv):
                dkey = (holder[0], name)
                if holder in allm or dkey in allm:
                    v = eff(dkey)
                    if v is None or not lo <= v < hi:
                        return holder, dkey, lo, hi
        return None


def _later_releases(state, pkey, vt):
    """Released, not yanked versions of `pkey` newer than `vt`, oldest first,
    as (order key, text)."""
    rel = state.releases.get(pkey)
    if rel is None:
        return []
    vers = rel.vers
    yanked = rel.yanked
    out = []
    from bisect import bisect_right
    for i in range(bisect_right(vers, vt), len(vers)):
        if vers[i] not in yanked:
            out.append((vers[i], rel.strs[i]))
    return out


def _heap_order(heap):
    while heap:
        yield heappop(heap)

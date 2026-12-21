"""Candidate strategy "net_new": upgrade to the release with the best net gain.

For each deployment whose windows include the plan's day and each package it
runs that has an open exposure, every released version newer than the one run
is a candidate. A candidate's net gain is the weight it closes (open exposures
of that deployment and package whose advisory ranges do not contain it, with
their weights on the plan's day, spec section 11) minus the weight it newly
opens (advisories of the package that are not open on the deployment and whose
ranges contain it, weighed as the deployment would carry them: criticality x
severity x exploited factor, not overdue). Only candidates that close at least
one open exposure count (section 1, rule 4). The best net gain wins and a tie
goes to the NEWER release; the deployment gets one upgrade per package. The
upgrades are ranked by net gain, highest first, then lower deployment_id, lower
package; the first `slots` are the plan. Every deployment+package with a
closing candidate is ranked, so a plan is short of `slots` only when no further
closing upgrade exists (rule 4).

Cost is counted in operations, never by the clock: past BUDGET operations, or
when more than MAX_EXPOSURES exposures are open, the whole plan is answered by
the reference strategy. The count depends only on the state, so the same state
always gives the same answer.
"""
from bisect import bisect_left, bisect_right

from .reference import ReferenceStrategy
from ..versions import NEG_INF, POS_INF

BUDGET = 500000
MAX_EXPOSURES = 250000

_REFERENCE = ReferenceStrategy()


class _OverBudget(Exception):
    pass


class _Segments:
    """Maximal runs of releases of one package covered by the same advisories."""
    __slots__ = ("starts", "ends", "covers", "cost")


def _segments(state, package, rel):
    cache = state.__dict__.setdefault("_net_new_segments", {})
    advs = state.advs_by_pkg.get(package, ())
    gen = (len(rel.vers), len(advs))
    hit = cache.get(package)
    if hit is not None and hit[0] == gen:
        return hit[1]
    vers = rel.vers
    n = len(vers)
    events = {}
    cost = 1
    for adv in advs:
        for lo, hi in adv.ranges:
            s = 0 if lo == NEG_INF else bisect_left(vers, lo)
            e = n if hi == POS_INF else bisect_left(vers, hi)
            cost += 1
            if s < e:
                events.setdefault(s, []).append((adv.id, 1))
                if e < n:
                    events.setdefault(e, []).append((adv.id, -1))
    bounds = sorted(set(events) | {0})
    counts = {}
    active = set()
    starts, ends, covers = [], [], []
    for k, b in enumerate(bounds):
        for aid, delta in events.get(b, ()):
            c = counts.get(aid, 0) + delta
            counts[aid] = c
            if delta > 0:
                active.add(aid)
            elif c == 0:
                active.discard(aid)
        end = (bounds[k + 1] - 1) if k + 1 < len(bounds) else n - 1
        cover = frozenset(active)
        cost += 1 + len(cover)
        if covers and covers[-1] == cover:
            ends[-1] = end
        else:
            starts.append(b)
            ends.append(end)
            covers.append(cover)
    seg = _Segments()
    seg.starts, seg.ends, seg.covers, seg.cost = starts, ends, covers, cost
    cache[package] = (gen, seg)
    return seg


class NetNewStrategy:
    name = "net_new"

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
        dow = day % 7
        exposures = state.exposures
        advs = state.advs
        base = {}          # advisory id -> severity x exploited factor
        pkg_seg = {}       # package -> _Segments (charged once per plan)
        keyed = {}         # (package, segment index) -> (best_net, best_idx, cands)
        spent = 0
        entries = []

        def b(aid):
            v = base.get(aid)
            if v is None:
                adv = advs[aid]
                ed = adv.exploited_day
                v = adv.severity * (10 if ed is not None and ed <= day else 1)
                base[aid] = v
            return v

        for dep_id in state.dep_sorted:
            if not state.dep_exps.get(dep_id):
                continue
            dep = state.deps[dep_id]
            if dow not in dep.windows:
                continue
            crit = dep.crit
            for package in dep.pkgs:
                rel = state.releases.get(package)
                if rel is None:
                    continue
                seg = pkg_seg.get(package)
                if seg is None:
                    # Charged by a bound on the work, before doing it, so the
                    # charge is the same whether or not the segments are cached.
                    nadv = len(state.advs_by_pkg.get(package, ()))
                    nr = sum(len(a.ranges) for a in state.advs_by_pkg.get(package, ()))
                    spent += (min(len(rel.vers), 2 * nr) + 1) * (nadv + 1) + nr
                    if spent > BUDGET:
                        raise _OverBudget()
                    seg = pkg_seg[package] = _segments(state, package, rel)
                vt = state.runners[package][dep_id][1]
                vidx = bisect_left(rel.vers, vt)
                si = bisect_right(seg.starts, vidx) - 1
                open_ids = seg.covers[si]
                if not open_ids:
                    continue
                spent += len(open_ids)
                if spent > BUDGET:
                    raise _OverBudget()
                key = (package, si)
                info = keyed.get(key)
                if info is None:
                    best_net, best_idx = None, -1
                    cands = []
                    for sj in range(len(seg.covers) - 1, si, -1):
                        cover = seg.covers[sj]
                        closed = open_ids - cover
                        spent += len(open_ids) + len(cover)
                        if spent > BUDGET:
                            raise _OverBudget()
                        if not closed:
                            continue
                        net = sum([b(a) for a in closed]) - sum([b(a) for a in cover - open_ids])
                        cands.append((net, seg.ends[sj], closed))
                        if best_net is None or net > best_net:
                            best_net, best_idx = net, seg.ends[sj]
                        if spent > BUDGET:
                            raise _OverBudget()
                    info = keyed[key] = (best_net, best_idx, cands)
                best_net, best_idx, cands = info
                if best_net is None:
                    continue
                overdue = [a for a in open_ids if day > exposures[(dep_id, a)].fix_by]
                if not overdue:
                    net, idx = best_net, best_idx
                else:
                    spent += len(cands) * (len(overdue) + 1)
                    if spent > BUDGET:
                        raise _OverBudget()
                    ov = frozenset(overdue)
                    net, idx = None, -1
                    for cnet, cidx, closed in cands:
                        total = cnet + 4 * sum([b(a) for a in ov & closed])
                        if net is None or total > net:
                            net, idx = total, cidx
                entries.append((-(net * crit), dep_id, package, rel.strs[idx]))
        entries.sort()
        return [(d, p, v) for _, d, p, v in entries[:slots]]

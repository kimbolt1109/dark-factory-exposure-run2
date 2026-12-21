"""Candidate strategy "net_new" for stage 2: the stage-1 idea with slots.

For each deployment whose windows include the plan's day (and that is not
frozen that day) and each package it runs that has an open exposure, every
released, not yanked version newer than the one run is a candidate. A
candidate's net gain is the weight it closes (open exposures of that
deployment and package whose advisory ranges do not contain it, weighed on the
plan's day, spec section 11) minus the weight it newly opens (advisories of the
package that are not open on the deployment and whose ranges contain it, weighed
as the deployment would carry them: criticality x severity x exploited factor,
not overdue). Only candidates that close at least one open exposure count. The
best net gain wins and a tie goes to the NEWER release; one upgrade per
deployment and package, naming the release as released.

The upgrades are ranked by net gain, highest first, then lower deployment_id,
lower package key. Slots are counted as the plans count them: one slot per
upgrade of a plain package, one slot per (package, version) of any other
ecosystem however many deployments move to it. The ranked upgrades are taken
while the slots allow (an upgrade into a group already in the plan costs
nothing). Deployments left out then join a group already in the plan of the same
package, at the best such version, when that gains weight. So the plan is short
of `slots` only when every deployment and package with a closing upgrade is in it
(rule 4).

Cost is counted in operations, never by the clock: past BUDGET operations, or
when more than MAX_EXPOSURES exposures are open, the whole plan is answered by
the reference strategy. The count depends only on the state, so the same state
always gives the same answer.
"""
from bisect import bisect_left, bisect_right

from .reference import ReferenceStrategy
from ..eco import NEG_INF, POS_INF

BUDGET = 350000
MAX_EXPOSURES = 250000

_REFERENCE = ReferenceStrategy()


class _OverBudget(Exception):
    pass


class _Segments:
    """Maximal runs of releases of one package covered by the same advisories."""
    __slots__ = ("starts", "ends", "covers")


def _segments(state, pkey, rel):
    cache = state.__dict__.setdefault("_net_new_segments", {})
    advs = state.advs_by_pkg.get(pkey, ())
    gen = (len(rel.vers), len(advs))
    hit = cache.get(pkey)
    if hit is not None and hit[0] == gen:
        return hit[1]
    vers = rel.vers
    n = len(vers)
    events = {}
    for adv in advs:
        for lo, hi in adv.ranges:
            s = 0 if lo == NEG_INF else bisect_left(vers, lo)
            e = n if hi == POS_INF else bisect_left(vers, hi)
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
        if covers and covers[-1] == cover:
            ends[-1] = end
        else:
            starts.append(b)
            ends.append(end)
            covers.append(cover)
    seg = _Segments()
    seg.starts, seg.ends, seg.covers = starts, ends, covers
    cache[pkey] = (gen, seg)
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
        pkg_seg = {}       # package key -> _Segments
        keyed = {}         # (pkey, first newer release, open ids, overdue ids) -> best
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

        def best_of(rel, seg, vlo, open_ids, overdue):
            """(net, release index) of the best closing candidate, or None."""
            vers = rel.vers
            yanked = rel.yanked
            best_net, best_idx = None, -1
            for sj in range(len(seg.covers) - 1, -1, -1):
                end = seg.ends[sj]
                if end < vlo:
                    break
                cover = seg.covers[sj]
                closed = open_ids - cover
                if not closed:
                    continue
                lo = max(seg.starts[sj], vlo)
                idx = end
                while idx >= lo and vers[idx] in yanked:
                    idx -= 1
                if idx < lo:
                    continue
                net = (sum([b(a) for a in closed])
                       + 4 * sum([b(a) for a in overdue & closed])
                       - sum([b(a) for a in cover - open_ids]))
                if best_net is None or net > best_net:
                    best_net, best_idx = net, idx
            return None if best_net is None else (best_net, best_idx)

        for dep_id in state.dep_sorted:
            dep_advs = state.dep_exps.get(dep_id)
            if not dep_advs:
                continue
            dep = state.deps[dep_id]
            if dow not in dep.windows or state.is_frozen(dep_id, day):
                continue
            crit = dep.crit
            by_pkg = {}
            for adv_id in dep_advs:
                e = exposures[(dep_id, adv_id)]
                by_pkg.setdefault(e.adv.pkey, []).append(e)
            spent += len(dep_advs)
            if spent > BUDGET:
                raise _OverBudget()
            for pkey in sorted(by_pkg):
                rel = state.releases.get(pkey)
                if rel is None:
                    continue
                vt = dep.pkgs[pkey][1]
                vlo = bisect_right(rel.vers, vt)
                if vlo >= len(rel.vers):
                    continue
                exps = by_pkg[pkey]
                open_ids = frozenset([e.adv.id for e in exps])
                overdue = frozenset([e.adv.id for e in exps if day > e.fix_by])
                key = (pkey, vlo, open_ids, overdue)
                if key in keyed:
                    res = keyed[key]
                else:
                    seg = pkg_seg.get(pkey)
                    if seg is None:
                        seg = pkg_seg[pkey] = _segments(state, pkey, rel)
                        nr = sum(len(a.ranges) for a in state.advs_by_pkg.get(pkey, ()))
                        spent += (len(rel.vers) + 2 * nr) * 2 + 1
                    # charged by a bound on the work, before doing it
                    spent += len(seg.covers) * (len(open_ids) + 2) + 1
                    if spent > BUDGET:
                        raise _OverBudget()
                    res = keyed[key] = best_of(rel, seg, vlo, open_ids, overdue)
                if res is None:
                    continue
                net, idx = res
                entries.append((-(net * crit), dep_id, pkey, rel.vers[idx],
                                rel.strs[idx], open_ids, overdue, vlo, crit))
        entries.sort()
        chosen = []
        used = 0
        groups = {}        # package key -> {release index key: text} of shared slots
        skipped = []
        for ent in entries:
            _, dep_id, pkey, vk, text = ent[:5]
            plain = pkey[0] == "plain"
            joins = not plain and vk in groups.get(pkey, ())
            if joins:
                chosen.append((dep_id, pkey[0], pkey[1], text))
            elif used < slots:
                used += 1
                chosen.append((dep_id, pkey[0], pkey[1], text))
                if not plain:
                    groups.setdefault(pkey, {})[vk] = text
            else:
                skipped.append(ent)
        # Rule 4 and free riders: a deployment left out joins a group of the
        # same package already in the plan when that gains weight.
        for _, dep_id, pkey, _vk, _text, open_ids, overdue, vlo, crit in skipped:
            g = groups.get(pkey)
            if not g:
                continue
            rel = state.releases[pkey]
            seg = pkg_seg[pkey]
            best_net, best_text = None, None
            for gk in sorted(g):
                idx = bisect_left(rel.vers, gk)
                if idx < vlo:
                    continue
                cover = seg.covers[bisect_right(seg.starts, idx) - 1]
                closed = open_ids - cover
                if not closed:
                    continue
                spent += len(open_ids) + len(cover)
                if spent > BUDGET:
                    raise _OverBudget()
                net = (sum([b(a) for a in closed])
                       + 4 * sum([b(a) for a in overdue & closed])
                       - sum([b(a) for a in cover - open_ids]))
                if best_net is None or net >= best_net:
                    best_net, best_text = net, g[gk]
            if best_net is not None and best_net > 0:
                chosen.append((dep_id, pkey[0], pkey[1], best_text))
        return chosen

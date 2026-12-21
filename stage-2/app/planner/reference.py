"""Reference planning strategy: the stage-2 starting policy.

The policy of stage 1 section 14 with every package in its ecosystem, versions
in the ecosystem's order, upgrades of one non-plain package to one version
sharing a slot, no frozen deployment on the plan's day and no yanked release.

List each open exposure on a deployment whose windows include the plan's day
(and that is not frozen that day) and which some released, not yanked version
newer than the one run would close. Rank by weight on that day, highest first;
on a tie the lower deployment_id, then the lower advisory_id. Walk the list:
if the plan has no upgrade yet for the deployment and package, move it to the
oldest version that closes the exposure and leaves the plan's upgrades taking
at most `slots` slots; an exposure that no such version closes is passed over
and the walk goes on to the end of the list. The upgrade names the release as
it was released.
"""
from .fixtarget import fix_target, joinable


class ReferenceStrategy:
    name = "reference"

    def plan(self, state, day, slots):
        """Return [(deployment_id, ecosystem, package, version text)] in the
        order added."""
        if slots <= 0:
            return []
        dow = day % 7
        exposures = state.exposures
        cache = state.fix_cache
        gens = {k: rel.gen() for k, rel in state.releases.items()}
        cands = []
        for dep_id in state.dep_sorted:
            advs = state.dep_exps.get(dep_id)
            if not advs:
                continue
            dep = state.deps[dep_id]
            if dow not in dep.windows or state.is_frozen(dep_id, day):
                continue
            crit = dep.crit
            for adv_id in advs:
                e = exposures[(dep_id, adv_id)]
                adv = e.adv
                hit = cache.get((adv_id, e.version))
                if hit is not None and hit[0] == gens.get(adv.pkey):
                    target = hit[1]
                else:
                    target = fix_target(state, adv, e.vt, e.version)
                if target is None:
                    continue
                w = crit * adv.severity
                ed = adv.exploited_day
                if ed is not None and ed <= day:
                    w *= 10
                if day > e.fix_by:
                    w *= 5
                cands.append((-w, dep_id, adv_id, target))
        cands.sort()
        chosen = []
        seen = set()
        used = 0
        groups = {}   # package key -> {version key: text} of shared slots
        for _, dep_id, adv_id, target in cands:
            e = exposures[(dep_id, adv_id)]
            pkey = e.adv.pkey
            if (dep_id, pkey) in seen:
                continue
            if used < slots:
                tkey, ttext = target
            else:
                g = groups.get(pkey)
                if not g:
                    if not groups:
                        break
                    continue
                tkey = joinable(state, e.adv, e.vt, g)
                if tkey is None:
                    continue
                ttext = g[tkey]
            seen.add((dep_id, pkey))
            chosen.append((dep_id, pkey[0], pkey[1], ttext))
            if pkey[0] == "plain":
                used += 1
            else:
                g = groups.setdefault(pkey, {})
                if tkey not in g:
                    g[tkey] = ttext
                    used += 1
        return chosen

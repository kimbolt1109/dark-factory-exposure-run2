"""Reference planning strategy: the starting policy of spec section 14.

List each open exposure on a deployment whose windows include the plan's day
and which some released version newer than the one run would close. Rank by
weight on that day, highest first; on a tie the lower deployment_id, then the
lower advisory_id. Take them in order; if the plan has no upgrade yet for that
deployment and package, add one to the oldest released version newer than the
one run that lies outside every range of the advisory. Stop at `slots`
upgrades or when the list ends.
"""
from .fixtarget import fix_target


class ReferenceStrategy:
    name = "reference"

    def plan(self, state, day, slots):
        """Return [(deployment_id, package, version_text)] in the order added."""
        if slots <= 0:
            return []
        dow = day % 7
        exposures = state.exposures
        cands = []
        for dep_id in state.dep_sorted:
            advs = state.dep_exps.get(dep_id)
            if not advs:
                continue
            dep = state.deps[dep_id]
            if dow not in dep.windows:
                continue
            crit = dep.crit
            for adv_id in advs:
                e = exposures[(dep_id, adv_id)]
                target = fix_target(state, e.adv, e.vt)
                if target is None:
                    continue
                adv = e.adv
                w = crit * adv.severity
                ed = adv.exploited_day
                if ed is not None and ed <= day:
                    w *= 10
                if day > e.fix_by:
                    w *= 5
                cands.append((-w, dep_id, adv_id, adv.package, target))
        cands.sort()
        chosen = []
        seen = set()
        for _, dep_id, _adv_id, package, target in cands:
            key = (dep_id, package)
            if key in seen:
                continue
            seen.add(key)
            chosen.append((dep_id, package, target))
            if len(chosen) >= slots:
                break
        return chosen

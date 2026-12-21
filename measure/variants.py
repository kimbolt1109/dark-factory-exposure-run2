"""Candidate planning strategies, tried in the measurement's in-memory model only.

Each uses only what the service knows at plan time: open exposures, the released versions,
advisories, criticality, exploit flags and fix-by days. Rule 3 and rule 4 are kept: after the
chosen upgrades, the slots are filled with any other upgrade that closes an open exposure.

  net_old    one upgrade per deployment+package to the release (newer than the one run) with the
             most weight closed minus weight opened on that day; ties to the older release;
             upgrades ranked by that net gain.
  net_new    as net_old, ties to the newer release.
  defer_old  as net_old for the target, ranked by the weight lost until the deployment's next
             window day (a weekly deployment waits up to 7 days; an every-day one, 1).
"""
from __future__ import annotations

from refsvc import RefService, inside, ver


class VariantService(RefService):
    strategy = "reference"

    def __init__(self, strategy: str = "reference"):
        super().__init__()
        self.strategy = strategy

    def w(self, crit, adv, day, due=None):
        exploited = adv["exploited_day"] is not None and adv["exploited_day"] <= day
        late = due is not None and day > due
        return crit * adv["severity"] * (10 if exploited else 1) * (5 if late else 1)

    def span(self, deployment_id, day):
        """Days until the deployment's next window after `day` (1 when tomorrow is one)."""
        windows = self.deps[deployment_id]["windows"]
        return next(n for n in range(1, 8) if (day + n) % 7 in windows)

    def plan(self, day, slots):
        if self.strategy == "reference":
            return super().plan(day, slots)
        groups: dict = {}
        for key, e in self.exposures.items():
            d = self.deps[key[0]]
            if day % 7 in d["windows"]:
                groups.setdefault((key[0], e["package"]), []).append(key)
        scored = []
        for (deployment_id, package), keys in groups.items():
            crit = self.deps[deployment_id]["criticality"]
            running = ver(self.exposures[keys[0]]["version"])
            open_ids = {k[1] for k in keys}
            pkg_adv = [self.advisories[a] for a in self.by_package.get(package, ())]
            best = None
            for vt, text in self.releases.get(package, ()):
                if vt <= running:
                    continue
                closed = sum(self.weight(k, day) for k in keys
                             if not inside(vt, self.advisories[k[1]]["ranges"]))
                n_closed = sum(1 for k in keys
                               if not inside(vt, self.advisories[k[1]]["ranges"]))
                if n_closed == 0:
                    continue
                opened = sum(self.w(crit, a, day) for a in pkg_adv
                             if a["advisory_id"] not in open_ids and inside(vt, a["ranges"]))
                net = closed - opened
                better = best is None or net > best[0] or (
                    net == best[0] and self.strategy == "net_new")
                if better:
                    best = (net, text, vt)
            if best is None:
                continue
            net, text, vt = best
            if self.strategy.startswith("defer"):
                n = self.span(deployment_id, day)
                lost = 0
                for k in keys:
                    a, e = self.advisories[k[1]], self.exposures[k]
                    if inside(vt, a["ranges"]):
                        continue
                    lost += sum(self.w(crit, a, day + t, e["fix_by"]) for t in range(n))
                rank = lost - 0   # opened exposures ignored in the ranking
            else:
                rank = net
            scored.append((-rank, deployment_id, package, text))
        scored.sort()
        return [{"deployment_id": d, "package": p, "version": v}
                for _, d, p, v in scored[:slots]]

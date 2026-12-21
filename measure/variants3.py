"""Stage 3 strategies in the in-memory model.

  reference  the stage 3 starting policy (single upgrades in weight order, then sets).
  net        stage 1/2's net-gain idea under rule 3: repeatedly add the single upgrade, allowed
             by rule 3 against the plan so far and by the slots, with the most weight closed
             minus weight newly opened (ties to the newer version, then lower deployment and
             package); when no single upgrade is allowed, the reference's set step. Free slots
             are still filled (rule 4), because the loop only ends when nothing is allowed.
"""
from refsvc2 import inside
from refsvc3 import Ref3Service


def service_for(strategy: str):
    return NetService(strategy) if strategy == "net" else Ref3Service(strategy)


class NetService(Ref3Service):
    def plan(self, day, slots):
        groups = {}
        for key, e in self.eligible(day):
            groups.setdefault((key[0], (e["eco"], e["package"])), []).append(key)
        ranked = sorted(((-self.weight(k, day), k[0], k[1]) for k, _ in self.eligible(day)))
        plan, done = [], {}

        def moves_of(deployment_id):
            return {pk: (t, vk) for d, pk, vk, t in plan if d == deployment_id}

        def add(deployment_id, pk, vk, text):
            plan.append((deployment_id, pk, vk, text))
            done.setdefault(deployment_id, set()).add(pk)

        def w_new(crit, a):
            exploited = a["exploited_day"] is not None and a["exploited_day"] <= day
            return crit * a["severity"] * (10 if exploited else 1)

        def best_single():
            best = None
            for (deployment_id, pk), keys in groups.items():
                if pk in done.get(deployment_id, ()):
                    continue
                crit = self.deps[deployment_id]["criticality"]
                run = self.deps[deployment_id]["run"][pk][1]
                open_ids = {k[1] for k in keys}
                advisories = [self.advisories[a] for a in self.by_package.get(pk, ())]
                gone = self.yanked.get(pk, ())
                moves = moves_of(deployment_id)
                pick = None
                for vk, text in self.releases.get(pk, {}).items():
                    if vk <= run or vk in gone:
                        continue
                    closed = [k for k in keys if not inside(
                        pk[0], vk, self.advisories[k[1]]["ranges"])]
                    if not closed:
                        continue
                    trial = [(d, p, v) for d, p, v, _ in plan] + [(deployment_id, pk, vk)]
                    if self.slots_of(trial) > slots:
                        continue
                    if self.broken(deployment_id, {**moves, pk: (text, vk)}):
                        continue
                    net = sum(self.weight(k, day) for k in closed) - sum(
                        w_new(crit, a) for a in advisories
                        if a["advisory_id"] not in open_ids and inside(pk[0], vk, a["ranges"]))
                    if pick is None or (net, vk) > (pick[0], pick[1]):
                        pick = (net, vk, text)
                if pick is not None:
                    cand = (-pick[0], deployment_id, pk)
                    if best is None or cand < best[0]:
                        best = (cand, deployment_id, pk, pick[1], pick[2])
            return best

        tried = set()
        while True:
            best = best_single()
            if best is not None:
                _, deployment_id, pk, vk, text = best
                add(deployment_id, pk, vk, text)
                continue
            added = False
            for _, deployment_id, advisory_id in ranked:
                e = self.exposures[(deployment_id, advisory_id)]
                if (e["eco"], e["package"]) in done.get(deployment_id, ()):
                    continue
                ck = (deployment_id, advisory_id, len(plan))
                if ck in tried:
                    continue
                chosen = self.find_set(deployment_id, (deployment_id, advisory_id), e, plan, slots,
                                       done.get(deployment_id, set()), moves_of(deployment_id))
                if not chosen:
                    tried.add(ck)
                    continue
                for pk, (vk, text) in chosen.items():
                    add(deployment_id, pk, vk, text)
                added = True
                break
            if not added:
                break
        return [{"deployment_id": d, "ecosystem": pk[0], "package": pk[1], "version": t}
                for d, pk, vk, t in plan]

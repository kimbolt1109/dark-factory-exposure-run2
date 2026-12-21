"""Stage 2 candidate strategies, tried in the in-memory model only (see refsvc2).

All use only what the service knows at plan time and keep rules 3 and 4 (slots counted with
sharing): after the chosen upgrades, free slots are filled with any other closing upgrade.

  port    stage 1's net_new idea with slot accounting: per deployment+package the released,
          not yanked, newer version with the most weight closed minus weight newly opened
          (ties to the newer); rank by that net; take in order while the slots allow (an
          upgrade joining a group already in the plan costs nothing).
  group   greedy by slot: repeatedly open the slot (one plain upgrade, or one non-plain
          package+version shared by many deployments) whose deployments gain most in total;
          every deployment with a positive net gain at that version joins it.
  group_strict   as group, but a deployment joins only at the version that is its own best.
"""
from refsvc2 import Ref2Service, inside, w2


def service_for(strategy: str):
    return Variant2Service(strategy)


class Variant2Service(Ref2Service):
    def plan(self, day, slots):
        if self.strategy == "reference":
            return self.plan_reference(day, slots)
        items = self.items(day)
        if self.strategy == "port":
            return self.finish(day, slots, *self.take_port(items, slots), items)
        strict = self.strategy == "group_strict"
        return self.finish(day, slots, *self.take_group(items, slots, strict), items)

    # ---- candidates ------------------------------------------------------------------
    def w_new(self, crit, a, day):
        exploited = a["exploited_day"] is not None and a["exploited_day"] <= day
        return crit * a["severity"] * (10 if exploited else 1)

    def items(self, day):
        """{(deployment, pk): {version key: (net, text)}} for every upgradable pair."""
        groups: dict = {}
        for key, e in self.eligible(day):
            groups.setdefault((key[0], (e["eco"], e["package"])), []).append(key)
        out = {}
        for (deployment_id, pk), keys in groups.items():
            crit = self.deps[deployment_id]["criticality"]
            run = self.deps[deployment_id]["run"][pk][1]
            open_ids = {k[1] for k in keys}
            advisories = [self.advisories[a] for a in self.by_package.get(pk, ())]
            gone = self.yanked.get(pk, ())
            cands = {}
            for vk, text in self.releases.get(pk, {}).items():
                if vk <= run or vk in gone:
                    continue
                closed = [k for k in keys if not inside(
                    pk[0], vk, self.advisories[k[1]]["ranges"])]
                if not closed:
                    continue
                gain = sum(self.weight(k, day) for k in closed)
                opened = sum(self.w_new(crit, a, day) for a in advisories
                             if a["advisory_id"] not in open_ids
                             and inside(pk[0], vk, a["ranges"]))
                cands[vk] = (gain - opened, text)
            if cands:
                out[(deployment_id, pk)] = cands
        return out

    # ---- strategies ------------------------------------------------------------------
    def take_port(self, items, slots):
        best = {}
        for pair, cands in items.items():
            vk = max(cands, key=lambda v: (cands[v][0], v))     # most net, newer on ties
            best[pair] = (cands[vk][0], vk, cands[vk][1])
        order = sorted(best, key=lambda p: (-best[p][0], p[0], p[1]))
        taken, groups, used = {}, set(), 0
        for pair in order:
            net, vk, text = best[pair]
            group = (pair[1], vk) if pair[1][0] != "plain" else None
            cost = 0 if group is not None and group in groups else 1
            if used + cost <= slots:
                used += cost
                if group is not None:
                    groups.add(group)
                taken[pair] = (vk, text)
        return taken, groups, used

    def take_group(self, items, slots, strict):
        best = {p: max(v[0] for v in c.values()) for p, c in items.items()}
        taken, groups, used = {}, set(), 0
        while used < slots:
            value = {}
            for pair, cands in items.items():
                if pair in taken:
                    continue
                for vk, (net, text) in cands.items():
                    if net <= 0 or (strict and net < best[pair]):
                        continue
                    key = (pair[1], vk) if pair[1][0] != "plain" else (pair[1], vk, pair[0])
                    value[key] = value.get(key, 0) + net
            if not value:
                break
            pick = max(value, key=lambda k: (value[k], k[0], k[1], k[2:]))
            pk, vk = pick[0], pick[1]
            for pair, cands in items.items():
                if pair in taken or pair[1] != pk or vk not in cands:
                    continue
                if pk[0] == "plain" and pair[0] != pick[2]:
                    continue
                net, text = cands[vk]
                if net > 0 and not (strict and net < best[pair]):
                    taken[pair] = (vk, text)
            if pk[0] != "plain":
                groups.add((pk, vk))
            used += 1
        return taken, groups, used

    def finish(self, day, slots, taken, groups, used, items):
        """Rule 4 and free riders. Walk the exposures in the reference order; a deployment
        not yet in the plan joins a group already planned when that gains weight; while slots
        remain it takes its best version (joining a planned group when that is the best)."""
        ranked = sorted(((-self.weight(k, day), k[0], k[1]) for k, _ in self.eligible(day)))
        for _, deployment_id, advisory_id in ranked:
            e = self.exposures[(deployment_id, advisory_id)]
            pk = (e["eco"], e["package"])
            pair = (deployment_id, pk)
            if pair in taken or pair not in items:
                continue
            cands = items[pair]
            options = [vk for vk in cands
                       if (pk[0] != "plain" and (pk, vk) in groups) or used < slots]
            if not options:
                continue
            vk = max(options, key=lambda v: (cands[v][0], v))
            joins = pk[0] != "plain" and (pk, vk) in groups
            if not joins and used >= slots:
                continue
            if cands[vk][0] <= 0 and used >= slots:
                continue
            taken[pair] = (vk, cands[vk][1])
            if not joins:
                used += 1
                if pk[0] != "plain":
                    groups.add((pk, vk))
        return [{"deployment_id": pair[0], "ecosystem": pair[1][0], "package": pair[1][1],
                 "version": taken[pair][1]} for pair in sorted(taken)]

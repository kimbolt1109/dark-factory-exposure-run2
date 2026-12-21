"""In-memory model of the stage 3 service with the stage 3 starting policy (reference strategy).

Adds to the stage 2 model: `requires` on releases, `via` on exposures, rules 3 and 4 with
requirements (the set step), and reads of the past (`as_of`) on exposures, summary and
deployments. Same interface as the supplied simulator's `Http`.
"""
from __future__ import annotations

from refsvc2 import Ref2Service, Refused, inside, w2


class Ref3Service(Ref2Service):
    def cleared(self) -> None:
        super().cleared()
        self.reqs: dict[tuple, dict] = {}     # (eco, pkg) -> {order key: [(dep pk, range)]}
        self.snaps: dict[int, dict] = {}      # day -> state at the end of the days from it on
        self.via_cache: dict[str, dict] = {}
        self.initial: dict = {}
        self.rev, self.live_rev, self.live = 0, -1, None

    def reset(self, body: dict) -> None:
        super().reset(body)
        self.initial = self.capture()

    # ---- requirements and via ----------------------------------------------------------
    def needs(self, pk, vk):
        return self.reqs.get(pk, {}).get(vk, ())

    def tops(self, run: dict) -> dict:
        """{pk: sorted names of top-level packages reaching it} for running {pk: (text, vk)}."""
        edges = {pk: [d for d, _ in self.needs(pk, vk) if d in run] for pk, (_, vk) in run.items()}
        required = {d for found in edges.values() for d in found}
        via = {pk: set() for pk in run}
        for top in sorted(set(run) - required):
            seen, stack = set(), [top]
            while stack:
                pk = stack.pop()
                if pk not in seen:
                    seen.add(pk)
                    via[pk].add(top[1])
                    stack.extend(edges[pk])
        return {pk: sorted(names) for pk, names in via.items()}

    def via_of(self, deployment_id):
        cached = self.via_cache.get(deployment_id)
        if cached is None:
            cached = self.via_cache[deployment_id] = self.tops(self.deps[deployment_id]["run"])
        return cached

    # ---- state capture for reads of the past ---------------------------------------------
    def capture(self) -> dict:
        deps = {i: (d["criticality"], list(d["windows"]), dict(d["run"]), d["last_scan_day"])
                for i, d in self.deps.items()}
        vias = {i: self.tops(d[2]) for i, d in deps.items()}
        exps = {k: (e["eco"], e["package"], e["version"], e["opened_day"], e["fix_by"],
                    vias[k[0]][(e["eco"], e["package"])]) for k, e in self.exposures.items()}
        return {"deps": deps, "exps": exps}

    def state_at(self, as_of):
        if as_of is None or as_of >= self.day:
            if self.live_rev != self.rev:
                self.live, self.live_rev = self.capture(), self.rev
            return self.live
        usable = [d for d in self.snaps if d <= as_of]
        return self.snaps[max(usable)] if usable else self.initial

    def row(self, key, e, as_of):
        eco, package, version, opened, due, via = e
        a = self.advisories[key[1]]
        return {"deployment_id": key[0], "advisory_id": key[1], "ecosystem": eco,
                "package": package, "version": version, "opened_day": opened, "fix_by": due,
                "exploited": a["exploited_day"] is not None and a["exploited_day"] <= as_of,
                "overdue": as_of > due, "via": via}

    # ---- reads -----------------------------------------------------------------------------
    def _get(self, path, params):
        as_of = params.get("as_of")
        if as_of is None:
            as_of_day = self.day
        else:
            as_of_day = int(as_of)
        state = self.state_at(as_of_day)
        if path == "/exposures":
            rows = sorted(state["exps"])
            if params.get("deployment_id"):
                rows = [k for k in rows if k[0] == params["deployment_id"]]
            if params.get("ecosystem"):
                rows = [k for k in rows if state["exps"][k][0] == params["ecosystem"]]
            if params.get("after"):
                after = tuple(params["after"].split("/"))
                rows = [k for k in rows if k > after]
            limit = int(params.get("limit", 100))
            return {"exposures": [self.row(k, state["exps"][k], as_of_day) for k in rows[:limit]],
                    "has_more": len(rows) > limit}
        if path == "/summary":
            shown = [self.row(k, e, as_of_day) for k, e in state["exps"].items()]
            risk = 0
            for k, e in state["exps"].items():
                a = self.advisories[k[1]]
                exploited = a["exploited_day"] is not None and a["exploited_day"] <= as_of_day
                risk += (state["deps"][k[0]][0] * a["severity"] * (10 if exploited else 1)
                         * (5 if as_of_day > e[4] else 1))
            return {"day": as_of_day, "open_exposures": len(shown),
                    "overdue": sum(r["overdue"] for r in shown),
                    "exploited_open": sum(r["exploited"] for r in shown), "risk": risk}
        if path.startswith("/deployments/"):
            deployment_id = path.split("/")[2]
            crit, windows, run, last = state["deps"][deployment_id]
            return {"deployment": {
                "deployment_id": deployment_id, "team_id": self.deps[deployment_id]["team_id"],
                "criticality": crit, "windows": windows,
                "packages": [{"ecosystem": e, "package": p, "version": v[0]}
                             for (e, p), v in sorted(run.items())], "last_scan_day": last}}
        return super()._get(path, params)

    def shown(self, key):
        e = self.exposures[key]
        row = super().shown(key)
        row["via"] = self.via_of(key[0])[(e["eco"], e["package"])]
        return row

    # ---- writes ----------------------------------------------------------------------------
    def _post(self, path, token, body):
        pre = self.capture() if isinstance(body, dict) and body.get("day", 0) > self.day else None
        old = self.day
        self.rev += 1
        if path.startswith("/deployments/") and path.endswith("/scans"):
            self.via_cache.pop(path.split("/")[2], None)
        result = super()._post(path, token, body)
        if path == "/releases" and result[0] == 201:
            eco = body.get("ecosystem", "plain")
            vk = w2.order(eco, body["version"])
            self.reqs.setdefault((eco, body["package"]), {})[vk] = [
                ((eco, r["package"]), r["range"]) for r in body.get("requires", [])]
            result[1]["release"]["requires"] = body.get("requires", [])
        if pre is not None and self.day > old:
            self.snaps[old] = pre
        return result

    # ---- planning (stage 3 starting policy) ------------------------------------------------
    def hold(self, pk, vk, rng):
        return vk is not None and inside(pk[0], vk, [rng])

    def broken(self, deployment_id, moves):
        """First requirement on or of a package moved by `moves` {pk: (text, vk)} that does not
        hold once they are carried out, as (holder pk, required pk, range), or None."""
        run = {pk: vk for pk, (_, vk) in self.deps[deployment_id]["run"].items()}
        for pk, (_, vk) in moves.items():
            run[pk] = vk
        for pk, vk in run.items():
            for dep, rng in self.needs(pk, vk):
                if (pk in moves or dep in moves) and not self.hold(dep, run.get(dep), rng):
                    return pk, dep, rng
        return None

    @staticmethod
    def slots_of(upgrades):
        """Slots taken by [(deployment, pk, vk)]: plain one each, others shared per pk+vk."""
        plain = sum(1 for _, pk, _ in upgrades if pk[0] == "plain")
        return plain + len({(pk, vk) for _, pk, vk in upgrades if pk[0] != "plain"})

    def newer(self, deployment_id, pk, taken):
        run = self.deps[deployment_id]["run"]
        if pk not in run or pk in taken:
            return []
        gone = self.yanked.get(pk, ())
        return [(vk, t) for vk, t in sorted(self.releases.get(pk, {}).items())
                if vk > run[pk][1] and vk not in gone]

    def find_set(self, deployment_id, key, e, plan, slots, done_pks, existing):
        """Fewest upgrades of one deployment that rule 3 lets join the plan together and that
        close exposure `key`; None when there is none. Ties: fewest slots, then first found.
        Breadth first over sets, each set once; a broken requirement is mended by moving the
        required package into its range or the requiring one to a newer release."""
        pk0 = (e["eco"], e["package"])
        base_plain = sum(1 for _, pk, _, _ in plan if pk[0] == "plain")
        base_groups = {(pk, vk) for _, pk, vk, _ in plan if pk[0] != "plain"}

        def cost(chosen):
            plain = sum(1 for pk in chosen if pk[0] == "plain")
            groups = {(pk, vk) for pk, (vk, _) in chosen.items() if pk[0] != "plain"}
            return base_plain + plain + len(base_groups | groups)

        level, seen = [], set()
        for vk, t in self.closers(key, e):
            chosen = {pk0: (vk, t)}
            fz = frozenset((pk, v) for pk, (v, _) in chosen.items())
            if fz not in seen:
                seen.add(fz)
                level.append(chosen)
        for _ in range(8):
            if not level:
                return None
            solutions, nxt = [], []
            for chosen in level:
                if cost(chosen) > slots:
                    continue
                problem = self.broken(deployment_id, {**existing, **{
                    pk: (t, vk) for pk, (vk, t) in chosen.items()}})
                if problem is None:
                    solutions.append(chosen)
                    continue
                holder, dep, rng = problem
                taken = set(chosen) | done_pks
                options = [(dep, vk, t) for vk, t in self.newer(deployment_id, dep, taken)
                           if self.hold(dep, vk, rng)]
                options += [(holder, vk, t) for vk, t in self.newer(deployment_id, holder, taken)]
                for pk, vk, t in options:
                    grown = {**chosen, pk: (vk, t)}
                    fz = frozenset((p, v) for p, (v, _) in grown.items())
                    if fz not in seen:
                        seen.add(fz)
                        nxt.append(grown)
            if solutions:
                return min(solutions, key=cost)
            level = nxt
        return None

    def plan(self, day, slots):
        return self.plan_reference(day, slots)

    def plan_reference(self, day, slots):
        ranked = sorted(((-self.weight(k, day), k[0], k[1]) for k, _ in self.eligible(day)))
        plan: list = []                 # (deployment, pk, vk, text) in the order added
        done: dict[str, set] = {}       # deployment -> pks upgraded

        tried: set = set()

        def moves_of(deployment_id):
            return {pk: (t, vk) for d, pk, vk, t in plan if d == deployment_id}

        def add(deployment_id, pk, vk, text):
            plan.append((deployment_id, pk, vk, text))
            done.setdefault(deployment_id, set()).add(pk)

        while True:
            added = False
            for _, deployment_id, advisory_id in ranked:
                key = (deployment_id, advisory_id)
                e = self.exposures[key]
                pk = (e["eco"], e["package"])
                if pk in done.get(deployment_id, ()):
                    continue
                for vk, text in self.closers(key, e):
                    trial = [(d, p, v) for d, p, v, _ in plan] + [(deployment_id, pk, vk)]
                    if self.slots_of(trial) > slots:
                        continue
                    if self.broken(deployment_id, {**moves_of(deployment_id), pk: (text, vk)}):
                        continue
                    add(deployment_id, pk, vk, text)
                    added = True
                    break
            if added:
                continue
            for _, deployment_id, advisory_id in ranked:
                key = (deployment_id, advisory_id)
                e = self.exposures[key]
                if (e["eco"], e["package"]) in done.get(deployment_id, ()):
                    continue
                ck = (deployment_id, advisory_id, len(plan))
                if ck in tried:
                    continue
                chosen = self.find_set(deployment_id, key, e, plan, slots,
                                       done.get(deployment_id, set()), moves_of(deployment_id))
                if not chosen:
                    tried.add(ck)
                if chosen:
                    for pk, (vk, text) in chosen.items():
                        add(deployment_id, pk, vk, text)
                    added = True
                    break
            if not added:
                break
        return [{"deployment_id": d, "ecosystem": pk[0], "package": pk[1], "version": t}
                for d, pk, vk, t in plan]

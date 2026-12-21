"""In-memory model of the stage 2 service with the stage 2 starting policy (reference strategy).

Same interface as the supplied simulator's `Http` (reset / get / post / calls / slowest / close).
Packages are keyed (ecosystem, package); versions compare by the supplied order key (imported
from the supplied simulator: it is measurement tooling, and the judge's own comparator).
Slots are shared by upgrades of one non-plain package to one version; yanks and freezes apply.
"""
from __future__ import annotations

import time

import play  # sets up the import path of the supplied material  # noqa: F401
import world_2 as w2

BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))
ECOSYSTEMS = w2.ECOSYSTEMS


class Refused(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


def inside(eco: str, vt, ranges: list) -> bool:
    for r in ranges:
        lo, hi = r["introduced"], r["fixed"]
        if (lo is None or vt >= w2.order(eco, lo)) and (hi is None or vt < w2.order(eco, hi)):
            return True
    return False


class Ref2Service:
    strategy = "reference"

    def __init__(self, strategy: str = "reference"):
        self.calls, self.slowest = 0, 0.0
        self.strategy = strategy
        self.plans_made: list = []
        self.times, self.plans = [], None
        self.cleared()

    def cleared(self) -> None:
        self.day = 0
        self.callers: dict[str, tuple] = {}
        self.deps: dict[str, dict] = {}
        self.releases: dict[tuple, dict] = {}     # (eco, pkg) -> {order key: text as released}
        self.yanked: dict[tuple, set] = {}        # (eco, pkg) -> {order key}
        self.advisories: dict[str, dict] = {}
        self.by_package: dict[tuple, list] = {}
        self.running_by_package: dict[tuple, set] = {}
        self.exposures: dict[tuple, dict] = {}
        self.planned: set = set()
        self.freezes: dict[str, list] = {}

    def close(self) -> None:
        pass

    # ---- interface -----------------------------------------------------------------------
    def reset(self, body: dict) -> None:
        self.cleared()
        for t in body["teams"]:
            self.callers[t["token"]] = ("team", t["team_id"])
        for role in ("feed", "scanner", "ops"):
            self.callers[body[f"{role}_token"]] = (role, None)
        for d in body["deployments"]:
            self.deps[d["deployment_id"]] = {
                "deployment_id": d["deployment_id"], "team_id": d["team_id"],
                "criticality": d["criticality"], "windows": list(d["windows"]),
                "run": {}, "last_scan_day": None}

    def get(self, path: str, token: str, **params) -> dict:
        self.calls += 1
        started = time.monotonic()
        try:
            return self._get(path, params)
        finally:
            self.slowest = max(self.slowest, time.monotonic() - started)

    def post(self, path: str, token: str, body: dict, key: str):
        self.calls += 1
        started = time.monotonic()
        try:
            return self._post(path, token, body)
        except Refused as r:
            return r.status, {"error": {"code": r.code, "message": r.code}}
        finally:
            self.slowest = max(self.slowest, time.monotonic() - started)

    # ---- reads ---------------------------------------------------------------------------
    def _get(self, path, params):
        if path == "/exposures":
            rows = sorted(self.exposures)
            if params.get("deployment_id"):
                rows = [k for k in rows if k[0] == params["deployment_id"]]
            if params.get("ecosystem"):
                rows = [k for k in rows if self.exposures[k]["eco"] == params["ecosystem"]]
            if params.get("after"):
                after = tuple(params["after"].split("/"))
                rows = [k for k in rows if k > after]
            limit = int(params.get("limit", 100))
            return {"exposures": [self.shown(k) for k in rows[:limit]],
                    "has_more": len(rows) > limit}
        if path == "/summary":
            shown = [self.shown(k) for k in self.exposures]
            return {"day": self.day, "open_exposures": len(shown),
                    "overdue": sum(e["overdue"] for e in shown),
                    "exploited_open": sum(e["exploited"] for e in shown),
                    "risk": sum(self.weight(k, self.day) for k in self.exposures)}
        if path.startswith("/deployments/"):
            return {"deployment": self.record(path.split("/")[2])}
        if path.startswith("/advisories/"):
            return {"advisory": self.advisory_row(path.split("/")[2])}
        raise KeyError(path)

    def record(self, deployment_id):
        d = self.deps[deployment_id]
        return {"deployment_id": deployment_id, "team_id": d["team_id"],
                "criticality": d["criticality"], "windows": d["windows"],
                "packages": [{"ecosystem": e, "package": p, "version": v[0]}
                             for (e, p), v in sorted(d["run"].items())],
                "last_scan_day": d["last_scan_day"]}

    def advisory_row(self, advisory_id):
        a = self.advisories[advisory_id]
        return {k: a[k] for k in ("advisory_id", "ecosystem", "package", "ranges", "severity",
                                  "likelihood", "published_day", "exploited_day")}

    def shown(self, key):
        e, a = self.exposures[key], self.advisories[key[1]]
        return {"deployment_id": key[0], "advisory_id": key[1], "ecosystem": e["eco"],
                "package": e["package"], "version": e["version"], "opened_day": e["opened_day"],
                "fix_by": e["fix_by"], "exploited": a["exploited_day"] is not None,
                "overdue": self.day > e["fix_by"]}

    def weight(self, key, day):
        e, a = self.exposures[key], self.advisories[key[1]]
        exploited = a["exploited_day"] is not None and a["exploited_day"] <= day
        return (self.deps[key[0]]["criticality"] * a["severity"] * (10 if exploited else 1)
                * (5 if day > e["fix_by"] else 1))

    # ---- writes --------------------------------------------------------------------------
    def stale(self, body):
        if body["day"] < self.day:
            raise Refused(409, "stale_time")

    def accept(self, body):
        self.day = max(self.day, body["day"])

    def _post(self, path, token, body):
        if path == "/releases":
            self.stale(body)
            pk = (body.get("ecosystem", "plain"), body["package"])
            vk = w2.order(pk[0], body["version"])
            rel = self.releases.setdefault(pk, {})
            if vk in rel:
                raise Refused(409, "already_released")
            rel[vk] = body["version"]
            self.accept(body)
            return 201, {"release": {"ecosystem": pk[0], "package": pk[1],
                                     "version": body["version"], "day": body["day"]}}
        if path == "/yanks":
            self.stale(body)
            pk = (body.get("ecosystem", "plain"), body["package"])
            vk = w2.order(pk[0], body["version"])
            rel = self.releases.get(pk, {})
            if vk not in rel:
                raise Refused(409, "unknown_release")
            if vk in self.yanked.setdefault(pk, set()):
                raise Refused(409, "already_yanked")
            self.yanked[pk].add(vk)
            self.accept(body)
            return 200, {"yank": {"ecosystem": pk[0], "package": pk[1], "version": rel[vk],
                                  "day": body["day"]}}
        if path == "/freezes":
            self.stale(body)
            self.freezes.setdefault(body["deployment_id"], []).append(
                (body["from"], body["until"]))
            self.accept(body)
            return 201, {"freeze": {k: body[k] for k in ("deployment_id", "from", "until", "day")}}
        if path == "/advisories":
            self.stale(body)
            if body["advisory_id"] in self.advisories:
                raise Refused(409, "already_exists")
            eco = body.get("ecosystem", "plain")
            self.advisories[body["advisory_id"]] = {
                "advisory_id": body["advisory_id"], "ecosystem": eco, "package": body["package"],
                "ranges": body["ranges"], "severity": body["severity"],
                "likelihood": body["likelihood"], "published_day": body["day"],
                "exploited_day": None}
            pk = (eco, body["package"])
            self.by_package.setdefault(pk, []).append(body["advisory_id"])
            for deployment_id in sorted(self.running_by_package.get(pk, ())):
                self.refresh(deployment_id, body["day"], only=body["advisory_id"])
            self.accept(body)
            return 201, {"advisory": self.advisory_row(body["advisory_id"])}
        if path.startswith("/advisories/") and path.endswith("/exploited"):
            advisory_id = path.split("/")[2]
            self.stale(body)
            if self.advisories[advisory_id]["exploited_day"] is not None:
                raise Refused(409, "already_exploited")
            self.advisories[advisory_id]["exploited_day"] = body["day"]
            self.accept(body)
            return 200, {"advisory": self.advisory_row(advisory_id)}
        if path.startswith("/deployments/") and path.endswith("/scans"):
            deployment_id = path.split("/")[2]
            self.stale(body)
            run = {}
            for row in body["packages"]:
                pk = (row.get("ecosystem", "plain"), row["package"])
                if pk in run:
                    raise Refused(422, "validation_failed")
                run[pk] = (row["version"], w2.order(pk[0], row["version"]))
            for pk, (text, vk) in run.items():
                if vk not in self.releases.get(pk, {}):
                    raise Refused(409, "unknown_release")
            d = self.deps[deployment_id]
            for pk in d["run"]:
                self.running_by_package.get(pk, set()).discard(deployment_id)
            d["run"] = run
            for pk in run:
                self.running_by_package.setdefault(pk, set()).add(deployment_id)
            d["last_scan_day"] = body["day"]
            self.refresh(deployment_id, body["day"])
            self.accept(body)
            return 200, {"deployment": self.record(deployment_id)}
        if path.startswith("/deployments/") and path.endswith("/changes"):
            deployment_id = path.split("/")[2]
            self.stale(body)
            d = self.deps[deployment_id]
            if "criticality" in body:
                d["criticality"] = body["criticality"]
            if "windows" in body:
                d["windows"] = list(body["windows"])
            self.accept(body)
            return 200, {"deployment": self.record(deployment_id)}
        if path == "/tokens":
            self.stale(body)
            if body["token"] in self.callers:
                raise Refused(409, "token_taken")
            who = (body["role"], None) if "role" in body else ("team", body["team_id"])
            for t in [t for t, c in self.callers.items() if c == who]:
                self.callers[t] = ("gone", None)
            self.callers[body["token"]] = who
            self.accept(body)
            return 200, {"token": ({"role": body["role"], "day": body["day"]} if "role" in body
                                   else {"team_id": body["team_id"], "day": body["day"]})}
        if path == "/plans":
            self.stale(body)
            if body["day"] in self.planned:
                raise Refused(409, "already_planned")
            self.planned.add(body["day"])
            plan = {"day": body["day"], "slots": body["slots"],
                    "upgrades": self.plan(body["day"], body["slots"])}
            self.accept(body)
            self.plans_made.append(plan)
            return 201, {"plan": plan}
        raise KeyError(path)

    # ---- exposures -----------------------------------------------------------------------
    def refresh(self, deployment_id, day, only=None):
        d = self.deps[deployment_id]
        if only is None:
            holding = {}
            for pk, (text, vk) in d["run"].items():
                for advisory_id in self.by_package.get(pk, ()):
                    if inside(pk[0], vk, self.advisories[advisory_id]["ranges"]):
                        holding[advisory_id] = (pk, text)
            for key in [k for k in self.exposures if k[0] == deployment_id]:
                if key[1] not in holding:
                    del self.exposures[key]
        else:
            a = self.advisories[only]
            pk = (a["ecosystem"], a["package"])
            run = d["run"].get(pk)
            holding = {only: (pk, run[0])} if run is not None and inside(
                pk[0], run[1], a["ranges"]) else {}
        for advisory_id, (pk, text) in holding.items():
            key = (deployment_id, advisory_id)
            if key in self.exposures:
                self.exposures[key]["version"] = text
            else:
                severity = self.advisories[advisory_id]["severity"]
                due = day + next(n for floor, n in BANDS if severity >= floor)
                self.exposures[key] = {"eco": pk[0], "package": pk[1], "version": text,
                                       "opened_day": day, "fix_by": due}

    # ---- planning ------------------------------------------------------------------------
    def frozen(self, deployment_id, day):
        return any(a <= day <= b for a, b in self.freezes.get(deployment_id, ()))

    def eligible(self, day):
        """Open exposures on deployments that may be upgraded on `day`."""
        for key, e in self.exposures.items():
            d = self.deps[key[0]]
            if day % 7 in d["windows"] and not self.frozen(key[0], day):
                yield key, e

    def closers(self, key, e):
        """Released, not yanked versions newer than the one run that close exposure `key`:
        [(order key, text as released)] oldest first."""
        a = self.advisories[key[1]]
        pk = (e["eco"], e["package"])
        run = self.deps[key[0]]["run"][pk][1]
        gone = self.yanked.get(pk, ())
        return [(vk, text) for vk, text in sorted(self.releases.get(pk, {}).items())
                if vk > run and vk not in gone and not inside(pk[0], vk, a["ranges"])]

    def plan(self, day, slots):
        return self.plan_reference(day, slots)

    def plan_reference(self, day, slots):
        ranked = sorted(((-self.weight(k, day), k[0], k[1]) for k, _ in self.eligible(day)))
        upgrades, done, groups, used = [], set(), set(), 0
        for _, deployment_id, advisory_id in ranked:
            key = (deployment_id, advisory_id)
            e = self.exposures[key]
            pk = (e["eco"], e["package"])
            if (deployment_id, pk) in done:
                continue
            for vk, text in self.closers(key, e):
                group = (pk, vk)
                cost = 0 if pk[0] != "plain" and group in groups else 1
                if used + cost <= slots:
                    if pk[0] != "plain":
                        groups.add(group)
                    used += cost
                    done.add((deployment_id, pk))
                    upgrades.append({"deployment_id": deployment_id, "ecosystem": pk[0],
                                     "package": pk[1], "version": text})
                    break
        return upgrades

"""An in-memory model of the stage 1 service with the specification's starting policy (§14).

It is the measurement's own build of the reference strategy: same interface as the supplied
simulator's `Http` (reset / get / post / calls / slowest / close), no network, deterministic.
Its loss on a seed is the start loss that scores are measured against, and its plans are what a
service's default strategy must reproduce. Only what the simulator exercises is modelled.
"""
from __future__ import annotations

import re
import time

VERSION = re.compile(r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})")
BANDS = ((90, 7), (70, 30), (40, 90), (0, 180))


def ver(text: str) -> tuple[int, int, int]:
    found = VERSION.fullmatch(text)
    if not found:
        raise ValueError(text)
    return tuple(int(p) for p in found.groups())


def inside(v: tuple, ranges: list) -> bool:
    for r in ranges:
        lo, hi = r["introduced"], r["fixed"]
        if (lo is None or v >= ver(lo)) and (hi is None or v < ver(hi)):
            return True
    return False


class Refused(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


class RefService:
    """The reference service, played in-process."""

    def __init__(self):
        self.calls, self.slowest = 0, 0.0
        self.plans_made: list = []            # every plan answer, in order
        self.cleared()

    def cleared(self) -> None:
        self.day = 0
        self.callers: dict[str, tuple] = {}
        self.deps: dict[str, dict] = {}
        self.releases: dict[str, list] = {}      # package -> sorted [(tuple, text)]
        self.released: set = set()
        self.advisories: dict[str, dict] = {}
        self.by_package: dict[str, list] = {}
        self.running_by_package: dict[str, set] = {}
        self.exposures: dict[tuple, dict] = {}   # (deployment, advisory) -> row
        self.planned: set = set()

    def close(self) -> None:
        pass

    # ---- interface of the supplied Http -----------------------------------------------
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
            return self._get(path, token, params)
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
    def _get(self, path, token, params):
        role, _ = self.callers[token]
        if path == "/exposures":
            rows = sorted(self.exposures)
            if params.get("deployment_id"):
                rows = [k for k in rows if k[0] == params["deployment_id"]]
            if params.get("after"):
                after = tuple(params["after"].split("/"))
                rows = [k for k in rows if k > after]
            limit = int(params.get("limit", 100))
            page = rows[:limit]
            return {"exposures": [self.shown(k) for k in page], "has_more": len(rows) > limit}
        if path == "/summary":
            exps = [self.shown(k) for k in self.exposures]
            risk = sum(self.weight(k, self.day) for k in self.exposures)
            return {"day": self.day, "open_exposures": len(exps),
                    "overdue": sum(e["overdue"] for e in exps),
                    "exploited_open": sum(e["exploited"] for e in exps), "risk": risk}
        if path.startswith("/deployments/"):
            return {"deployment": self.record(path.split("/")[2])}
        if path.startswith("/advisories/"):
            return {"advisory": self.advisory_row(path.split("/")[2])}
        raise KeyError(path)

    def record(self, deployment_id):
        d = self.deps[deployment_id]
        return {"deployment_id": deployment_id, "team_id": d["team_id"],
                "criticality": d["criticality"], "windows": d["windows"],
                "packages": [{"package": p, "version": v} for p, v in sorted(d["run"].items())],
                "last_scan_day": d["last_scan_day"]}

    def advisory_row(self, advisory_id):
        a = self.advisories[advisory_id]
        return {k: a[k] for k in ("advisory_id", "package", "ranges", "severity", "likelihood",
                                  "published_day", "exploited_day")}

    def shown(self, key):
        e, a = self.exposures[key], self.advisories[key[1]]
        return {"deployment_id": key[0], "advisory_id": key[1], "package": e["package"],
                "version": e["version"], "opened_day": e["opened_day"], "fix_by": e["fix_by"],
                "exploited": a["exploited_day"] is not None, "overdue": self.day > e["fix_by"]}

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
        role, team = self.callers[token]
        if path == "/releases":
            self.stale(body)
            key = (body["package"], body["version"])
            if key in self.released:
                raise Refused(409, "already_released")
            self.released.add(key)
            self.releases.setdefault(body["package"], []).append((ver(body["version"]), body["version"]))
            self.releases[body["package"]].sort()
            self.accept(body)
            return 201, {"release": dict(body)}
        if path == "/advisories":
            self.stale(body)
            if body["advisory_id"] in self.advisories:
                raise Refused(409, "already_exists")
            self.advisories[body["advisory_id"]] = {
                **{k: body[k] for k in ("advisory_id", "package", "ranges", "severity",
                                        "likelihood")},
                "published_day": body["day"], "exploited_day": None}
            self.by_package.setdefault(body["package"], []).append(body["advisory_id"])
            for deployment_id in sorted(self.running_by_package.get(body["package"], ())):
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
                if row["package"] in run:
                    raise Refused(422, "validation_failed")
                run[row["package"]] = row["version"]
            for p, v in run.items():
                if (p, v) not in self.released:
                    raise Refused(409, "unknown_release")
            d = self.deps[deployment_id]
            for p in d["run"]:
                self.running_by_package.get(p, set()).discard(deployment_id)
            d["run"] = run
            for p in run:
                self.running_by_package.setdefault(p, set()).add(deployment_id)
            d["last_scan_day"] = body["day"]
            self.refresh(deployment_id, body["day"])
            self.accept(body)
            return 200, {"deployment": self.record(deployment_id)}
        if path.startswith("/deployments/") and path.endswith("/changes"):
            deployment_id = path.split("/")[2]
            self.stale(body)
            d = self.deps[deployment_id]
            for field in ("criticality", "windows"):
                if field in body:
                    d[field] = body[field] if field == "criticality" else list(body[field])
            self.accept(body)
            return 200, {"deployment": self.record(deployment_id)}
        if path == "/tokens":
            self.stale(body)
            if body["token"] in self.callers:
                raise Refused(409, "token_taken")
            if "role" in body:
                who = (body["role"], None)
            else:
                who = ("team", body["team_id"])
            old = [t for t, c in self.callers.items() if c == who]
            for t in old:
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
            for p, v in d["run"].items():
                vt = ver(v)
                for advisory_id in self.by_package.get(p, ()):
                    if inside(vt, self.advisories[advisory_id]["ranges"]):
                        holding[advisory_id] = (p, v)
            for key in [k for k in self.exposures if k[0] == deployment_id]:
                if key[1] not in holding:
                    del self.exposures[key]
        else:
            p = self.advisories[only]["package"]
            v = d["run"].get(p)
            holding = {only: (p, v)} if v is not None and inside(
                ver(v), self.advisories[only]["ranges"]) else {}
        for advisory_id, (p, v) in holding.items():
            key = (deployment_id, advisory_id)
            if key in self.exposures:
                self.exposures[key]["version"] = v
            else:
                severity = self.advisories[advisory_id]["severity"]
                due = day + next(n for floor, n in BANDS if severity >= floor)
                self.exposures[key] = {"package": p, "version": v, "opened_day": day,
                                       "fix_by": due}

    def plan(self, day, slots):
        """The starting policy of spec §14."""
        ranked = []
        for key, e in self.exposures.items():
            d = self.deps[key[0]]
            if day % 7 not in d["windows"]:
                continue
            ranges = self.advisories[key[1]]["ranges"]
            running = ver(e["version"])
            target = next((t for vt, t in self.releases.get(e["package"], ())
                           if vt > running and not inside(vt, ranges)), None)
            if target is None:
                continue
            ranked.append((-self.weight(key, day), key[0], key[1], e["package"], target))
        ranked.sort()
        upgrades, seen = [], set()
        for _, deployment_id, _, package, target in ranked:
            if len(upgrades) >= slots:
                break
            if (deployment_id, package) in seen:
                continue
            seen.add((deployment_id, package))
            upgrades.append({"deployment_id": deployment_id, "package": package,
                             "version": target})
        return upgrades

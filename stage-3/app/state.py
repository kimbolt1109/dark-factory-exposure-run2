"""The service state and the deterministic transitions applied to it.

Every state change is a record (a dict) passed to State.apply. The same
records are written to the journal and replayed after a restart, so live
behaviour and recovered behaviour cannot differ. A package is identified by
its key (ecosystem, name); versions are identified by their order key.
"""
import json
from bisect import bisect_left, bisect_right, insort
from operator import attrgetter

from .eco import ECOSYSTEMS, parse as parse_eco
from .model import Dep, Adv, Exp, Releases, fix_days
from .validation import ranges as v_ranges, requirements as v_requirements


class State:
    def __init__(self):
        self.teams = set()
        self.owner = {}          # token -> caller
        self.caller_token = {}   # caller -> current token
        self.history = set()     # every token ever held
        self.deps = {}
        self.dep_sorted = []
        self.team_deps = {}      # team_id -> sorted deployment ids
        self.releases = {}       # package key -> Releases
        self.advs = {}
        self.advs_by_pkg = {}    # package key -> [Adv]
        self.runners = {}        # package key -> {deployment_id: (text, key)}
        self.exposures = {}      # (deployment_id, advisory_id) -> Exp
        self.closed = {}         # deployment_id -> JSON of each exposure it closed [advisory id, opened, closed], in order
        self.lives = {}          # deployment_id -> every Exp it ever had (open or closed)
        self.floor = 0           # earliest day as_of may name (an imported document's last day)
        self._graph = {}         # id(pkgs) -> (pkgs, (holders, via))
        self._at = None          # (day, mut, rows) of the last as_of read
        self.any_reqs = False    # some release carries requirements
        self.dep_exps = {}       # deployment_id -> sorted advisory ids
        self.dep_exps_eco = {e: {} for e in ECOSYSTEMS}
        self.freezes = {}        # deployment_id -> [(from, until)]
        self.plans = {}          # day -> plan dict
        self.max_day = 0
        self.idem = {}           # (caller, key) -> [path, canon, status, resp]
        self.mut = 0
        self._summary = None
        self._export = None
        self._plan_frag = {}     # day -> (plan, json text), see transfer
        self._exp_frag = {}      # deployment_id -> json text of its exposure list
        self._hist_frag = {}     # deployment_id -> json text of its history
        self._past_frag = {}     # deployment_id -> json text of its closed exposures
        self._idem_frag = {}     # (caller, key) -> (entry, json text)

    # ----- construction -------------------------------------------------
    @classmethod
    def from_reset(cls, body):
        st = cls()
        for t in body["teams"]:
            st.teams.add(t["team_id"])
            st._set_token("team:" + t["team_id"], t["token"])
        st._set_token("feed", body["feed_token"])
        st._set_token("scanner", body["scanner_token"])
        st._set_token("ops", body["ops_token"])
        for d in body["deployments"]:
            st.add_dep(Dep(d["deployment_id"], d["team_id"], d["criticality"],
                           list(d["windows"])))
        return st

    def add_dep(self, dep):
        self.deps[dep.id] = dep
        insort(self.dep_sorted, dep.id)
        insort(self.team_deps.setdefault(dep.team, []), dep.id)

    def _set_token(self, caller, token):
        old = self.caller_token.get(caller)
        if old is not None:
            self.owner.pop(old, None)
        self.caller_token[caller] = token
        self.owner[token] = caller
        self.history.add(token)

    # ----- releases -----------------------------------------------------
    def add_release(self, pkey, text, day, requires=()):
        """`requires` is the list as given: [{"package", "range"}]."""
        rel = self.releases.get(pkey)
        if rel is None:
            rel = self.releases[pkey] = Releases()
        reqs = ()
        if requires:
            self.any_reqs = True
            out, reqs = v_requirements(requires, pkey[0], pkey[1])
            requires = out
        rel.add(parse_eco(pkey[0], text), text, day, reqs, requires)

    def release_of(self, pkey, key):
        """Releases of the package when `key` is released, else None."""
        rel = self.releases.get(pkey)
        if rel is not None and key in rel.days:
            return rel
        return None

    def is_frozen(self, dep_id, day):
        for lo, hi in self.freezes.get(dep_id, ()):
            if lo <= day <= hi:
                return True
        return False

    # ----- exposures ----------------------------------------------------
    def _open(self, dep, adv, text, vt, day):
        e = self.exposures[(dep.id, adv.id)] = Exp(
            dep, adv, text, vt, day, day + fix_days(adv.severity))
        self.lives.setdefault(dep.id, []).append(e)
        self._exp_frag.pop(dep.id, None)
        insort(self.dep_exps.setdefault(dep.id, []), adv.id)
        insort(self.dep_exps_eco[adv.pkey[0]].setdefault(dep.id, []), adv.id)

    def _close(self, dep_id, adv_id, day):
        e = self.exposures.pop((dep_id, adv_id))
        e.closed_day = day
        self.closed.setdefault(dep_id, []).append('["%s",%d,%d]' % (adv_id, e.opened_day, day))
        self._exp_frag.pop(dep_id, None)
        self._past_frag.pop(dep_id, None)
        for lst in (self.dep_exps[dep_id],
                    self.dep_exps_eco[e.adv.pkey[0]][dep_id]):
            del lst[bisect_left(lst, adv_id)]

    def _attach_advisory(self, adv):
        self.advs[adv.id] = adv
        self.advs_by_pkg.setdefault(adv.pkey, []).append(adv)

    # ----- transitions --------------------------------------------------
    def apply(self, rec):
        op = rec["op"]
        if op == "release":
            self.add_release((rec["ecosystem"], rec["package"]), rec["version"],
                             rec["day"], rec.get("requires", ()))
        elif op == "yank":
            pkey = (rec["ecosystem"], rec["package"])
            self.releases[pkey].yanked[parse_eco(pkey[0], rec["version"])] = rec["day"]
        elif op == "freeze":
            self.freezes.setdefault(rec["deployment_id"], []).append(
                (rec["from"], rec["until"]))
        elif op == "advisory":
            self._apply_advisory(rec)
        elif op == "exploit":
            self.advs[rec["advisory_id"]].exploited_day = rec["day"]
        elif op == "scan":
            self._apply_scan(rec)
        elif op == "change":
            dep = self.deps[rec["deployment_id"]]
            if rec.get("criticality") is not None:
                dep.crit = rec["criticality"]
            if rec.get("windows") is not None:
                dep.windows = list(rec["windows"])
            dep.meta_hist.append((rec["day"], dep.crit, dep.windows))
            self._hist_frag.pop(dep.id, None)
        elif op == "token":
            caller = rec["kind"] if rec["kind"] != "team" else "team:" + rec["team_id"]
            self._set_token(caller, rec["token"])
        elif op == "plan":
            self.plans[rec["day"]] = {
                "day": rec["day"], "slots": rec["slots"],
                "upgrades": rec["upgrades"]}
        elif op != "noop":
            raise ValueError("unknown record " + str(op))
        if op != "noop" and rec.get("day") is not None and rec["day"] > self.max_day:
            self.max_day = rec["day"]
        entry = rec.get("idem")
        if entry is not None:
            self.put_idem(entry)
        self.mut += 1

    def put_idem(self, entry):
        ck = (entry[0], entry[1])
        v = entry[2:]
        self.idem[ck] = v
        # the export document's text for this entry, made once, here
        self._idem_frag[ck] = (v, json.dumps(entry, separators=(",", ":")))

    def _apply_advisory(self, rec):
        pkey = (rec["ecosystem"], rec["package"])
        out, tup = v_ranges(rec["ranges"], pkey[0])
        adv = Adv(rec["advisory_id"], pkey, out, tup,
                  rec["severity"], rec["likelihood"], rec["day"])
        self._attach_advisory(adv)
        for dep_id, (text, vt) in self.runners.get(pkey, {}).items():
            if adv.covers(vt):
                self._open(self.deps[dep_id], adv, text, vt, rec["day"])

    def _apply_scan(self, rec):
        dep = self.deps[rec["deployment_id"]]
        day = rec["day"]
        new = {}
        for eco, p, text in rec["packages"]:
            new[(eco, p)] = (text, parse_eco(eco, text))
        for pkey in dep.pkgs:
            if pkey not in new:
                self.runners[pkey].pop(dep.id, None)
        want = {}
        for pkey, (text, vt) in new.items():
            self.runners.setdefault(pkey, {})[dep.id] = (text, vt)
            for adv in self.advs_by_pkg.get(pkey, ()):
                if adv.covers(vt):
                    want[adv.id] = (text, vt)
        if new != dep.pkgs:
            dep.pkgs = new
            dep.pk_hist.append((day, new))
        dep.last_scan_day = day
        if not dep.scan_days or dep.scan_days[-1] != day:
            dep.scan_days.append(day)
        self._hist_frag.pop(dep.id, None)
        for adv_id in list(self.dep_exps.get(dep.id, ())):
            if adv_id not in want:
                self._close(dep.id, adv_id, day)
            else:
                e = self.exposures[(dep.id, adv_id)]
                e.version, e.vt = want.pop(adv_id)
        for adv_id, (text, vt) in want.items():
            self._open(dep, self.advs[adv_id], text, vt, day)

    # ----- requirements and via ------------------------------------------
    def graph(self, pkgs):
        """(holders, via) of a set of running packages `pkgs` (package key ->
        (text, order key)). A package requires another when the release of the
        version it runs lists it and the deployment runs the other. holders:
        package key -> running package keys that require it. via: package key ->
        names of the top-level packages that reach it, sorted. Made once per
        distinct `pkgs` (a scan that changes nothing keeps the same dict)."""
        hit = self._graph.get(id(pkgs))
        if hit is not None and hit[0] is pkgs:
            return hit[1]
        releases = self.releases
        edges = {}
        holders = {}
        for pkey, (text, key) in pkgs.items():
            rel = releases.get(pkey)
            reqs = rel.reqs.get(key) if rel is not None else None
            if reqs:
                eco = pkey[0]
                for name, _lo, _hi in reqs:
                    dkey = (eco, name)
                    if dkey in pkgs:
                        edges.setdefault(pkey, []).append(dkey)
                        holders.setdefault(dkey, []).append(pkey)
        via = {}
        if not edges:
            for pkey in pkgs:
                via[pkey] = [pkey[1]]
        else:
            for top in sorted(set(pkgs) - set(holders)):
                seen = set()
                stack = [top]
                while stack:
                    k = stack.pop()
                    if k in seen:
                        continue
                    seen.add(k)
                    via.setdefault(k, set()).add(top[1])
                    stack.extend(edges.get(k, ()))
            via = {k: sorted(v) for k, v in via.items()}
        res = (holders, via)
        if len(self._graph) > 200000:
            self._graph.clear()
        self._graph[id(pkgs)] = (pkgs, res)
        return res

    def requires_of(self, pkey, key):
        rel = self.releases.get(pkey)
        if rel is None:
            return ()
        return rel.reqs.get(key, ())

    # ----- reads --------------------------------------------------------
    def dep_view(self, dep):
        return {
            "deployment_id": dep.id,
            "team_id": dep.team,
            "criticality": dep.crit,
            "windows": list(dep.windows),
            "packages": [{"ecosystem": k[0], "package": k[1], "version": dep.pkgs[k][0]}
                         for k in sorted(dep.pkgs)],
            "last_scan_day": dep.last_scan_day,
        }

    def dep_view_at(self, dep, day):
        """The deployment as it stood at the end of `day`."""
        m = dep.meta_hist[bisect_right(dep.meta_hist, day, key=_day_of) - 1]
        pk = dep.pk_hist[bisect_right(dep.pk_hist, day, key=_day_of) - 1][1]
        i = bisect_right(dep.scan_days, day)
        return {
            "deployment_id": dep.id,
            "team_id": dep.team,
            "criticality": m[1],
            "windows": list(m[2]),
            "packages": [{"ecosystem": k[0], "package": k[1], "version": pk[k][0]}
                         for k in sorted(pk)],
            "last_scan_day": dep.scan_days[i - 1] if i else None,
        }

    def adv_view(self, adv):
        return {
            "advisory_id": adv.id,
            "ecosystem": adv.pkey[0],
            "package": adv.pkey[1],
            "ranges": [dict(r) for r in adv.ranges_out],
            "severity": adv.severity,
            "likelihood": adv.likelihood,
            "published_day": adv.published_day,
            "exploited_day": adv.exploited_day,
        }

    def exp_view(self, e):
        return {
            "deployment_id": e.dep.id,
            "advisory_id": e.adv.id,
            "ecosystem": e.adv.pkey[0],
            "package": e.adv.pkey[1],
            "version": e.version,
            "via": self.graph(e.dep.pkgs)[1].get(e.adv.pkey, []),
            "opened_day": e.opened_day,
            "fix_by": e.fix_by,
            "exploited": e.adv.exploited_day is not None,
            "overdue": self.max_day > e.fix_by,
        }

    def exp_view_at(self, e, pk, via, day):
        pkey = e.adv.pkey
        return {
            "deployment_id": e.dep.id,
            "advisory_id": e.adv.id,
            "ecosystem": pkey[0],
            "package": pkey[1],
            "version": pk[pkey][0],
            "via": via.get(pkey, []),
            "opened_day": e.opened_day,
            "fix_by": e.fix_by,
            "exploited": e.adv.exploited_day is not None and e.adv.exploited_day <= day,
            "overdue": day > e.fix_by,
        }

    def fleet_at(self, day):
        """{deployment_id: ([Exp by advisory id], packages, via)} of the
        exposures open at the end of `day` (made once per day and state)."""
        cached = self._at
        if cached is not None and cached[0] == day and cached[1] == self.mut:
            return cached[2]
        out = {}
        key = _ADV_ID
        for dep_id in self.dep_sorted:
            lives = self.lives.get(dep_id)
            if not lives:
                continue
            sel = [e for e in lives
                   if e.opened_day <= day and (e.closed_day is None or e.closed_day > day)]
            if not sel:
                continue
            sel.sort(key=key)
            dep = self.deps[dep_id]
            pk = dep.pk_hist[bisect_right(dep.pk_hist, day, key=_day_of) - 1][1]
            out[dep_id] = (sel, pk, self.graph(pk)[1])
        self._at = (day, self.mut, out)
        return out

    def list_exposures(self, dep_ids, after, limit, ecosystem=None, as_of=None):
        """Open exposures (of `ecosystem` when given) of the sorted deployment
        ids `dep_ids`, after the (deployment_id, advisory_id) pair `after`, at
        most `limit`; returns (views, has_more). With `as_of`, those open at the
        end of that day."""
        if as_of is not None:
            return self._list_at(dep_ids, after, limit, ecosystem, as_of)
        index = self.dep_exps if ecosystem is None else self.dep_exps_eco[ecosystem]
        out = []
        start = 0
        if after is not None:
            start = bisect_left(dep_ids, after[0])
        for i in range(start, len(dep_ids)):
            dep_id = dep_ids[i]
            advs = index.get(dep_id)
            if not advs:
                continue
            j = 0
            if after is not None and dep_id == after[0]:
                j = bisect_right(advs, after[1])
            while j < len(advs):
                if len(out) > limit:
                    break
                out.append(self.exposures[(dep_id, advs[j])])
                j += 1
            if len(out) > limit:
                break
        more = len(out) > limit
        return [self.exp_view(e) for e in out[:limit]], more

    def _list_at(self, dep_ids, after, limit, ecosystem, day):
        rows = self.fleet_at(day)
        out = []
        start = 0
        if after is not None:
            start = bisect_left(dep_ids, after[0])
        for i in range(start, len(dep_ids)):
            ent = rows.get(dep_ids[i])
            if ent is None:
                continue
            lst = ent[0]
            j = 0
            if after is not None and dep_ids[i] == after[0]:
                j = bisect_right(lst, after[1], key=_ADV_ID)
            while j < len(lst):
                if len(out) > limit:
                    break
                e = lst[j]
                j += 1
                if ecosystem is None or e.adv.pkey[0] == ecosystem:
                    out.append((e, ent[1], ent[2]))
            if len(out) > limit:
                break
        more = len(out) > limit
        return [self.exp_view_at(e, pk, via, day) for e, pk, via in out[:limit]], more

    def summary(self, as_of=None):
        if as_of is not None:
            return self._summary_at(as_of)
        cached = self._summary
        if cached is not None and cached[0] == self.mut:
            return cached[1]
        d = self.max_day
        n = overdue = exploited = risk = 0
        for e in self.exposures.values():
            n += 1
            adv = e.adv
            w = e.dep.crit * adv.severity
            ed = adv.exploited_day
            if ed is not None:
                exploited += 1
                if ed <= d:
                    w *= 10
            if d > e.fix_by:
                overdue += 1
                w *= 5
            risk += w
        res = {"day": d, "open_exposures": n, "overdue": overdue,
               "exploited_open": exploited, "risk": risk}
        self._summary = (self.mut, res)
        return res

    def _summary_at(self, d):
        n = overdue = exploited = risk = 0
        for dep_id, ent in self.fleet_at(d).items():
            dep = self.deps[dep_id]
            crit = dep.meta_hist[bisect_right(dep.meta_hist, d, key=_day_of) - 1][1]
            sub = 0
            for e in ent[0]:
                adv = e.adv
                w = adv.severity
                ed = adv.exploited_day
                if ed is not None and ed <= d:
                    exploited += 1
                    w *= 10
                if d > e.fix_by:
                    overdue += 1
                    w *= 5
                sub += w
            n += len(ent[0])
            risk += crit * sub
        return {"day": d, "open_exposures": n, "overdue": overdue,
                "exploited_open": exploited, "risk": risk}


def _day_of(entry):
    return entry[0]


_ADV_ID = attrgetter("adv.id")

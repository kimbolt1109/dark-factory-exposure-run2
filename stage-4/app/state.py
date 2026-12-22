"""The service state and the deterministic transitions applied to it.

Every state change is a record (a dict) passed to State.apply. The same
records are written to the journal and replayed after a restart, so live
behaviour and recovered behaviour cannot differ. A package is identified by
its key (ecosystem, name); versions are identified by their order key.

Time (stage 4): a request has a moment, (day, acceptance sequence). A
deployment runs, at a moment, what its last scan up to that moment reported; an
advisory has the ranges and severity of its last revision up to that moment and
covers nothing before its publication or after its withdrawal. An exposure runs
from the moment both hold until the moment one stops. Requests other than scans
arrive in moment order, so they are applied to the present; a scan dated below
the highest accepted day is a late scan: the deployment's exposures are derived
again from its scans and the advisories' revisions (`derive`).
"""
import json
from bisect import bisect_left, bisect_right, insort

from .eco import ECOSYSTEMS, parse as parse_eco
from .history import History
from .model import Dep, Adv, Exp, Releases, fix_days, ranges_cover
from .validation import ranges as v_ranges, requirements as v_requirements


class _Track:
    """The exposures of one deployment worked out moment by moment."""
    __slots__ = ("st", "dep", "running", "held", "lives")

    def __init__(self, st, dep):
        """Start with nothing running and nothing held."""
        self.st = st
        self.dep = dep
        self.running = {}
        self.held = {}        # advisory id -> Exp
        self.lives = []       # every Exp, in the order made

    def advance(self, day, seq, new_running=None, adv=None):
        """A scan reporting `new_running`, or a change of the advisory `adv`."""
        st = self.st
        if new_running is not None:
            old = self.running
            self.running = new_running
            check = []
            for pkey, v in new_running.items():
                o = old.get(pkey)
                if o is None or o[0] != v[0]:
                    check.extend(st.advs_by_pkg.get(pkey, ()))
            for pkey in old:
                if pkey not in new_running:
                    check.extend(st.advs_by_pkg.get(pkey, ()))
        else:
            check = (adv,)
        mom = (day, seq)
        running = self.running
        held = self.held
        for a in check:
            cur = running.get(a.pkey)
            cov = a.ranges_at(mom)
            e = held.get(a.id)
            if cur is None or cov is None or not ranges_cover(cov, cur[1]):
                if e is not None:
                    e.closed_day = day
                    del held[a.id]
            elif e is None:
                e = Exp(self.dep, a, cur[0], cur[1], day, day + fix_days(a.severity))
                held[a.id] = e
                self.lives.append(e)
            else:
                e.version, e.vt = cur


class State(History):
    """The state: its fields and the transitions (reads are in `History`)."""

    def __init__(self):
        """An empty service state."""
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
        self.exposures = {}      # (deployment_id, advisory_id) -> Exp, those open now
        self.lives = {}          # deployment_id -> every Exp it ever had (open or closed)
        self.floor = 0           # earliest day as_of may name (an imported document's last day)
        self.scan_floor = 0      # no scan below this day (an imported document's last day)
        self.known_floor = 0     # earliest day known may name (the same)
        self._graph = {}         # id(pkgs) -> (pkgs, (holders, via))
        self._at = {}            # (day, known) -> _Fleet of the as_of reads made since the last change
        self._at_mut = None      # the `mut` those belong to
        self._sums = {}          # (as_of, known) -> summary, same lifetime
        self._kc = (None, {})    # (mut, {(cutoff, deployment id): lives}) of known reads
        self.before = {}         # sequence of a late scan -> the deployment's lives just before it
        self.kept = 0            # exposures held in `before`
        self.any_reqs = False    # some release carries requirements
        self.dep_exps = {}       # deployment_id -> sorted advisory ids
        self.dep_exps_eco = {e: {} for e in ECOSYSTEMS}
        self.freezes = {}        # deployment_id -> [(from, until)]
        self.plans = {}          # day -> plan dict
        self.acc = {}            # (deployment_id, advisory_id) -> [(from, until)]
        self.max_day = 0
        self.seq = 0             # accepted requests so far
        self.firsts = []         # (day, sequence) of each request that raised the highest day
        self.first_days = []
        self.late = []           # (sequence, day, deployment id) of each late scan
        self.late_seq = []       # their sequences
        self.log = []            # compact JSON of every record, in acceptance order
        self.base_text = None    # compact JSON of what the log continues, see transfer
        self.idem = {}           # (caller, key) -> [path, canon, status, resp]
        self.mut = 0
        self._summary = None
        self._export = None

    # ----- construction -------------------------------------------------
    @classmethod
    def from_reset(cls, body):
        """A fresh state from a /_test/reset body: teams, deployments and the three tokens."""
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
        st.base_text = json.dumps({"reset": body}, separators=(",", ":"))
        return st

    def add_dep(self, dep):
        """Register a deployment, kept sorted by id (also per team)."""
        self.deps[dep.id] = dep
        insort(self.dep_sorted, dep.id)
        insort(self.team_deps.setdefault(dep.team, []), dep.id)

    def _set_token(self, caller, token):
        """Make `token` the current token of `caller`; every token ever held is remembered."""
        old = self.caller_token.get(caller)
        if old is not None:
            self.owner.pop(old, None)
        self.caller_token[caller] = token
        self.owner[token] = caller
        self.history.add(token)

    def seal_base(self):
        """Call once an imported document has been read: what the document says
        is the beginning of the timeline (sequence -1). A deployment keeps its
        exposures as the document had them, to which later moments are added."""
        for adv in self.advs.values():
            adv.revs = [(adv.published_day, -1, adv.ranges, adv.ranges_out, adv.severity)]
            adv.rev_keys = [(adv.published_day, -1)]
            adv.rev_days = [adv.published_day]
        for dep in self.deps.values():
            lives = self.lives.get(dep.id, ())
            opens = [(e.adv.id, e.opened_day) for e in lives if e.closed_day is None]
            closeds = [(e.adv.id, e.opened_day, e.closed_day) for e in lives
                       if e.closed_day is not None]
            dep.base = (dep.pkgs, opens, closeds)
        self._at = {}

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
        """Whether a freeze of the deployment covers `day`."""
        for lo, hi in self.freezes.get(dep_id, ()):
            if lo <= day <= hi:
                return True
        return False

    # ----- exposures, as they are now -----------------------------------
    def _open(self, dep, adv, text, vt, day):
        """Open the exposure of a deployment to an advisory at `day` (S4-14)."""
        e = self.exposures[(dep.id, adv.id)] = Exp(
            dep, adv, text, vt, day, day + fix_days(adv.severity))
        self.lives.setdefault(dep.id, []).append(e)
        insort(self.dep_exps.setdefault(dep.id, []), adv.id)
        insort(self.dep_exps_eco[adv.pkey[0]].setdefault(dep.id, []), adv.id)

    def _close(self, dep_id, adv_id, day):
        """Close the open exposure of the pair at `day`."""
        e = self.exposures.pop((dep_id, adv_id))
        e.closed_day = day
        for lst in (self.dep_exps[dep_id],
                    self.dep_exps_eco[e.adv.pkey[0]][dep_id]):
            del lst[bisect_left(lst, adv_id)]

    def _attach_advisory(self, adv):
        """Register an advisory under its id and its package."""
        self.advs[adv.id] = adv
        self.advs_by_pkg.setdefault(adv.pkey, []).append(adv)

    def derive(self, dep, cutoff=None):
        """The exposures of `dep` worked out again from its scans (without those
        accepted at or after sequence `cutoff`) and the advisories' revisions."""
        tr = _Track(self, dep)
        base = dep.base
        advs = self.advs
        if base is not None:
            running, opens, closeds = base
            tr.running = running
            for adv_id, opened, closed in closeds:
                adv = advs[adv_id]
                e = Exp(dep, adv, None, None, opened, opened + fix_days(adv.severity))
                e.closed_day = closed
                tr.lives.append(e)
            for adv_id, opened in opens:
                adv = advs[adv_id]
                text, vt = running[adv.pkey]
                e = Exp(dep, adv, text, vt, opened, opened + fix_days(adv.severity))
                tr.held[adv_id] = e
                tr.lives.append(e)
        events = []
        for day, seq, pk in dep.scans:
            if seq >= 0 and (cutoff is None or seq < cutoff):
                events.append((day, seq, pk, None))
        by_pkg = self.advs_by_pkg
        for pkey in dep.ever:
            for adv in by_pkg.get(pkey, ()):
                for day, seq, _r, _o, _s in adv.revs:
                    if seq >= 0:
                        events.append((day, seq, None, adv))
                if adv.gone is not None and adv.gone[1] >= 0:
                    events.append((adv.gone[0], adv.gone[1], None, adv))
        events.sort(key=_MOMENT)
        for day, seq, pk, adv in events:
            tr.advance(day, seq, pk, adv)
        return tr

    def _rebuild(self, dep):
        """Install what `derive` finds as the deployment's exposures."""
        tr = self.derive(dep)
        dep_id = dep.id
        for adv_id in self.dep_exps.pop(dep_id, ()):
            del self.exposures[(dep_id, adv_id)]
        for per in self.dep_exps_eco.values():
            per.pop(dep_id, None)
        self.lives[dep_id] = tr.lives
        ids = sorted(tr.held)
        if ids:
            self.dep_exps[dep_id] = ids
        for adv_id in ids:
            e = tr.held[adv_id]
            self.exposures[(dep_id, adv_id)] = e
            self.dep_exps_eco[e.adv.pkey[0]].setdefault(dep_id, []).append(adv_id)

    # ----- transitions --------------------------------------------------
    def apply(self, rec):
        """Apply one accepted record; live requests and the journal replay use this one path (S4-22)."""
        op = rec["op"]
        day = rec.get("day")
        seq = self.seq
        if op != "noop":
            self.seq = seq + 1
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
            self._apply_advisory(rec, seq)
        elif op == "amend":
            self._apply_amend(rec, seq)
        elif op == "withdraw":
            self._apply_withdraw(rec, seq)
        elif op == "exploit":
            adv = self.advs[rec["advisory_id"]]
            adv.exploited_day = rec["since"] if rec.get("since") is not None else rec["day"]
            adv.exploit_seq = seq
        elif op == "scan":
            self._apply_scan(rec, seq)
        elif op == "accept":
            self.acc.setdefault((rec["deployment_id"], rec["advisory_id"]), []).append(
                (rec["from"], rec["until"]))
        elif op == "change":
            dep = self.deps[rec["deployment_id"]]
            if rec.get("criticality") is not None:
                dep.crit = rec["criticality"]
            if rec.get("windows") is not None:
                dep.windows = list(rec["windows"])
            dep.meta_hist.append((rec["day"], dep.crit, dep.windows))
        elif op == "token":
            caller = rec["kind"] if rec["kind"] != "team" else "team:" + rec["team_id"]
            self._set_token(caller, rec["token"])
        elif op == "plan":
            self.plans[rec["day"]] = {
                "day": rec["day"], "slots": rec["slots"],
                "upgrades": rec["upgrades"]}
        elif op != "noop":
            raise ValueError("unknown record " + str(op))
        if op != "noop" and day is not None and day > self.max_day:
            self.max_day = day
            self.firsts.append((day, seq))
            self.first_days.append(day)
        entry = rec.get("idem")
        if entry is not None:
            self.put_idem(entry)
        self.mut += 1

    def record(self, rec):
        """Remember an applied record (with its stored answer) in the log."""
        self.log.append(json.dumps(rec, separators=(",", ":")))

    def put_idem(self, entry):
        """Store the answer recorded for an Idempotency-Key (section 12) after checking its shape."""
        if (type(entry) is not list or len(entry) != 6 or type(entry[0]) is not str
                or type(entry[1]) is not str or type(entry[2]) is not str
                or type(entry[3]) is not str or type(entry[4]) is not int
                or type(entry[5]) is not str):
            raise ValueError("bad stored answer")
        self.idem[(entry[0], entry[1])] = entry[2:]

    def _apply_advisory(self, rec, seq):
        """A published advisory opens exposures on the deployments running a covered version."""
        pkey = (rec["ecosystem"], rec["package"])
        out, tup = v_ranges(rec["ranges"], pkey[0])
        adv = Adv(rec["advisory_id"], pkey, out, tup,
                  rec["severity"], rec["likelihood"], rec["day"])
        adv.revs = [(rec["day"], seq, tup, out, rec["severity"])]
        adv.rev_keys = [(rec["day"], seq)]
        self._attach_advisory(adv)
        for dep_id, (text, vt) in self.runners.get(pkey, {}).items():
            if adv.covers(vt):
                self._open(self.deps[dep_id], adv, text, vt, rec["day"])

    def _apply_amend(self, rec, seq):
        """An amendment counts from its day on: exposures open, close or change due day (S4-4, S4-8, S4-15)."""
        adv = self.advs[rec["advisory_id"]]
        day = rec["day"]
        if rec.get("ranges") is not None:
            out, tup = v_ranges(rec["ranges"], adv.pkey[0])
        else:
            out, tup = adv.ranges_out, adv.ranges
        if rec.get("severity") is not None:
            adv.severity = rec["severity"]
        adv.ranges_out, adv.ranges = out, tup
        adv.revs.append((day, seq, tup, out, adv.severity))
        adv.rev_keys.append((day, seq))
        adv.rev_days.append(day)
        adv.amended_day = day
        adv.fixc = {}
        adv.fixg = None
        exposures = self.exposures
        fb = fix_days(adv.severity)
        for dep_id, (text, vt) in list(self.runners.get(adv.pkey, {}).items()):
            e = exposures.get((dep_id, adv.id))
            if adv.covers(vt):
                if e is None:
                    self._open(self.deps[dep_id], adv, text, vt, day)
                else:
                    e.fix_by = e.opened_day + fb
            elif e is not None:
                self._close(dep_id, adv.id, day)

    def _apply_withdraw(self, rec, seq):
        """A withdrawal closes the advisory's exposures at its day (S4-5)."""
        adv = self.advs[rec["advisory_id"]]
        day = rec["day"]
        adv.gone = (day, seq)
        adv.withdrawn_day = day
        for dep_id in list(self.runners.get(adv.pkey, ())):
            if (dep_id, adv.id) in self.exposures:
                self._close(dep_id, adv.id, day)

    def _apply_scan(self, rec, seq):
        """A scan (S4-12): applied to the present, or the deployment is derived again when it is late (S4-18, S4-19)."""
        dep = self.deps[rec["deployment_id"]]
        day = rec["day"]
        new = {}
        for eco, p, text in rec["packages"]:
            new[(eco, p)] = (text, parse_eco(eco, text))
        late = day < self.max_day
        if late:
            self.late.append((seq, day, dep.id))
            self.late_seq.append(seq)
            self._keep(seq, dep.id)
        key = (day, seq)
        i = bisect_right(dep.scan_keys, key)
        prev = dep.scans[i - 1][2] if i else {}
        if new == prev:
            new = prev
        dep.scans.insert(i, (day, seq, new))
        dep.scan_keys.insert(i, key)
        j = bisect_left(dep.scan_days, day)
        if j == len(dep.scan_days) or dep.scan_days[j] != day:
            dep.scan_days.insert(j, day)
        dep.last_scan_day = dep.scan_days[-1]
        dep.ever.update(new)
        last = i == len(dep.scans) - 1
        old = dep.pkgs
        if last:
            for pkey in old:
                if pkey not in new:
                    self.runners[pkey].pop(dep.id, None)
            for pkey, v in new.items():
                self.runners.setdefault(pkey, {})[dep.id] = v
            if new is not old:
                dep.pkgs = new
        if late or not last:
            self._rebuild(dep)
            return
        # the present moment: only the packages that changed can change an exposure
        exposures = self.exposures
        changed = [k for k, v in new.items() if old.get(k, (None,))[0] != v[0]]
        changed.extend(k for k in old if k not in new)
        opens = []
        for pkey in changed:
            cur = new.get(pkey)
            for adv in self.advs_by_pkg.get(pkey, ()):
                e = exposures.get((dep.id, adv.id))
                if cur is not None and adv.gone is None and adv.covers(cur[1]):
                    if e is None:
                        opens.append((adv, cur))
                    else:
                        e.version, e.vt = cur
                elif e is not None:
                    self._close(dep.id, adv.id, day)
        if opens:
            self._open_many(dep, opens, day)

    def _open_many(self, dep, opens, day):
        """`_open` for many exposures of one deployment at once: [(advisory, (text, key))]."""
        exposures = self.exposures
        lives = self.lives.setdefault(dep.id, [])
        ids = []
        per = {}
        for adv, (text, vt) in opens:
            e = Exp(dep, adv, text, vt, day, day + fix_days(adv.severity))
            exposures[(dep.id, adv.id)] = e
            lives.append(e)
            ids.append(adv.id)
            per.setdefault(adv.pkey[0], []).append(adv.id)
        lst = self.dep_exps.setdefault(dep.id, [])
        lst.extend(ids)
        lst.sort()
        for eco, sub in per.items():
            lst = self.dep_exps_eco[eco].setdefault(dep.id, [])
            lst.extend(sub)
            lst.sort()

    # ----- accepted risk ------------------------------------------------
    def accepted_until(self, dep_id, adv_id, day):
        """The highest `until` among the acceptances covering `day`, or None."""
        lst = self.acc.get((dep_id, adv_id))
        if not lst:
            return None
        best = None
        for lo, hi in lst:
            if lo <= day <= hi and (best is None or hi > best):
                best = hi
        return best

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
        """The requirements of release `key` of package `pkey`."""
        rel = self.releases.get(pkey)
        if rel is None:
            return ()
        return rel.reqs.get(key, ())


def _moment_of(entry):
    """Sort key of an event: its moment (day, sequence)."""
    return entry[0], entry[1]


_MOMENT = _moment_of

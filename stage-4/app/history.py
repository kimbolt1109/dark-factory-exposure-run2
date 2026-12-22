"""What the service knew and what it shows: the reads of the state.

`History` is the read side of `State` (app/state.py keeps the transitions): the
exposures open at the end of a day as known now (`as_of`) or as known at the end
of a later day (`known`: what was accepted before the first request with a day
above it), the views of deployments, advisories and exposures, the exposure
listing and the summary. Nothing here changes the state.
"""
from bisect import bisect_left, bisect_right
from operator import attrgetter

from .model import fix_days

_BIG = 1 << 60
KEEP_LIMIT = 1000000     # exposures kept for `known` reads (see History._keep)


def _day_of(entry):
    """The day of a (day, ...) entry, for bisect."""
    return entry[0]


_ADV_ID = attrgetter("adv.id")


class History:
    """Read side of State (a mixin: it uses the State's own fields)."""

    # ----- what was known -----------------------------------------------
    def cutoff(self, known):
        """The sequence of the first accepted request with a day above `known`
        (what is known at the end of day `known` is what was accepted before it),
        or None when there is none."""
        i = bisect_right(self.first_days, known)
        return self.firsts[i][1] if i < len(self.firsts) else None

    def _keep(self, seq, dep_id):
        """Hold the lives of a deployment as they are just before the late scan
        `seq` is applied: they are what a `known` read that leaves that scan out
        shows (nothing accepted after it with a day up to `known` is left in).
        Bounded by a count of exposures; past it the lives are derived again."""
        lives = self.lives.get(dep_id) or ()
        if self.kept + len(lives) <= KEEP_LIMIT:
            self.before[seq] = lives
            self.kept += len(lives)

    def _unknown_from(self, cutoff, known):
        """{deployment id: sequence of its first scan accepted at or after
        `cutoff` and dated no later than `known`}: the days up to `known` are
        read differently for these deployments."""
        out = {}
        late = self.late
        for i in range(bisect_left(self.late_seq, cutoff), len(late)):
            seq, day, dep_id = late[i]
            if day <= known and dep_id not in out:
                out[dep_id] = seq
        return out

    def _known_lives(self, dep, cutoff, seq):
        """The exposures of `dep` as known before sequence `cutoff`: its lives
        before the first scan that was left out, else worked out again."""
        kept = self.before.get(seq)
        if kept is not None:
            return kept
        mut, cache = self._kc
        if mut != self.mut:
            cache = {}
            self._kc = (self.mut, cache)
        key = (cutoff, dep.id)
        got = cache.get(key)
        if got is None:
            got = cache[key] = self.derive(dep, cutoff).lives
        return got

    @staticmethod
    def pkgs_at(dep, day, cutoff=None):
        """What the deployment ran at the end of `day`: its last scan up to then
        (among those accepted before sequence `cutoff`)."""
        i = bisect_right(dep.scan_keys, (day, _BIG)) - 1
        scans = dep.scans
        if cutoff is not None:
            while i >= 0 and scans[i][1] >= cutoff:
                i -= 1
        return scans[i][2] if i >= 0 else {}

    @staticmethod
    def exploited_at(adv, cutoff):
        """The advisory's `exploited_day` as known before sequence `cutoff`."""
        ed = adv.exploited_day
        if ed is not None and cutoff is not None and adv.exploit_seq >= cutoff:
            return None
        return ed

    # ----- reads --------------------------------------------------------
    def dep_view(self, dep):
        """A deployment as it is now."""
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
        """The deployment as it stood at the end of `day`, as known now."""
        m = dep.meta_hist[bisect_right(dep.meta_hist, day, key=_day_of) - 1]
        pk = self.pkgs_at(dep, day)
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
        """An advisory as it is now, with amended_day and withdrawn_day (S4-7)."""
        return {
            "advisory_id": adv.id,
            "ecosystem": adv.pkey[0],
            "package": adv.pkey[1],
            "ranges": [dict(r) for r in adv.ranges_out],
            "severity": adv.severity,
            "likelihood": adv.likelihood,
            "published_day": adv.published_day,
            "exploited_day": adv.exploited_day,
            "amended_day": adv.amended_day,
            "withdrawn_day": adv.withdrawn_day,
        }

    def exp_view(self, e):
        """An open exposure as it is now, with accepted_until (S4-26, S4-27)."""
        day = self.max_day
        until = self.accepted_until(e.dep.id, e.adv.id, day) if self.acc else None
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
            "overdue": day > e.fix_by and until is None,
            "accepted_until": until,
        }

    def exp_view_at(self, e, pk, via, day, cutoff):
        """An exposure as it stood at the end of `day` as known at `cutoff` (S4-15, S4-16, S4-21)."""
        adv = e.adv
        pkey = adv.pkey
        fix_by = e.opened_day + fix_days(adv.severity_at(day))
        until = self.accepted_until(e.dep.id, adv.id, day) if self.acc else None
        ed = self.exploited_at(adv, cutoff)
        return {
            "deployment_id": e.dep.id,
            "advisory_id": adv.id,
            "ecosystem": pkey[0],
            "package": pkey[1],
            "version": pk[pkey][0],
            "via": via.get(pkey, []),
            "opened_day": e.opened_day,
            "fix_by": fix_by,
            "exploited": ed is not None and ed <= day,
            "overdue": day > fix_by and until is None,
            "accepted_until": until,
        }

    def fleet_at(self, day, known=None):
        """The exposures open at the end of `day` as known at the end of `known`
        (see `_Fleet`); the last few asked for are kept until the state changes."""
        if self._at_mut != self.mut:
            self._at = {}
            self._sums = {}
            self._at_mut = self.mut
        fleet = self._at.get((day, known))
        if fleet is None:
            if len(self._at) >= 12:
                self._at.clear()
            fleet = self._at[(day, known)] = _Fleet(self, day, known)
        return fleet

    def list_exposures(self, dep_ids, after, limit, ecosystem=None, as_of=None, known=None):
        """Open exposures (of `ecosystem` when given) of the sorted deployment
        ids `dep_ids`, after the (deployment_id, advisory_id) pair `after`, at
        most `limit`; returns (views, has_more). With `as_of`, those open at the
        end of that day (as known at the end of `known`, when given)."""
        if as_of is not None:
            return self._list_at(dep_ids, after, limit, ecosystem, as_of, known)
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

    def _list_at(self, dep_ids, after, limit, ecosystem, day, known):
        """`list_exposures` for an as_of read; the deployments' rows are made as the page reaches them."""
        rows = self.fleet_at(day, known)
        cutoff = rows.cutoff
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
            via = self.graph(ent[1])[1] if j < len(lst) else None
            while j < len(lst):
                if len(out) > limit:
                    break
                e = lst[j]
                j += 1
                if ecosystem is None or e.adv.pkey[0] == ecosystem:
                    out.append((e, ent[1], via))
            if len(out) > limit:
                break
        more = len(out) > limit
        return [self.exp_view_at(e, pk, via, day, cutoff) for e, pk, via in out[:limit]], more

    def summary(self, as_of=None, known=None):
        """GET /summary: now, or as_of (and known) when given; accepted exposures weigh 0 (S4-27)."""
        if as_of is not None:
            return self._summary_at(as_of, known)
        cached = self._summary
        if cached is not None and cached[0] == self.mut:
            return cached[1]
        d = self.max_day
        n = overdue = exploited = risk = 0
        acc = bool(self.acc)
        for e in self.exposures.values():
            n += 1
            adv = e.adv
            ed = adv.exploited_day
            if ed is not None:
                exploited += 1
            if acc and self.accepted_until(e.dep.id, adv.id, d) is not None:
                continue
            w = e.dep.crit * adv.severity
            if ed is not None and ed <= d:
                w *= 10
            if d > e.fix_by:
                overdue += 1
                w *= 5
            risk += w
        res = {"day": d, "open_exposures": n, "overdue": overdue,
               "exploited_open": exploited, "risk": risk}
        self._summary = (self.mut, res)
        return res

    def _summary_at(self, d, known):
        """The summary of the exposures open at the end of day `d` as known at `known`."""
        fleet = self.fleet_at(d, known)       # also drops what a change made stale
        got = self._sums.get((d, known))
        if got is not None:
            return got
        cutoff = fleet.cutoff
        n = overdue = exploited = risk = 0
        acc = bool(self.acc)
        per = {}          # advisory -> (severity on d, days to fix it, exploited on d)
        for dep_id, ent in fleet.items():
            dep = self.deps[dep_id]
            crit = dep.meta_hist[bisect_right(dep.meta_hist, d, key=_day_of) - 1][1]
            sub = 0
            for e in ent[0]:
                adv = e.adv
                n += 1
                p = per.get(adv)
                if p is None:
                    ed = self.exploited_at(adv, cutoff)
                    sev = adv.severity_at(d)
                    p = per[adv] = (sev, fix_days(sev), ed is not None and ed <= d)
                sev, days, expl = p
                if expl:
                    exploited += 1
                if acc and self.accepted_until(dep_id, adv.id, d) is not None:
                    continue
                w = sev * 10 if expl else sev
                if d > e.opened_day + days:
                    overdue += 1
                    w *= 5
                sub += w
            risk += crit * sub
        if len(self._sums) >= 256:
            self._sums.clear()
        got = self._sums[(d, known)] = {"day": d, "open_exposures": n, "overdue": overdue,
                                        "exploited_open": exploited, "risk": risk}
        return got


class _Fleet:
    """The exposures open at the end of `day` as known at the end of `known`,
    worked out deployment by deployment as they are asked for."""
    __slots__ = ("st", "day", "cutoff", "affected", "rows")

    def __init__(self, st, day, known):
        """Work out which deployments differ for `known`; the rows are made on demand."""
        self.st = st
        self.day = day
        self.cutoff = None
        self.affected = {}
        if known is not None:
            self.cutoff = st.cutoff(known)
            if self.cutoff is not None:
                self.affected = st._unknown_from(self.cutoff, known)
        self.rows = {}

    def get(self, dep_id):
        """([Exp by advisory id], packages) of the deployment, or None."""
        rows = self.rows
        if dep_id in rows:
            return rows[dep_id]
        st = self.st
        dep = st.deps[dep_id]
        day = self.day
        if dep_id in self.affected:
            lives = st._known_lives(dep, self.cutoff, self.affected[dep_id])
        else:
            lives = st.lives.get(dep_id)
        ent = None
        if lives:
            sel = [e for e in lives
                   if e.opened_day <= day and (e.closed_day is None or e.closed_day > day)]
            if sel:
                sel.sort(key=_ADV_ID)
                ent = (sel, st.pkgs_at(dep, day, self.cutoff))
        rows[dep_id] = ent
        return ent

    def items(self):
        """The deployments with open exposures, in id order."""
        for dep_id in self.st.dep_sorted:
            ent = self.get(dep_id)
            if ent is not None:
                yield dep_id, ent

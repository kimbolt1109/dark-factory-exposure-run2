"""Plain records held in memory. A package key is (ecosystem, name)."""
from bisect import bisect_left, bisect_right


class Dep:
    __slots__ = ("id", "team", "crit", "windows", "pkgs", "last_scan_day",
                 "meta_hist", "scans", "scan_keys", "scan_days", "ever", "base", "via")

    def __init__(self, dep_id, team, crit, windows):
        self.id = dep_id
        self.team = team
        self.crit = crit
        self.windows = windows
        self.pkgs = {}            # package key -> (version text, order key)
        self.last_scan_day = None
        # What the deployment was at the end of each day it changed, oldest
        # first (a day may appear more than once; the last entry of a day
        # counts): (day, criticality, windows) and (day, pkgs), the first made
        # when the deployment is created, day -1; and the days of its scans.
        self.meta_hist = [(-1, crit, windows)]
        # Every scan, in moment order: (day, sequence, packages) and the parallel
        # (day, sequence) keys; the packages dict of a scan that changes nothing is
        # the previous one. `scan_days`: the distinct days of the scans, sorted.
        self.scans = []
        self.scan_keys = []
        self.scan_days = []
        self.ever = set()         # every package key the deployment ever ran
        self.base = None          # what an imported document made it: see State.seal_base
        self.via = None

    def rebase(self):
        """Make the present the whole history (a deployment built from an
        exported document that carries none)."""
        self.meta_hist = [(-1, self.crit, self.windows)]
        self.scans = [(-1, -1, self.pkgs)] if self.pkgs else []
        self.scan_keys = [(d, s) for d, s, _ in self.scans]
        self.scan_days = [] if self.last_scan_day is None else [self.last_scan_day]
        self.ever = set(self.pkgs)


class Adv:
    __slots__ = ("id", "pkey", "ranges_out", "ranges", "severity",
                 "likelihood", "published_day", "exploited_day", "fixc", "fixg",
                 "revs", "rev_keys", "rev_days", "gone", "amended_day", "withdrawn_day",
                 "exploit_seq")

    def __init__(self, adv_id, pkey, ranges_out, ranges, severity,
                 likelihood, published_day, exploited_day=None):
        self.id = adv_id
        self.pkey = pkey
        self.ranges_out = ranges_out
        self.ranges = ranges      # [(lo key, hi key)]
        self.severity = severity
        self.likelihood = likelihood
        self.published_day = published_day
        self.exploited_day = exploited_day
        self.fixc = {}            # version text -> fix target, see planner.fixtarget
        self.fixg = None          # release generation the fixc entries hold for
        # What the advisory was at each moment it changed, oldest first:
        # (day, sequence, ranges, ranges as given, severity); the first is its
        # publication. `gone`: (day, sequence) of its withdrawal.
        self.revs = [(published_day, -1, ranges, ranges_out, severity)]
        self.rev_keys = [(published_day, -1)]
        self.rev_days = [published_day]
        self.gone = None
        self.amended_day = None
        self.withdrawn_day = None
        self.exploit_seq = -1     # sequence of the request that flagged it

    def covers(self, key):
        for lo, hi in self.ranges:
            if lo <= key < hi:
                return True
        return False

    def ranges_at(self, moment):
        """The ranges the advisory has at `moment` (day, sequence), or None
        before its publication or after its withdrawal."""
        if self.gone is not None and self.gone <= moment:
            return None
        i = bisect_right(self.rev_keys, moment)
        return self.revs[i - 1][2] if i else None

    def severity_at(self, day):
        """The severity at the end of `day`."""
        i = bisect_right(self.rev_days, day)
        return self.revs[i - 1][4] if i else self.revs[0][4]


class Exp:
    __slots__ = ("dep", "adv", "version", "vt", "opened_day", "fix_by", "closed_day")

    def __init__(self, dep, adv, version, vt, opened_day, fix_by):
        self.dep = dep
        self.adv = adv
        self.version = version    # text as the latest scan wrote it
        self.vt = vt              # order key
        self.opened_day = opened_day
        self.fix_by = fix_by
        self.closed_day = None    # day a scan closed it; None while open


class Releases:
    """Released versions of one package, kept sorted by order key."""
    __slots__ = ("vers", "strs", "days", "yanked", "reqs", "reqs_out")

    def __init__(self):
        self.vers = []     # sorted order keys
        self.strs = []     # parallel texts, as released
        self.days = {}     # order key -> release day
        self.yanked = {}   # order key -> yank day
        self.reqs = {}     # order key -> ((package name, lo, hi), ...), only if any
        self.reqs_out = {}  # order key -> requires as given, only if any

    def add(self, key, text, day, reqs=(), reqs_out=()):
        i = bisect_left(self.vers, key)
        self.vers.insert(i, key)
        self.strs.insert(i, text)
        self.days[key] = day
        if reqs:
            self.reqs[key] = tuple(reqs)
            self.reqs_out[key] = list(reqs_out)

    def text_of(self, key):
        return self.strs[bisect_left(self.vers, key)]

    def gen(self):
        return (len(self.vers), len(self.yanked))


def fix_days(severity):
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def ranges_cover(ranges, key):
    for lo, hi in ranges:
        if lo <= key < hi:
            return True
    return False


def weight(exp, day):
    """Weight of an open exposure on `day` (stage-1 spec section 11)."""
    adv = exp.adv
    w = exp.dep.crit * adv.severity
    ed = adv.exploited_day
    if ed is not None and ed <= day:
        w *= 10
    if day > exp.fix_by:
        w *= 5
    return w

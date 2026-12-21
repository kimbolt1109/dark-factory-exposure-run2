"""Plain records held in memory."""
from bisect import bisect_left


class Dep:
    __slots__ = ("id", "team", "crit", "windows", "pkgs", "last_scan_day")

    def __init__(self, dep_id, team, crit, windows):
        self.id = dep_id
        self.team = team
        self.crit = crit
        self.windows = windows
        self.pkgs = {}            # package -> version text
        self.last_scan_day = None


class Adv:
    __slots__ = ("id", "package", "ranges_out", "ranges", "severity",
                 "likelihood", "published_day", "exploited_day")

    def __init__(self, adv_id, package, ranges_out, ranges, severity,
                 likelihood, published_day, exploited_day=None):
        self.id = adv_id
        self.package = package
        self.ranges_out = ranges_out
        self.ranges = ranges
        self.severity = severity
        self.likelihood = likelihood
        self.published_day = published_day
        self.exploited_day = exploited_day

    def covers(self, version):
        for lo, hi in self.ranges:
            if lo <= version < hi:
                return True
        return False


class Exp:
    __slots__ = ("dep", "adv", "version", "vt", "opened_day", "fix_by")

    def __init__(self, dep, adv, version, vt, opened_day, fix_by):
        self.dep = dep
        self.adv = adv
        self.version = version
        self.vt = vt
        self.opened_day = opened_day
        self.fix_by = fix_by


class Releases:
    """Released versions of one package, kept sorted."""
    __slots__ = ("vers", "strs", "days")

    def __init__(self):
        self.vers = []   # sorted version tuples
        self.strs = []   # parallel version texts
        self.days = {}   # version tuple -> release day

    def add(self, vt, text, day):
        i = bisect_left(self.vers, vt)
        self.vers.insert(i, vt)
        self.strs.insert(i, text)
        self.days[vt] = day


def fix_days(severity):
    if severity >= 90:
        return 7
    if severity >= 70:
        return 30
    if severity >= 40:
        return 90
    return 180


def weight(exp, day):
    """Weight of an open exposure on `day` (spec section 11)."""
    adv = exp.adv
    w = exp.dep.crit * adv.severity
    ed = adv.exploited_day
    if ed is not None and ed <= day:
        w *= 10
    if day > exp.fix_by:
        w *= 5
    return w

"""Plain records held in memory. A package key is (ecosystem, name)."""
from bisect import bisect_left


class Dep:
    __slots__ = ("id", "team", "crit", "windows", "pkgs", "last_scan_day")

    def __init__(self, dep_id, team, crit, windows):
        self.id = dep_id
        self.team = team
        self.crit = crit
        self.windows = windows
        self.pkgs = {}            # package key -> (version text, order key)
        self.last_scan_day = None


class Adv:
    __slots__ = ("id", "pkey", "ranges_out", "ranges", "severity",
                 "likelihood", "published_day", "exploited_day", "fixc", "fixg")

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

    def covers(self, key):
        for lo, hi in self.ranges:
            if lo <= key < hi:
                return True
        return False


class Exp:
    __slots__ = ("dep", "adv", "version", "vt", "opened_day", "fix_by")

    def __init__(self, dep, adv, version, vt, opened_day, fix_by):
        self.dep = dep
        self.adv = adv
        self.version = version    # text as the latest scan wrote it
        self.vt = vt              # order key
        self.opened_day = opened_day
        self.fix_by = fix_by


class Releases:
    """Released versions of one package, kept sorted by order key."""
    __slots__ = ("vers", "strs", "days", "yanked")

    def __init__(self):
        self.vers = []     # sorted order keys
        self.strs = []     # parallel texts, as released
        self.days = {}     # order key -> release day
        self.yanked = {}   # order key -> yank day

    def add(self, key, text, day):
        i = bisect_left(self.vers, key)
        self.vers.insert(i, key)
        self.strs.insert(i, text)
        self.days[key] = day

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

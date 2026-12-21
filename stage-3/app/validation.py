"""Body and field validation. Every failure raises Invalid (-> 422)."""
import re

from .eco import ECOSYSTEMS, NEG_INF, POS_INF, parse as parse_eco

ID_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
LIMIT_RE = re.compile(r"[0-9]{1,9}")
TOKEN_CHARS = re.compile(r"[\x21-\x7e]{1,256}")


class Invalid(Exception):
    pass


def is_int(x):
    return type(x) is int


def obj(x, required, optional=()):
    if type(x) is not dict:
        raise Invalid("an object is required")
    for k in x:
        if k not in required and k not in optional:
            raise Invalid("unknown field %r" % (k,))
    for k in required:
        if k not in x:
            raise Invalid("missing field %r" % (k,))
    return x


def ident(x, what="id"):
    if type(x) is not str or ID_RE.fullmatch(x) is None:
        raise Invalid("invalid %s" % what)
    return x


def valid_id(x):
    return type(x) is str and ID_RE.fullmatch(x) is not None


def name(x):
    if type(x) is not str or NAME_RE.fullmatch(x) is None:
        raise Invalid("invalid package name")
    return x


def day(x):
    if not is_int(x) or x < 0:
        raise Invalid("day must be an integer of 0 or more")
    return x


def int_range(x, lo, hi, what):
    if not is_int(x) or x < lo or x > hi:
        raise Invalid("%s must be an integer from %d to %d" % (what, lo, hi))
    return x


def ecosystem(b):
    """The ecosystem a record names: absent means plain, anything else listed."""
    if "ecosystem" not in b:
        return "plain"
    e = b["ecosystem"]
    if type(e) is not str or e not in ECOSYSTEMS:
        raise Invalid("invalid ecosystem")
    return e


def version(x, eco):
    """Order key of `x` as a version of ecosystem `eco`."""
    key = parse_eco(eco, x)
    if key is None:
        raise Invalid("invalid version")
    return key


def windows(x):
    if type(x) is not list or not x:
        raise Invalid("windows must be a non-empty list")
    seen = set()
    for w in x:
        int_range(w, 0, 6, "window")
        if w in seen:
            raise Invalid("windows must be distinct")
        seen.add(w)
    return list(x)


def criticality(x):
    return int_range(x, 1, 5, "criticality")


def one_range(r, eco):
    """(as_given dict, (lo, hi) order keys) for one range of `eco`."""
    obj(r, ("introduced", "fixed"))
    intro, fixed = r["introduced"], r["fixed"]
    lo, hi = NEG_INF, POS_INF
    if intro is not None:
        lo = version(intro, eco)
    if fixed is not None:
        hi = version(fixed, eco)
    if intro is not None and fixed is not None and not lo < hi:
        raise Invalid("introduced must be older than fixed")
    return {"introduced": intro, "fixed": fixed}, (lo, hi)


def ranges(x, eco):
    """Return (as_given list, [(lo, hi)] order keys) for ranges of `eco`."""
    if type(x) is not list or not 1 <= len(x) <= 10:
        raise Invalid("ranges must hold 1 to 10 ranges")
    out, tup = [], []
    for r in x:
        given, pair = one_range(r, eco)
        out.append(given)
        tup.append(pair)
    return out, tup


def requirements(x, eco, own):
    """Return (as_given list, [(package name, lo, hi)]) for the `requires` of a
    release of package `own` in ecosystem `eco`: at most 10, each naming another
    package once, with a range of its versions."""
    if type(x) is not list or len(x) > 10:
        raise Invalid("requires must be a list of at most 10 requirements")
    out, tup, seen = [], [], set()
    for r in x:
        obj(r, ("package", "range"))
        p = name(r["package"])
        if p == own:
            raise Invalid("a release cannot require its own package")
        if p in seen:
            raise Invalid("a package is required at most once")
        seen.add(p)
        given, (lo, hi) = one_range(r["range"], eco)
        out.append({"package": p, "range": given})
        tup.append((p, lo, hi))
    return out, tup


def package_list(x):
    """Scan entries: [(ecosystem, package, version text, order key)]."""
    if type(x) is not list:
        raise Invalid("packages must be a list")
    seen = set()
    out = []
    for e in x:
        obj(e, ("package", "version"), ("ecosystem",))
        eco = ecosystem(e)
        p = name(e["package"])
        key = version(e["version"], eco)
        if (eco, p) in seen:
            raise Invalid("package listed twice")
        seen.add((eco, p))
        out.append((eco, p, e["version"], key))
    return out


def token_value(x):
    if type(x) is not str or TOKEN_CHARS.fullmatch(x) is None:
        raise Invalid("invalid token")
    return x


def reset_body(b):
    """Validate a reset body. Returns it unchanged when valid."""
    obj(b, ("teams", "deployments", "feed_token", "scanner_token", "ops_token"))
    tokens = set()

    def tok(t):
        if type(t) is not str or t == "" or t in tokens:
            raise Invalid("tokens must be unique non-empty strings")
        tokens.add(t)

    teams = b["teams"]
    if type(teams) is not list:
        raise Invalid("teams must be a list")
    team_ids = set()
    for t in teams:
        obj(t, ("team_id", "token"))
        tid = ident(t["team_id"], "team_id")
        if tid in team_ids:
            raise Invalid("duplicate team_id")
        team_ids.add(tid)
        tok(t["token"])
    for k in ("feed_token", "scanner_token", "ops_token"):
        tok(b[k])
    deps = b["deployments"]
    if type(deps) is not list:
        raise Invalid("deployments must be a list")
    dep_ids = set()
    for d in deps:
        obj(d, ("deployment_id", "team_id", "criticality", "windows"))
        did = ident(d["deployment_id"], "deployment_id")
        if did in dep_ids:
            raise Invalid("duplicate deployment_id")
        dep_ids.add(did)
        if type(d["team_id"]) is not str or d["team_id"] not in team_ids:
            raise Invalid("deployment team_id is not a listed team")
        criticality(d["criticality"])
        windows(d["windows"])
    return b

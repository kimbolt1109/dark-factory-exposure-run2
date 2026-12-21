"""State export and import (spec section 13).

The document is {"format": MARK, "digest": sha256 of the payload, "payload": {...}}.
The journal's first record is always a snapshot made with `export_doc`.
"""
import hashlib
import json
from bisect import insort

from .model import Dep, Adv, Exp
from .state import State
from .validation import Invalid, ranges as v_ranges
from .versions import parse_version

MARK = "exposure-stage1-state-v1"

_KEYS = ("teams", "feed_token", "scanner_token", "ops_token", "history",
         "deployments", "releases", "advisories", "exposures", "plans",
         "max_day", "idem")


def _digest(payload):
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def export_doc(st):
    ct = st.caller_token
    payload = {
        "teams": [{"team_id": t, "token": ct["team:" + t]} for t in sorted(st.teams)],
        "feed_token": ct["feed"],
        "scanner_token": ct["scanner"],
        "ops_token": ct["ops"],
        "history": sorted(st.history),
        "deployments": [
            {"deployment_id": d.id, "team_id": d.team, "criticality": d.crit,
             "windows": list(d.windows),
             "packages": [[p, d.pkgs[p]] for p in sorted(d.pkgs)],
             "last_scan_day": d.last_scan_day}
            for d in (st.deps[i] for i in st.dep_sorted)],
        "releases": [[p, st.releases[p].strs[i], st.releases[p].days[v]]
                     for p in sorted(st.releases)
                     for i, v in enumerate(st.releases[p].vers)],
        "advisories": [st.adv_view(a) for a in st.advs.values()],
        "exposures": [[e.dep.id, e.adv.id, e.version, e.opened_day, e.fix_by]
                      for _, e in sorted(st.exposures.items())],
        "plans": [st.plans[d] for d in sorted(st.plans)],
        "max_day": st.max_day,
        "idem": [[c, k] + v for (c, k), v in st.idem.items()],
    }
    return {"format": MARK, "digest": _digest(payload), "payload": payload}


def import_doc(doc):
    """Build a State from a document; raise Invalid for anything else."""
    try:
        return _import(doc)
    except Invalid:
        raise
    except Exception as exc:  # any malformed content
        raise Invalid("not an exported document: %s" % type(exc).__name__)


def _import(doc):
    if type(doc) is not dict or set(doc) != {"format", "digest", "payload"}:
        raise Invalid("not an exported document")
    if doc["format"] != MARK:
        raise Invalid("not an exported document")
    p = doc["payload"]
    if type(p) is not dict or set(p) != set(_KEYS):
        raise Invalid("not an exported document")
    if doc["digest"] != _digest(p):
        raise Invalid("digest mismatch")
    st = State()
    for t in p["teams"]:
        st.teams.add(t["team_id"])
        st.caller_token["team:" + t["team_id"]] = t["token"]
        st.owner[t["token"]] = "team:" + t["team_id"]
    for caller, key in (("feed", "feed_token"), ("scanner", "scanner_token"),
                        ("ops", "ops_token")):
        st.caller_token[caller] = p[key]
        st.owner[p[key]] = caller
    st.history = set(p["history"])
    for d in p["deployments"]:
        dep = Dep(d["deployment_id"], d["team_id"], d["criticality"],
                  list(d["windows"]))
        dep.pkgs = {pk: v for pk, v in d["packages"]}
        dep.last_scan_day = d["last_scan_day"]
        st.add_dep(dep)
        for pk, v in dep.pkgs.items():
            st.runners.setdefault(pk, {})[dep.id] = (v, parse_version(v))
    for pk, v, day in p["releases"]:
        st.add_release(pk, v, day)
    for a in p["advisories"]:
        out, tup = v_ranges(a["ranges"])
        st._attach_advisory(Adv(a["advisory_id"], a["package"], out, tup,
                                a["severity"], a["likelihood"],
                                a["published_day"], a["exploited_day"]))
    for dep_id, adv_id, v, opened, fix_by in p["exposures"]:
        st.exposures[(dep_id, adv_id)] = Exp(
            st.deps[dep_id], st.advs[adv_id], v, parse_version(v), opened, fix_by)
        insort(st.dep_exps.setdefault(dep_id, []), adv_id)
    for plan in p["plans"]:
        st.plans[plan["day"]] = plan
    st.max_day = p["max_day"]
    for entry in p["idem"]:
        st.put_idem(entry)
    return st

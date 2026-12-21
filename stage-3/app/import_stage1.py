"""Reader of the document the accepted stage-1 service exports.

Stage-1 format: {"format": "exposure-stage1-state-v1", "digest": sha256 of the
payload text, "payload": {...}} where the payload text is the compact JSON of
the payload in document order. Every package in it is in `plain`; the
exposures are {deployment_id: [[advisory_id, opened_day], ...]} and carry the
deployment's version and the advisory's fix-by term implicitly.
"""
import hashlib
import json

from .eco import parse as parse_eco
from .model import Dep, Adv, Exp, fix_days
from .state import State
from .validation import Invalid, ranges as v_ranges

MARK = "exposure-stage1-state-v1"

_KEYS = ("teams", "feed_token", "scanner_token", "ops_token", "history",
         "deployments", "releases", "advisories", "exposures", "plans",
         "max_day", "idem")


def _digest(payload):
    text = json.dumps(payload, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def import_doc(doc):
    """Build a State from a stage-1 document; Invalid when it is damaged."""
    if doc["digest"] != _digest(doc["payload"]):
        raise Invalid("digest mismatch")
    p = doc["payload"]
    if type(p) is not dict or set(p) != set(_KEYS):
        raise Invalid("not an exported document")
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
        for name, text in d["packages"]:
            key = parse_eco("plain", text)
            dep.pkgs[("plain", name)] = (text, key)
            st.runners.setdefault(("plain", name), {})[dep.id] = (text, key)
        dep.last_scan_day = d["last_scan_day"]
        dep.rebase()
        st.add_dep(dep)
    for name, text, day in p["releases"]:
        st.add_release(("plain", name), text, day)
    for a in p["advisories"]:
        out, tup = v_ranges(a["ranges"], "plain")
        st._attach_advisory(Adv(a["advisory_id"], ("plain", a["package"]), out, tup,
                                a["severity"], a["likelihood"],
                                a["published_day"], a["exploited_day"]))
    for dep_id, rows in p["exposures"].items():
        dep = st.deps[dep_id]
        for adv_id, opened in rows:
            adv = st.advs[adv_id]
            text, key = dep.pkgs[adv.pkey]
            e = st.exposures[(dep_id, adv_id)] = Exp(
                dep, adv, text, key, opened, opened + fix_days(adv.severity))
            st.lives.setdefault(dep_id, []).append(e)
        ids = sorted(r[0] for r in rows)
        st.dep_exps[dep_id] = ids
        st.dep_exps_eco["plain"][dep_id] = list(ids)
    for plan in p["plans"]:
        st.plans[plan["day"]] = plan
    st.max_day = p["max_day"]
    st.floor = st.max_day
    for entry in p["idem"]:
        st.put_idem(entry)
    return st

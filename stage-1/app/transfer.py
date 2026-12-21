"""State export and import (spec section 13).

The document is {"format": MARK, "digest": sha256 of the payload, "payload": {...}}.
The journal's first record is always a snapshot made with `export_doc`.
"""
import hashlib
import json

from .model import Dep, Adv, Exp, fix_days
from .state import State
from .validation import Invalid, ranges as v_ranges
from .versions import parse_version

MARK = "exposure-stage1-state-v1"

_KEYS = ("teams", "feed_token", "scanner_token", "ops_token", "history",
         "deployments", "releases", "advisories", "exposures", "plans",
         "max_day", "idem")


def _text(payload):
    """Canonical text of a payload (document order, no spaces)."""
    return json.dumps(payload, separators=(",", ":"))


def _digest_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _payload(st):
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
        # Compact: per deployment, [advisory_id, opened_day] in advisory order.
        # The version is the one the deployment runs and fix_by follows from
        # opened_day and the advisory's severity (both fixed once set).
        "exposures": _exposure_rows(st),
        "plans": [st.plans[d] for d in sorted(st.plans)],
        "max_day": st.max_day,
        "idem": [[c, k] + v for (c, k), v in st.idem.items()],
    }
    return payload


def _exposure_rows(st):
    exposures = st.exposures
    out = {}
    for dep_id in st.dep_sorted:
        advs = st.dep_exps.get(dep_id)
        if advs:
            out[dep_id] = [[a, exposures[(dep_id, a)].opened_day] for a in advs]
    return out


def export_doc(st):
    payload = _payload(st)
    return {"format": MARK, "digest": _digest_of(_text(payload)), "payload": payload}


def export_text(st):
    """The export document as JSON text, built from one serialisation of the
    payload and remembered until the state next changes."""
    cached = st._export
    if cached is not None and cached[0] == st.mut:
        return cached[1]
    text = _text(_payload(st))
    doc = '{"format":"%s","digest":"%s","payload":%s}' % (MARK, _digest_of(text), text)
    st._export = (st.mut, doc)
    return doc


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
    if doc["digest"] != _digest_of(_text(p)):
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
    for dep_id, rows in p["exposures"].items():
        dep = st.deps[dep_id]
        ids = []
        for adv_id, opened in rows:
            adv = st.advs[adv_id]
            v = dep.pkgs[adv.package]
            st.exposures[(dep_id, adv_id)] = Exp(
                dep, adv, v, parse_version(v), opened, opened + fix_days(adv.severity))
            ids.append(adv_id)
        ids.sort()
        st.dep_exps[dep_id] = ids
    for plan in p["plans"]:
        st.plans[plan["day"]] = plan
    st.max_day = p["max_day"]
    for entry in p["idem"]:
        st.put_idem(entry)
    return st

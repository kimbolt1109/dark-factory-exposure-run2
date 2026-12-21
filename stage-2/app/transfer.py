"""State export and import (stage-1 spec section 13, extended in stage 2).

The stage-2 document is {"format": MARK, "digest": sha256 of the payload,
"payload": {...}}. The importer also reads the document the stage-1 service
exports (see import_stage1) and answers 422 to anything else. The journal's
first record is always a snapshot made with `export_doc`.
"""
import hashlib
import json

from . import import_stage1
from .eco import parse as parse_eco
from .model import Dep, Adv, Exp, fix_days
from .state import State
from .validation import Invalid, ranges as v_ranges

MARK = "exposure-stage2-state-v1"

_KEYS = ("teams", "feed_token", "scanner_token", "ops_token", "history",
         "deployments", "releases", "yanks", "freezes", "advisories",
         "exposures", "plans", "max_day", "idem")


def _text(payload):
    """Canonical text of a payload (document order, no spaces)."""
    return json.dumps(payload, separators=(",", ":"))


def _digest_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _payload(st, idem=True, plans=True, exposures=True):
    """The payload as a dict, in document order. With idem/plans False those
    two sections are left out (export_text serialises them from cached
    fragments)."""
    ct = st.caller_token
    out = {
        "teams": [{"team_id": t, "token": ct["team:" + t]} for t in sorted(st.teams)],
        "feed_token": ct["feed"],
        "scanner_token": ct["scanner"],
        "ops_token": ct["ops"],
        "history": sorted(st.history),
        "deployments": [
            {"deployment_id": d.id, "team_id": d.team, "criticality": d.crit,
             "windows": list(d.windows),
             "packages": [[k[0], k[1], d.pkgs[k][0]] for k in sorted(d.pkgs)],
             "last_scan_day": d.last_scan_day}
            for d in (st.deps[i] for i in st.dep_sorted)],
        "releases": [[k[0], k[1], rel.strs[i], rel.days[v]]
                     for k, rel in sorted(st.releases.items())
                     for i, v in enumerate(rel.vers)],
        "yanks": [[k[0], k[1], rel.text_of(v), day]
                  for k, rel in sorted(st.releases.items())
                  for v, day in sorted(rel.yanked.items())],
        "freezes": [[d, lo, hi] for d in sorted(st.freezes) for lo, hi in st.freezes[d]],
        "advisories": [st.adv_view(a) for a in st.advs.values()],
        # Compact: per deployment, [advisory_id, opened_day] in advisory order.
        # The version is the one the deployment runs and fix_by follows from
        # opened_day and the advisory's severity (both fixed once set).
    }
    if exposures:
        out["exposures"] = _exposure_rows(st)
    if plans:
        out["plans"] = [st.plans[d] for d in sorted(st.plans)]
    out["max_day"] = st.max_day
    if idem:
        out["idem"] = [[c, k] + v for (c, k), v in st.idem.items()]
    return out


def _frags(cache, items):
    """Text of each (key, value) in `items`, from `cache` when the value is
    the one the text was made from."""
    out = []
    for key, v in items:
        f = cache.get(key)
        if f is None or f[0] is not v:
            f = cache[key] = (v, json.dumps(v, separators=(",", ":")))
        out.append(f[1])
    return out


def _joined(frags):
    out = []
    for f in frags:
        out.append(f)
        out.append(",")
    if out:
        out.pop()
    return out


def _parts(st):
    """Pieces whose concatenation is _text(_payload(st)). The plans, the
    stored retry answers and each deployment's exposure list (most of the
    document at volume) come from fragments kept per entry, so a repeated
    export does not serialise them again."""
    dumps = json.dumps
    body = _payload(st, idem=False, plans=False, exposures=False)
    parts = []
    first = True
    for k, v in body.items():
        parts.append('%s"%s":%s' % ("{" if first else ",", k, dumps(v, separators=(",", ":"))))
        first = False
        if k == "advisories":
            parts.append(',"exposures":{')
            ef = st._exp_frag
            for dep_id in st.dep_sorted:
                advs = st.dep_exps.get(dep_id)
                if not advs:
                    continue
                f = ef.get(dep_id)
                if f is None:
                    exps = st.exposures
                    f = ef[dep_id] = '%s:%s' % (dumps(dep_id), dumps(
                        [[a, exps[(dep_id, a)].opened_day] for a in advs],
                        separators=(",", ":")))
                parts.append(f)
                parts.append(",")
            if parts[-1] == ",":
                parts.pop()
            parts.append('},"plans":[')
            parts.extend(_joined(_frags(st._plan_frag, ((d, st.plans[d]) for d in sorted(st.plans)))))
            parts.append("]")
    parts.append(',"idem":[')
    idf = st._idem_frag
    idem = []
    for ck, v in st.idem.items():
        f = idf.get(ck)
        if f is None or f[0] is not v:
            f = idf[ck] = (v, json.dumps([ck[0], ck[1]] + v, separators=(",", ":")))
        idem.append(f[1])
    parts.extend(_joined(idem))
    parts.append("]}")
    return parts


def _payload_text(st):
    return "".join(_parts(st))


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
    parts = _parts(st)
    h = hashlib.sha256()
    for piece in parts:
        h.update(piece.encode("utf-8"))
    doc = "".join(['{"format":"%s","digest":"%s","payload":' % (MARK, h.hexdigest())]
                  + parts + ["}"])
    st._export = (st.mut, doc)
    return doc


def import_doc(doc):
    """Build a State from a stage-2 or stage-1 document; raise Invalid for
    anything else."""
    try:
        if type(doc) is not dict or set(doc) != {"format", "digest", "payload"}:
            raise Invalid("not an exported document")
        if doc["format"] == import_stage1.MARK:
            return import_stage1.import_doc(doc)
        if doc["format"] != MARK:
            raise Invalid("not an exported document")
        return _import(doc)
    except Invalid:
        raise
    except Exception as exc:  # any malformed content
        raise Invalid("not an exported document: %s" % type(exc).__name__)


def _import(doc):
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
        for eco, name, text in d["packages"]:
            key = parse_eco(eco, text)
            dep.pkgs[(eco, name)] = (text, key)
            st.runners.setdefault((eco, name), {})[dep.id] = (text, key)
        dep.last_scan_day = d["last_scan_day"]
        st.add_dep(dep)
    for eco, name, text, day in p["releases"]:
        st.add_release((eco, name), text, day)
    for eco, name, text, day in p["yanks"]:
        st.releases[(eco, name)].yanked[parse_eco(eco, text)] = day
    for dep_id, lo, hi in p["freezes"]:
        st.freezes.setdefault(dep_id, []).append((lo, hi))
    for a in p["advisories"]:
        pkey = (a["ecosystem"], a["package"])
        out, tup = v_ranges(a["ranges"], pkey[0])
        st._attach_advisory(Adv(a["advisory_id"], pkey, out, tup,
                                a["severity"], a["likelihood"],
                                a["published_day"], a["exploited_day"]))
    for dep_id, rows in p["exposures"].items():
        dep = st.deps[dep_id]
        ids = []
        for adv_id, opened in rows:
            adv = st.advs[adv_id]
            text, key = dep.pkgs[adv.pkey]
            st.exposures[(dep_id, adv_id)] = Exp(
                dep, adv, text, key, opened, opened + fix_days(adv.severity))
            ids.append(adv_id)
        ids.sort()
        st.dep_exps[dep_id] = ids
        for eco in st.dep_exps_eco:
            sub = [a for a in ids if st.advs[a].pkey[0] == eco]
            if sub:
                st.dep_exps_eco[eco][dep_id] = sub
    for plan in p["plans"]:
        st.plans[plan["day"]] = plan
    st.max_day = p["max_day"]
    for entry in p["idem"]:
        st.put_idem(entry)
    return st

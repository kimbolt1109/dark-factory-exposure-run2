"""State export and import (stage-1 spec section 13, extended in stages 2 to 4).

The stage-4 document is {"format": MARK4, "digest": sha256 of the payload,
"payload": {"base": ..., "log": [...]}}. `log` is every record the service has
accepted since `base`, in acceptance order, each with the answer it stored for
its Idempotency-Key; `base` is what the log continues: {"reset": the reset body}
for a state made by a reset, {"doc": the document it was imported from} for one
made by importing a document of an earlier stage. Importing replays the log, so
the time of every request is kept: what was known on each day can still be read.

The importer also reads the documents the stage-3, stage-2 and stage-1 services
export (`_import`, import_stage1) and answers 422 to anything else. The
journal's first record is always a snapshot made with `export_text`.
"""
import hashlib
import json

from . import import_stage1
from .eco import parse as parse_eco
from .model import Dep, Adv, Exp, fix_days
from .state import State
from .validation import ID_RE, Invalid, reset_body, ranges as v_ranges

MARK = "exposure-stage3-state-v1"
MARK2 = "exposure-stage2-state-v1"
MARK4 = "exposure-stage4-state-v1"

_KEYS = ("teams", "feed_token", "scanner_token", "ops_token", "history",
         "deployments", "dep_hist", "releases", "yanks", "freezes", "advisories",
         "exposures", "past", "plans", "max_day", "floor", "idem")
_KEYS2 = ("teams", "feed_token", "scanner_token", "ops_token", "history",
          "deployments", "releases", "yanks", "freezes", "advisories",
          "exposures", "plans", "max_day", "idem")

_COMPACT = (",", ":")


def _text(payload):
    """Canonical text of a payload (document order, no spaces)."""
    return json.dumps(payload, separators=_COMPACT)


def _digest_of(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ----- export ---------------------------------------------------------------

def _payload_text(st):
    return '{"base":%s,"log":[%s]}' % (st.base_text, ",".join(st.log))


def export_text(st):
    """The export document as JSON text, remembered until the state next changes."""
    cached = st._export
    if cached is not None and cached[0] == st.mut and cached[2] == len(st.log):
        return cached[1]
    payload = _payload_text(st)
    doc = '{"format":"%s","digest":"%s","payload":%s}' % (
        MARK4, _digest_of(payload), payload)
    st._export = (st.mut, doc, len(st.log))
    return doc


def export_doc(st):
    return json.loads(export_text(st))


# ----- import ---------------------------------------------------------------

def import_doc(doc, raw=None):
    """Build a State from a stage-4, stage-3, stage-2 or stage-1 document; raise
    Invalid for anything else."""
    try:
        if type(doc) is not dict or set(doc) != {"format", "digest", "payload"}:
            raise Invalid("not an exported document")
        fmt = doc["format"]
        if fmt == MARK4:
            return _import4(doc, raw)
        st = _import_old(doc, raw)
        st.seal_base()
        st.scan_floor = st.known_floor = st.max_day
        st.base_text = json.dumps({"doc": doc}, separators=_COMPACT)
        return st
    except Invalid:
        raise
    except Exception as exc:  # any malformed content
        raise Invalid("not an exported document: %s" % type(exc).__name__)


def _import_old(doc, raw):
    fmt = doc["format"]
    if fmt == import_stage1.MARK:
        return import_stage1.import_doc(doc)
    if fmt == MARK2:
        return _import(doc, MARK2, _KEYS2, None)
    if fmt != MARK:
        raise Invalid("not an exported document")
    return _import(doc, MARK, _KEYS, raw)


def _import4(doc, raw):
    p = doc["payload"]
    if type(p) is not dict or set(p) != {"base", "log"} or type(p["log"]) is not list:
        raise Invalid("not an exported document")
    ptext = _payload4_in(doc, raw)
    if ptext is None:
        if doc["digest"] != _digest_of(_text(p)):
            raise Invalid("digest mismatch")
    base = p["base"]
    if type(base) is not dict or len(base) != 1:
        raise Invalid("not an exported document")
    if "reset" in base:
        st = State.from_reset(reset_body(base["reset"]))
    elif "doc" in base:
        d = base["doc"]
        if type(d) is not dict or set(d) != {"format", "digest", "payload"} \
                or d["format"] == MARK4:
            raise Invalid("not an exported document")
        st = _import_old(d, None)
        st.seal_base()
        st.scan_floor = st.known_floor = st.max_day
        st.base_text = json.dumps({"doc": d}, separators=_COMPACT)
    else:
        raise Invalid("not an exported document")
    for rec in p["log"]:
        if type(rec) is not dict or type(rec.get("op")) is not str:
            raise Invalid("not an exported document")
        st.apply(rec)
        st.record(rec)
    return st


def _payload4_in(doc, raw):
    """The payload text of a document exactly as this service writes it, cut
    from the raw body when its digest matches; None otherwise."""
    if raw is None or type(doc["digest"]) is not str:
        return None
    head = ('{"format":"%s","digest":"%s","payload":' % (MARK4, doc["digest"])).encode("utf-8")
    if not raw.startswith(head) or not raw.endswith(b"}"):
        return None
    cut = raw[len(head):-1]
    if hashlib.sha256(cut).hexdigest() != doc["digest"]:
        return None
    return cut.decode("utf-8")


def _payload_in(doc, raw):
    """The payload text of a document exactly as this service writes it, cut
    from the raw body when its digest matches (it then is what the digest was
    made from); None otherwise."""
    if raw is None or type(doc["digest"]) is not str:
        return None
    head = ('{"format":"%s","digest":"%s","payload":' % (MARK, doc["digest"])).encode("utf-8")
    if not raw.startswith(head) or not raw.endswith(b"}"):
        return None
    cut = raw[len(head):-1]
    if hashlib.sha256(cut).hexdigest() != doc["digest"]:
        return None
    return cut.decode("utf-8")


def _import(doc, mark, keys, raw):
    p = doc["payload"]
    if type(p) is not dict or set(p) != set(keys):
        raise Invalid("not an exported document")
    full = mark == MARK
    ptext = _payload_in(doc, raw) if full else None
    if ptext is None:
        ptext = _text(p)
        if doc["digest"] != _digest_of(ptext):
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
        dep.rebase()
        st.add_dep(dep)
    if full:
        for dep_id, (meta, snaps, scans) in p["dep_hist"].items():
            dep = st.deps[dep_id]
            dep.meta_hist = [(day, crit, list(w)) for day, crit, w in meta]
            dep.scan_days = list(scans)
            hist = []
            cur = {}
            for day, lst in snaps:
                cur = dict(cur)
                for e, n, t in lst:
                    if t is None:
                        del cur[(e, n)]
                    else:
                        cur[(e, n)] = (t, parse_eco(e, t))
                hist.append((day, cur))
            # the present state is the last snapshot: share its dict
            if hist and hist[-1][1] == dep.pkgs:
                hist[-1] = (hist[-1][0], dep.pkgs)
            dep.scans = [(day, -1, pk) for day, pk in hist if day >= 0 or pk]
            dep.scan_keys = [(d, sq) for d, sq, _ in dep.scans]
            dep.ever = set()
            for _d, _s, pk in dep.scans:
                dep.ever.update(pk)
    for row in p["releases"]:
        eco, name, text, day = row[:4]
        st.add_release((eco, name), text, day, row[4] if len(row) > 4 else ())
    for eco, name, text, day in p["yanks"]:
        st.releases[(eco, name)].yanked[parse_eco(eco, text)] = day
    for dep_id, lo, hi in p["freezes"]:
        st.freezes.setdefault(dep_id, []).append((lo, hi))
    for a in p["advisories"]:
        # advisory ids go into the exposure fragments as plain text: they must
        # be in the id grammar (letters, digits, _ . : -), as when they were made
        if type(a["advisory_id"]) is not str or ID_RE.fullmatch(a["advisory_id"]) is None:
            raise Invalid("not an exported document")
        pkey = (a["ecosystem"], a["package"])
        out, tup = v_ranges(a["ranges"], pkey[0])
        st._attach_advisory(Adv(a["advisory_id"], pkey, out, tup,
                                a["severity"], a["likelihood"],
                                a["published_day"], a["exploited_day"]))
    advs = st.advs
    ecos = list(st.dep_exps_eco)
    for dep_id, rows in p["exposures"].items():
        dep = st.deps[dep_id]
        pk = dep.pkgs
        ids = []
        per = {eco: [] for eco in ecos}
        lives = st.lives.setdefault(dep_id, [])
        for row in rows:
            adv_id = row[0]
            opened = row[1]
            if type(opened) is not int:
                raise Invalid("not an exported document")
            adv = advs[adv_id]
            pkey = adv.pkey
            text, key = pk[pkey]
            e = Exp(dep, adv, text, key, opened, opened + fix_days(adv.severity))
            st.exposures[(dep_id, adv_id)] = e
            lives.append(e)
            ids.append(adv_id)
            per[pkey[0]].append(adv_id)
        ids.sort()
        st.dep_exps[dep_id] = ids
        for eco, sub in per.items():
            if sub:
                sub.sort()
                st.dep_exps_eco[eco][dep_id] = sub
    if full:
        for dep_id, rows in p["past"].items():
            dep = st.deps[dep_id]
            lives = st.lives.setdefault(dep_id, [])
            for adv_id, opened, closed in rows:
                if type(opened) is not int or type(closed) is not int:
                    raise Invalid("not an exported document")
                adv = st.advs[adv_id]
                e = Exp(dep, adv, None, None, opened, opened + fix_days(adv.severity))
                e.closed_day = closed
                lives.append(e)
    for plan in p["plans"]:
        st.plans[plan["day"]] = plan
    st.max_day = p["max_day"]
    st.floor = p["floor"] if full else p["max_day"]
    for entry in p["idem"]:
        st.put_idem(entry)
    return st

"""State export and import (stage-1 spec section 13, extended in stages 2 and 3).

The stage-3 document is {"format": MARK, "digest": sha256 of the payload,
"payload": {...}}. The importer also reads the documents the stage-2 and
stage-1 services export (see `_import2` and import_stage1) and answers 422 to
anything else. The journal's first record is always a snapshot made with
`export_text`.

The payload carries what the service needs to read the past: per deployment the
days it changed (`dep_hist`) and the exposures a scan closed (`past`, as
[advisory_id, opened_day, closed_day]). Exposures still open are listed compactly:
[advisory_id, opened_day]; the version shown is the one the deployment runs
(then) and fix_by follows from opened_day and the advisory's severity.
"""
import hashlib
import json

from . import import_stage1
from .eco import parse as parse_eco
from .model import Dep, Adv, Exp, fix_days
from .state import State
from .validation import Invalid, ranges as v_ranges

MARK = "exposure-stage3-state-v1"
MARK2 = "exposure-stage2-state-v1"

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

def _dep_hist_frag(st, dep):
    """[[day, criticality, windows]...], the package snapshots (the first in
    full, each later one as the packages it changed: [ecosystem, name, text],
    text null for a package no longer run), and the scan days."""
    pk = dep.pk_hist
    snaps = []
    prev = None
    for day, cur in pk:
        if prev is None:
            snaps.append([day, [[k[0], k[1], cur[k][0]] for k in sorted(cur)]])
        else:
            ch = [[k[0], k[1], cur[k][0]] for k in sorted(cur)
                  if k not in prev or prev[k][0] != cur[k][0]]
            ch.extend([k[0], k[1], None] for k in sorted(prev) if k not in cur)
            snaps.append([day, ch])
        prev = cur
    return json.dumps([[[d, c, list(w)] for d, c, w in dep.meta_hist], snaps,
                       dep.scan_days], separators=_COMPACT)


def _open_frag(st, dep_id, advs):
    exps = st.exposures
    return json.dumps([[a, exps[(dep_id, a)].opened_day] for a in advs], separators=_COMPACT)


def _past_frag(st, dep_id):
    rows = [[e.adv.id, e.opened_day, e.closed_day]
            for e in st.lives.get(dep_id, ()) if e.closed_day is not None]
    return json.dumps(rows, separators=_COMPACT) if rows else None


def _simple(st):
    """The payload sections that are cheap to build, as a dict in document order."""
    ct = st.caller_token
    return {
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
    }


def _simple2(st):
    return {
        "releases": [[k[0], k[1], rel.strs[i], rel.days[v], rel.reqs_out.get(v, [])]
                     for k, rel in sorted(st.releases.items())
                     for i, v in enumerate(rel.vers)],
        "yanks": [[k[0], k[1], rel.text_of(v), day]
                  for k, rel in sorted(st.releases.items())
                  for v, day in sorted(rel.yanked.items())],
        "freezes": [[d, lo, hi] for d in sorted(st.freezes) for lo, hi in st.freezes[d]],
        "advisories": [st.adv_view(a) for a in st.advs.values()],
    }


def _parts(st):
    """Pieces whose concatenation is the compact JSON of the payload. The
    deployments' histories, exposure lists, plans and the stored retry answers
    (most of the document at volume) come from fragments kept per entry, so a
    repeated export does not serialise them again."""
    dumps = json.dumps
    parts = []
    first = True

    def section(key, text):
        nonlocal first
        parts.append('%s"%s":%s' % ("{" if first else ",", key, text))
        first = False

    for k, v in _simple(st).items():
        section(k, dumps(v, separators=_COMPACT))
    # histories
    hf = st._hist_frag
    parts.append(',"dep_hist":{')
    items = []
    for dep_id in st.dep_sorted:
        dep = st.deps[dep_id]
        f = hf.get(dep_id)
        if f is None:
            f = hf[dep_id] = '%s:%s' % (dumps(dep_id), _dep_hist_frag(st, dep))
        items.append(f)
    parts.extend(_joined(items))
    parts.append("}")
    for k, v in _simple2(st).items():
        section(k, dumps(v, separators=_COMPACT))
    # open exposures
    parts.append(',"exposures":{')
    ef = st._exp_frag
    items = []
    for dep_id in st.dep_sorted:
        advs = st.dep_exps.get(dep_id)
        if not advs:
            continue
        f = ef.get(dep_id)
        if f is None:
            f = ef[dep_id] = '%s:%s' % (dumps(dep_id), _open_frag(st, dep_id, advs))
        items.append(f)
    parts.extend(_joined(items))
    parts.append("}")
    # closed exposures
    parts.append(',"past":{')
    pf = st._past_frag
    items = []
    for dep_id in st.dep_sorted:
        if dep_id not in st.lives:
            continue
        f = pf.get(dep_id, False)
        if f is False:
            body = _past_frag(st, dep_id)
            f = pf[dep_id] = None if body is None else '%s:%s' % (dumps(dep_id), body)
        if f is not None:
            items.append(f)
    parts.extend(_joined(items))
    parts.append("}")
    parts.append(',"plans":[')
    parts.extend(_joined(_frags(st._plan_frag, ((d, st.plans[d]) for d in sorted(st.plans)))))
    parts.append("]")
    parts.append(',"max_day":%d,"floor":%d' % (st.max_day, st.floor))
    parts.append(',"idem":[')
    idf = st._idem_frag
    idem = []
    for ck, v in st.idem.items():
        f = idf.get(ck)
        if f is None or f[0] is not v:
            f = idf[ck] = (v, dumps([ck[0], ck[1]] + v, separators=_COMPACT))
        idem.append(f[1])
    parts.extend(_joined(idem))
    parts.append("]}")
    return parts


def _frags(cache, items):
    """Text of each (key, value) in `items`, from `cache` when the value is
    the one the text was made from."""
    out = []
    for key, v in items:
        f = cache.get(key)
        if f is None or f[0] is not v:
            f = cache[key] = (v, json.dumps(v, separators=_COMPACT))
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


def _payload_text(st):
    return "".join(_parts(st))


def export_text(st):
    """The export document as JSON text, built from one pass over the pieces
    and remembered until the state next changes."""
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


def export_doc(st):
    return json.loads(export_text(st))


# ----- import ---------------------------------------------------------------

def import_doc(doc):
    """Build a State from a stage-3, stage-2 or stage-1 document; raise Invalid
    for anything else."""
    try:
        if type(doc) is not dict or set(doc) != {"format", "digest", "payload"}:
            raise Invalid("not an exported document")
        if doc["format"] == import_stage1.MARK:
            return import_stage1.import_doc(doc)
        if doc["format"] == MARK2:
            return _import(doc, MARK2, _KEYS2)
        if doc["format"] != MARK:
            raise Invalid("not an exported document")
        return _import(doc, MARK, _KEYS)
    except Invalid:
        raise
    except Exception as exc:  # any malformed content
        raise Invalid("not an exported document: %s" % type(exc).__name__)


def _import(doc, mark, keys):
    p = doc["payload"]
    if type(p) is not dict or set(p) != set(keys):
        raise Invalid("not an exported document")
    if doc["digest"] != _digest_of(_text(p)):
        raise Invalid("digest mismatch")
    full = mark == MARK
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
            dep.pk_hist = hist
    for row in p["releases"]:
        eco, name, text, day = row[:4]
        st.add_release((eco, name), text, day, row[4] if len(row) > 4 else ())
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
        lives = st.lives.setdefault(dep_id, [])
        for row in rows:
            adv_id, opened = row[0], row[1]
            adv = st.advs[adv_id]
            text, key = dep.pkgs[adv.pkey]
            e = Exp(dep, adv, text, key, opened, opened + fix_days(adv.severity))
            st.exposures[(dep_id, adv_id)] = e
            lives.append(e)
            ids.append(adv_id)
        ids.sort()
        st.dep_exps[dep_id] = ids
        for eco in st.dep_exps_eco:
            sub = [a for a in ids if st.advs[a].pkey[0] == eco]
            if sub:
                st.dep_exps_eco[eco][dep_id] = sub
    if full:
        for dep_id, rows in p["past"].items():
            dep = st.deps[dep_id]
            lives = st.lives.setdefault(dep_id, [])
            for adv_id, opened, closed in rows:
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

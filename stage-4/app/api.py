"""Routing, authentication, validation order and the endpoints.

Check order for every request (spec section 4): token, caller permission,
path ids, body (and Idempotency-Key header), repeated key, stale_time, state.
"""
import json
import os
import re
import sys
import threading
import traceback
from urllib.parse import parse_qs, unquote

from . import config, dashboard, transfer, validation as V
from .eco import ECOSYSTEMS
from .journal import Journal
from .planner import get_strategy, REFERENCE
from .state import State


class ApiError(Exception):
    """An error answer: status, error code and message."""
    def __init__(self, status, code, message):
        """Keep the three parts of the answer."""
        Exception.__init__(self, message)
        self.status = status
        self.code = code
        self.message = message


JSON = "application/json"
LATE_DAYS = 14        # a scan may be dated this many days before the highest day


def err_body(code, message):
    """The JSON body of an error answer."""
    return json.dumps({"error": {"code": code, "message": message}},
                      separators=(",", ":"))


def dumps(obj):
    """Compact JSON text."""
    return json.dumps(obj, separators=(",", ":"))


class Req:
    """A request as the handler sees it: method, path, query, headers, body."""
    __slots__ = ("method", "path", "query", "headers", "body")

    def __init__(self, method, path, query, headers, body):
        """Keep the parts of the request."""
        self.method = method
        self.path = path
        self.query = query
        self.headers = headers
        self.body = body


class App:
    """The service: state, journal, planner strategy and the one lock that orders every request."""
    def __init__(self, data_dir, strategy_name):
        """Open the journal and replay it into the state."""
        self.lock = threading.Lock()
        self.journal = Journal(data_dir)
        self.strategy = get_strategy(strategy_name)
        self.state = State()
        for rec in self.journal.load():
            if rec.get("op") == "snapshot":
                self.state = transfer.import_doc(rec["doc"])
            else:
                self.state.apply(rec)
                self.state.record(rec)

    # ----- the one entry point ------------------------------------------
    def handle(self, req):
        """Return (status, body_text or None, content type)."""
        ctype = JSON
        with self.lock:
            try:
                res = self._dispatch(req)
                status, body = res[0], res[1]
                if len(res) > 2:
                    ctype = res[2]
            except ApiError as e:
                status, body = e.status, err_body(e.code, e.message)
            except V.Invalid as e:
                status, body = 422, err_body("validation_failed", str(e))
            except Exception:
                traceback.print_exc()
                status, body = 500, err_body("internal_error", "internal error")
            seq = self.journal.seq
        self.journal.wait(seq)
        return status, body, ctype

    # ----- routing ------------------------------------------------------
    def _dispatch(self, req):
        """Route, authenticate (401), check the caller (403), then run the endpoint."""
        path = req.path
        if not path.startswith("/"):
            raise ApiError(404, "not_found", "unknown route")
        segs = [unquote(s) for s in path[1:].split("/")]
        route = _route(req.method, segs)
        if route is None:
            raise ApiError(404, "not_found", "unknown route")
        name, ids = route
        if name == "health":
            return 200, dumps({"status": "ok"})
        if name == "dashboard":
            return 200, dashboard.PAGE, "text/html; charset=utf-8"
        if name == "reset":
            return self._reset(req)
        if name == "export":
            return 200, transfer.export_text(self.state)
        if name == "import":
            return self._import(req)
        caller = self._authenticate(req)
        allowed = _ALLOWED[name]
        kind = caller.split(":", 1)[0]
        if kind not in allowed:
            raise ApiError(403, "forbidden", "not allowed for this caller")
        return getattr(self, "_ep_" + name)(req, caller, *ids)

    def _authenticate(self, req):
        """The caller of the token in the Authorization header, else 401."""
        header = req.headers.get("Authorization")
        if header is None:
            raise ApiError(401, "unauthenticated", "missing token")
        parts = header.split(" ", 1)
        if len(parts) != 2 or parts[0].lower() != "bearer" or parts[1] == "":
            raise ApiError(401, "unauthenticated", "invalid token")
        caller = self.state.owner.get(parts[1])
        if caller is None:
            raise ApiError(401, "unauthenticated", "unknown token")
        return caller

    # ----- helpers ------------------------------------------------------
    def _json_body(self, req):
        """The request body as a JSON value, else 422."""
        raw = req.body
        if not raw:
            raise V.Invalid("a JSON body is required")
        try:
            return json.loads(raw.decode("utf-8"), parse_constant=_no_constant)
        except (ValueError, RecursionError):
            raise V.Invalid("malformed JSON body")

    def _idem_key(self, req):
        """The Idempotency-Key of the request (section 12), or None."""
        key = req.headers.get("Idempotency-Key")
        if key is None or not 1 <= len(key) <= 200:
            raise V.Invalid("Idempotency-Key must be 1 to 200 characters")
        for ch in key:
            if ord(ch) < 32 or ord(ch) == 127:
                raise V.Invalid("Idempotency-Key has control characters")
        return key

    def _mutate(self, req, caller, key, parsed, day, decide, scan=False):
        """Repeated-key check, stale_time, then `decide()` (state checks).

        `decide()` returns ("refuse", status, code, message) or
        ("accept", status, record, make_response)."""
        st = self.state
        canon = json.dumps(parsed, sort_keys=True, separators=(",", ":"))
        prev = st.idem.get((caller, key))
        if prev is not None:
            if prev[0] == req.path and prev[1] == canon:
                return prev[2], prev[3]
            raise ApiError(409, "idempotency_key_reuse",
                           "key was used with another request")
        lowest = st.max_day
        if scan:
            # a scan may be dated up to LATE_DAYS before the highest day, and never
            # before the day an imported document ended
            lowest = max(st.max_day - LATE_DAYS, st.scan_floor)
        if day < lowest:
            res = ("refuse", 409, "stale_time", "day is older than the latest accepted day")
        else:
            res = decide()
        try:
            if res[0] == "refuse":
                _, status, code, message = res
                resp = err_body(code, message)
                rec = {"op": "noop"}
            else:
                _, status, rec, make_response = res
                st.apply(rec)
                resp = dumps(make_response())
            entry = [caller, key, req.path, canon, status, resp]
            if res[0] == "refuse":
                st.apply({"op": "noop", "idem": entry})
            else:
                st.put_idem(entry)
            rec["idem"] = entry
            st.record(rec)
            self.journal.append(rec)
        except BaseException:
            traceback.print_exc()
            sys.stderr.flush()
            os._exit(71)  # memory and journal could disagree: restart from disk
        return status, resp

    # ----- test endpoints -----------------------------------------------
    def _reset(self, req):
        """POST /_test/reset: start the quarter over with the given teams and deployments."""
        body = V.reset_body(self._json_body(req))
        st = State.from_reset(body)
        self._install(st)
        return 204, None

    def _import(self, req):
        """POST /_test/import: replace the state with an exported document (S4-30)."""
        st = transfer.import_doc(self._json_body(req), req.body)
        self._install(st)
        return 204, None

    def _install(self, st):
        """Make `st` the state and write it as the journal's first record."""
        self.journal.replace_text('{"op":"snapshot","doc":%s}' % transfer.export_text(st))
        self.state = st

    # ----- feed ---------------------------------------------------------
    def _ep_release(self, req, caller):
        """POST /releases (feed)."""
        b = self._json_body(req)
        V.obj(b, ("package", "version", "day"), ("ecosystem", "requires"))
        eco = V.ecosystem(b)
        package = V.name(b["package"])
        text = b["version"]
        vkey = V.version(text, eco)
        day = V.day(b["day"])
        requires = []
        if "requires" in b:
            requires, _ = V.requirements(b["requires"], eco, package)
        key = self._idem_key(req)
        st = self.state
        pkey = (eco, package)

        def decide():
            if st.release_of(pkey, vkey) is not None:
                return ("refuse", 409, "already_released", "already released")
            rec = {"op": "release", "ecosystem": eco, "package": package,
                   "version": text, "day": day, "requires": requires}
            return ("accept", 201, rec, lambda: {"release": {
                "ecosystem": eco, "package": package, "version": text, "day": day,
                "requires": requires}})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_yank(self, req, caller):
        """POST /yanks (feed)."""
        b = self._json_body(req)
        V.obj(b, ("package", "version", "day"), ("ecosystem",))
        eco = V.ecosystem(b)
        package = V.name(b["package"])
        vkey = V.version(b["version"], eco)
        day = V.day(b["day"])
        key = self._idem_key(req)
        st = self.state
        pkey = (eco, package)

        def decide():
            rel = st.release_of(pkey, vkey)
            if rel is None:
                return ("refuse", 409, "unknown_release", "version is not released")
            if vkey in rel.yanked:
                return ("refuse", 409, "already_yanked", "release is already yanked")
            released = rel.text_of(vkey)
            rec = {"op": "yank", "ecosystem": eco, "package": package,
                   "version": released, "day": day}
            return ("accept", 200, rec, lambda: {"yank": {
                "ecosystem": eco, "package": package, "version": released, "day": day}})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_freeze(self, req, caller):
        """POST /freezes (team, ops)."""
        b = self._json_body(req)
        V.obj(b, ("deployment_id", "from", "until", "day"))
        dep_id = V.ident(b["deployment_id"], "deployment_id")
        day = V.day(b["day"])
        lo, hi = b["from"], b["until"]
        if not V.is_int(lo) or lo < day:
            raise V.Invalid("from must be a day, at least day")
        if not V.is_int(hi) or hi < lo:
            raise V.Invalid("until must be a day, at least from")
        key = self._idem_key(req)
        st = self.state

        def decide():
            dep = st.deps.get(dep_id)
            if dep is None or not _may_see(caller, dep):
                return ("refuse", 404, "not_found", "unknown deployment")
            rec = {"op": "freeze", "deployment_id": dep_id, "from": lo,
                   "until": hi, "day": day}
            return ("accept", 201, rec, lambda: {"freeze": {
                "deployment_id": dep_id, "from": lo, "until": hi, "day": day}})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_advisory_create(self, req, caller):
        """POST /advisories (feed)."""
        b = self._json_body(req)
        V.obj(b, ("advisory_id", "package", "ranges", "severity", "likelihood", "day"),
              ("ecosystem",))
        eco = V.ecosystem(b)
        adv_id = V.ident(b["advisory_id"], "advisory_id")
        package = V.name(b["package"])
        out, _ = V.ranges(b["ranges"], eco)
        severity = V.int_range(b["severity"], 0, 100, "severity")
        likelihood = V.int_range(b["likelihood"], 0, 1000, "likelihood")
        day = V.day(b["day"])
        key = self._idem_key(req)
        st = self.state

        def decide():
            if adv_id in st.advs:
                return ("refuse", 409, "already_exists", "advisory already exists")
            rec = {"op": "advisory", "advisory_id": adv_id, "ecosystem": eco,
                   "package": package, "ranges": out, "severity": severity,
                   "likelihood": likelihood, "day": day}
            return ("accept", 201, rec,
                    lambda: {"advisory": st.adv_view(st.advs[adv_id])})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_exploit(self, req, caller, adv_id):
        """POST /advisories/{id}/exploited (feed), with the optional `since` (S4-9, S4-10)."""
        st = self.state
        if adv_id not in st.advs:
            raise ApiError(404, "not_found", "unknown advisory")
        b = self._json_body(req)
        V.obj(b, ("day",), ("since",))
        day = V.day(b["day"])
        since = None
        if "since" in b:
            since = V.int_range(b["since"], 0, day, "since")
        key = self._idem_key(req)

        def decide():
            adv = st.advs[adv_id]
            if adv.gone is not None:
                return ("refuse", 409, "withdrawn", "advisory is withdrawn")
            if adv.exploited_day is not None:
                return ("refuse", 409, "already_exploited", "already flagged")
            if since is not None and since < adv.published_day:
                return ("refuse", 409, "before_publication",
                        "since is before the advisory was published")
            rec = {"op": "exploit", "advisory_id": adv_id, "day": day}
            if since is not None:
                rec["since"] = since
            return ("accept", 200, rec, lambda: {"advisory": st.adv_view(adv)})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_amend(self, req, caller, adv_id):
        """POST /advisories/{id}/amendments (feed) (S4-4, S4-6)."""
        st = self.state
        adv = st.advs.get(adv_id)
        if adv is None:
            raise ApiError(404, "not_found", "unknown advisory")
        b = self._json_body(req)
        V.obj(b, ("day",), ("ranges", "severity"))
        day = V.day(b["day"])
        if "ranges" not in b and "severity" not in b:
            raise V.Invalid("an amendment needs ranges or severity")
        out = V.ranges(b["ranges"], adv.pkey[0])[0] if "ranges" in b else None
        severity = V.int_range(b["severity"], 0, 100, "severity") if "severity" in b else None
        key = self._idem_key(req)

        def decide():
            if adv.gone is not None:
                return ("refuse", 409, "withdrawn", "advisory is withdrawn")
            rec = {"op": "amend", "advisory_id": adv_id, "day": day}
            if out is not None:
                rec["ranges"] = out
            if severity is not None:
                rec["severity"] = severity
            return ("accept", 200, rec, lambda: {"advisory": st.adv_view(adv)})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_withdraw(self, req, caller, adv_id):
        """POST /advisories/{id}/withdrawal (feed) (S4-5, S4-6)."""
        st = self.state
        adv = st.advs.get(adv_id)
        if adv is None:
            raise ApiError(404, "not_found", "unknown advisory")
        b = self._json_body(req)
        V.obj(b, ("day",))
        day = V.day(b["day"])
        key = self._idem_key(req)

        def decide():
            if adv.gone is not None:
                return ("refuse", 409, "withdrawn", "advisory is withdrawn")
            rec = {"op": "withdraw", "advisory_id": adv_id, "day": day}
            return ("accept", 200, rec, lambda: {"advisory": st.adv_view(adv)})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_accept(self, req, caller):
        """POST /acceptances (team, ops) (S4-23..S4-25)."""
        b = self._json_body(req)
        V.obj(b, ("deployment_id", "advisory_id", "until", "day"))
        dep_id = V.ident(b["deployment_id"], "deployment_id")
        adv_id = V.ident(b["advisory_id"], "advisory_id")
        day = V.day(b["day"])
        until = b["until"]
        if not V.is_int(until) or until < day:
            raise V.Invalid("until must be a day, at least day")
        key = self._idem_key(req)
        st = self.state

        def decide():
            dep = st.deps.get(dep_id)
            if dep is None or not _may_see(caller, dep):
                return ("refuse", 404, "not_found", "unknown deployment")
            if (dep_id, adv_id) not in st.exposures:
                return ("refuse", 409, "not_exposed", "the deployment has no open exposure")
            rec = {"op": "accept", "deployment_id": dep_id, "advisory_id": adv_id,
                   "from": day, "until": until, "day": day}
            return ("accept", 201, rec, lambda: {"acceptance": {
                "deployment_id": dep_id, "advisory_id": adv_id, "from": day, "until": until}})

        return self._mutate(req, caller, key, b, day, decide)

    # ----- scanner ------------------------------------------------------
    def _ep_scan(self, req, caller, dep_id):
        """POST /deployments/{id}/scans (scanner), up to 14 days late (S4-18)."""
        st = self.state
        dep = st.deps.get(dep_id)
        if dep is None:
            raise ApiError(404, "not_found", "unknown deployment")
        b = self._json_body(req)
        V.obj(b, ("day", "packages"))
        day = V.day(b["day"])
        packages = V.package_list(b["packages"])
        key = self._idem_key(req)

        def decide():
            for eco, p, text, vkey in packages:
                if st.release_of((eco, p), vkey) is None:
                    return ("refuse", 409, "unknown_release",
                            "package and version are not released")
            rec = {"op": "scan", "deployment_id": dep_id, "day": day,
                   "packages": [[eco, p, text] for eco, p, text, _ in packages]}
            return ("accept", 200, rec, lambda: {"deployment": st.dep_view(dep)})

        return self._mutate(req, caller, key, b, day, decide, scan=True)

    # ----- ops ----------------------------------------------------------
    def _ep_change(self, req, caller, dep_id):
        """POST /deployments/{id}/changes (ops)."""
        st = self.state
        dep = st.deps.get(dep_id)
        if dep is None:
            raise ApiError(404, "not_found", "unknown deployment")
        b = self._json_body(req)
        V.obj(b, ("day",), ("criticality", "windows"))
        day = V.day(b["day"])
        if "criticality" not in b and "windows" not in b:
            raise V.Invalid("a change needs criticality or windows")
        crit = V.criticality(b["criticality"]) if "criticality" in b else None
        windows = V.windows(b["windows"]) if "windows" in b else None
        key = self._idem_key(req)

        def decide():
            rec = {"op": "change", "deployment_id": dep_id, "day": day,
                   "criticality": crit, "windows": windows}
            return ("accept", 200, rec, lambda: {"deployment": st.dep_view(dep)})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_plan(self, req, caller):
        """POST /plans (ops): the planner's list of upgrades for a day."""
        b = self._json_body(req)
        V.obj(b, ("day", "slots"))
        day = V.day(b["day"])
        slots = V.int_range(b["slots"], 0, 1000, "slots")
        key = self._idem_key(req)
        st = self.state

        def decide():
            if day in st.plans:
                return ("refuse", 409, "already_planned", "a plan exists for this day")
            try:
                ups = self.strategy.plan(st, day, slots)
            except Exception:
                traceback.print_exc()
                ups = REFERENCE.plan(st, day, slots)
            upgrades = [{"deployment_id": d, "ecosystem": e, "package": p, "version": v}
                        for d, e, p, v in ups]
            rec = {"op": "plan", "day": day, "slots": slots, "upgrades": upgrades}
            return ("accept", 201, rec, lambda: {"plan": st.plans[day]})

        return self._mutate(req, caller, key, b, day, decide)

    def _ep_tokens(self, req, caller):
        """POST /tokens (ops): replace a caller's token."""
        b = self._json_body(req)
        V.obj(b, ("token", "day"), ("role", "team_id"))
        token = V.token_value(b["token"])
        day = V.day(b["day"])
        role = b.get("role")
        if "role" in b:
            if role not in ("feed", "scanner", "team"):
                raise V.Invalid("invalid role")
            if role == "team" and "team_id" not in b:
                raise V.Invalid("team_id is required")
            if role != "team" and "team_id" in b:
                raise V.Invalid("team_id is only for a team token")
        else:
            if "team_id" not in b:
                raise V.Invalid("role or team_id is required")
            role = "team"
        team_id = None
        if role == "team":
            team_id = V.ident(b["team_id"], "team_id")
        key = self._idem_key(req)
        st = self.state

        def decide():
            if role == "team" and team_id not in st.teams:
                return ("refuse", 404, "not_found", "unknown team")
            if token in st.history:
                return ("refuse", 409, "token_taken", "token is or was in use")
            rec = {"op": "token", "kind": role, "team_id": team_id,
                   "token": token, "day": day}
            if role == "team":
                out = {"token": {"team_id": team_id, "day": day}}
            else:
                out = {"token": {"role": role, "day": day}}
            return ("accept", 200, rec, lambda: out)

        return self._mutate(req, caller, key, b, day, decide)

    # ----- reads --------------------------------------------------------
    def _ep_advisory_get(self, req, caller, adv_id):
        """GET /advisories/{id} (ops)."""
        adv = self.state.advs.get(adv_id)
        if adv is None:
            raise ApiError(404, "not_found", "unknown advisory")
        return 200, dumps({"advisory": self.state.adv_view(adv)})

    def _as_of(self, q):
        """The `as_of` query value as a day, or None when it is absent."""
        if "as_of" not in q:
            return None
        text = q["as_of"]
        st = self.state
        if V.LIMIT_RE.fullmatch(text) is None or not st.floor <= int(text) <= st.max_day:
            raise V.Invalid("as_of must be a day from %d to %d" % (st.floor, st.max_day))
        return int(text)

    def _known(self, q, as_of):
        """The `known` query value as a day, or None when it is absent."""
        if "known" not in q:
            return None
        st = self.state
        text = q["known"]
        lo = max(as_of, st.known_floor) if as_of is not None else None
        if (as_of is None or V.LIMIT_RE.fullmatch(text) is None
                or not lo <= int(text) <= st.max_day):
            raise V.Invalid("known must be a day from as_of up to the highest day")
        return int(text)

    def _ep_dep_get(self, req, caller, dep_id):
        """GET /deployments/{id}, now or as_of (team, ops)."""
        st = self.state
        dep = st.deps.get(dep_id)
        if dep is None or not _may_see(caller, dep):
            raise ApiError(404, "not_found", "unknown deployment")
        as_of = self._as_of(req.query)
        if as_of is not None:
            return 200, dumps({"deployment": st.dep_view_at(dep, as_of)})
        return 200, dumps({"deployment": st.dep_view(dep)})

    def _ep_exposures(self, req, caller):
        """GET /exposures (team, ops), now or as_of, with known (S4-20, S4-21)."""
        st = self.state
        q = req.query
        dep_filter = q.get("deployment_id")
        if dep_filter is not None:
            dep = st.deps.get(dep_filter)
            if dep is None or not _may_see(caller, dep):
                raise ApiError(404, "not_found", "unknown deployment")
        limit = 100
        if "limit" in q:
            text = q["limit"]
            if V.LIMIT_RE.fullmatch(text) is None or not 1 <= int(text) <= 500:
                raise V.Invalid("limit must be an integer from 1 to 500")
            limit = int(text)
        after = None
        if "after" in q:
            parts = q["after"].split("/")
            if len(parts) != 2 or not V.valid_id(parts[0]) or not V.valid_id(parts[1]):
                raise V.Invalid("after must be <deployment_id>/<advisory_id>")
            after = (parts[0], parts[1])
        eco = None
        if "ecosystem" in q:
            eco = q["ecosystem"]
            if eco not in ECOSYSTEMS:
                raise V.Invalid("invalid ecosystem")
        as_of = self._as_of(q)
        known = self._known(q, as_of)
        if dep_filter is not None:
            dep_ids = [dep_filter]
        elif caller.startswith("team:"):
            dep_ids = st.team_deps.get(caller[5:], [])
        else:
            dep_ids = st.dep_sorted
        views, more = st.list_exposures(dep_ids, after, limit, eco, as_of, known)
        return 200, dumps({"exposures": views, "has_more": more})

    def _ep_summary(self, req, caller):
        """GET /summary (ops), now or as_of, with known."""
        as_of = self._as_of(req.query)
        return 200, dumps(self.state.summary(as_of, self._known(req.query, as_of)))


def _may_see(caller, dep):
    """Whether `caller` may see the deployment: ops, or the team that owns it."""
    return caller == "ops" or caller == "team:" + dep.team


def _no_constant(name):
    """json.loads hook that refuses NaN and Infinity."""
    raise ValueError("invalid constant " + name)


_ALLOWED = {
    "release": ("feed",),
    "yank": ("feed",),
    "freeze": ("team", "ops"),
    "advisory_create": ("feed",),
    "exploit": ("feed",),
    "amend": ("feed",),
    "withdraw": ("feed",),
    "accept": ("team", "ops"),
    "advisory_get": ("ops",),
    "scan": ("scanner",),
    "dep_get": ("team", "ops"),
    "change": ("ops",),
    "exposures": ("team", "ops"),
    "plan": ("ops",),
    "summary": ("ops",),
    "tokens": ("ops",),
}


def _route(method, segs):
    """Match (method, path segments) to (endpoint name, path ids), or None."""
    n = len(segs)
    a = segs[0]
    if n == 1:
        if a == "health" and method == "GET":
            return "health", ()
        if a == "releases" and method == "POST":
            return "release", ()
        if a == "yanks" and method == "POST":
            return "yank", ()
        if a == "freezes" and method == "POST":
            return "freeze", ()
        if a == "dashboard" and method == "GET":
            return "dashboard", ()
        if a == "advisories" and method == "POST":
            return "advisory_create", ()
        if a == "exposures" and method == "GET":
            return "exposures", ()
        if a == "plans" and method == "POST":
            return "plan", ()
        if a == "summary" and method == "GET":
            return "summary", ()
        if a == "tokens" and method == "POST":
            return "tokens", ()
        if a == "acceptances" and method == "POST":
            return "accept", ()
        return None
    if n == 2:
        if a == "_test":
            if segs[1] == "reset" and method == "POST":
                return "reset", ()
            if segs[1] == "export" and method == "GET":
                return "export", ()
            if segs[1] == "import" and method == "POST":
                return "import", ()
        elif a == "advisories" and method == "GET":
            return "advisory_get", (segs[1],)
        elif a == "deployments" and method == "GET":
            return "dep_get", (segs[1],)
        return None
    if n == 3:
        if a == "advisories" and segs[2] == "exploited" and method == "POST":
            return "exploit", (segs[1],)
        if a == "advisories" and segs[2] == "amendments" and method == "POST":
            return "amend", (segs[1],)
        if a == "advisories" and segs[2] == "withdrawal" and method == "POST":
            return "withdraw", (segs[1],)
        if a == "deployments" and method == "POST":
            if segs[2] == "scans":
                return "scan", (segs[1],)
            if segs[2] == "changes":
                return "change", (segs[1],)
    return None


def parse_query(qs):
    """The query string as a dict; a repeated as_of or known counts as invalid."""
    out = {}
    for k, vals in parse_qs(qs, keep_blank_values=True).items():
        out[k] = vals[0]
        if k in ("as_of", "known") and len(vals) > 1:
            out[k] = ""        # a repeated as_of is refused like an empty one
    return out

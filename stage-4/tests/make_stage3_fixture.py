"""Regenerates tests/fixtures/stage3_export.json by driving the accepted
stage-3 service code (run from a checkout of commit 4b9769a's stage-3/ folder):

    cd <stage-3 folder> && python <path>/make_stage3_fixture.py <out.json>

The fixture holds the export document, the answers to a few reads and the
recorded responses of requests that carried an Idempotency-Key.
"""
import json
import sys
import tempfile

from app.api import App, Req

app = App(tempfile.mkdtemp(), "reference")


def call(method, path, body=None, token=None, key=None, query=None):
    h = {}
    if token:
        h["Authorization"] = "Bearer " + token
    if key:
        h["Idempotency-Key"] = key
    req = Req(method, path, query or {}, h, json.dumps(body).encode() if body is not None else b"")
    status, text, *_ = app.handle(req)
    return status, text


reset = {"teams": [{"team_id": "t1", "token": "tokaaa"}, {"team_id": "t2", "token": "tokbbb"}],
         "deployments": [
             {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
             {"deployment_id": "d2", "team_id": "t2", "criticality": 1, "windows": [1, 4]}],
         "feed_token": "feedtok", "scanner_token": "scantok", "ops_token": "opstok"}
recorded = []


def keyed(method, path, body, token, key):
    status, text = call(method, path, body, token, key)
    recorded.append({"method": method, "path": path, "body": body, "token": token,
                     "key": key, "status": status, "text": text})
    return status, text


def req(package, lo=None, hi=None):
    return {"package": package, "range": {"introduced": lo, "fixed": hi}}


call("POST", "/_test/reset", reset)
for v in ("3.2.0", "3.4.0", "3.6.0"):
    keyed("POST", "/releases", {"ecosystem": "wren", "package": "tidal", "version": v, "day": 1},
          "feedtok", "rel-tidal-" + v)
keyed("POST", "/releases", {"ecosystem": "wren", "package": "harbor", "version": "4.1.0", "day": 1,
                            "requires": [req("tidal", "3.2.0", "3.6.0")]}, "feedtok", "rel-harbor")
keyed("POST", "/advisories", {"advisory_id": "ADV-1", "ecosystem": "wren", "package": "tidal",
      "ranges": [{"introduced": "3.2.0", "fixed": "3.4.0"}], "severity": 75, "likelihood": 100,
      "day": 2}, "feedtok", "adv-1")
keyed("POST", "/advisories", {"advisory_id": "ADV-2", "ecosystem": "wren", "package": "tidal",
      "ranges": [{"introduced": "3.4.0", "fixed": "3.6.0"}], "severity": 30, "likelihood": 10,
      "day": 2}, "feedtok", "adv-2")
for dep, day, pk in (("d1", 3, {"tidal": "3.2.0", "harbor": "4.1.0"}), ("d2", 3, {"tidal": "3.4.0"}),
                     ("d2", 5, {"tidal": "3.6.0"}), ("d1", 6, {"tidal": "3.4.0", "harbor": "4.1.0"})):
    keyed("POST", "/deployments/%s/scans" % dep,
          {"day": day, "packages": [{"ecosystem": "wren", "package": p, "version": v}
                                    for p, v in sorted(pk.items())]}, "scantok", "scan-%s-%d" % (dep, day))
keyed("POST", "/advisories/ADV-1/exploited", {"day": 6}, "feedtok", "exp-1")
keyed("POST", "/freezes", {"deployment_id": "d1", "from": 7, "until": 9, "day": 7}, "tokaaa", "frz-1")
keyed("POST", "/plans", {"day": 7, "slots": 2}, "opstok", "plan-7")
keyed("POST", "/plans", {"day": 8, "slots": 1}, "opstok", "plan-8")
status, text = call("GET", "/_test/export")
reads = {}
for name, path, q in (("exposures", "/exposures", {}), ("summary", "/summary", {}),
                      ("exposures_as_of_4", "/exposures", {"as_of": "4"}),
                      ("summary_as_of_5", "/summary", {"as_of": "5"}),
                      ("dep_as_of_4", "/deployments/d1", {"as_of": "4"})):
    s, t = call("GET", path, None, "opstok", None, q)
    reads[name] = t
json.dump({"export": json.loads(text), "reads": reads, "recorded": recorded},
          open(sys.argv[1], "w"), separators=(",", ":"))

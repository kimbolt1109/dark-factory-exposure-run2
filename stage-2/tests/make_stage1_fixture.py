"""Regenerates tests/fixtures/stage1_export.json by driving the accepted
stage-1 service code (run from a checkout of commit 4661317's stage-1/ folder):

    cd <stage-1 folder> && python <path>/make_stage1_fixture.py <out.json>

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
    status, text, *_ = app.handle(req) if True else None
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


call("POST", "/_test/reset", reset)
for v in ("1.0.0", "1.1.0", "1.2.0", "2.0.0"):
    keyed("POST", "/releases", {"package": "libz", "version": v, "day": 1}, "feedtok", "rel-" + v)
keyed("POST", "/releases", {"package": "libz", "version": "1.0.0", "day": 1}, "feedtok", "rel-again")
keyed("POST", "/advisories", {"advisory_id": "A1", "package": "libz",
      "ranges": [{"introduced": "1.0.0", "fixed": "1.2.0"}], "severity": 75, "likelihood": 100,
      "day": 2}, "feedtok", "adv-1")
keyed("POST", "/deployments/d1/scans", {"day": 3, "packages": [{"package": "libz", "version": "1.0.0"}]},
      "scantok", "scan-1")
keyed("POST", "/deployments/d2/scans", {"day": 3, "packages": [{"package": "libz", "version": "1.1.0"}]},
      "scantok", "scan-2")
keyed("POST", "/advisories/A1/exploited", {"day": 4}, "feedtok", "expl-1")
keyed("POST", "/plans", {"day": 7, "slots": 3}, "opstok", "plan-7")
keyed("POST", "/plans", {"day": 6, "slots": 3}, "opstok", "plan-stale")
reads = {}
for name, args in (("exposures", ("GET", "/exposures", None, "opstok")),
                   ("summary", ("GET", "/summary", None, "opstok")),
                   ("d1", ("GET", "/deployments/d1", None, "tokaaa")),
                   ("advisory", ("GET", "/advisories/A1", None, "opstok"))):
    reads[name] = call(*args)[1]
status, export = call("GET", "/_test/export")
json.dump({"reset": reset, "export": json.loads(export), "reads": reads, "recorded": recorded},
          open(sys.argv[1], "w"), indent=1)
print("written", sys.argv[1], len(recorded), "recorded")

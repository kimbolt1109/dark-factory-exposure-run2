"""Max-volume timing of the state layer (no HTTP): python -m tests.perf_volume"""
import random
import time
import tempfile

from app.api import App, Req

import os
ADV = os.environ.get("ADVERSARIAL") == "1"
rnd = random.Random(7)
ECO = os.environ.get("ECO", "plain")
FMT = {"plain": "1.%d.0", "wren": "1.%d.0-rc.1", "heron": "1.%d", "crane": "1.%d-1"}[ECO]
DENSE = os.environ.get("DENSE") == "1"
app = App(tempfile.mkdtemp(), os.environ.get("STRATEGY", "reference"))


def call(method, path, body=None, token=None, key=None, query=None):
    h = {}
    if token:
        h["Authorization"] = "Bearer " + token
    if key:
        h["Idempotency-Key"] = key
    import json
    req = Req(method, path, query or {}, h, json.dumps(body).encode() if body is not None else b"")
    t = time.perf_counter()
    s, b, _ctype = app.handle(req)
    return s, b, time.perf_counter() - t


teams = [{"team_id": "t%d" % i, "token": "tk%d" % i} for i in range(20)]
deps = [{"deployment_id": "d%03d" % i, "team_id": "t%d" % (i % 20), "criticality": 1 + i % 5,
         "windows": list(range(7))} for i in range(300)]
call("POST", "/_test/reset", {"teams": teams, "deployments": deps, "feed_token": "f", "scanner_token": "s", "ops_token": "o"})
n = 0
def k():
    global n
    n += 1
    return "k%d" % n
pk = ["p%02d" % i for i in range(100)]
for p in pk:
    for j in range(30):
        s, b, t = call("POST", "/releases", {"ecosystem": ECO, "package": p, "version": FMT % j, "day": 0}, "f", k())
        assert s == 201
for i in range(600):
    p = pk[i % 30] if (ADV or DENSE) else pk[i % 100]
    a = rnd.randrange(0, 20)
    rngs = ([{"introduced": FMT % j, "fixed": FMT % (j + 2)} for j in range(0, 20, 2)]
            if ADV else [{"introduced": FMT % a, "fixed": FMT % (a + 8)}])
    s, b, t = call("POST", "/advisories", {"advisory_id": "A%03d" % i, "package": p,
        "ecosystem": ECO, "ranges": rngs, "severity": rnd.randrange(101), "likelihood": 5, "day": 0}, "f", k())
    assert s == 201, b
worst = 0
for d in deps:
    mine = pk[:30] if (ADV or DENSE) else rnd.sample(pk, 30)
    s, b, t = call("POST", "/deployments/%s/scans" % d["deployment_id"], {"day": 1, "packages": [{"ecosystem": ECO, "package": p, "version": FMT % (rnd.randrange(0, 20, 2) if ADV else rnd.randrange(8, 22))} for p in mine]}, "s", k())
    assert s == 200, b
    worst = max(worst, t)
print("exposures", len(app.state.exposures), "worst scan", worst)
for name, args in [("summary", ("GET", "/summary", None, "o")), ("exposures", ("GET", "/exposures", None, "o")),
                   ("plan", ("POST", "/plans", {"day": 2, "slots": 1000}, "o", k()))]:
    s, b, t = call(*args)
    print(name, s, round(t, 4), len(b))
s, b, t = call("POST", "/plans", {"day": 3, "slots": 1000}, "o", k()); print("plan2", s, round(t, 4))
s, b, t = call("GET", "/_test/export"); print("export", s, round(t, 3), len(b))
import json
doc = json.loads(b)
s, b2, t = call("POST", "/_test/import", doc); print("import", s, round(t, 3))

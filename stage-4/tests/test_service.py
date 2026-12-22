"""Builder's own checks, written from the specification text."""
import http.client
import json
import os
import tempfile
import threading
import unittest

from app.api import App
from app.server import make_server

RESET = {
    "teams": [{"team_id": "t1", "token": "tokaaa"}, {"team_id": "t2", "token": "tokbbb"}],
    "deployments": [
        {"deployment_id": "d1", "team_id": "t1", "criticality": 3, "windows": [0, 3]},
        {"deployment_id": "d2", "team_id": "t2", "criticality": 1, "windows": [1]},
    ],
    "feed_token": "feedtok", "scanner_token": "scantok", "ops_token": "opstok",
}


class Service:
    def __init__(self, data_dir):
        self.app = App(data_dir, "reference")
        self.server = make_server(self.app, 0)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.app.journal.close()

    def call(self, method, path, body=None, token=None, key=None, raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {}
        if token is not None:
            headers["Authorization"] = "Bearer " + token
        if key is not None:
            headers["Idempotency-Key"] = key
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        c.request(method, path, body=data, headers=headers)
        r = c.getresponse()
        text = r.read()
        c.close()
        return r.status, (json.loads(text) if text else None)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.svc = Service(self.tmp.name)
        self.n = 0
        self.assertEqual(self.svc.call("POST", "/_test/reset", RESET)[0], 204)

    def tearDown(self):
        self.svc.stop()
        self.tmp.cleanup()

    def post(self, path, body, token, key=None):
        self.n += 1
        return self.svc.call("POST", path, body, token, key or "k%d" % self.n)

    def get(self, path, token):
        return self.svc.call("GET", path, token=token)

    def release(self, pkg, ver, day=0):
        s, b = self.post("/releases", {"package": pkg, "version": ver, "day": day}, "feedtok")
        self.assertEqual(s, 201, b)

    def advisory(self, aid, pkg, ranges, sev, day, lik=10):
        return self.post("/advisories", {"advisory_id": aid, "package": pkg, "ranges": ranges,
                                         "severity": sev, "likelihood": lik, "day": day}, "feedtok")

    def scan(self, dep, pkgs, day):
        return self.post("/deployments/%s/scans" % dep,
                         {"day": day, "packages": [{"package": p, "version": v} for p, v in pkgs]},
                         "scantok")


class Flow(Base):
    def test_health_and_auth(self):
        self.assertEqual(self.svc.call("GET", "/health")[0], 200)
        self.assertEqual(self.get("/summary", None)[0], 401)
        self.assertEqual(self.get("/summary", "nope")[0], 401)
        self.assertEqual(self.get("/summary", "feedtok")[0], 403)
        self.assertEqual(self.get("/summary", "opstok")[0], 200)
        self.assertEqual(self.get("/deployments/d2", "tokaaa")[0], 404)
        self.assertEqual(self.get("/deployments/d1", "tokaaa")[0], 200)
        self.assertEqual(self.svc.call("GET", "/nothing")[0], 404)

    def test_exposure_lifecycle_and_plan(self):
        for v in ("1.0.0", "1.1.0", "1.2.0", "1.10.0"):
            self.release("libz", v)
        s, b = self.advisory("A1", "libz", [{"introduced": "1.0.0", "fixed": "1.2.0"}], 75, 3)
        self.assertEqual(s, 201)
        s, b = self.scan("d1", [("libz", "1.0.0")], 4)
        self.assertEqual(s, 200)
        self.assertEqual(b["deployment"]["last_scan_day"], 4)
        s, b = self.get("/exposures", "tokaaa")
        e = b["exposures"][0]
        self.assertEqual((e["opened_day"], e["fix_by"], e["version"], e["overdue"]), (4, 34, "1.0.0", False))
        # in-range rescan keeps the exposure open with the same fix_by
        self.scan("d1", [("libz", "1.1.0")], 6)
        e = self.get("/exposures", "opstok")[1]["exposures"][0]
        self.assertEqual((e["opened_day"], e["fix_by"], e["version"]), (4, 34, "1.1.0"))
        # plan on a window day (day 7 mod 7 = 0)
        s, b = self.post("/plans", {"day": 7, "slots": 5}, "opstok")
        self.assertEqual(s, 201)
        self.assertEqual(b["plan"]["upgrades"],
                         [{"deployment_id": "d1", "ecosystem": "plain", "package": "libz", "version": "1.2.0"}])
        self.assertEqual(self.post("/plans", {"day": 7, "slots": 5}, "opstok")[1]["error"]["code"],
                         "already_planned")
        # summary: day 7, risk = 3*75 = 225
        s, b = self.get("/summary", "opstok")
        self.assertEqual(b, {"day": 7, "open_exposures": 1, "overdue": 0,
                             "exploited_open": 0, "risk": 225})
        # flag exploited and look at risk x10
        s, b = self.post("/advisories/A1/exploited", {"day": 8}, "feedtok")
        self.assertEqual(s, 200)
        self.assertEqual(self.get("/summary", "opstok")[1]["risk"], 2250)
        self.assertEqual(self.post("/advisories/A1/exploited", {"day": 9}, "feedtok")[1]["error"]["code"],
                         "already_exploited")
        # fixed by the upgrade
        self.scan("d1", [("libz", "1.2.0")], 9)
        self.assertEqual(self.get("/exposures", "opstok")[1], {"exposures": [], "has_more": False})

    def test_advisory_publication_opens_and_overdue(self):
        self.release("libz", "1.0.0")
        self.release("libz", "2.0.0")
        self.scan("d1", [("libz", "1.0.0")], 1)
        self.advisory("A9", "libz", [{"introduced": None, "fixed": "2.0.0"}], 95, 2)
        e = self.get("/exposures?deployment_id=d1", "opstok")[1]["exposures"][0]
        self.assertEqual((e["opened_day"], e["fix_by"]), (2, 9))
        self.post("/deployments/d1/changes", {"day": 20, "criticality": 5}, "opstok")
        s, b = self.get("/summary", "opstok")
        self.assertEqual((b["day"], b["overdue"], b["risk"]), (20, 1, 5 * 95 * 5))

    def test_stale_and_idempotency(self):
        s, b = self.post("/releases", {"package": "p", "version": "1.0.0", "day": 5}, "feedtok", key="same")
        self.assertEqual(s, 201)
        s2, b2 = self.post("/releases", {"package": "p", "version": "1.0.0", "day": 5}, "feedtok", key="same")
        self.assertEqual((s2, b2), (s, b))
        s, b = self.post("/releases", {"package": "p", "version": "1.0.1", "day": 5}, "feedtok", key="same")
        self.assertEqual((s, b["error"]["code"]), (409, "idempotency_key_reuse"))
        s, b = self.post("/releases", {"package": "q", "version": "1.0.0", "day": 4}, "feedtok")
        self.assertEqual((s, b["error"]["code"]), (409, "stale_time"))
        s, b = self.post("/releases", {"package": "p", "version": "1.0.0", "day": 6}, "feedtok")
        self.assertEqual((s, b["error"]["code"]), (409, "already_released"))
        # missing key
        self.assertEqual(self.svc.call("POST", "/releases", {"package": "z", "version": "1.0.0", "day": 6},
                                       "feedtok")[0], 422)

    def test_validation(self):
        bad = [{"package": "p", "version": "01.0.0", "day": 0},
               {"package": "p", "version": "1.0", "day": 0},
               {"package": "P", "version": "1.0.0", "day": 0},
               {"package": "p", "version": "1.0.0", "day": -1},
               {"package": "p", "version": "1.0.0", "day": 1.0},
               {"package": "p", "version": "1.0.0", "day": True},
               {"package": "p", "version": "1.0.0", "day": 0, "extra": 1},
               {"package": "p", "version": "1.0.0\n", "day": 0},
               {"package": "p", "version": "1234567890.0.0", "day": 0}]
        for b in bad:
            self.assertEqual(self.post("/releases", b, "feedtok")[0], 422, b)
        self.assertEqual(self.svc.call("POST", "/releases", None, "feedtok", "k", raw=b"{bad")[0], 422)
        self.assertEqual(self.advisory("A", "p", [{"introduced": "2.0.0", "fixed": "1.0.0"}], 1, 0)[0], 422)
        self.assertEqual(self.advisory("A", "p", [{"introduced": "1.0.0"}], 1, 0)[0], 422)
        self.assertEqual(self.advisory("A", "p", [], 1, 0)[0], 422)
        self.assertEqual(self.advisory("A", "p", [{"introduced": None, "fixed": None}], 101, 0)[0], 422)
        self.assertEqual(self.advisory("A", "p", [{"introduced": None, "fixed": None}], 100, 0)[0], 201)
        self.release("p", "1.0.0")
        self.assertEqual(self.scan("d1", [("p", "1.0.0"), ("p", "1.0.0")], 0)[0], 422)
        self.assertEqual(self.scan("d1", [("p", "9.0.0")], 0)[1]["error"]["code"], "unknown_release")
        self.assertEqual(self.scan("nope", [], 0)[0], 404)

    def test_tokens(self):
        s, b = self.post("/tokens", {"role": "feed", "token": "feed2", "day": 0}, "opstok")
        self.assertEqual((s, b), (200, {"token": {"role": "feed", "day": 0}}))
        self.assertEqual(self.post("/releases", {"package": "p", "version": "1.0.0", "day": 0}, "feedtok")[0], 401)
        self.assertEqual(self.post("/releases", {"package": "p", "version": "1.0.0", "day": 0}, "feed2")[0], 201)
        s, b = self.post("/tokens", {"team_id": "t1", "token": "feedtok", "day": 0}, "opstok")
        self.assertEqual((s, b["error"]["code"]), (409, "token_taken"))
        s, b = self.post("/tokens", {"team_id": "t1", "token": "tokaaa", "day": 0}, "opstok")
        self.assertEqual(b["error"]["code"], "token_taken")
        s, b = self.post("/tokens", {"team_id": "t9", "token": "x9", "day": 0}, "opstok")
        self.assertEqual(s, 404)
        s, b = self.post("/tokens", {"team_id": "t1", "token": "newt", "day": 3}, "opstok")
        self.assertEqual((s, b), (200, {"token": {"team_id": "t1", "day": 3}}))
        self.assertEqual(self.get("/deployments/d1", "tokaaa")[0], 401)
        self.assertEqual(self.get("/deployments/d1", "newt")[0], 200)
        self.assertEqual(self.post("/tokens", {"role": "feed", "team_id": "t1", "token": "q", "day": 3},
                                   "opstok")[0], 422)

    def test_pagination(self):
        self.release("p", "1.0.0")
        self.release("p", "2.0.0")
        for a in ("A3", "A1", "A2"):
            self.advisory(a, "p", [{"introduced": None, "fixed": "2.0.0"}], 50, 0)
        self.scan("d1", [("p", "1.0.0")], 0)
        self.scan("d2", [("p", "1.0.0")], 0)
        s, b = self.get("/exposures?limit=2", "opstok")
        self.assertEqual([(e["deployment_id"], e["advisory_id"]) for e in b["exposures"]],
                         [("d1", "A1"), ("d1", "A2")])
        self.assertTrue(b["has_more"])
        s, b = self.get("/exposures?limit=2&after=d1/A2", "opstok")
        self.assertEqual([(e["deployment_id"], e["advisory_id"]) for e in b["exposures"]],
                         [("d1", "A3"), ("d2", "A1")])
        self.assertTrue(b["has_more"])
        s, b = self.get("/exposures?limit=5&after=d2/A1", "opstok")
        self.assertEqual(len(b["exposures"]), 2)
        self.assertFalse(b["has_more"])
        self.assertEqual(self.get("/exposures?limit=0", "opstok")[0], 422)
        self.assertEqual(self.get("/exposures?limit=501", "opstok")[0], 422)
        self.assertEqual(self.get("/exposures?after=d1", "opstok")[0], 422)
        self.assertEqual(self.get("/exposures?deployment_id=zz", "opstok")[0], 404)
        self.assertEqual(self.get("/exposures?deployment_id=d2", "tokaaa")[0], 404)
        self.assertEqual(len(self.get("/exposures", "tokbbb")[1]["exposures"]), 3)
        self.assertEqual(self.get("/exposures", "feedtok")[0], 403)

    def test_plan_rules(self):
        for v in ("1.0.0", "1.5.0", "2.0.0"):
            self.release("a", v)
            self.release("b", v)
        self.advisory("X", "a", [{"introduced": None, "fixed": "2.0.0"}], 50, 0)
        self.advisory("Y", "b", [{"introduced": None, "fixed": "2.0.0"}], 90, 0)
        self.scan("d1", [("a", "1.0.0"), ("b", "1.0.0")], 0)
        self.scan("d2", [("a", "1.0.0")], 0)
        # day 8: 8 mod 7 = 1 -> only d2 has the window
        s, b = self.post("/plans", {"day": 8, "slots": 10}, "opstok")
        self.assertEqual(b["plan"]["upgrades"],
                         [{"deployment_id": "d2", "ecosystem": "plain", "package": "a", "version": "2.0.0"}])
        # day 10: 10 mod 7 = 3 -> d1; Y (90*3) outranks X (50*3); slots 1
        s, b = self.post("/plans", {"day": 10, "slots": 1}, "opstok")
        self.assertEqual(b["plan"]["upgrades"],
                         [{"deployment_id": "d1", "ecosystem": "plain", "package": "b", "version": "2.0.0"}])
        self.assertEqual(self.post("/plans", {"day": 11, "slots": 0}, "opstok")[1]["plan"]["upgrades"], [])
        self.assertEqual(self.post("/plans", {"day": 12, "slots": 1001}, "opstok")[0], 422)
        self.assertEqual(self.post("/plans", {"day": 3, "slots": 1}, "opstok")[1]["error"]["code"],
                         "stale_time")


class Durability(Base):
    def test_restart_and_export_import(self):
        self.release("p", "1.0.0")
        self.release("p", "2.0.0")
        self.advisory("A", "p", [{"introduced": None, "fixed": "2.0.0"}], 80, 1)
        self.scan("d1", [("p", "1.0.0")], 2)
        s, plan = self.post("/plans", {"day": 7, "slots": 3}, "opstok", key="plankey")
        before = self.get("/exposures", "opstok")[1]
        self.svc.stop()
        self.svc = Service(self.tmp.name)  # reload from the journal
        self.assertEqual(self.get("/exposures", "opstok")[1], before)
        self.assertEqual(self.svc.call("POST", "/plans", {"day": 7, "slots": 3}, "opstok", "plankey"),
                         (s, plan))
        self.assertEqual(self.get("/summary", "opstok")[1]["day"], 7)
        s, doc = self.svc.call("GET", "/_test/export")
        self.assertEqual(s, 200)
        self.assertEqual(self.svc.call("POST", "/_test/reset", RESET)[0], 204)
        self.assertEqual(self.get("/exposures", "opstok")[1]["exposures"], [])
        self.assertEqual(self.svc.call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual(self.get("/exposures", "opstok")[1], before)
        for bad in ({}, RESET, {"format": "x"}):
            self.assertEqual(self.svc.call("POST", "/_test/import", bad)[0], 422)
        self.assertEqual(self.get("/exposures", "opstok")[1], before)

    def test_torn_tail(self):
        self.release("p", "1.0.0")
        self.svc.stop()
        with open(os.path.join(self.tmp.name, "journal.log"), "ab") as f:
            f.write(b'deadbeef {"op":"release","pac')
        self.svc = Service(self.tmp.name)
        self.assertEqual(self.post("/releases", {"package": "p", "version": "1.0.0", "day": 0},
                                   "feedtok")[1]["error"]["code"], "already_released")

    def test_reset_validation(self):
        bad = dict(RESET, ops_token="feedtok")
        self.assertEqual(self.svc.call("POST", "/_test/reset", bad)[0], 422)
        bad = dict(RESET, extra=1)
        self.assertEqual(self.svc.call("POST", "/_test/reset", bad)[0], 422)
        self.assertEqual(self.get("/summary", "opstok")[0], 200)


if __name__ == "__main__":
    unittest.main()

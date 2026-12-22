"""Import of a document exported by the accepted stage-1 service."""
import json
import os
import unittest

from tests.test_service import Base

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "stage1_export.json")


class ImportStage1(Base):
    def setUp(self):
        Base.setUp(self)
        with open(FIXTURE) as f:
            self.fx = json.load(f)

    def raw_call(self, rec, body=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.svc.port, timeout=5)
        h = {"Authorization": "Bearer " + rec["token"], "Idempotency-Key": rec["key"]}
        c.request(rec["method"], rec["path"], body=json.dumps(body if body is not None else rec["body"]).encode(), headers=h)
        r = c.getresponse()
        out = (r.status, r.read().decode())
        c.close()
        return out

    def test_state_and_stored_responses_carry_over(self):
        s, _ = self.svc.call("POST", "/_test/import", self.fx["export"])
        self.assertEqual(s, 204)
        # reads: same content, now with the ecosystem fields
        old = json.loads(self.fx["reads"]["exposures"])["exposures"]
        new = self.get("/exposures", "opstok")[1]["exposures"]
        self.assertEqual(len(old), len(new))
        for o, n in zip(old, new):
            self.assertEqual(n.pop("ecosystem"), "plain")
            self.assertEqual(n.pop("via"), [n["package"]])
            self.assertIsNone(n.pop("accepted_until"))
            self.assertEqual(o, n)
        self.assertEqual(self.get("/summary", "opstok")[1], json.loads(self.fx["reads"]["summary"]))
        d1 = self.get("/deployments/d1", "tokaaa")[1]["deployment"]
        self.assertEqual(d1["packages"][0]["ecosystem"], "plain")
        # every recorded response is repeated exactly, status and text
        for rec in self.fx["recorded"]:
            status, text = self.raw_call(rec)
            self.assertEqual((status, text), (rec["status"], rec["text"]), rec["path"])
        # same key, another body: refused
        rec = self.fx["recorded"][-2]
        status, text = self.raw_call(rec, {"day": 8, "slots": 9})
        self.assertEqual((status, json.loads(text)["error"]["code"]), (409, "idempotency_key_reuse"))
        # the quarter continues: stale day, already planned, a new plan and token history
        self.assertEqual(self.post("/plans", {"day": 6, "slots": 1}, "opstok")[1]["error"]["code"], "stale_time")
        self.assertEqual(self.post("/plans", {"day": 7, "slots": 1}, "opstok")[1]["error"]["code"], "already_planned")
        s, b = self.post("/plans", {"day": 8, "slots": 4}, "opstok")
        self.assertEqual(s, 201)
        self.assertEqual(self.post("/tokens", {"team_id": "t1", "token": "tokbbb", "day": 8}, "opstok")[1]["error"]["code"],
                         "token_taken")
        # an exposure that stays open keeps its opened_day and fix_by when a stage-2 scan arrives
        s, b = self.post("/deployments/d1/scans", {"day": 9, "packages": [
            {"package": "libz", "version": "1.0.0"}]}, "scantok")
        self.assertEqual(s, 200)
        e = self.get("/exposures?deployment_id=d1", "opstok")[1]["exposures"][0]
        self.assertEqual((e["opened_day"], e["fix_by"], e["exploited"]), (3, 33, True))

    def test_damaged_documents_change_nothing(self):
        before = self.get("/summary", "opstok")
        bad = json.loads(json.dumps(self.fx["export"]))
        bad["digest"] = "0" * 64
        self.assertEqual(self.svc.call("POST", "/_test/import", bad)[0], 422)
        bad = json.loads(json.dumps(self.fx["export"]))
        bad["payload"]["max_day"] += 1
        self.assertEqual(self.svc.call("POST", "/_test/import", bad)[0], 422)
        for junk in ({}, {"format": "x", "digest": "y", "payload": {}}, [], self.fx["reset"]):
            self.assertEqual(self.svc.call("POST", "/_test/import", junk)[0], 422)
        self.assertEqual(self.get("/summary", "opstok"), before)
        # a stage-2 export round-trips
        self.svc.call("POST", "/_test/import", self.fx["export"])
        s, doc = self.svc.call("GET", "/_test/export")
        self.svc.call("POST", "/_test/reset", self.fx["reset"])
        self.assertEqual(self.svc.call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual(self.get("/summary", "opstok")[1]["day"], 7)


if __name__ == "__main__":
    unittest.main()

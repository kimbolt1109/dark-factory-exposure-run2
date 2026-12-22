"""Stage 4 behaviour: amendments, late scans, reading what was known, accepted risk,
export and import of the request log, upgrades from a stage-3 document.

Written from the stage-4 specification text."""
import hashlib
import json
import os
import random
import unittest

from app import transfer
from app.planner import REFERENCE, NET
from tests.test_service import Service, RESET
from tests.test_stage3 import Http, Rules, build3, req

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "stage3_export.json")


class Base4(Http):
    """libz-like world in `wren`: tidal 3.2.0 / 3.4.0 / 3.6.0, ADV-1 below 3.4.0 (severity 50)."""

    def world(self):
        for v in ("3.2.0", "3.4.0", "3.6.0"):
            self.assertEqual(self.rel("tidal", v)[0], 201)
        s, b = self.adv3("ADV-1", "tidal", "3.4.0", 0, sev=50)
        self.assertEqual(s, 201, b)
        self.assertEqual(self.scan3("d1", 0, tidal="3.2.0")[0], 200)

    def amend(self, adv, day, **body):
        return self.post("/advisories/%s/amendments" % adv, dict(body, day=day), "feedtok")

    def rows(self, **q):
        s, b = self.exps(**q)
        self.assertEqual(s, 200, b)
        return [(e["deployment_id"], e["advisory_id"]) for e in b["exposures"]]

    def restart(self):
        self.svc.stop()
        self.svc = Service(self.tmp.name)


class Amendments(Base4):
    def test_amend_ranges_and_severity(self):
        self.world()
        self.assertEqual(self.scan3("d2", 2, tidal="3.4.0")[0], 200)
        self.assertEqual(self.rows(), [("d1", "ADV-1")])
        s, b = self.amend("ADV-1", 3, ranges=[{"introduced": None, "fixed": "3.6.0"}])
        self.assertEqual(s, 200, b)
        a = b["advisory"]
        self.assertEqual((a["amended_day"], a["withdrawn_day"], a["severity"]), (3, None, 50))
        self.assertEqual(a["ranges"], [{"introduced": None, "fixed": "3.6.0"}])
        e = {x["deployment_id"]: x for x in self.exps()[1]["exposures"]}
        self.assertEqual({k: (v["opened_day"], v["fix_by"]) for k, v in e.items()},
                         {"d1": (0, 90), "d2": (3, 93)})
        # a severity amendment moves fix_by of open exposures from its day on
        self.assertEqual(self.amend("ADV-1", 5, severity=95)[0], 200)
        e = {x["deployment_id"]: x for x in self.exps()[1]["exposures"]}
        self.assertEqual({k: v["fix_by"] for k, v in e.items()}, {"d1": 7, "d2": 10})
        past = {x["deployment_id"]: x for x in self.exps(as_of="4")[1]["exposures"]}
        self.assertEqual({k: v["fix_by"] for k, v in past.items()}, {"d1": 90, "d2": 93})
        self.assertEqual(self.get("/advisories/ADV-1", "opstok")[1]["advisory"]["amended_day"], 5)
        # it stops covering d2: the exposure closes on the amendment's day, d1 keeps its own
        self.assertEqual(self.amend("ADV-1", 6, ranges=[{"introduced": None, "fixed": "3.4.0"}])[0], 200)
        self.assertEqual(self.rows(), [("d1", "ADV-1")])
        self.assertEqual(self.rows(as_of="5"), [("d1", "ADV-1"), ("d2", "ADV-1")])
        # and covers it again: a new exposure, opened on that day
        self.assertEqual(self.amend("ADV-1", 8, ranges=[{"introduced": None, "fixed": "3.6.0"}])[0], 200)
        e = {x["deployment_id"]: x for x in self.exps()[1]["exposures"]}
        self.assertEqual((e["d1"]["opened_day"], e["d2"]["opened_day"]), (0, 8))

    def test_validation_and_order(self):
        self.world()
        self.assertEqual(self.amend("ADV-1", 3)[0], 422)
        self.assertEqual(self.amend("ADV-1", 3, severity=101)[0], 422)
        self.assertEqual(self.amend("ADV-1", 3, severity=True)[0], 422)
        self.assertEqual(self.amend("ADV-1", 3, ranges=[])[0], 422)
        self.assertEqual(self.amend("ADV-1", 3, severity=5, extra=1)[0], 422)
        self.assertEqual(self.amend("ADV-1", 3, ranges=[{"introduced": None, "fixed": "x"}])[0], 422)
        self.assertEqual(self.amend("NOPE", 3, severity=5)[0], 404)
        self.assertEqual(self.post("/advisories/ADV-1/amendments", {"day": 3, "severity": 5}, "scantok")[0], 403)
        self.assertEqual(self.post("/advisories/ADV-1/withdrawal", {"day": 3, "x": 1}, "feedtok")[0], 422)
        self.assertEqual(self.post("/advisories/NOPE/withdrawal", {"day": 3}, "feedtok")[0], 404)
        self.assertEqual(self.amend("ADV-1", 5, severity=5)[0], 200)
        s, b = self.amend("ADV-1", 4, severity=6)
        self.assertEqual((s, b["error"]["code"]), (409, "stale_time"))
        # the repeated key answers before stale_time
        s1, b1 = self.svc.call("POST", "/advisories/ADV-1/amendments", {"day": 6, "severity": 7}, "feedtok", "same")
        s2, b2 = self.svc.call("POST", "/advisories/ADV-1/amendments", {"day": 6, "severity": 7}, "feedtok", "same")
        self.assertEqual((s1, s2, b1), (200, 200, b2))
        self.assertEqual(self.get("/advisories/ADV-1", "opstok")[1]["advisory"]["severity"], 7)
        self.assertEqual(self.amend("ADV-1", 7, severity=8)[0], 200)

    def test_withdrawal(self):
        self.world()
        s, b = self.post("/advisories/ADV-1/withdrawal", {"day": 4}, "feedtok")
        self.assertEqual((s, b["advisory"]["withdrawn_day"], b["advisory"]["amended_day"]), (200, 4, None))
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.rows(as_of="3"), [("d1", "ADV-1")])
        self.assertEqual(self.rows(as_of="4"), [])
        for path, body in (("amendments", {"day": 5, "severity": 1}), ("withdrawal", {"day": 5}),
                           ("exploited", {"day": 5})):
            s, b = self.post("/advisories/ADV-1/" + path, body, "feedtok")
            self.assertEqual((s, b["error"]["code"]), (409, "withdrawn"), path)
        # a scan after the withdrawal opens nothing
        self.assertEqual(self.scan3("d2", 7, tidal="3.2.0")[0], 200)
        self.assertEqual(self.rows(), [])
        # a new advisory record carries both fields, null
        s, b = self.adv3("ADV-2", "tidal", "3.6.0", 7)
        self.assertEqual((b["advisory"]["amended_day"], b["advisory"]["withdrawn_day"]), (None, None))

    def test_since(self):
        self.world()
        self.assertEqual(self.adv3("ADV-2", "tidal", "3.6.0", 5, sev=20)[0], 201)
        path = "/advisories/ADV-2/exploited"
        for bad in (True, 1.5, "2", -1, 9):
            self.assertEqual(self.post(path, {"day": 8, "since": bad}, "feedtok")[0], 422, bad)
        s, b = self.post(path, {"day": 8, "since": 4}, "feedtok")
        self.assertEqual((s, b["error"]["code"]), (409, "before_publication"))
        s, b = self.post(path, {"day": 8, "since": 6}, "feedtok")
        self.assertEqual((s, b["advisory"]["exploited_day"]), (200, 6))
        by = {e["advisory_id"]: e for e in self.exps(as_of="8")[1]["exposures"]}
        self.assertTrue(by["ADV-2"]["exploited"])
        self.assertFalse({e["advisory_id"]: e for e in self.exps(as_of="5")[1]["exposures"]}["ADV-2"]["exploited"])
        self.assertTrue({e["advisory_id"]: e for e in self.exps(as_of="6")[1]["exposures"]}["ADV-2"]["exploited"])
        # as known now: the weight on day 6 counts the exploit
        self.assertEqual(self.get("/summary?as_of=6", "opstok")[1]["exploited_open"], 1)
        s, b = self.post("/advisories/ADV-1/exploited", {"day": 9}, "feedtok")
        self.assertEqual(b["advisory"]["exploited_day"], 9)


class Late(Base4):
    def test_late_scans(self):
        self.world()
        self.assertEqual(self.rel("tidal", "3.8.0", day=20)[0], 201)
        s, b = self.scan3("d2", 7, tidal="3.2.0")
        self.assertEqual(s, 200, b)
        e = {x["deployment_id"]: x for x in self.exps()[1]["exposures"]}
        self.assertEqual((e["d2"]["opened_day"], e["d2"]["fix_by"]), (7, 97))
        self.assertEqual(self.rows(as_of="7"), [("d1", "ADV-1"), ("d2", "ADV-1")])
        self.assertEqual(self.rows(as_of="6"), [("d1", "ADV-1")])
        self.assertEqual(self.get("/deployments/d2?as_of=6", "opstok")[1]["deployment"]["last_scan_day"], None)
        self.assertEqual(self.get("/deployments/d2?as_of=7", "opstok")[1]["deployment"]["last_scan_day"], 7)
        self.assertEqual(self.scan3("d2", 5, tidal="3.2.0")[0], 409)       # 15 days lower
        s, b = self.scan3("d2", 7, tidal="3.2.0")
        self.assertEqual(s, 200)
        # the highest day stays
        self.assertEqual(self.get("/summary", "opstok")[1]["day"], 20)
        # another request below the highest day is still refused
        s, b = self.rel("tidal", "3.9.0", day=19)
        self.assertEqual((s, b["error"]["code"]), (409, "stale_time"))

    def test_late_scan_changes_only_until_the_later_scan(self):
        self.world()
        self.assertEqual(self.scan3("d1", 10, tidal="3.6.0")[0], 200)
        self.assertEqual(self.rows(), [])
        # a scan dated 5 (late) does not undo the one dated 10; the exposure it makes ends there
        self.assertEqual(self.scan3("d1", 5, tidal="3.4.0")[0], 200)
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.rows(as_of="4"), [("d1", "ADV-1")])
        self.assertEqual(self.rows(as_of="5"), [])
        d = self.get("/deployments/d1", "opstok")[1]["deployment"]
        self.assertEqual((d["last_scan_day"], d["packages"][0]["version"]), (10, "3.6.0"))
        d = self.get("/deployments/d1?as_of=7", "opstok")[1]["deployment"]
        self.assertEqual((d["last_scan_day"], d["packages"][0]["version"]), (5, "3.4.0"))
        # a later accepted scan of the same day wins
        self.assertEqual(self.scan3("d1", 10, tidal="3.2.0")[0], 200)
        self.assertEqual(self.rows(), [("d1", "ADV-1")])
        self.assertEqual(self.rows(as_of="9"), [])
        self.assertEqual(self.rows(as_of="10"), [("d1", "ADV-1")])


class Known(Base4):
    def test_known_cuts_the_log(self):
        self.world()
        self.assertEqual(self.rel("tidal", "3.8.0", day=12)[0], 201)
        self.assertEqual(self.scan3("d2", 7, tidal="3.2.0")[0], 200)      # late, accepted after day 12
        self.assertEqual(self.rows(as_of="8"), [("d1", "ADV-1"), ("d2", "ADV-1")])
        self.assertEqual(self.rows(as_of="8", known="12"), [("d1", "ADV-1"), ("d2", "ADV-1")])
        self.assertEqual(self.rows(as_of="8", known="11"), [("d1", "ADV-1")])
        self.assertEqual(self.rows(as_of="8", known="8"), [("d1", "ADV-1")])
        s, b = self.get("/summary?as_of=8&known=11", "opstok")
        self.assertEqual((s, b["day"], b["open_exposures"]), (200, 8, 1))
        self.assertEqual(self.get("/summary?as_of=8&known=12", "opstok")[1]["open_exposures"], 2)
        for q in ("known=8", "as_of=8&known=7", "as_of=8&known=13", "as_of=8&known=x",
                  "as_of=8&known=", "as_of=8&known=11&known=11", "as_of=9&known=-1"):
            self.assertEqual(self.get("/exposures?" + q, "opstok")[0], 422, q)
            self.assertEqual(self.get("/summary?" + q, "opstok")[0], 422, q)
        # as_of is checked before known
        self.assertEqual(self.get("/exposures?as_of=99&known=1", "opstok")[0], 422)

    def test_known_flags_and_amendments(self):
        self.world()
        self.assertEqual(self.rel("tidal", "3.8.0", day=10)[0], 201)
        self.assertEqual(self.post("/advisories/ADV-1/exploited", {"day": 12, "since": 3}, "feedtok")[0], 200)
        self.assertEqual(self.amend("ADV-1", 13, severity=95)[0], 200)
        row = lambda **q: self.exps(**q)[1]["exposures"][0]
        self.assertTrue(row(as_of="5")["exploited"])
        self.assertFalse(row(as_of="5", known="10")["exploited"])
        self.assertTrue(row(as_of="5", known="12")["exploited"])
        self.assertEqual(row(as_of="5", known="12")["fix_by"], 90)       # severity of day 5
        self.assertEqual(row(as_of="13")["fix_by"], 7)
        self.assertEqual(self.get("/summary?as_of=5&known=10", "opstok")[1]["risk"], 3 * 50)
        self.assertEqual(self.get("/summary?as_of=5&known=12", "opstok")[1]["risk"], 3 * 50 * 10)

    def test_survives_restart_and_export_import(self):
        self.world()
        self.assertEqual(self.rel("tidal", "3.8.0", day=12)[0], 201)
        self.assertEqual(self.scan3("d2", 7, tidal="3.2.0")[0], 200)
        self.assertEqual(self.amend("ADV-1", 12, severity=10)[0], 200)
        q = ("/exposures?as_of=8&known=11", "/exposures?as_of=8", "/summary?as_of=8&known=11",
             "/summary?as_of=7&known=12", "/exposures", "/summary", "/deployments/d2?as_of=7")
        before = [self.get(p, "opstok") for p in q]
        self.restart()
        self.assertEqual([self.get(p, "opstok") for p in q], before)
        s, doc = self.svc.call("GET", "/_test/export")
        self.assertEqual(s, 200)
        self.svc.call("POST", "/_test/reset", RESET)
        self.assertEqual(self.get("/summary", "opstok")[1]["open_exposures"], 0)
        self.assertEqual(self.svc.call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual([self.get(p, "opstok") for p in q], before)
        self.assertEqual(self.svc.call("GET", "/_test/export")[1], doc)
        self.restart()
        self.assertEqual([self.get(p, "opstok") for p in q], before)
        # the quarter goes on
        self.assertEqual(self.scan3("d2", 12, tidal="3.6.0")[0], 200)
        self.assertEqual(self.rows(), [("d1", "ADV-1")])


class Accepted(Base4):
    def grant(self, token, dep, adv, until, day):
        return self.post("/acceptances", {"deployment_id": dep, "advisory_id": adv, "until": until,
                                          "day": day}, token)

    def test_accepted_exposures(self):
        self.world()
        s, b = self.grant("tokaaa", "d1", "ADV-1", 25, 8)
        self.assertEqual((s, b), (201, {"acceptance": {"deployment_id": "d1", "advisory_id": "ADV-1",
                                                        "from": 8, "until": 25}}))
        e = self.exps()[1]["exposures"][0]
        self.assertEqual((e["accepted_until"], e["overdue"]), (25, False))
        self.assertEqual(self.get("/summary", "opstok")[1]["risk"], 0)
        s = self.get("/summary?as_of=7", "opstok")[1]
        self.assertEqual((s["risk"], s["open_exposures"]), (150, 1))
        self.assertIsNone(self.exps(as_of="7")[1]["exposures"][0]["accepted_until"])
        # overlapping acceptances: the highest until counts; it ends and the weight comes back
        self.assertEqual(self.grant("opstok", "d1", "ADV-1", 33, 9)[0], 201)
        self.assertEqual(self.rel("tidal", "3.8.0", day=35)[0], 201)
        self.assertEqual(self.exps(as_of="12")[1]["exposures"][0]["accepted_until"], 33)
        self.assertEqual(self.get("/summary?as_of=34", "opstok")[1]["risk"], 150)
        self.assertEqual(self.rel("tidal", "3.9.0", day=100)[0], 201)
        e = self.exps()[1]["exposures"][0]
        self.assertEqual((e["accepted_until"], e["overdue"]), (None, True))
        s = self.get("/summary", "opstok")[1]
        self.assertEqual((s["overdue"], s["risk"]), (1, 150 * 5))

    def test_validation_and_errors(self):
        self.world()
        ok = {"deployment_id": "d1", "advisory_id": "ADV-1", "until": 9, "day": 5}
        for bad in ({"until": 4}, {"until": True}, {"day": -1}, {"until": "9"}, {"extra": 1},
                    {"deployment_id": "d 1"}):
            self.assertEqual(self.post("/acceptances", dict(ok, **bad), "tokaaa")[0], 422, bad)
        self.assertEqual(self.post("/acceptances", {k: v for k, v in ok.items() if k != "day"}, "tokaaa")[0], 422)
        self.assertEqual(self.post("/acceptances", ok, "feedtok")[0], 403)
        self.assertEqual(self.post("/acceptances", ok, "scantok")[0], 403)
        self.assertEqual(self.post("/acceptances", ok, "tokbbb")[0], 404)          # another team's
        self.assertEqual(self.post("/acceptances", dict(ok, deployment_id="nope"), "opstok")[0], 404)
        s, b = self.post("/acceptances", dict(ok, advisory_id="nope"), "tokaaa")
        self.assertEqual((s, b["error"]["code"]), (409, "not_exposed"))
        s, b = self.post("/acceptances", dict(ok, deployment_id="d2"), "opstok")
        self.assertEqual((s, b["error"]["code"]), (409, "not_exposed"))
        self.assertEqual(self.post("/acceptances", ok, "tokaaa", )[0], 201)
        s1 = self.svc.call("POST", "/acceptances", dict(ok, until=12), "tokaaa", "same")
        s2 = self.svc.call("POST", "/acceptances", dict(ok, until=12), "tokaaa", "same")
        self.assertEqual(s1, s2)
        self.assertEqual(self.svc.call("POST", "/acceptances", dict(ok, until=13), "tokaaa", "same")[0], 409)
        self.assertEqual(self.rel("tidal", "3.8.0", day=8)[0], 201)
        s, b = self.post("/acceptances", dict(ok, day=7), "tokaaa")
        self.assertEqual((s, b["error"]["code"]), (409, "stale_time"))

    def test_plans_leave_accepted_exposures_off(self):
        self.world()
        self.assertEqual(self.scan3("d2", 0, tidal="3.2.0")[0], 200)
        up = lambda day, slots: [(u["deployment_id"], u["package"]) for u in
                                 self.post("/plans", {"day": day, "slots": slots}, "opstok")[1]["plan"]["upgrades"]]
        self.assertEqual(up(1, 1), [("d2", "tidal")])         # d2's window is day 1, d1's days 0 and 3
        self.assertEqual(self.grant("tokaaa", "d1", "ADV-1", 9, 2)[0], 201)
        self.assertEqual(up(3, 1), [])                         # d1 is accepted that day
        self.assertEqual(up(7, 3), [])
        self.assertEqual(up(10, 3), [("d1", "tidal")])         # the acceptance ended on day 9


class FromStage3(Base4):
    def fixture(self):
        with open(FIXTURE) as f:
            return json.load(f)

    def raw(self, rec, body=None):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.svc.port, timeout=5)
        h = {"Authorization": "Bearer " + rec["token"], "Idempotency-Key": rec["key"]}
        c.request(rec["method"], rec["path"], body=json.dumps(body if body is not None else rec["body"]).encode(),
                  headers=h)
        r = c.getresponse()
        out = (r.status, r.read().decode())
        c.close()
        return out

    def test_import_keeps_state_and_stored_answers(self):
        fx = self.fixture()
        self.assertEqual(self.svc.call("POST", "/_test/import", fx["export"])[0], 204)
        old = json.loads(fx["reads"]["exposures"])["exposures"]
        new = self.get("/exposures", "opstok")[1]["exposures"]
        self.assertEqual(len(old), len(new))
        for o, n in zip(old, new):
            self.assertIsNone(n.pop("accepted_until"))
            self.assertEqual(o, n)
        for name, path in (("exposures_as_of_4", "/exposures?as_of=4"), ("summary_as_of_5", "/summary?as_of=5"),
                           ("summary", "/summary")):
            got = self.get(path, "opstok")[1]
            want = json.loads(fx["reads"][name])
            for e in got.get("exposures", ()):
                self.assertIsNone(e.pop("accepted_until"))
            self.assertEqual(got, want, name)
        self.assertEqual(self.get("/deployments/d1?as_of=4", "opstok")[1], json.loads(fx["reads"]["dep_as_of_4"]))
        for rec in fx["recorded"]:
            self.assertEqual(self.raw(rec), (rec["status"], rec["text"]), rec["path"])
        adv = self.get("/advisories/ADV-1", "opstok")[1]["advisory"]
        self.assertEqual((adv["amended_day"], adv["withdrawn_day"]), (None, None))
        # restart and re-export keep it
        s, doc = self.svc.call("GET", "/_test/export")
        self.restart()
        self.assertEqual(self.svc.call("GET", "/_test/export")[1], doc)
        self.assertEqual(self.get("/exposures?as_of=4", "opstok")[1]["exposures"] and 1, 1)

    def test_floors_after_the_import(self):
        fx = self.fixture()
        top = fx["export"]["payload"]["max_day"]
        self.assertEqual(self.svc.call("POST", "/_test/import", fx["export"])[0], 204)
        s, b = self.scan3("d1", top - 1, tidal="3.4.0")
        self.assertEqual((s, b["error"]["code"]), (409, "stale_time"))
        self.assertEqual(self.scan3("d1", top, tidal="3.4.0")[0], 200)
        self.assertEqual(self.get("/summary?as_of=%d&known=%d" % (top, top - 1), "opstok")[0], 422)
        self.assertEqual(self.get("/summary?as_of=%d&known=%d" % (top, top), "opstok")[0], 200)
        self.assertEqual(self.rel("tidal", "3.8.0", day=top + 20)[0], 201)
        # the window now is 14 days, but never below the document's day
        self.assertEqual(self.scan3("d2", top + 6, tidal="3.4.0")[0], 200)
        s, b = self.scan3("d2", top + 5, tidal="3.4.0")
        self.assertEqual((s, b["error"]["code"]), (409, "stale_time"))
        # a scan before the document's day stays refused, a late one after it works
        self.assertEqual(self.get("/summary?as_of=%d&known=%d" % (top, top + 20), "opstok")[0], 200)
        # amendments of imported advisories work
        s, b = self.amend("ADV-1", top + 20, severity=95)
        self.assertEqual((s, b["advisory"]["amended_day"]), (200, top + 20))

    def test_late_scan_after_an_import_keeps_older_exposures(self):
        fx = self.fixture()
        self.assertEqual(self.svc.call("POST", "/_test/import", fx["export"])[0], 204)
        top = fx["export"]["payload"]["max_day"]
        before = {(e["deployment_id"], e["advisory_id"]): e["opened_day"]
                  for e in self.exps()[1]["exposures"]}
        self.assertEqual(self.rel("tidal", "3.8.0", day=top + 10)[0], 201)
        self.assertEqual(self.scan3("d2", top + 2, tidal="3.6.0")[0], 200)       # in order for d2
        self.assertEqual(self.scan3("d1", top + 1, tidal="3.4.0", harbor="4.1.0")[0], 200)  # late, d1 unchanged
        after = {(e["deployment_id"], e["advisory_id"]): e["opened_day"]
                 for e in self.exps()[1]["exposures"]}
        self.assertEqual(before, after)
        pre = self.get("/exposures?as_of=%d" % (top - 1), "opstok")
        self.assertEqual(pre[0], 200)

    def test_crafted_documents_are_refused(self):
        doc = self.fixture()["export"]

        def crafted(change):
            d = json.loads(json.dumps(doc))
            change(d["payload"])
            d["digest"] = transfer._digest_of(transfer._text(d["payload"]))
            return d

        def rename(new):
            def go(p):
                old = p["advisories"][0]["advisory_id"]
                p["advisories"][0]["advisory_id"] = new
                for rows in p["exposures"].values():
                    for r in rows:
                        if r[0] == old:
                            r[0] = new
                for rows in p["past"].values():
                    for r in rows:
                        if r[0] == old:
                            r[0] = new
            return go

        for bad in ('A"x', "A\\x", "A\nx", "A\u00e9", "", "A x", "a" * 65):
            self.assertEqual(self.svc.call("POST", "/_test/import", crafted(rename(bad)))[0], 422, repr(bad))
        s = self.svc.call("POST", "/_test/import", crafted(rename("ADV-9")))[0]
        self.assertEqual(s, 204)
        text = self.svc.app.state.base_text
        self.assertIn('"ADV-9"', text)
        d = self.fixture()["export"]
        d["digest"] = "0" * 64
        self.assertEqual(self.svc.call("POST", "/_test/import", d)[0], 422)
        bad4 = self.svc.call("GET", "/_test/export")[1]
        bad4["payload"]["log"].append({"op": "scan", "deployment_id": "zzz", "day": 99, "packages": []})
        bad4["digest"] = transfer._digest_of(transfer._text(bad4["payload"]))
        self.assertEqual(self.svc.call("POST", "/_test/import", bad4)[0], 422)
        self.assertEqual(self.svc.call("POST", "/_test/import", {"format": "x", "digest": "", "payload": {}})[0], 422)


class KnownKept(unittest.TestCase):
    """A `known` read that leaves late scans out shows the lives kept just before
    the first of them; worked out again from the log it must show the same."""

    @staticmethod
    def build(seed, keep):
        from app import state as state_mod, history as history_mod
        rnd = random.Random(seed)
        old = history_mod.KEEP_LIMIT
        history_mod.KEEP_LIMIT = keep
        try:
            st = state_mod.State.from_reset({
                "teams": [{"team_id": "tm", "token": "tokena"}],
                "deployments": [{"deployment_id": "dep%d" % i, "team_id": "tm",
                                 "criticality": 1 + i, "windows": [0, 1, 2]} for i in range(3)],
                "feed_token": "feeda", "scanner_token": "scana", "ops_token": "opsa"})
            now = 0
            adv_ids = []
            for v in range(1, 7):
                st.apply({"op": "release", "ecosystem": "plain", "package": "tidal",
                          "version": "1.%d.0" % v, "day": 0, "requires": []})
            for _ in range(60):
                kind = rnd.random()
                if kind < 0.4 or not adv_ids and kind < 0.5:
                    now += rnd.randrange(0, 3)
                    lo, hi = sorted(rnd.sample(range(1, 7), 2))
                    adv_ids.append("ADV-%d" % len(adv_ids))
                    st.apply({"op": "advisory", "advisory_id": adv_ids[-1], "ecosystem": "plain",
                              "package": "tidal", "ranges": [{"introduced": "1.%d.0" % lo,
                              "fixed": "1.%d.0" % hi}], "severity": rnd.randrange(0, 101),
                              "likelihood": 5, "day": now})
                elif kind < 0.5 and adv_ids:
                    now += rnd.randrange(0, 3)
                    lo, hi = sorted(rnd.sample(range(1, 7), 2))
                    st.apply({"op": "amend", "advisory_id": rnd.choice(adv_ids), "day": now,
                              "ranges": [{"introduced": "1.%d.0" % lo, "fixed": "1.%d.0" % hi}]})
                else:
                    day = now if rnd.random() < 0.5 else max(0, now - rnd.randrange(1, 7))
                    st.apply({"op": "scan", "deployment_id": "dep%d" % rnd.randrange(3), "day": day,
                              "packages": [["plain", "tidal", "1.%d.0" % rnd.randrange(1, 7)]]})
            return st, now
        finally:
            history_mod.KEEP_LIMIT = old

    def test_kept_lives_equal_derived_ones(self):
        reads = held = 0
        for seed in range(40):
            kept, top = self.build(seed, 1000000)
            derived, _ = self.build(seed, 0)
            held += sum(1 for v in kept.before.values() if v)
            self.assertFalse(any(derived.before.values()))
            ids = kept.dep_sorted
            for as_of in range(0, top + 1):
                for known in range(max(as_of, 0), top + 1):
                    self.assertEqual(kept.summary(as_of, known), derived.summary(as_of, known))
                    self.assertEqual(kept.list_exposures(ids, None, 1000, None, as_of, known),
                                     derived.list_exposures(ids, None, 1000, None, as_of, known))
                    reads += 1
        self.assertGreater(reads, 500)
        self.assertGreater(held, 20)


class DefaultPlanner(unittest.TestCase):
    def test_net_is_the_default_and_the_reference_the_fallback(self):
        from app import config
        from app.planner import get_strategy
        self.assertEqual(config.DEFAULT_STRATEGY, "net")
        self.assertIs(get_strategy(config.DEFAULT_STRATEGY), NET)
        self.assertIs(get_strategy("reference"), REFERENCE)
        self.assertIs(get_strategy("unknown"), REFERENCE)


class Random(unittest.TestCase):
    def test_plans_with_acceptances_follow_rules_1_to_4(self):
        """Random worlds where some exposures are accepted on the plan's day: the plans keep
        rules 1 to 4 counting only the exposures that are not accepted."""
        rnd = random.Random(5)
        checker = Rules("check")
        plans = 0
        for trial in range(200):
            st, _ = build3(rnd)
            day = rnd.randrange(0, 21)
            slots = rnd.randrange(0, 5)
            for (dep_id, adv_id) in sorted(st.exposures):
                if rnd.random() < 0.4:
                    st.apply({"op": "accept", "deployment_id": dep_id, "advisory_id": adv_id,
                              "from": 0, "until": rnd.choice((day - 1, day, day + 3)), "day": 0})
            for strategy in (REFERENCE, NET):
                plan = strategy.plan(st, day, slots)
                self.assertEqual(plan, strategy.plan(st, day, slots))
                plans += bool(plan)
                accepted = {(d, a) for (d, a), e in st.exposures.items()
                            if st.accepted_until(d, a, day) is not None}
                held = {k: st.exposures.pop(k) for k in accepted}
                try:
                    # the rules see the exposures that are not accepted
                    checker.check(st, day, slots, plan)
                finally:
                    st.exposures.update(held)
        self.assertGreater(plans, 20)


if __name__ == "__main__":
    unittest.main()

"""Stage-2 behaviour over HTTP, written from the stage-2 specification."""
import unittest

from tests.test_service import Base, Service, RESET


class Stage2(Base):
    def rel(self, pkg, ver, eco=None, day=0):
        b = {"package": pkg, "version": ver, "day": day}
        if eco:
            b["ecosystem"] = eco
        return self.post("/releases", b, "feedtok")

    def adv(self, aid, pkg, ranges, sev, day, eco=None):
        b = {"advisory_id": aid, "package": pkg, "ranges": ranges, "severity": sev,
             "likelihood": 1, "day": day}
        if eco:
            b["ecosystem"] = eco
        return self.post("/advisories", b, "feedtok")

    def scan2(self, dep, pkgs, day):
        return self.post("/deployments/%s/scans" % dep, {"day": day, "packages": [
            dict(zip(("ecosystem", "package", "version"), p)) for p in pkgs]}, "scantok")

    def test_ecosystem_fields_and_packages_are_keyed(self):
        s, b = self.rel("libz", "1.0.0")
        self.assertEqual((s, b["release"]["ecosystem"]), (201, "plain"))
        s, b = self.rel("libz", "2.0", "heron")
        self.assertEqual((s, b), (201, {"release": {"ecosystem": "heron", "package": "libz",
                                                    "version": "2.0", "day": 0,
                                                    "requires": []}}))
        self.assertEqual(self.rel("libz", "2.0.0", "heron")[1]["error"]["code"], "already_released")
        self.assertEqual(self.rel("libz", "2.0.0", "crane")[0], 201)
        for bad in (None, "", "ruby", 3):
            self.assertEqual(self.post("/releases", {"package": "x", "version": "1.0.0", "day": 0,
                                                     "ecosystem": bad}, "feedtok")[0], 422, bad)
        self.assertEqual(self.rel("x", "1.0", "plain")[0], 422)
        self.assertEqual(self.rel("x", "1.0.0-rc", "heron")[0], 422)
        self.assertEqual(self.rel("x", "1" * 65, "crane")[0], 422)
        s, b = self.scan2("d1", [("heron", "libz", "2.0.0"), ("crane", "libz", "2.0.0"),
                                 ("plain", "libz", "1.0.0")], 1)
        self.assertEqual(s, 200, b)
        self.assertEqual(b["deployment"]["packages"], [
            {"ecosystem": "crane", "package": "libz", "version": "2.0.0"},
            {"ecosystem": "heron", "package": "libz", "version": "2.0.0"},
            {"ecosystem": "plain", "package": "libz", "version": "1.0.0"}])
        # same package twice, written differently, is still twice
        self.assertEqual(self.scan2("d1", [("heron", "libz", "2.0"), ("heron", "libz", "2.0.0")], 1)[0], 422)
        self.assertEqual(self.scan2("d1", [("wren", "libz", "1.0.0")], 1)[1]["error"]["code"],
                         "unknown_release")

    def test_exposures_keep_scan_spelling_and_filter(self):
        self.rel("libz", "1.9", "heron")
        self.rel("libz", "2.0", "heron")
        self.rel("libz", "1.0.0")
        self.rel("libz", "2.0.0")
        self.adv("A1", "libz", [{"introduced": "1.0", "fixed": "2.0"}], 50, 0, "heron")
        self.adv("A2", "libz", [{"introduced": "1.0.0", "fixed": "2.0.0"}], 50, 0)
        self.scan2("d1", [("heron", "libz", "1.9"), ("plain", "libz", "1.0.0")], 1)
        e = self.get("/exposures", "opstok")[1]["exposures"]
        self.assertEqual([(x["advisory_id"], x["ecosystem"], x["package"], x["version"]) for x in e],
                         [("A1", "heron", "libz", "1.9"), ("A2", "plain", "libz", "1.0.0")])
        self.scan2("d1", [("heron", "libz", "1.9.0"), ("plain", "libz", "1.0.0")], 2)
        e = self.get("/exposures?ecosystem=heron", "opstok")[1]["exposures"]
        self.assertEqual([(x["advisory_id"], x["version"], x["opened_day"]) for x in e],
                         [("A1", "1.9.0", 1)])
        self.assertEqual(self.get("/exposures?ecosystem=wren", "opstok")[1]["exposures"], [])
        for bad in ("ruby", ""):
            self.assertEqual(self.get("/exposures?ecosystem=" + bad, "opstok")[0], 422)
        s, b = self.get("/exposures?ecosystem=plain&limit=1&after=d1/A0", "opstok")
        self.assertEqual([x["advisory_id"] for x in b["exposures"]], ["A2"])
        self.assertEqual(self.get("/exposures?deployment_id=zz&ecosystem=ruby", "opstok")[0], 404)

    def test_plan_slot_sharing_and_ordering(self):
        for v in ("1.0", "2.0", "2.1"):
            self.rel("libz", v, "heron")
        self.rel("libz", "1.0.0")
        self.rel("libz", "2.0.0")
        self.rel("libz", "1.0.0", "crane")
        self.rel("libz", "2.0.0", "crane")
        self.adv("H", "libz", [{"introduced": None, "fixed": "2.0"}], 80, 0, "heron")
        self.adv("P", "libz", [{"introduced": None, "fixed": "2.0.0"}], 10, 0)
        self.adv("C", "libz", [{"introduced": None, "fixed": "2.0.0"}], 5, 0, "crane")
        for d in ("d1", "d2"):
            self.scan2(d, [("heron", "libz", "1.0"), ("plain", "libz", "1.0.0"),
                           ("crane", "libz", "1.0.0")], 0)
        # day 7 -> window 0: only d1. day 15 -> window 1: only d2.
        s, b = self.post("/plans", {"day": 7, "slots": 2}, "opstok")
        ups = b["plan"]["upgrades"]
        self.assertEqual([(u["ecosystem"], u["package"], u["version"]) for u in ups],
                         [("heron", "libz", "2.0"), ("plain", "libz", "2.0.0")])
        # a second deployment sharing the heron version, with one slot only
        self.post("/deployments/d2/changes", {"day": 8, "windows": [0]}, "opstok")
        s, b = self.post("/plans", {"day": 14, "slots": 1}, "opstok")
        self.assertEqual(s, 201)
        # both d1 and d2 upgrade heron libz to 2.0 in one slot
        self.assertEqual([(u["deployment_id"], u["ecosystem"], u["version"]) for u in b["plan"]["upgrades"]],
                         [("d1", "heron", "2.0"), ("d2", "heron", "2.0")])

    def test_full_plan_still_adds_upgrades_that_share_a_slot(self):
        for v in ("1.0", "1.5", "2.0"):
            self.rel("libz", v, "heron")
        self.adv("X", "libz", [{"introduced": None, "fixed": "2.0"}], 90, 0, "heron")
        self.adv("Y", "libz", [{"introduced": None, "fixed": "1.2"}], 5, 0, "heron")
        self.post("/deployments/d2/changes", {"day": 0, "windows": [0]}, "opstok")
        self.scan2("d1", [("heron", "libz", "1.0")], 0)
        self.scan2("d2", [("heron", "libz", "1.0")], 0)
        # d1 has X and Y open, d2 too; give d2 only Y by moving it to 1.5 first
        self.scan2("d2", [("heron", "libz", "1.5")], 0)
        s, b = self.post("/plans", {"day": 7, "slots": 1}, "opstok")
        self.assertEqual([(u["deployment_id"], u["version"]) for u in b["plan"]["upgrades"]],
                         [("d1", "2.0"), ("d2", "2.0")])

    def test_yank_and_freeze(self):
        for v in ("1.0.0", "2.0.0", "3.0.0"):
            self.rel("p", v)
        self.adv("X", "p", [{"introduced": None, "fixed": "2.0.0"}], 50, 0)
        self.scan2("d1", [("plain", "p", "1.0.0")], 0)
        s, b = self.post("/yanks", {"package": "p", "version": "2.0.0", "day": 1}, "feedtok")
        self.assertEqual((s, b), (200, {"yank": {"ecosystem": "plain", "package": "p",
                                                  "version": "2.0.0", "day": 1}}))
        self.assertEqual(self.post("/yanks", {"package": "p", "version": "2.0.0", "day": 1}, "feedtok")[1]["error"]["code"],
                         "already_yanked")
        self.assertEqual(self.post("/yanks", {"package": "p", "version": "9.0.0", "day": 1}, "feedtok")[1]["error"]["code"],
                         "unknown_release")
        self.assertEqual(self.post("/yanks", {"package": "p", "version": "2.0.0", "day": 1}, "opstok")[0], 403)
        self.assertEqual(self.rel("p", "2.0.0", day=2)[1]["error"]["code"], "already_released")
        # a frozen deployment: freeze day 7 for team t1's d1, plan skips it
        s, b = self.post("/freezes", {"deployment_id": "d1", "from": 7, "until": 7, "day": 2}, "tokaaa")
        self.assertEqual((s, b), (201, {"freeze": {"deployment_id": "d1", "from": 7, "until": 7, "day": 2}}))
        s, b = self.post("/plans", {"day": 7, "slots": 5}, "opstok")
        self.assertEqual(b["plan"]["upgrades"], [])
        s, b = self.post("/plans", {"day": 14, "slots": 5}, "opstok")
        self.assertEqual([u["version"] for u in b["plan"]["upgrades"]], ["3.0.0"])
        # foreign team, bad fields
        self.assertEqual(self.post("/freezes", {"deployment_id": "d1", "from": 20, "until": 21, "day": 15}, "tokbbb")[0], 404)
        self.assertEqual(self.post("/freezes", {"deployment_id": "d1", "from": 14, "until": 21, "day": 15}, "opstok")[0], 422)
        self.assertEqual(self.post("/freezes", {"deployment_id": "d1", "from": 20, "until": 19, "day": 15}, "opstok")[0], 422)
        self.assertEqual(self.post("/freezes", {"deployment_id": "d1", "from": 20, "until": 21, "day": 15}, "feedtok")[0], 403)
        self.assertEqual(self.post("/freezes", {"deployment_id": "zz", "from": 20, "until": 21, "day": 15}, "opstok")[0], 404)

    def test_dashboard_page(self):
        import http.client
        h = http.client.HTTPConnection("127.0.0.1", self.svc.port)
        h.request("GET", "/dashboard")
        r = h.getresponse()
        body = r.read().decode()
        self.assertTrue(r.getheader("Content-Type").startswith("text/html"))
        for tid in ("dashboard-token", "dashboard-open", "dashboard-refresh", "dashboard-error",
                    "summary-day", "summary-open-exposures", "summary-overdue",
                    "summary-exploited-open", "summary-risk", "exposures-ecosystem", '"exposures"'):
            self.assertIn(tid, body)
        self.assertNotIn("http://", body)
        self.assertNotIn("https://", body)


class Ids(Base):
    def test_ids_in_bodies_are_checked_before_state(self):
        for bad in ("d1 x", "", "x" * 65, "d/1", "\u00e9"):
            s, b = self.post("/freezes", {"deployment_id": bad, "from": 12, "until": 15, "day": 10}, "opstok")
            self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"), bad)
            s, b = self.post("/tokens", {"token": "newtoken", "team_id": bad, "day": 1}, "opstok")
            self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"), bad)
        s, b = self.post("/freezes", {"deployment_id": "nope", "from": 12, "until": 15, "day": 10}, "opstok")
        self.assertEqual((s, b["error"]["code"]), (404, "not_found"))


class ExportText(Base):
    def test_fast_export_text_equals_plain_serialisation(self):
        import json
        from app import transfer
        self.release("p", "1.0.0")
        self.release("p", "1.2.0")
        self.advisory("A1", "p", [{"introduced": "1.0.0", "fixed": "1.2.0"}], 50, 1)
        self.scan("d1", [("p", "1.0.0")], 2)
        self.post("/plans", {"day": 3, "slots": 2}, "opstok")
        self.post("/freezes", {"deployment_id": "d1", "from": 5, "until": 9, "day": 3}, "opstok")
        st = self.svc.app.state
        for _ in range(2):
            text = transfer._payload_text(st)
            doc = json.loads(transfer.export_text(st))
            self.assertEqual(json.dumps(doc["payload"], separators=(",", ":")), text)
            self.assertEqual(doc["digest"], transfer._digest_of(text))
            self.post("/plans", {"day": 4, "slots": 1}, "opstok")

    def test_import_survives_restart_and_exports_the_same_text(self):
        self.release("p", "1.0.0")
        self.release("p", "1.2.0")
        self.advisory("A1", "p", [{"introduced": "1.0.0", "fixed": "1.2.0"}], 50, 1)
        self.scan("d1", [("p", "1.0.0")], 2)
        self.post("/plans", {"day": 3, "slots": 2}, "opstok")
        s, doc = self.svc.call("GET", "/_test/export")
        self.assertEqual(self.svc.call("POST", "/_test/reset", RESET)[0], 204)
        self.assertEqual(self.svc.call("POST", "/_test/import", doc)[0], 204)
        s, again = self.svc.call("GET", "/_test/export")
        self.assertEqual(again, doc)
        self.svc.stop()
        self.svc = Service(self.tmp.name)
        s, after = self.svc.call("GET", "/_test/export")
        self.assertEqual(after, doc)


class Restart(Base):
    def test_yank_freeze_survive_restart_and_export(self):
        self.post("/releases", {"package": "p", "version": "1.0.0", "day": 0}, "feedtok")
        self.post("/yanks", {"package": "p", "version": "1.0.0", "day": 1}, "feedtok", key="yk")
        self.post("/freezes", {"deployment_id": "d1", "from": 3, "until": 9, "day": 1}, "opstok")
        self.svc.stop()
        self.svc = Service(self.tmp.name)
        self.assertEqual(self.svc.call("POST", "/yanks", {"package": "p", "version": "1.0.0", "day": 1},
                                       "feedtok", "yk")[0], 200)
        s, doc = self.svc.call("GET", "/_test/export")
        self.svc.call("POST", "/_test/reset", RESET)
        self.assertEqual(self.svc.call("POST", "/_test/import", doc)[0], 204)
        self.assertTrue(self.svc.app.state.is_frozen("d1", 5))
        self.assertEqual(self.post("/yanks", {"package": "p", "version": "1.0.0", "day": 2}, "feedtok")[1]["error"]["code"],
                         "already_yanked")


if __name__ == "__main__":
    unittest.main()

"""Stage 3 behaviour: requirements, via, rules 3 and 4 with requirements, reading the past.

Written from the stage-3 specification text."""
import itertools
import json
import random
import unittest

from app.eco import parse
from app.planner import NET, REFERENCE, SETRANK
from app.state import State
from tests.test_service import Base, Service, RESET


def req(package, lo=None, hi=None):
    return {"package": package, "range": {"introduced": lo, "fixed": hi}}


class Http(Base):
    def rel(self, pkg, ver, *requires, day=0, eco="wren"):
        b = {"ecosystem": eco, "package": pkg, "version": ver, "day": day}
        if requires is not None and len(requires):
            b["requires"] = list(requires)
        return self.post("/releases", b, "feedtok")

    def scan3(self, dep, day, **pkgs):
        return self.post("/deployments/%s/scans" % dep, {"day": day, "packages": [
            {"ecosystem": "wren", "package": p, "version": v} for p, v in sorted(pkgs.items())]},
            "scantok")

    def adv3(self, aid, pkg, fixed, day, sev=80):
        return self.post("/advisories", {"advisory_id": aid, "ecosystem": "wren", "package": pkg,
                                         "ranges": [{"introduced": None, "fixed": fixed}],
                                         "severity": sev, "likelihood": 10, "day": day}, "feedtok")

    def exps(self, **q):
        qs = "&".join("%s=%s" % kv for kv in q.items())
        return self.get("/exposures" + ("?" + qs if qs else ""), "opstok")


class Requires(Http):
    def test_requires_are_echoed_and_default_to_empty(self):
        s, b = self.rel("harbor", "3.2.0", req("tidal", "3.2.0", "4.1.0"))
        self.assertEqual((s, b["release"]["requires"]), (201, [req("tidal", "3.2.0", "4.1.0")]))
        s, b = self.rel("tidal", "3.2.0")
        self.assertEqual((s, b["release"]["requires"]), (201, []))
        s, b = self.post("/releases", {"ecosystem": "wren", "package": "x", "version": "3.2.0",
                                       "day": 0, "requires": []}, "feedtok")
        self.assertEqual((s, b["release"]["requires"]), (201, []))

    def test_requires_validation(self):
        bad = [
            None, "x", {}, [1], [{"package": "a"}], [{"range": {"introduced": None, "fixed": None}}],
            [req("harbor")],                                    # its own package
            [req("a"), req("a", "3.2.0")],                   # twice
            [req("a%d" % i) for i in range(11)],             # too many
            [req("a", "4.1.0", "3.2.0")],                    # empty range
            [req("a", "x1", None)],                          # not a version
            [req("bad name")],
            [{"package": "a", "range": {"introduced": None}}],
            [{"package": "a", "range": {"introduced": None, "fixed": None}, "more": 1}],
        ]
        for i, requires in enumerate(bad):
            s, b = self.post("/releases", {"ecosystem": "wren", "package": "harbor", "version": "3.2.0",
                                           "day": 0, "requires": requires}, "feedtok")
            self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"), (i, requires))
        ten = [req("a%d" % i) for i in range(10)]
        self.assertEqual(self.rel("harbor", "3.2.0", *ten)[0], 201)

    def test_exposure_lists_the_packages_that_pull_it_in(self):
        for v in ("3.2.0", "3.4.0"):
            self.rel("tidal", v)
        self.rel("harbor", "3.2.0", req("tidal", "3.2.0", "4.1.0"))
        self.rel("dock", "3.2.0", req("tidal", "3.2.0", None))
        self.adv3("ADV-1", "tidal", "3.4.0", 0)
        self.assertEqual(self.scan3("d1", 0, harbor="3.2.0", dock="3.2.0", tidal="3.2.0")[0], 200)
        rows = self.exps()[1]["exposures"]
        self.assertEqual([(e["package"], e["via"]) for e in rows], [("tidal", ["dock", "harbor"])])

    def test_via_chain_cycle_and_standalone(self):
        for p in ("a", "b", "c", "x", "y", "z"):
            self.rel(p, "3.2.0", *{"a": [req("b")], "b": [req("c")], "x": [req("y")],
                                   "y": [req("x")], "c": [], "z": []}[p])
        for p in ("a", "b", "c", "x", "y", "z"):
            self.adv3("ADV-" + p, p, "4.1.0", 0)
        self.scan3("d1", 0, a="3.2.0", b="3.2.0", c="3.2.0", x="3.2.0", y="3.2.0", z="3.2.0")
        got = {e["package"]: e["via"] for e in self.exps()[1]["exposures"]}
        self.assertEqual(got, {"a": ["a"], "b": ["a"], "c": ["a"], "x": [], "y": [], "z": ["z"]})

    def test_requirements_on_packages_not_run_do_not_count(self):
        self.rel("tidal", "3.2.0")
        self.rel("harbor", "3.2.0", req("tidal"), req("other"))
        self.adv3("ADV-1", "tidal", "4.1.0", 0)
        self.scan3("d1", 0, harbor="3.2.0", tidal="3.2.0")
        self.assertEqual(self.exps()[1]["exposures"][0]["via"], ["harbor"])

    def test_plan_with_requirements(self):
        """The spec's example: a deployment runs tidal, harbor and dock at 3.2.0."""
        self.rel("tidal", "3.2.0")
        self.rel("tidal", "3.4.0")
        self.rel("tidal", "4.1.0")
        self.rel("harbor", "3.2.0", req("tidal", None, "3.4.0"))
        self.rel("dock", "3.2.0", req("tidal", None, "3.4.0"))
        self.rel("harbor", "4.1.0", req("tidal", "3.4.0", None))
        self.rel("dock", "4.1.0", req("tidal", "3.4.0", "4.1.0"))
        self.adv3("ADV-1", "tidal", "3.4.0", 0)
        self.scan3("d1", 0, harbor="3.2.0", dock="3.2.0", tidal="3.2.0")
        s, b = self.post("/plans", {"day": 0, "slots": 3}, "opstok")
        ups = sorted((u["package"], u["version"]) for u in b["plan"]["upgrades"])
        self.assertEqual((s, ups), (201, [("dock", "4.1.0"), ("harbor", "4.1.0"), ("tidal", "3.4.0")]))
        s, b = self.post("/plans", {"day": 1, "slots": 2}, "opstok")
        self.assertEqual((s, b["plan"]["upgrades"]), (201, []))

    def test_unreleased_required_package_is_fine(self):
        self.assertEqual(self.rel("harbor", "3.2.0", req("neverseen"))[0], 201)
        self.rel("tidal", "3.2.0")
        self.adv3("ADV-1", "tidal", "4.1.0", 0)
        self.scan3("d1", 0, harbor="3.2.0", tidal="3.2.0")
        self.assertEqual(self.exps()[1]["exposures"][0]["via"], ["tidal"])


class Past(Http):
    def test_exposures_summary_and_deployment_as_of(self):
        for v in ("3.2.0", "3.4.0"):
            self.rel("tidal", v)
        self.adv3("ADV-1", "tidal", "3.4.0", 0)
        self.scan3("d1", 0, tidal="3.2.0")
        self.scan3("d1", 2, tidal="3.4.0")
        past = self.exps(as_of=1)[1]["exposures"]
        self.assertEqual([(e["deployment_id"], e["version"]) for e in past], [("d1", "3.2.0")])
        self.assertEqual(self.exps()[1]["exposures"], [])
        self.assertEqual(self.exps(as_of=2)[1]["exposures"], [])
        s, b = self.get("/summary?as_of=1", "opstok")
        crit = self.get("/deployments/d1", "tokaaa")[1]["deployment"]["criticality"]
        self.assertEqual((s, b["day"], b["open_exposures"], b["risk"]), (200, 1, 1, crit * 80))
        self.assertEqual(self.get("/summary?as_of=3", "opstok")[0], 422)
        self.post("/deployments/d1/changes", {"criticality": 4, "day": 2}, "opstok")
        s, b = self.get("/deployments/d1?as_of=1", "tokaaa")
        self.assertEqual((s, b["deployment"]["criticality"], b["deployment"]["last_scan_day"]),
                         (200, crit, 0))
        s, b = self.get("/deployments/d1?as_of=2", "tokaaa")
        self.assertEqual((b["deployment"]["criticality"], b["deployment"]["last_scan_day"],
                          b["deployment"]["packages"][0]["version"]), (4, 2, "3.4.0"))
        s, b = self.get("/deployments/d1?as_of=0", "tokaaa")
        self.assertEqual(b["deployment"]["packages"][0]["version"], "3.2.0")

    def test_as_of_validation_and_before_any_scan(self):
        self.rel("tidal", "3.2.0", day=3)
        for bad in ("-1", "x", "", "1.5", "99", "0x1"):
            self.assertEqual(self.get("/exposures?as_of=" + bad, "opstok")[0], 422, bad)
            self.assertEqual(self.get("/summary?as_of=" + bad, "opstok")[0], 422, bad)
            self.assertEqual(self.get("/deployments/d1?as_of=" + bad, "tokaaa")[0], 422, bad)
        # limit and after are checked first
        s, b = self.get("/exposures?limit=0&as_of=zz", "opstok")
        self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"))
        self.assertEqual(self.get("/deployments/d1?as_of=2", "tokaaa")[1]["deployment"]["last_scan_day"], None)
        self.assertEqual(self.get("/summary?as_of=0", "opstok")[1]["open_exposures"], 0)

    def test_exploited_overdue_and_via_as_they_were(self):
        for v in ("3.2.0", "3.4.0"):
            self.rel("tidal", v)
        self.rel("harbor", "3.2.0", req("tidal"))
        self.adv3("ADV-1", "tidal", "3.4.0", 0, sev=95)       # fix_by 7
        self.scan3("d1", 0, tidal="3.2.0")
        self.post("/advisories/ADV-1/exploited", {"day": 3}, "feedtok")
        self.scan3("d1", 5, tidal="3.2.0", harbor="3.2.0")
        self.scan3("d1", 9, tidal="3.2.0", harbor="3.2.0")
        crit = self.get("/deployments/d1", "tokaaa")[1]["deployment"]["criticality"]
        at = {d: self.exps(as_of=d)[1]["exposures"][0] for d in (0, 2, 3, 5, 7, 8, 9)}
        self.assertEqual([at[d]["exploited"] for d in (0, 2, 3, 5)], [False, False, True, True])
        self.assertEqual([at[d]["overdue"] for d in (5, 7, 8, 9)], [False, False, True, True])
        self.assertEqual([at[d]["via"] for d in (0, 2, 3)], [["tidal"]] * 3)
        self.assertEqual([at[d]["via"] for d in (5, 9)], [["harbor"]] * 2)
        s, b = self.get("/summary?as_of=3", "opstok")
        self.assertEqual((b["exploited_open"], b["risk"]), (1, crit * 95 * 10))
        s, b = self.get("/summary?as_of=8", "opstok")
        self.assertEqual((b["overdue"], b["risk"]), (1, crit * 95 * 10 * 5))

    def test_past_survives_restart_and_export_import(self):
        for v in ("3.2.0", "3.4.0"):
            self.rel("tidal", v)
        self.adv3("ADV-1", "tidal", "3.4.0", 0)
        self.scan3("d1", 0, tidal="3.2.0")
        self.scan3("d1", 2, tidal="3.4.0")
        self.scan3("d1", 4, tidal="3.2.0")
        before = [self.exps(as_of=d)[1] for d in range(5)]
        dep_before = [self.get("/deployments/d1?as_of=%d" % d, "tokaaa")[1] for d in range(5)]
        self.svc.stop()
        self.svc = Service(self.tmp.name)
        self.assertEqual([self.exps(as_of=d)[1] for d in range(5)], before)
        s, doc = self.svc.call("GET", "/_test/export")
        self.svc.call("POST", "/_test/reset", RESET)
        self.assertEqual(self.svc.call("POST", "/_test/import", doc)[0], 204)
        self.assertEqual([self.exps(as_of=d)[1] for d in range(5)], before)
        self.assertEqual([self.get("/deployments/d1?as_of=%d" % d, "tokaaa")[1] for d in range(5)],
                         dep_before)
        self.assertEqual(self.svc.call("GET", "/_test/export")[1], doc)

    def test_import_from_the_exact_text_or_a_reformatted_one(self):
        from app import transfer
        self.rel("tidal", "3.2.0")
        self.rel("tidal", "3.4.0")
        self.adv3("ADV-1", "tidal", "3.4.0", 0)
        self.scan3("d1", 0, tidal="3.2.0")
        self.scan3("d1", 3, tidal="3.4.0")
        text = transfer.export_text(self.svc.app.state)
        doc = json.loads(text)
        self.assertIsNotNone(transfer._payload_in(doc, text.encode()))
        for raw in (text.encode(), json.dumps(doc).encode(), None):
            st = transfer.import_doc(json.loads(text), raw)
            self.assertEqual(transfer.export_text(st), text)
            st._export = None
            self.assertEqual(transfer.export_text(st), text)
        bad = text.replace('"3.4.0"', '"3.5.0"', 1)
        for raw in (bad.encode(), None):
            with self.assertRaises(Exception):
                transfer.import_doc(json.loads(bad), raw)

    def test_import_refuses_ids_and_days_the_fragments_cannot_hold(self):
        from app import transfer
        self.rel("tidal", "3.2.0")
        self.rel("tidal", "3.4.0")
        self.adv3("ADV-1", "tidal", "3.4.0", 0)
        self.scan3("d1", 0, tidal="3.2.0")
        self.scan3("d1", 3, tidal="3.4.0")      # closes it: a past row too
        text = transfer.export_text(self.svc.app.state)

        def crafted(change):
            doc = json.loads(text)
            change(doc["payload"])
            doc["digest"] = transfer._digest_of(transfer._text(doc["payload"]))
            return doc

        def rename(new):
            def go(p):
                p["advisories"][0]["advisory_id"] = new
                for rows in p["exposures"].values():
                    for r in rows:
                        r[0] = new
                for rows in p["past"].values():
                    for r in rows:
                        r[0] = new
            return go

        for bad in ('A"x', "A\\x", "A\nx", "A\u00e9", "", "A x", "a" * 65):
            with self.assertRaises(Exception, msg=repr(bad)):
                transfer.import_doc(crafted(rename(bad)), None)

        def float_day(p):
            for rows in p["past"].values():
                for r in rows:
                    r[2] = 3.5
        with self.assertRaises(Exception):
            transfer.import_doc(crafted(float_day), None)
        # the same document with a good id imports and exports valid JSON
        st = transfer.import_doc(crafted(rename("ADV-9")), None)
        st._export = None
        self.assertEqual(json.loads(transfer.export_text(st))["payload"]["advisories"][0]["advisory_id"], "ADV-9")

    def test_pagination_and_filters_as_of(self):
        for p in ("a", "b", "c"):
            self.rel(p, "3.2.0")
            self.adv3("ADV-" + p, p, "4.1.0", 0)
        self.rel("h", "1.0", eco="heron")
        self.post("/advisories", {"advisory_id": "ADV-h", "ecosystem": "heron", "package": "h",
                                  "ranges": [{"introduced": None, "fixed": "2.0"}],
                                  "severity": 10, "likelihood": 1, "day": 0}, "feedtok")
        self.scan3("d1", 1, a="3.2.0", b="3.2.0", c="3.2.0")
        self.post("/deployments/d1/scans", {"day": 1, "packages": [
            {"package": p, "ecosystem": "wren", "version": "3.2.0"} for p in "abc"] + [
            {"package": "h", "ecosystem": "heron", "version": "1.0"}]}, "scantok")
        s, b = self.exps(as_of=1, limit=2)
        self.assertEqual([e["advisory_id"] for e in b["exposures"]], ["ADV-a", "ADV-b"])
        self.assertTrue(b["has_more"])
        s, b = self.exps(as_of=1, limit=5, after="d1/ADV-b")
        self.assertEqual([e["advisory_id"] for e in b["exposures"]], ["ADV-c", "ADV-h"])
        s, b = self.exps(as_of=1, ecosystem="heron")
        self.assertEqual([e["advisory_id"] for e in b["exposures"]], ["ADV-h"])
        s, b = self.exps(as_of=0)
        self.assertEqual(b["exposures"], [])


class Upgrade(Base):
    def test_stage2_document_floor_and_replays(self):
        self.svc.call("POST", "/releases", None)  # warm path, ignored
        self.post("/releases", {"ecosystem": "wren", "package": "p", "version": "3.2.0", "day": 5},
                  "feedtok")
        s, doc = self.svc.call("GET", "/_test/export")
        # a stage-2 style document: same payload without the stage-3 sections
        p = doc["payload"]
        p2 = {k: v for k, v in p.items() if k not in ("dep_hist", "past", "floor")}
        p2["releases"] = [r[:4] for r in p2["releases"]]
        import hashlib
        text = json.dumps(p2, separators=(",", ":"))
        doc2 = {"format": "exposure-stage2-state-v1",
                "digest": hashlib.sha256(text.encode()).hexdigest(), "payload": p2}
        self.svc.call("POST", "/_test/reset", RESET)
        self.assertEqual(self.svc.call("POST", "/_test/import", doc2)[0], 204)
        self.assertEqual(self.get("/summary?as_of=4", "opstok")[0], 422)
        self.assertEqual(self.get("/summary?as_of=5", "opstok")[0], 200)
        self.assertEqual(self.get("/summary?as_of=6", "opstok")[0], 422)
        s, b = self.post("/releases", {"ecosystem": "wren", "package": "q", "version": "3.2.0",
                                       "day": 7}, "feedtok")
        self.assertEqual((s, b["release"]["requires"]), (201, []))
        self.assertEqual(self.get("/summary?as_of=7", "opstok")[1]["day"], 7)


# ----- rules 3 and 4 against a brute force -----------------------------------

def build3(rnd):
    deps = [("d%d" % i, rnd.randrange(1, 6), rnd.sample(range(7), rnd.randrange(1, 5)))
            for i in range(4)]
    st = State.from_reset({
        "teams": [{"team_id": "t", "token": "x"}],
        "deployments": [{"deployment_id": d, "team_id": "t", "criticality": c, "windows": w}
                        for d, c, w in deps],
        "feed_token": "f", "scanner_token": "s", "ops_token": "o"})
    names = ["p%d" % i for i in range(rnd.randrange(2, 5))]
    eco = rnd.choice(["wren", "plain", "heron"])
    fmt = {"wren": "%d.0.0", "plain": "%d.0.0", "heron": "%d.0"}[eco]
    nvers = {n: rnd.randrange(2, 5) for n in names}
    for n in names:
        for v in range(1, nvers[n] + 1):
            others = [m for m in names if m != n]
            reqs = []
            for m in rnd.sample(others, rnd.randrange(0, min(2, len(others)) + 1)):
                lo = fmt % rnd.randrange(1, nvers[m] + 1) if rnd.random() < 0.6 else None
                hi = fmt % rnd.randrange(2, nvers[m] + 2) if rnd.random() < 0.7 else None
                if lo and hi and parse(eco, lo) >= parse(eco, hi):
                    hi = None
                reqs.append(req(m, lo, hi))
            st.apply({"op": "release", "ecosystem": eco, "package": n, "version": fmt % v,
                      "day": 0, "requires": reqs})
        if rnd.random() < 0.3:
            st.apply({"op": "yank", "ecosystem": eco, "package": n,
                      "version": fmt % rnd.randrange(1, nvers[n] + 1), "day": 0})
    for i in range(rnd.randrange(1, 5)):
        n = rnd.choice(names)
        hi = fmt % rnd.randrange(2, nvers[n] + 2)
        st.apply({"op": "advisory", "advisory_id": "A%d" % i, "ecosystem": eco, "package": n,
                  "ranges": [{"introduced": None, "fixed": hi}], "severity": rnd.randrange(101),
                  "likelihood": 1, "day": 0})
    for d, _, _ in deps:
        mine = rnd.sample(names, rnd.randrange(1, len(names) + 1))
        st.apply({"op": "scan", "deployment_id": d, "day": 0, "packages": [
            [eco, n, fmt % rnd.randrange(1, nvers[n] + 1)] for n in mine]})
        if rnd.random() < 0.2:
            st.apply({"op": "freeze", "deployment_id": d, "from": 0, "until": 20, "day": 0})
    return st, eco


def req_ok(st, dep, new):
    """Rule 3's requirements: with the upgrades `new` ({pkey: key}) carried out
    together every requirement of an upgraded package and on an upgraded package holds."""
    run = {k: v[1] for k, v in dep.pkgs.items()}
    run.update(new)
    for k, v in run.items():
        for name, lo, hi in st.requires_of(k, v):
            d = (k[0], name)
            if k in new or d in new:
                if d not in run or not lo <= run[d] < hi:
                    return False
    return True


def cost(upgs):
    plain = sum(1 for (_d, k) in upgs if k[0] == "plain")
    groups = {(k, v) for (_d, k), v in upgs.items() if k[0] != "plain"}
    return plain + len(groups)


class Rules(unittest.TestCase):
    def check(self, st, day, slots, plan):
        by_dep = {}
        for dep_id, eco, p, text in plan:
            key = parse(eco, text)
            rel = st.release_of((eco, p), key)
            self.assertIsNotNone(rel)
            self.assertNotIn(key, rel.yanked)
            dep = st.deps[dep_id]
            self.assertIn(day % 7, dep.windows)
            self.assertFalse(st.is_frozen(dep_id, day))
            self.assertGreater(key, dep.pkgs[(eco, p)][1])
            self.assertNotIn((eco, p), by_dep.setdefault(dep_id, {}))
            by_dep[dep_id][(eco, p)] = key
        upgs = {(d, k): v for d, m in by_dep.items() for k, v in m.items()}
        self.assertLessEqual(cost(upgs), slots)
        for dep_id, m in by_dep.items():
            self.assertTrue(req_ok(st, st.deps[dep_id], m), (dep_id, m))
        if cost(upgs) < slots:
            for dep_id in st.dep_sorted:
                dep = st.deps[dep_id]
                if day % 7 not in dep.windows or st.is_frozen(dep_id, day):
                    continue
                have = by_dep.get(dep_id, {})
                free = [k for k in dep.pkgs if k not in have]
                options = []
                for k in free:
                    rel = st.releases.get(k, None)
                    vs = [v for v in (rel.vers if rel else []) if v > dep.pkgs[k][1]
                          and v not in rel.yanked]
                    options.append([None] + vs)
                for combo in itertools.product(*options):
                    extra = {k: v for k, v in zip(free, combo) if v is not None}
                    if not extra:
                        continue
                    new = dict(have)
                    new.update(extra)
                    if not req_ok(st, dep, new):
                        continue
                    if cost({**upgs, **{(dep_id, k): v for k, v in extra.items()}}) > slots:
                        continue
                    # would it close an open exposure?
                    for e in st.exposures.values():
                        if e.dep.id != dep_id or e.adv.pkey in have:
                            continue
                        v = extra.get(e.adv.pkey)
                        if v is not None and not e.adv.covers(v):
                            self.fail("rule 4: %s %s could be added: %s plan %s" % (
                                dep_id, extra, e.adv.id, plan))

    def test_random_worlds(self):
        rnd = random.Random(31)
        nonempty = 0
        for trial in range(250):
            st, _ = build3(rnd)
            day = rnd.randrange(0, 21)
            slots = rnd.randrange(0, 5)
            plan = REFERENCE.plan(st, day, slots)
            self.assertEqual(plan, REFERENCE.plan(st, day, slots))
            nonempty += bool(plan)
            self.check(st, day, slots, plan)
        self.assertGreater(nonempty, 40)

    def test_random_worlds_net(self):
        """The net strategy's plans satisfy rules 1 to 4 and are repeatable."""
        rnd = random.Random(77)
        nonempty = 0
        for trial in range(250):
            st, _ = build3(rnd)
            day = rnd.randrange(0, 21)
            slots = rnd.randrange(0, 5)
            plan = NET.plan(st, day, slots)
            self.assertEqual(plan, NET.plan(st, day, slots))
            nonempty += bool(plan)
            self.check(st, day, slots, plan)
        self.assertGreater(nonempty, 20)

    def test_random_worlds_setrank(self):
        """The setrank strategy's plans satisfy rules 1 to 4 and are repeatable."""
        rnd = random.Random(91)
        nonempty = 0
        for trial in range(250):
            st, _ = build3(rnd)
            day = rnd.randrange(0, 21)
            slots = rnd.randrange(0, 5)
            plan = SETRANK.plan(st, day, slots)
            self.assertEqual(plan, SETRANK.plan(st, day, slots))
            nonempty += bool(plan)
            self.check(st, day, slots, plan)
        self.assertGreater(nonempty, 20)

    def test_setrank_takes_the_set_with_the_better_net_gain(self):
        """The client's fix needs the library at 2 or 3; 2 carries a hole of its own.
        The reference takes the oldest (2.0.0), setrank the set that opens nothing."""
        st = State.from_reset({
            "teams": [{"team_id": "t", "token": "x"}],
            "deployments": [{"deployment_id": "d1", "team_id": "t", "criticality": 3,
                             "windows": list(range(7))}],
            "feed_token": "f", "scanner_token": "s", "ops_token": "o"})
        rel = lambda p, v, rq=(): st.apply({"op": "release", "ecosystem": "wren", "package": p,
                                            "version": v, "day": 0, "requires": list(rq)})
        for v in ("1.0.0", "2.0.0", "3.0.0"):
            rel("shoal", v)
        rel("skiff", "1.0.0")
        rel("skiff", "2.0.0", [req("shoal", "2.0.0", "4.0.0")])
        st.apply({"op": "advisory", "advisory_id": "ADV-skiff", "ecosystem": "wren", "package": "skiff",
                  "ranges": [{"introduced": None, "fixed": "2.0.0"}], "severity": 60,
                  "likelihood": 1, "day": 0})
        st.apply({"op": "advisory", "advisory_id": "ADV-shoal", "ecosystem": "wren", "package": "shoal",
                  "ranges": [{"introduced": "2.0.0", "fixed": "3.0.0"}], "severity": 40,
                  "likelihood": 1, "day": 0})
        st.apply({"op": "scan", "deployment_id": "d1", "day": 0,
                  "packages": [["wren", "shoal", "1.0.0"], ["wren", "skiff", "1.0.0"]]})
        ref = REFERENCE.plan(st, 1, 2)
        net = NET.plan(st, 1, 2)
        ranked = SETRANK.plan(st, 1, 2)
        self.assertEqual(sorted(ref), [("d1", "wren", "shoal", "2.0.0"), ("d1", "wren", "skiff", "2.0.0")])
        self.assertEqual(net, ref)
        self.assertEqual(sorted(ranked), [("d1", "wren", "shoal", "3.0.0"), ("d1", "wren", "skiff", "2.0.0")])
        self.check(st, 1, 2, ranked)
        self.assertEqual(ranked, SETRANK.plan(st, 1, 2))


if __name__ == "__main__":
    unittest.main()

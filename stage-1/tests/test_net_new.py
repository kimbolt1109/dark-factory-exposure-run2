"""Checks of the net_new planner strategy, written from the specification."""
import random
import unittest

from app.planner import get_strategy, REFERENCE, net_new
from app.state import State
from app.versions import parse_version

NET = net_new.NetNewStrategy()


def world(deps, releases, advisories, scans, day=0):
    """deps: [(id, crit, windows)]; releases [(pkg, ver)]; advisories
    [(id, pkg, [(intro, fixed)], severity)]; scans [(dep, [(pkg, ver)])]."""
    st = State.from_reset({
        "teams": [{"team_id": "t", "token": "x"}],
        "deployments": [{"deployment_id": d, "team_id": "t", "criticality": c, "windows": w}
                        for d, c, w in deps],
        "feed_token": "f", "scanner_token": "s", "ops_token": "o"})
    for p, v in releases:
        st.apply({"op": "release", "package": p, "version": v, "day": day})
    for aid, p, rs, sev in advisories:
        st.apply({"op": "advisory", "advisory_id": aid, "package": p, "severity": sev,
                  "likelihood": 1, "day": day,
                  "ranges": [{"introduced": a, "fixed": b} for a, b in rs]})
    for d, pk in scans:
        st.apply({"op": "scan", "deployment_id": d, "day": day,
                  "packages": [list(x) for x in pk]})
    return st


class NetNew(unittest.TestCase):
    def test_registry_and_default(self):
        self.assertEqual(get_strategy("net_new").name, "net_new")
        self.assertIs(get_strategy("reference"), REFERENCE)
        self.assertIs(get_strategy("no-such-strategy"), REFERENCE)
        from app import config
        self.assertEqual(config.DEFAULT_STRATEGY, "reference")

    def test_prefers_net_gain_over_oldest_fix(self):
        st = world([("d", 2, [0])],
                   [("p", "1.0.0"), ("p", "1.5.0"), ("p", "2.0.0"), ("p", "3.0.0")],
                   [("X", "p", [("1.0.0", "2.0.0")], 50), ("Y", "p", [("2.0.0", "3.0.0")], 100)],
                   [("d", [("p", "1.0.0")])])
        self.assertEqual(REFERENCE.plan(st, 7, 5), [("d", "p", "2.0.0")])
        self.assertEqual(NET.plan(st, 7, 5), [("d", "p", "3.0.0")])

    def test_tie_goes_to_newer_release(self):
        st = world([("d", 1, [0])],
                   [("p", "1.0.0"), ("p", "2.0.0"), ("p", "2.1.0"), ("p", "2.2.0")],
                   [("X", "p", [("1.0.0", "2.0.0")], 50)],
                   [("d", [("p", "1.0.0")])])
        self.assertEqual(NET.plan(st, 7, 5), [("d", "p", "2.2.0")])

    def test_rank_by_net_gain_then_ids(self):
        st = world([("d1", 1, [0]), ("d2", 3, [0]), ("d3", 3, [0])],
                   [("p", "1.0.0"), ("p", "2.0.0")],
                   [("X", "p", [(None, "2.0.0")], 10)],
                   [("d1", [("p", "1.0.0")]), ("d2", [("p", "1.0.0")]), ("d3", [("p", "1.0.0")])])
        self.assertEqual([u[0] for u in NET.plan(st, 7, 2)], ["d2", "d3"])
        self.assertEqual(NET.plan(st, 7, 0), [])

    def test_rules_3_and_4_on_random_worlds(self):
        rnd = random.Random(5)
        for trial in range(60):
            pk = ["a", "b", "c"]
            rel = [(p, "%d.%d.0" % (rnd.randrange(1, 4), rnd.randrange(0, 4)))
                   for p in pk for _ in range(rnd.randrange(2, 7))]
            rel = sorted(set(rel))
            advs = []
            for i in range(rnd.randrange(1, 7)):
                lo = rnd.choice([None, "1.0.0", "1.2.0", "2.1.0"])
                hi = rnd.choice([None, "2.0.0", "3.0.0", "3.2.0"])
                if lo and hi and parse_version(lo) >= parse_version(hi):
                    lo = None
                advs.append(("A%d" % i, rnd.choice(pk), [(lo, hi)], rnd.randrange(101)))
            deps = [("d%d" % i, rnd.randrange(1, 6), rnd.sample(range(7), rnd.randrange(1, 4)))
                    for i in range(5)]
            scans = []
            for d, _, _ in deps:
                mine = {}
                for p, v in rnd.sample(rel, min(len(rel), rnd.randrange(0, 5))):
                    mine[p] = v
                scans.append((d, list(mine.items())))
            st = world(deps, rel, advs, scans)
            day = rnd.randrange(0, 14)
            slots = rnd.randrange(0, 8)
            plan = NET.plan(st, day, slots)
            ref = REFERENCE.plan(st, day, slots)
            self.assertEqual(plan, NET.plan(st, day, slots))
            pairs = set()
            for dep_id, adv_id in st.exposures:
                dep = st.deps[dep_id]
                if day % 7 not in dep.windows:
                    continue
                e = st.exposures[(dep_id, adv_id)]
                for r in st.releases[e.adv.package].vers:
                    if r > e.vt and not e.adv.covers(r):
                        pairs.add((dep_id, e.adv.package))
            self.assertEqual(len(plan), min(slots, len(pairs)), (trial, plan))
            self.assertEqual(len(ref), min(slots, len(pairs)))
            seen = set()
            for dep_id, p, v in plan:
                dep = st.deps[dep_id]
                self.assertIn(day % 7, dep.windows)
                self.assertIn(p, dep.pkgs)
                self.assertTrue(st.is_released(p, v))
                self.assertGreater(parse_version(v), parse_version(dep.pkgs[p]))
                self.assertNotIn((dep_id, p), seen)
                seen.add((dep_id, p))
                self.assertIn((dep_id, p), pairs)

    def test_falls_back_to_reference_past_the_bound(self):
        st = world([("d", 2, [0])],
                   [("p", "1.0.0"), ("p", "2.0.0"), ("p", "3.0.0")],
                   [("X", "p", [("1.0.0", "2.0.0")], 50), ("Y", "p", [("2.0.0", "3.0.0")], 100)],
                   [("d", [("p", "1.0.0")])])
        self.assertEqual(NET.plan(st, 7, 5), [("d", "p", "3.0.0")])
        old = net_new.BUDGET
        net_new.BUDGET = 1
        try:
            self.assertEqual(NET.plan(st, 7, 5), REFERENCE.plan(st, 7, 5))
        finally:
            net_new.BUDGET = old
        old = net_new.MAX_EXPOSURES
        net_new.MAX_EXPOSURES = 0
        try:
            self.assertEqual(NET.plan(st, 7, 5), REFERENCE.plan(st, 7, 5))
        finally:
            net_new.MAX_EXPOSURES = old


if __name__ == "__main__":
    unittest.main()

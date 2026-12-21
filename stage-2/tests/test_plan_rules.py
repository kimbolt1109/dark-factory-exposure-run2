"""Rules 3 and 4 (counted in slots) of the reference planner on random worlds."""
import random
import unittest

from app.eco import parse
from app.planner import REFERENCE, NET_NEW
from app.planner import net_new as net_new_mod
from app.state import State


def build(rnd):
    deps = [("d%d" % i, rnd.randrange(1, 6), rnd.sample(range(7), rnd.randrange(1, 5)))
            for i in range(6)]
    st = State.from_reset({
        "teams": [{"team_id": "t", "token": "x"}],
        "deployments": [{"deployment_id": d, "team_id": "t", "criticality": c, "windows": w}
                        for d, c, w in deps],
        "feed_token": "f", "scanner_token": "s", "ops_token": "o"})
    fmt = {"plain": "%d.%d.0", "heron": "%d.%d", "wren": "%d.%d.0", "crane": "%d.%d-1"}
    pkgs = [(e, "p%d" % i) for e in fmt for i in range(2)]
    for eco, p in pkgs:
        for _ in range(rnd.randrange(2, 7)):
            text = fmt[eco] % (rnd.randrange(1, 4), rnd.randrange(0, 4))
            if st.release_of((eco, p), parse(eco, text)) is None:
                st.apply({"op": "release", "ecosystem": eco, "package": p, "version": text, "day": 0})
        rel = st.releases[(eco, p)]
        for k in rnd.sample(rel.vers, rnd.randrange(0, 2)):
            st.apply({"op": "yank", "ecosystem": eco, "package": p, "version": rel.text_of(k), "day": 0})
    for i in range(rnd.randrange(2, 9)):
        eco, p = rnd.choice(pkgs)
        lo = fmt[eco] % (rnd.randrange(1, 3), 0) if rnd.random() < 0.5 else None
        hi = fmt[eco] % (rnd.randrange(2, 5), rnd.randrange(0, 4))
        if lo and parse(eco, lo) >= parse(eco, hi):
            lo = None
        st.apply({"op": "advisory", "advisory_id": "A%d" % i, "ecosystem": eco, "package": p,
                  "ranges": [{"introduced": lo, "fixed": hi}], "severity": rnd.randrange(101),
                  "likelihood": 1, "day": 0})
    for d, _, _ in deps:
        mine = {}
        for eco, p in rnd.sample(pkgs, rnd.randrange(0, 5)):
            rel = st.releases[(eco, p)]
            mine[(eco, p)] = rel.strs[rnd.randrange(len(rel.strs))]
        st.apply({"op": "scan", "deployment_id": d, "day": 0,
                  "packages": [[e, p, t] for (e, p), t in mine.items()]})
        if rnd.random() < 0.3:
            st.apply({"op": "freeze", "deployment_id": d, "from": rnd.randrange(0, 15),
                      "until": 20, "day": 0})
    return st


class PlanRules(unittest.TestCase):
    strategy = REFERENCE

    def test_random_worlds(self):
        rnd = random.Random(11)
        for trial in range(150):
            st = build(rnd)
            day = rnd.randrange(0, 21)
            slots = rnd.randrange(0, 7)
            plan = self.strategy.plan(st, day, slots)
            self.assertEqual(plan, self.strategy.plan(st, day, slots))
            used = set()
            pairs = set()
            for dep_id, eco, p, text in plan:
                dep = st.deps[dep_id]
                pkey = (eco, p)
                self.assertIn(day % 7, dep.windows)
                self.assertFalse(st.is_frozen(dep_id, day), (trial, dep_id))
                self.assertIn(pkey, dep.pkgs)
                key = parse(eco, text)
                rel = st.release_of(pkey, key)
                self.assertIsNotNone(rel)
                self.assertNotIn(key, rel.yanked)
                self.assertEqual(text, rel.text_of(key))
                self.assertGreater(key, dep.pkgs[pkey][1])
                self.assertNotIn((dep_id, pkey), pairs)
                pairs.add((dep_id, pkey))
                used.add((pkey, key) if eco != "plain" else (dep_id, pkey))
            self.assertLessEqual(len(used), slots)
            if len(used) < slots:
                for (dep_id, adv_id), e in st.exposures.items():
                    dep = st.deps[dep_id]
                    if day % 7 not in dep.windows or st.is_frozen(dep_id, day):
                        continue
                    if (dep_id, e.adv.pkey) in pairs:
                        continue
                    rel = st.releases[e.adv.pkey]
                    closing = [r for r in rel.vers if r > e.vt and r not in rel.yanked
                               and not e.adv.covers(r)]
                    self.assertEqual(closing, [], (trial, dep_id, adv_id, plan))


class NetNewPlanRules(PlanRules):
    strategy = NET_NEW

    def test_budget_falls_back_to_reference(self):
        rnd = random.Random(5)
        old = net_new_mod.BUDGET
        net_new_mod.BUDGET = 0
        try:
            for _ in range(40):
                st = build(rnd)
                day, slots = rnd.randrange(0, 21), rnd.randrange(0, 7)
                got = NET_NEW.plan(st, day, slots)
                self.assertEqual(got, REFERENCE.plan(st, day, slots))
        finally:
            net_new_mod.BUDGET = old

    def test_beats_nothing_it_should_not_and_closes_something(self):
        rnd = random.Random(21)
        for _ in range(60):
            st = build(rnd)
            day, slots = rnd.randrange(0, 21), rnd.randrange(1, 7)
            ref = REFERENCE.plan(st, day, slots)
            got = NET_NEW.plan(st, day, slots)
            self.assertEqual(bool(ref), bool(got))


if __name__ == "__main__":
    unittest.main()

"""Order tables for the four ecosystems, written from the stage-2 specification."""
import unittest

from app.eco import parse


def older(eco, a, b):
    return parse(eco, a) < parse(eco, b)


def same(eco, a, b):
    return parse(eco, a) == parse(eco, b)


class Plain(unittest.TestCase):
    def test_order_and_syntax(self):
        self.assertTrue(older("plain", "1.9.0", "1.10.0"))
        self.assertTrue(same("plain", "0.0.0", "0.0.0"))
        for bad in ("1.2", "1.2.3.4", "01.2.3", "1.2.3-rc", "v1.2.3", " 1.2.3", "1.2.3\n",
                    "1234567890.0.0", "١.٢.٣"):
            self.assertIsNone(parse("plain", bad), bad)


class Wren(unittest.TestCase):
    def test_prerelease_chain(self):
        chain = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-beta", "1.0.0-beta.2",
                 "1.0.0-rc.1", "1.0.0"]
        for a, b in zip(chain, chain[1:]):
            self.assertTrue(older("wren", a, b), (a, b))
        # numeric identifiers are newer than alphanumeric ones (the specification's rule)
        self.assertTrue(older("wren", "1.0.0-alpha", "1.0.0-1"))
        self.assertTrue(older("wren", "1.0.0-2", "1.0.0-10"))
        self.assertTrue(older("wren", "1.0.0-Z", "1.0.0-a"))
        self.assertTrue(older("wren", "1.0.0-a", "1.0.0-a.0"))

    def test_build_ignored_and_syntax(self):
        self.assertTrue(same("wren", "1.4.0+a", "1.4.0+b"))
        self.assertTrue(same("wren", "1.4.0-rc.2+exp.7", "1.4.0-rc.2"))
        self.assertIsNotNone(parse("wren", "1.0.0+001"))
        self.assertIsNotNone(parse("wren", "1.0.0-a-b.c--"))
        for bad in ("1.0.0-", "1.0.0-a..b", "1.0.0+", "1.0.0-01", "1.0.0-1234567890",
                    "1.0", "1.0.0-a_b", "1.0.0 ", "1.0.0+a+b"):
            self.assertIsNone(parse("wren", bad), bad)


class Heron(unittest.TestCase):
    def test_order(self):
        self.assertTrue(same("heron", "2.0", "2.0.0"))
        self.assertTrue(same("heron", "0!2.0", "2.0"))
        self.assertTrue(older("heron", "9.9", "1!0.1"))
        chain = ["2.0.dev0", "2.0a1", "2.0a2", "2.0b1", "2.0rc1", "2.0", "2.0.post1", "2.0.1"]
        for a, b in zip(chain, chain[1:]):
            self.assertTrue(older("heron", a, b), (a, b))
        self.assertTrue(older("heron", "1.4.2", "1.4.10"))

    def test_syntax(self):
        for good in ("2.0", "1.4.2", "1!0.3", "2.0rc1", "2.0.post3", "3.1.dev0", "1.2.3.4.5"):
            self.assertIsNotNone(parse("heron", good), good)
        for bad in ("2.0rc", "1.2.3.4.5.6", "2.0.post", "2.0-1", "2.0c1", "01.0", "1!", "!1",
                    "2.0.post3.dev1", "2.0rc1rc2"):
            self.assertIsNone(parse("heron", bad), bad)


class Crane(unittest.TestCase):
    def test_order(self):
        self.assertTrue(older("crane", "1.0~rc1-1", "1.0-1"))
        self.assertTrue(older("crane", "1.0~rc1", "1.0~rc2"))
        self.assertTrue(same("crane", "1.01", "1.1"))
        self.assertTrue(same("crane", "1.2", "1.2-0"))
        self.assertTrue(same("crane", "1.2a", "1.2a0"))
        self.assertTrue(older("crane", "1.2", "1.2.0"))
        self.assertTrue(older("crane", "1.2~", "1.2"))
        self.assertTrue(older("crane", "1.2", "1.2a"))
        self.assertTrue(older("crane", "1.2a", "1.2b"))
        self.assertTrue(older("crane", "1.2Z", "1.2a"))   # strings by code point
        self.assertTrue(older("crane", "1.2z", "1.2."))   # letters older than .
        self.assertTrue(older("crane", "1.2.", "1.2+"))   # . older than +
        self.assertTrue(older("crane", "1.9", "1.10"))
        self.assertTrue(older("crane", "2:0.9~rc1-1", "2:0.9-1"))
        self.assertTrue(older("crane", "9.9", "1:0.1"))
        self.assertTrue(older("crane", "1.2-1", "1.2-2"))
        self.assertTrue(older("crane", "1.2-9", "1.2-10"))

    def test_syntax(self):
        for good in ("1.2", "1.2-3", "2:0.9~rc1-1", "1.10+dfsg.1", "000000001", "1~"):
            self.assertIsNotNone(parse("crane", good), good)
        for bad in ("1.2-3-4", "a1", "1.2-", ":1.2", "01:1.2", "1.2:3", "0000000001",
                    "1.2_3", "1.2 ", "1.2-3\n"):
            self.assertIsNone(parse("crane", bad), bad)

    def test_longest_version_keeps_order(self):
        a = "1" + "a1" * 31 + "a"
        self.assertEqual(len(a), 64)
        self.assertIsNotNone(parse("crane", a))
        self.assertIsNone(parse("crane", a + "b"))
        self.assertTrue(older("crane", a, a + "") is False)


class AnyEcosystem(unittest.TestCase):
    def test_length_and_ascii(self):
        self.assertIsNone(parse("wren", "1.0.0-" + "a" * 59))
        self.assertIsNotNone(parse("wren", "1.0.0-" + "a" * 58))
        self.assertIsNone(parse("heron", "1.0é"))
        self.assertIsNone(parse("plain", 12))


if __name__ == "__main__":
    unittest.main()

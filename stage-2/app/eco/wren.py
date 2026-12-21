"""wren: MAJOR.MINOR.PATCH[-prerelease][+build].

Order: core as numbers; a version without a pre-release is newer than one with
one; pre-releases compare identifier by identifier (two numeric identifiers as
numbers, two alphanumeric ones as strings, a numeric identifier is newer than
an alphanumeric one; a pre-release equal to the first identifiers of a longer
one is older); build metadata is ignored.

Key: (major, minor, patch, pre) where pre is (1,) without a pre-release and
(0, id, id, ...) with one; an id is (1, number) or (0, text).
"""
import re

_NUM = r"(?:0|[1-9][0-9]{0,8})"
_IDS = r"[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*"
_RE = re.compile(r"(%s)\.(%s)\.(%s)(?:-(%s))?(?:\+(%s))?" % (_NUM, _NUM, _NUM, _IDS, _IDS))
_NUM_RE = re.compile(_NUM)
_DIGITS = re.compile(r"[0-9]+")


def parse(text):
    m = _RE.fullmatch(text)
    if m is None:
        return None
    core = (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    pre = m.group(4)
    if pre is None:
        return core + ((1,),)
    ids = []
    for ident in pre.split("."):
        if _DIGITS.fullmatch(ident):
            if _NUM_RE.fullmatch(ident) is None:
                return None
            ids.append((1, int(ident)))
        else:
            ids.append((0, ident))
    return core + ((0,) + tuple(ids),)

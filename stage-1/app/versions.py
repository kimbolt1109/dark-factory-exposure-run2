"""Versions and ranges (spec section 3)."""
import re

_VERSION = re.compile(
    r"(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})\.(0|[1-9][0-9]{0,8})"
)

# Sentinels for open range ends. Real components are 0..999999999.
NEG_INF = (-1, -1, -1)
POS_INF = (10 ** 10, 0, 0)


def parse_version(text):
    """Return (major, minor, patch) or None when `text` is not a version."""
    if type(text) is not str:
        return None
    m = _VERSION.fullmatch(text)
    if m is None:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def covers(ranges, version):
    """True when `version` (tuple) lies inside one of `ranges` [(lo, hi)]."""
    for lo, hi in ranges:
        if lo <= version < hi:
            return True
    return False

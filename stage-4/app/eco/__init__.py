"""Ecosystems: each has its own version text and order (stage 2).

parse(ecosystem, text) returns an order key or None. Two texts are the same
version exactly when their keys are equal; keys compare as the ecosystem's order.
"""
from . import crane, heron, plain, wren

# Sorted as strings: the order of a deployment's packages (spec "Ecosystems").
ECOSYSTEMS = ("crane", "heron", "plain", "wren")
_PARSERS = {"plain": plain.parse, "wren": wren.parse, "heron": heron.parse,
            "crane": crane.parse}

# Open range ends; compare below / above every key of every ecosystem because
# the first element of a key is a number from 0 to 999999999.
NEG_INF = (-1,)
POS_INF = (10 ** 10,)

MAX_LENGTH = 64


_MEMO_LIMIT = 300000
_memo = {e: {} for e in _PARSERS}


def parse(ecosystem, text):
    """Order key of `text` in `ecosystem`, or None when it is not a version.
    Answers are remembered: the same few thousand spellings come back on every
    scan, advisory and import."""
    if type(text) is not str:
        return None
    memo = _memo[ecosystem]
    try:
        return memo[text]
    except KeyError:
        pass
    if len(text) > MAX_LENGTH or not text.isascii():
        key = None
    else:
        key = _PARSERS[ecosystem](text)
    if len(memo) >= _MEMO_LIMIT:
        memo.clear()
    memo[text] = key
    return key

"""heron: [epoch!]release[suffix], suffix one of aN, bN, rcN, .postN, .devN.

Order: epoch; release component by component (the shorter taken as followed by
zeros); suffix .dev < a < b < rc < none < .post; same kind by number.

Key: (epoch, release padded to five numbers, suffix rank, suffix number).
"""
import re

_NUM = r"(?:0|[1-9][0-9]{0,8})"
_RE = re.compile(
    r"(?:(%s)!)?(%s(?:\.%s){0,4})(?:(a|b|rc)(%s)|\.(post|dev)(%s))?"
    % (_NUM, _NUM, _NUM, _NUM, _NUM))
_RANK = {"dev": 0, "a": 1, "b": 2, "rc": 3, "post": 5}


def parse(text):
    m = _RE.fullmatch(text)
    if m is None:
        return None
    epoch = int(m.group(1)) if m.group(1) is not None else 0
    release = [int(x) for x in m.group(2).split(".")]
    release += [0] * (5 - len(release))
    if m.group(3) is not None:
        rank, num = _RANK[m.group(3)], int(m.group(4))
    elif m.group(5) is not None:
        rank, num = _RANK[m.group(5)], int(m.group(6))
    else:
        rank, num = 4, 0
    return (epoch, tuple(release), rank, num)

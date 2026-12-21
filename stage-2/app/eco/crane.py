"""crane: [epoch:]upstream[-revision].

Order: epoch as a number, then the upstream parts, then the revisions (a
missing revision is 0). A part splits from the left into alternating runs, a
run of non-digits (perhaps empty) then a run of digits (perhaps empty), and so
on. Digit runs compare as numbers (empty is 0). Non-digit runs compare
character by character with ~ older than the end of the run, older than any
letter, letters older than '.', '.' older than '+'.

Key: (epoch, upstream, revision), the parts flattened into integers: for each
run pair the weights of its non-digit characters, 1 for the end of the run,
then the number. Parts are padded with empty pairs (1, 0) to a fixed length,
so versions that are the same version have the same key.
"""
import re

_NUM = r"(?:0|[1-9][0-9]{0,8})"
_EPOCH = re.compile(_NUM)
_UP = re.compile(r"[0-9][0-9A-Za-z.+~]*")
_REV = re.compile(r"[0-9A-Za-z.+~]+")
_RUNS = re.compile(r"[0-9]+")
_PAIRS = 36  # a part of at most 64 characters has at most 33 run pairs


def _weight(ch):
    if ch == "~":
        return 0
    if ch == ".":
        return 1000
    if ch == "+":
        return 1001
    return 100 + ord(ch)  # letters, by code point


def _part(text):
    out = []
    pairs = 0
    i, n = 0, len(text)
    while i < n:
        j = i
        while j < n and not text[j].isdigit():
            out.append(_weight(text[j]))
            j += 1
        out.append(1)
        k = j
        while k < n and text[k].isdigit():
            k += 1
        out.append(int(text[j:k]) if k > j else 0)
        pairs += 1
        i = k
    out.extend((1, 0) * (_PAIRS - pairs))
    return tuple(out)


def parse(text):
    epoch = 0
    rest = text
    if ":" in text:
        head, _, rest = text.partition(":")
        if _EPOCH.fullmatch(head) is None:
            return None
        epoch = int(head)
    if rest.count("-") > 1:
        return None
    up, dash, rev = rest.partition("-")
    if _UP.fullmatch(up) is None:
        return None
    if dash:
        if _REV.fullmatch(rev) is None:
            return None
    else:
        rev = "0"
    for part in (up, rev):
        for run in _RUNS.findall(part):
            if len(run) > 9:
                return None
    return (epoch, _part(up), _part(rev))

"""Verifier's own comparators for the four ecosystems, written from the stage-2 specification text only.
valid(eco, text) -> bool; cmp(eco, a, b) -> -1/0/1; canon(eco, v) -> hashable, equal iff the same version."""
import functools
import re

NUM = r'(?:0|[1-9][0-9]{0,8})'
ID = r'[0-9A-Za-z-]+'
ECOS = ['plain', 'wren', 'heron', 'crane']

_plain = re.compile(r'\A(%s)\.(%s)\.(%s)\Z' % (NUM, NUM, NUM))
_wren = re.compile(r'\A(%s)\.(%s)\.(%s)(?:-(%s(?:\.%s)*))?(?:\+(%s(?:\.%s)*))?\Z' % (NUM, NUM, NUM, ID, ID, ID, ID))
_heron = re.compile(r'\A(?:(%s)!)?(%s(?:\.%s){0,4})(?:(a|b|rc)(%s)|\.(post|dev)(%s))?\Z' % (NUM, NUM, NUM, NUM, NUM))
_crane = re.compile(r'\A(?:(%s):)?([0-9][0-9A-Za-z.+~]*)(?:-([0-9A-Za-z.+~]+))?\Z' % NUM)
_numre = re.compile(r'\A%s\Z' % NUM)


def _ascii(t):
    return isinstance(t, str) and t.isascii() and 0 < len(t) <= 64


def parse(eco, t):
    """Return a parsed structure or None when t is not a version of eco."""
    if not _ascii(t):
        return None
    if eco == 'plain':
        m = _plain.match(t)
        return tuple(int(x) for x in m.groups()) if m else None
    if eco == 'wren':
        m = _wren.match(t)
        if not m:
            return None
        core = tuple(int(x) for x in m.groups()[:3])
        pre = m.group(4)
        ids = None
        if pre is not None:
            ids = []
            for i in pre.split('.'):
                if i.isdigit():
                    if not _numre.match(i):
                        return None
                    ids.append((1, int(i), ''))  # numeric is newer than alphanumeric
                else:
                    ids.append((0, 0, i))
        return core, ids
    if eco == 'heron':
        m = _heron.match(t)
        if not m:
            return None
        epoch = int(m.group(1)) if m.group(1) else 0
        rel = tuple(int(x) for x in m.group(2).split('.'))
        while rel and rel[-1] == 0:
            rel = rel[:-1]
        if m.group(3):
            rank, n = {'a': 1, 'b': 2, 'rc': 3}[m.group(3)], int(m.group(4))
        elif m.group(5):
            rank, n = {'dev': 0, 'post': 5}[m.group(5)], int(m.group(6))
        else:
            rank, n = 4, 0
        return epoch, rel, rank, n
    if eco == 'crane':
        m = _crane.match(t)
        if not m:
            return None
        up, rev = m.group(2), m.group(3)
        if t.count('-') > 1 and (rev is None):
            return None
        for part in (up, rev or ''):
            for run in re.findall(r'[0-9]+', part):
                if len(run) > 9:
                    return None
        epoch = int(m.group(1)) if m.group(1) else 0
        return epoch, _runs(up), _runs(rev if rev is not None else '0')
    return None


def _runs(s):
    out = []
    i = 0
    while i < len(s):
        j = i
        while j < len(s) and not s[j].isdigit():
            j += 1
        k = j
        while k < len(s) and s[k].isdigit():
            k += 1
        out.append((s[i:j], int(s[j:k]) if k > j else 0))
        i = k
    while out and out[-1] == ('', 0):
        out.pop()
    return out


def _w(c):
    if c == '~':
        return (-1, '')
    if c.isalpha():
        return (1, c)
    if c == '.':
        return (2, '')
    return (3, '')  # '+'


def _cmp_nd(a, b):
    ka = [_w(c) for c in a] + [(0, '')]
    kb = [_w(c) for c in b] + [(0, '')]
    return (ka > kb) - (ka < kb)


def _cmp_runs(ra, rb):
    for i in range(max(len(ra), len(rb))):
        x = ra[i] if i < len(ra) else ('', 0)
        y = rb[i] if i < len(rb) else ('', 0)
        c = _cmp_nd(x[0], y[0])
        if c:
            return c
        if x[1] != y[1]:
            return -1 if x[1] < y[1] else 1
    return 0


def valid(eco, t):
    return parse(eco, t) is not None


def cmp(eco, a, b):
    pa, pb = parse(eco, a), parse(eco, b)
    assert pa is not None and pb is not None, (eco, a, b)
    if eco in ('plain', 'heron'):
        return (pa > pb) - (pa < pb)
    if eco == 'wren':
        if pa[0] != pb[0]:
            return -1 if pa[0] < pb[0] else 1
        ia, ib = pa[1], pb[1]
        if ia is None and ib is None:
            return 0
        if ia is None:
            return 1
        if ib is None:
            return -1
        return (ia > ib) - (ia < ib)
    # crane
    if pa[0] != pb[0]:
        return -1 if pa[0] < pb[0] else 1
    c = _cmp_runs(pa[1], pb[1])
    if c:
        return c
    return _cmp_runs(pa[2], pb[2])


def canon(eco, v):
    p = parse(eco, v)
    if eco in ('plain', 'heron'):
        return p
    if eco == 'wren':
        return (p[0], None if p[1] is None else tuple(p[1]))
    return (p[0], tuple(p[1]), tuple(p[2]))


def sort_versions(eco, vs):
    return sorted(vs, key=functools.cmp_to_key(lambda a, b: cmp(eco, a, b)))
